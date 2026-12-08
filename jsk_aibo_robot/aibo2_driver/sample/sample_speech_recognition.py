#!/usr/bin/env python3
"""sample_speech_recognition: exercise speech_recognition_bridge by
listening on speech_to_text (speech_recognition_msgs/
SpeechRecognitionCandidates) for --duration seconds and printing whatever
final transcripts arrive.

speech_recognition_bridge only publishes a *complete* (is_complete=true)
utterance (see that bridge's own docstring), so this script publishes
nothing itself: talk near the robot, in whichever language aibo2_driver's
`language` launch arg last set (default ja-JP), while it's running.

Usage:
    ./sample_speech_recognition.py                  # listen 20s
    ./sample_speech_recognition.py --duration 60 --topic speech_to_text
"""

import argparse
import time

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy

from speech_recognition_msgs.msg import SpeechRecognitionCandidates


class SpeechRecognitionListener(Node):

    def __init__(self, topic):
        super().__init__('sample_speech_recognition')
        self.utterance_count = 0
        qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE)
        self.create_subscription(SpeechRecognitionCandidates, topic, self._on_candidates, qos)

    def _on_candidates(self, msg):
        self.utterance_count += 1
        for transcript, confidence in zip(msg.transcript, msg.confidence):
            self.get_logger().info('heard: "{}" (confidence={:.2f})'.format(transcript, confidence))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--duration', type=float, default=20.0,
                        help='how long to listen [s] (default 20.0)')
    parser.add_argument('--topic', default='speech_to_text',
                        help="must match speech_recognition_bridge's voice_topic param "
                             "(default speech_to_text)")
    args = parser.parse_args()

    rclpy.init()
    node = SpeechRecognitionListener(args.topic)
    node.get_logger().info('listening on {} for {:.0f}s -- talk near the robot now'.format(
        args.topic, args.duration))

    end_time = time.monotonic() + args.duration
    while time.monotonic() < end_time:
        rclpy.spin_once(node, timeout_sec=0.2)

    if node.utterance_count == 0:
        node.get_logger().warning(
            'no utterances arrived -- either nobody finished a sentence, '
            'or the bridge/aibo-sdk recognizer path is broken')
    else:
        node.get_logger().info('received {} utterance(s)'.format(node.utterance_count))

    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
