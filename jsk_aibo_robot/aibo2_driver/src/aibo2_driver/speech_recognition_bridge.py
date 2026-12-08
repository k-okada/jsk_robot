"""speech_recognition_bridge: converts aibo-sdk's built-in speech recognition
(perception_msgs/Speech on /perception/speech/transcript) to
ros_speech_recognition's own output format (speech_recognition_msgs/
SpeechRecognitionCandidates), published on the same default topic name
(voice_topic, default 'speech_to_text') speech_recognition_node.py itself
uses -- so anything already consuming that topic works unmodified against
aibo's own recognizer, in whichever language aibo2_driver's own `language`
param last set via /perception/speech/switch_language.

Only is_complete=true (final) results are published, matching
ros_speech_recognition's own candidates topic, which likewise carries
finished utterances rather than every partial update. Confidence is a
string enum on the aibo side ("very high"/"high"/"middle"/"low", empty for
partial results); mapped to speech_recognition_msgs' float32 1.0/0.75/0.5/0.25
(0.0 if empty/unrecognized).
"""

from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy

from perception_msgs.msg import Speech
from speech_recognition_msgs.msg import SpeechRecognitionCandidates

TRANSCRIPT_TOPIC = '/perception/speech/transcript'

CONFIDENCE_SCORE = {
    'very high': 1.0,
    'high': 0.75,
    'middle': 0.5,
    'low': 0.25,
}


class SpeechRecognitionBridge(Node):

    def __init__(self):
        super().__init__('speech_recognition_bridge')
        self.declare_parameter('voice_topic', 'speech_to_text')
        voice_topic = self.get_parameter('voice_topic').value

        qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
        self._pub = self.create_publisher(SpeechRecognitionCandidates, voice_topic, 10)
        self.create_subscription(Speech, TRANSCRIPT_TOPIC, self._on_speech, qos)
        self.get_logger().info('{} -> {}'.format(TRANSCRIPT_TOPIC, voice_topic))

    def _on_speech(self, msg):
        if not msg.is_complete or not msg.results:
            return
        alternatives = msg.results[0].alternatives
        if not alternatives:
            return
        self._pub.publish(SpeechRecognitionCandidates(
            transcript=[alt.transcript for alt in alternatives],
            confidence=[CONFIDENCE_SCORE.get(alt.confidence, 0.0) for alt in alternatives],
        ))
