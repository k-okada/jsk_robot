"""voice_audio_bridge: aibo's own speech-enhanced, VAD-segmented,
single-channel mic audio (perception_msgs/ExtAudioData on
/perception/voice/extracted_voice; 16 kHz, 16-bit, published only during an
utterance) bridged to the generic audio_common_msgs/AudioData format
ros_speech_recognition expects, so it can run speech recognition against
aibo's own microphone feed (in whichever language aibo2_driver's own
`language` param last set via /perception/speech/switch_language).
"""

import array

from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy

from perception_msgs.msg import ExtAudioData
from audio_common_msgs.msg import AudioData

EXTRACTED_VOICE_TOPIC = '/perception/voice/extracted_voice'
AUDIO_TOPIC = '/audio'


class VoiceAudioBridge(Node):

    def __init__(self):
        super().__init__('voice_audio_bridge')
        qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.create_subscription(ExtAudioData, EXTRACTED_VOICE_TOPIC, self._on_extracted_voice, qos)
        self._pub_audio = self.create_publisher(AudioData, AUDIO_TOPIC, 10)
        self.get_logger().info('{} -> {}'.format(EXTRACTED_VOICE_TOPIC, AUDIO_TOPIC))

    def _on_extracted_voice(self, msg):
        # int16[] interleaved samples -> raw little-endian PCM bytes;
        # AudioData itself carries no format metadata, so the consumer
        # (ros_speech_recognition's ROSAudio) is configured to match:
        # 16 kHz, 16-bit, single channel, matching ExtAudioData's own format.
        self._pub_audio.publish(AudioData(data=array.array('h', msg.data).tobytes()))
