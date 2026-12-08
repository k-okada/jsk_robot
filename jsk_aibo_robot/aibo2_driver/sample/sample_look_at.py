#!/usr/bin/env python3
"""sample_look_at: exercise look_at_bridge by publishing a single
/look_at_point, the same message type rviz2's "Publish Point" tool sends
(on /clicked_point, also subscribed by look_at_bridge).

Usage:
    ./sample_look_at.py 0.5 0.0 0.0              # look 0.5m straight ahead (base_link)
    ./sample_look_at.py 0.3 0.2 0.1 --frame map
"""

import argparse

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy

from geometry_msgs.msg import PointStamped


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('x', type=float, help='target x [m]')
    parser.add_argument('y', type=float, help='target y [m]')
    parser.add_argument('z', type=float, help='target z [m]')
    parser.add_argument('--frame', default='base_link', help='header.frame_id (default base_link)')
    args = parser.parse_args()

    rclpy.init()
    node = Node('sample_look_at')
    qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE)
    pub = node.create_publisher(PointStamped, '/look_at_point', qos)

    point = PointStamped()
    point.header.frame_id = args.frame
    point.header.stamp = node.get_clock().now().to_msg()
    point.point.x = args.x
    point.point.y = args.y
    point.point.z = args.z

    node.get_logger().info('publishing look-at point x={} y={} z={} frame={}'.format(
        args.x, args.y, args.z, args.frame))

    # publish a couple of times: look_at_bridge's subscription may not have
    # matched this late publisher's single shot yet (no latching)
    for _ in range(3):
        pub.publish(point)
        rclpy.spin_once(node, timeout_sec=0.2)

    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
