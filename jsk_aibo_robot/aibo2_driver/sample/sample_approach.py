#!/usr/bin/env python3
"""sample_approach: exercise approach_bridge by publishing a single
/approach_target (the recognizer class name to walk up to).

Usage:
    ./sample_approach.py Person   # walk up to the nearest recognized person
    ./sample_approach.py ""       # cancel the current approach
"""

import argparse

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy

from std_msgs.msg import String


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target_class_name',
                        help='recognizer class name to approach (e.g. Person), '
                             'or "" to cancel')
    args = parser.parse_args()

    rclpy.init()
    node = Node('sample_approach')
    qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE)
    pub = node.create_publisher(String, '/approach_target', qos)

    node.get_logger().info('publishing approach_target="{}"'.format(args.target_class_name))

    # publish a couple of times: approach_bridge's subscription may not have
    # matched this late publisher's single shot yet (no latching)
    for _ in range(3):
        pub.publish(String(data=args.target_class_name))
        rclpy.spin_once(node, timeout_sec=0.2)

    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
