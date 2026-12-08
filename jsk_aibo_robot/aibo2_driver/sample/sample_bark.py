#!/usr/bin/env python3
"""sample_bark: play aibo-sdk's built-in voice/vocalization sounds, straight
through /system/audio_ctrl/play (audio_interfaces/PlayRequest) -- no bridge
in between, unlike sample_speak.py (which goes through audio_play_bridge's
sound_play-compatible robotsound topic).

Per docs/api/content-values/sound-categories.md, the "voice" family has
exactly three categories (playback varies by the robot's personality
setting): bark, whine, yap. (Everything else documented there -- breath,
cheer, eatCookie, etc. -- are one-shot sound effects/music, not voice.)

Usage:
    ./sample_bark.py                 # plays bark, whine, yap in turn, 2s apart
    ./sample_bark.py --category yap  # just one
"""

import argparse
import time
import uuid

import rclpy
from rclpy.node import Node

from audio_interfaces.msg import PlayRequest

PLAY_TOPIC = '/system/audio_ctrl/play'
VOICE_CATEGORIES = ['bark', 'whine', 'yap']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--category', choices=VOICE_CATEGORIES,
                        help='play just this one (default: all three, in turn)')
    parser.add_argument('--pause', type=float, default=2.0,
                        help='seconds between sounds when playing all three (default 2.0)')
    args = parser.parse_args()

    rclpy.init()
    node = Node('sample_bark')
    pub = node.create_publisher(PlayRequest, PLAY_TOPIC, 10)
    time.sleep(0.5)  # let the publisher match audio_manager's subscription first

    categories = [args.category] if args.category else VOICE_CATEGORIES
    for category in categories:
        node.get_logger().info('playing: {}'.format(category))
        pub.publish(PlayRequest(request_id=uuid.uuid4().hex, category=category))
        rclpy.spin_once(node, timeout_sec=args.pause)

    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
