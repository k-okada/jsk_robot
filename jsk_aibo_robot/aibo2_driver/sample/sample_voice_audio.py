#!/usr/bin/env python3
"""sample_voice_audio: exercise voice_audio_bridge by listening on /audio
(audio_common_msgs/AudioData) for --duration seconds and reporting what
arrives.

voice_audio_bridge only relays audio while aibo-sdk's own VAD detects an
utterance (/perception/voice/extracted_voice is "published only during an
utterance" -- see that bridge's own docstring), so this script publishes
nothing itself: talk near the robot while it's running.

Usage:
    ./sample_voice_audio.py                       # listen 15s, report stats
    ./sample_voice_audio.py --duration 30 --wav-out /tmp/voice.wav
"""

import argparse
import time
import wave

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy

from audio_common_msgs.msg import AudioData

AUDIO_TOPIC = '/audio'
# Matches ExtAudioData's own format; see voice_audio_bridge.py.
SAMPLE_RATE_HZ = 16000
SAMPLE_WIDTH_BYTES = 2  # int16


class VoiceAudioListener(Node):

    def __init__(self):
        super().__init__('sample_voice_audio')
        self.msg_count = 0
        self.byte_count = 0
        self._chunks = []
        qos = QoSProfile(depth=50, reliability=ReliabilityPolicy.RELIABLE)
        self.create_subscription(AudioData, AUDIO_TOPIC, self._on_audio, qos)

    def _on_audio(self, msg):
        self.msg_count += 1
        self.byte_count += len(msg.data)
        self._chunks.append(bytes(msg.data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--duration', type=float, default=15.0,
                        help='how long to listen [s] (default 15.0)')
    parser.add_argument('--wav-out', help='also write received PCM to this .wav file')
    args = parser.parse_args()

    rclpy.init()
    node = VoiceAudioListener()
    node.get_logger().info('listening on {} for {:.0f}s -- talk near the robot now'.format(
        AUDIO_TOPIC, args.duration))

    end_time = time.monotonic() + args.duration
    while time.monotonic() < end_time:
        rclpy.spin_once(node, timeout_sec=0.2)

    seconds_of_audio = node.byte_count / SAMPLE_WIDTH_BYTES / SAMPLE_RATE_HZ
    node.get_logger().info('received {} message(s), {} bytes ({:.2f}s of audio)'.format(
        node.msg_count, node.byte_count, seconds_of_audio))

    if node.msg_count == 0:
        node.get_logger().warning(
            'no audio arrived -- either nobody spoke, or the bridge/aibo-sdk VAD path is broken')
    elif args.wav_out:
        with wave.open(args.wav_out, 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(SAMPLE_WIDTH_BYTES)
            wf.setframerate(SAMPLE_RATE_HZ)
            wf.writeframes(b''.join(node._chunks))
        node.get_logger().info('wrote {}'.format(args.wav_out))

    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
