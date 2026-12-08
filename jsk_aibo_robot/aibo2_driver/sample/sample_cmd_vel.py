#!/usr/bin/env python3
"""sample_cmd_vel: exercise cmd_vel_bridge by publishing /cmd_vel directly,
no teleop keyboard/joystick needed.

Publishes a single geometry_msgs/Twist repeatedly for --duration seconds
(cmd_vel_bridge re-issues a motion_integrator move every tick as long as
/cmd_vel keeps arriving; it stops on its own --cmd-vel-timeout after the
last message), then falls silent.

Usage:
    ./sample_cmd_vel.py                       # walk straight, 0.3 m/s, 2 s
    ./sample_cmd_vel.py --angular 0.5 --linear 0.0 --duration 3   # turn in place
    ./sample_cmd_vel.py --linear 0.2 --angular 0.3 --duration 4  # arc
"""

import argparse
import time

import rclpy
from rclpy.node import Node

from geometry_msgs.msg import Twist


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--linear', type=float, default=0.3, help='linear.x [m/s] (default 0.3)')
    parser.add_argument('--angular', type=float, default=0.0, help='angular.z [rad/s] (default 0.0)')
    parser.add_argument('--duration', type=float, default=2.0, help='how long to keep publishing [s] (default 2.0)')
    parser.add_argument('--rate', type=float, default=10.0, help='publish rate [Hz] (default 10.0)')
    args = parser.parse_args()

    rclpy.init()
    node = Node('sample_cmd_vel')
    pub = node.create_publisher(Twist, '/cmd_vel', 10)

    twist = Twist()
    twist.linear.x = args.linear
    twist.angular.z = args.angular

    node.get_logger().info('publishing linear.x={} angular.z={} for {}s'.format(
        args.linear, args.angular, args.duration))

    end_time = time.monotonic() + args.duration
    period = 1.0 / args.rate
    while time.monotonic() < end_time:
        pub.publish(twist)
        rclpy.spin_once(node, timeout_sec=period)

    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
