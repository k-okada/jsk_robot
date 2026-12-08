"""Shared helpers for aibo_apps game scripts (janken_app, hi_low_app, ...).

Not an executable itself -- a plain sibling module, installed alongside the
app scripts and imported via sys.path (see the `import aibo_apps_common`
line at the top of each app for how it's found).
"""

import base64
import os
import subprocess
import tempfile
import threading
import time

import rclpy
from openai_ros.srv import AudioSpeech
from speech_recognition_msgs.msg import SpeechRecognitionCandidates


class Speaker:
    """Text-to-speech via openai_ros's /openai/audio_speech, played locally
    with aplay. speak() blocks until playback finishes, so callers don't
    need their own sequencing."""

    def __init__(self, node, voice='alloy', model='tts-1'):
        self.node = node
        self.voice = voice
        self.model = model
        self.client = node.create_client(AudioSpeech, '/openai/audio_speech')
        self.node.get_logger().info("waiting for /openai/audio_speech")
        self.client.wait_for_service()

    def speak(self, text):
        self.node.get_logger().info("speak: {}".format(text))
        req = AudioSpeech.Request()
        req.model = self.model
        req.voice = self.voice
        req.input = text
        req.response_format = 'wav'

        # nothing else spins this node (no background spin thread, unlike
        # make_aibo_diary.py), so spin_until_future_complete is the correct
        # way to wait here, not database_talker's _ServiceProxy polling
        # pattern (that one exists specifically to avoid this call when a
        # node IS already being spun elsewhere)
        future = self.client.call_async(req)
        rclpy.spin_until_future_complete(self.node, future)
        result = future.result()
        if result is None or not result.content:
            self.node.get_logger().error("speak('{}') failed: empty response".format(text))
            return

        audio_bytes = base64.b64decode(bytes(result.content))
        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as f:
            f.write(audio_bytes)
            wav_path = f.name
        try:
            subprocess.run(['aplay', '-q', wav_path], check=False)
        finally:
            os.unlink(wav_path)


class SpeechListener:
    """Buffers the latest /speech_to_text transcript so apps can poll for
    "did the user say X in the last N seconds" without missing anything
    published between checks."""

    def __init__(self, node):
        self._lock = threading.Lock()
        self._latest = None  # (text, monotonic_time)
        node.create_subscription(
            SpeechRecognitionCandidates, '/speech_to_text', self._callback, 1)

    def _callback(self, msg):
        if not msg.transcript:
            return
        with self._lock:
            self._latest = (msg.transcript[0], time.monotonic())

    def wait_for_match(self, node, keywords_map, timeout):
        """Spin until a transcript (newer than the call) matches one of
        keywords_map's keyword lists, or timeout (s) elapses. keywords_map:
        {result_key: [keyword, ...]}. Returns the matching result_key, or
        None on timeout."""
        import rclpy
        start = time.monotonic()
        with self._lock:
            self._latest = None
        while time.monotonic() - start < timeout:
            rclpy.spin_once(node, timeout_sec=0.1)
            with self._lock:
                latest = self._latest
            if latest is not None:
                text, _ = latest
                for key, keywords in keywords_map.items():
                    if any(k in text for k in keywords):
                        return key
        return None
