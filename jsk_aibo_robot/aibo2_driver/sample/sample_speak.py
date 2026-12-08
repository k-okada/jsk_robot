#!/usr/bin/env python3
"""sample_speak: exercise audio_play_bridge's sound_play-compatible
'robotsound' topic.

aibo has no onboard speech synthesis -- "speak" here means playing an
already-synthesized WAV file (PLAY_FILE), e.g. one made by VOICEVOX or
festival ahead of time. Without --wav, falls back to playing a built-in
aibo system sound category (default "bark"), just to sanity-check that the
whole robotsound -> audio_ctrl pipeline is alive without needing a WAV file.

Usage:
    ./sample_speak.py                          # plays the built-in "bark" category
    ./sample_speak.py --category barkHappy      # a different built-in category
    ./sample_speak.py --wav /path/to/hello.wav  # plays that WAV file (PLAY_FILE)
"""

import argparse
import time

import rclpy
from rclpy.node import Node

from sound_play_msgs.msg import SoundRequest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wav', help='path to a WAV file to play (PLAY_FILE)')
    parser.add_argument('--category', default='bark',
                        help='built-in aibo system sound category to play if --wav is not given (default "bark")')
    args = parser.parse_args()

    rclpy.init()
    node = Node('sample_speak')
    pub = node.create_publisher(SoundRequest, 'robotsound', 10)

    if args.wav:
        req = SoundRequest(sound=SoundRequest.PLAY_FILE, command=SoundRequest.PLAY_ONCE, arg=args.wav)
        node.get_logger().info('playing file: {}'.format(args.wav))
    else:
        req = SoundRequest(sound=0, command=SoundRequest.PLAY_ONCE, arg=args.category)
        node.get_logger().info('playing built-in category: {}'.format(args.category))

    # give the publisher a moment to match audio_play_bridge's subscription
    # before the only message goes out (no latching on this topic)
    time.sleep(0.5)
    pub.publish(req)
    rclpy.spin_once(node, timeout_sec=0.5)

    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
