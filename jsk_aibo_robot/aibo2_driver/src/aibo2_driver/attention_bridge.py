"""attention_bridge: sets aibo-sdk's microphone attention sense once at
startup, via /intention/attention_orchestrator/set_profile
(attention_msgs/msg/AttentionProfile).

Without this, audio_sense defaults to OFF and the microphone is not
actually listening, so voice_audio_bridge/speech_recognition_bridge receive
only near-silent noise and empty recognition results even while a person is
clearly talking near the robot (confirmed empirically: /audio arrives but at
~1% of full scale, and speech_to_text utterances arrive with empty
transcripts).

Only audio_sense is set here (the other fields are left as empty strings),
since per docs/api/api.md, "Senses specified with an empty string ... are
not changed" -- this does not touch ground_sense/target_sense/tactile_sense/
taste_sense/cognition_sense, which other parts of the system (or Ego) may
already be managing.

Parameters:
  audio_sense (string, default 'STBY') - set to '' to not change audio_sense
    at all (e.g. if something else is already managing it)
"""

from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy

from attention_msgs.msg import AttentionProfile

SET_PROFILE_TOPIC = '/intention/attention_orchestrator/set_profile'


class AttentionBridge(Node):

    def __init__(self):
        super().__init__('attention_bridge')
        self.declare_parameter('audio_sense', AttentionProfile.PROFILE_STBY)
        audio_sense = self.get_parameter('audio_sense').value

        # transient_local per docs/api/api.md, matching the publisher's QoS.
        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                          durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self._pub = self.create_publisher(AttentionProfile, SET_PROFILE_TOPIC, qos)

        if audio_sense:
            # Give the publisher a moment to match the orchestrator's
            # subscription before publishing (transient_local only replays to
            # subscribers that exist by the time this message is sent).
            self._startup_timer = self.create_timer(0.5, lambda: self._set_audio_sense(audio_sense))
        else:
            self.get_logger().info('audio_sense parameter is empty, leaving attention profile untouched')

    def _set_audio_sense(self, audio_sense):
        self._startup_timer.cancel()
        self._pub.publish(AttentionProfile(audio_sense=audio_sense))
        self.get_logger().info('set audio_sense={} via {}'.format(audio_sense, SET_PROFILE_TOPIC))
