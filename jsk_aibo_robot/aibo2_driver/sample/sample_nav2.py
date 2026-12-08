#!/usr/bin/env python3
"""sample_nav2: exercise nav2_bridge by publishing a single /goal_pose,
the same message rviz2's "2D Nav Goal" tool sends.

Usage:
    ./sample_nav2.py 1.0 0.5             # x=1.0 y=0.5, facing +x
    ./sample_nav2.py 1.0 0.5 --yaw 1.57  # facing +y
    ./sample_nav2.py 1.0 0.5 --frame map
"""

import argparse
import math

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy

from geometry_msgs.msg import PoseStamped


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('x', type=float, help='goal x [m]')
    parser.add_argument('y', type=float, help='goal y [m]')
    parser.add_argument('--yaw', type=float, default=0.0, help='goal heading [rad] (default 0.0)')
    parser.add_argument('--frame', default='odom', help='header.frame_id (default odom)')
    args = parser.parse_args()

    rclpy.init()
    node = Node('sample_nav2')
    qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE)
    pub = node.create_publisher(PoseStamped, '/goal_pose', qos)

    goal = PoseStamped()
    goal.header.frame_id = args.frame
    goal.header.stamp = node.get_clock().now().to_msg()
    goal.pose.position.x = args.x
    goal.pose.position.y = args.y
    goal.pose.orientation.z = math.sin(args.yaw / 2.0)
    goal.pose.orientation.w = math.cos(args.yaw / 2.0)

    node.get_logger().info('publishing goal x={} y={} yaw={} frame={}'.format(
        args.x, args.y, args.yaw, args.frame))

    # publish a couple of times: nav2_bridge's subscription may not have
    # matched this late publisher's single shot yet (no latching)
    for _ in range(3):
        pub.publish(goal)
        rclpy.spin_once(node, timeout_sec=0.2)

    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
