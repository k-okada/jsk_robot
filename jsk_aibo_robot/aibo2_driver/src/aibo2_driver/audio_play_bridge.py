"""audio_play_bridge: sound_play-compatible (and audio_play-compatible, for
pre-synthesized raw audio) playback, routed through aibo-sdk's own
RegisterCustomSound+PlayRequest audio_ctrl API (aibo has no onboard speech
synthesis, only sound playback).

Three ways in:
  - topic 'robotsound' (sound_play_msgs/SoundRequest) -- sound_play's own
    topic interface; sound_play.libsoundplay.SoundClient and most existing
    clients use this.
  - action 'sound_play' (sound_play_msgs/action/SoundRequest) -- sound_play's
    own action interface, same dispatch. Simplification: the goal succeeds
    once the request is dispatched, not once the sound actually finishes
    playing (result.playing just reflects whether a PlayRequest was already
    issued synchronously by the time the goal completes -- true for a
    built-in category, false for a file/raw-bytes request, whose
    RegisterCustomSound round-trip is async).
  - topic 'audio' (audio_common_msgs/AudioData) -- audio_play_node.cpp's own
    topic/type, for piping already-synthesized audio (e.g. VOICEVOX) in
    directly as raw WAV bytes, no filesystem round-trip needed. Each
    message is treated as one complete WAV file, not a continuous PCM
    chunk stream (aibo-sdk's own audio_ctrl API is register-then-play, not
    a streaming sink).

SoundRequest dispatch (sound_play_msgs/SoundRequest.sound/.command):
  - sound == PLAY_FILE: arg is a local WAV file path (arg2, if set, is a
    package name the path is resolved relative to -- same convention
    sound_play_node.py itself uses). Read, register, play.
  - sound == SAY: NOT supported -- aibo has no onboard speech synthesis.
    Synthesize to a WAV file yourself first (e.g. sound_play + VOICEVOX's
    text2wave replacement, or any other TTS) and send PLAY_FILE instead.
  - sound >= 0 (PR2's built-in BACKINGUP/NEEDS_PLUGGING/etc. codes, which
    have no aibo equivalent): treated as "play one of aibo's own built-in
    system sounds" instead -- arg is taken directly as the aibo
    PlayRequest category (e.g. "bark", "barkHappy", "growl"), defaulting
    to "bark" if arg is empty. No registration needed; system categories
    play directly.
  - command == PLAY_STOP: stops the request(s) started by a previous call
    with the same sound value (sound == ALL stops every request this
    bridge has outstanding).
  - command == PLAY_START (loop): aibo-sdk's own PlayRequest.loop=true is
    rejected by the robot (ERROR_UNSUPPORTED), so this bridge logs a
    warning and plays once instead of looping.

volume (SoundRequest.volume) has no equivalent in PlayRequest and is
ignored.
"""

import os
import threading
import uuid

from rclpy.action import ActionServer
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy

from ament_index_python.packages import get_package_share_directory

from audio_common_msgs.msg import AudioData
from audio_interfaces.msg import AudioStatus, PlayRequest, StopRequest
from audio_interfaces.srv import RegisterCustomSound, UnregisterCustomSound
from sound_play_msgs.action import SoundRequest as SoundRequestAction
from sound_play_msgs.msg import SoundRequest

PLAY_TOPIC = '/system/audio_ctrl/play'
STOP_TOPIC = '/system/audio_ctrl/stop'
STATUS_TOPIC = '/system/audio_manager/status'
REGISTER_SERVICE = '/system/audio_ctrl/register_custom_sound'
UNREGISTER_SERVICE = '/system/audio_ctrl/unregister_custom_sound'

ROBOTSOUND_TOPIC = 'robotsound'
SOUND_PLAY_ACTION = 'sound_play'
AUDIO_TOPIC = 'audio'

DEFAULT_BUILTIN_CATEGORY = 'bark'


class _PendingSound:
    "Bookkeeping for one dispatched sound, correlated by request_id via AudioStatus."

    def __init__(self, sound, custom_uuid=None):
        self.sound = sound              # originating SoundRequest.sound, so PLAY_STOP can target it by value
        self.custom_uuid = custom_uuid  # set if this request registered a custom (file/raw-bytes) sound to clean up


class AudioPlayBridge(Node):

    def __init__(self):
        super().__init__('audio_play_bridge')
        self._lock = threading.Lock()
        self._pending = {}  # request_id -> _PendingSound

        qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE)
        self._play_pub = self.create_publisher(PlayRequest, PLAY_TOPIC, qos)
        self._stop_pub = self.create_publisher(StopRequest, STOP_TOPIC, qos)
        self.create_subscription(AudioStatus, STATUS_TOPIC, self._on_audio_status, qos)

        self._register_client = self.create_client(RegisterCustomSound, REGISTER_SERVICE)
        self._unregister_client = self.create_client(UnregisterCustomSound, UNREGISTER_SERVICE)

        self.create_subscription(SoundRequest, ROBOTSOUND_TOPIC, self._on_sound_request, 10)
        self.create_subscription(AudioData, AUDIO_TOPIC, self._on_audio_data, 10)
        self._action_server = ActionServer(self, SoundRequestAction, SOUND_PLAY_ACTION, self._execute_action)

        self.get_logger().info(
            '{} / {} ({}) -> {} / {}'.format(
                ROBOTSOUND_TOPIC, SOUND_PLAY_ACTION, AUDIO_TOPIC, PLAY_TOPIC, REGISTER_SERVICE))

    # ------------------------------------------------------------------
    # entry points
    # ------------------------------------------------------------------
    def _on_sound_request(self, msg):
        self._dispatch(msg)

    def _execute_action(self, goal_handle):
        request_id = self._dispatch(goal_handle.request.sound_request)
        goal_handle.succeed()
        result = SoundRequestAction.Result()
        result.playing = request_id is not None
        return result

    def _on_audio_data(self, msg):
        self._play_bytes(bytes(msg.data), category_hint='audio_play_bridge')

    # ------------------------------------------------------------------
    # dispatch
    # ------------------------------------------------------------------
    def _dispatch(self, req):
        if req.command == SoundRequest.PLAY_STOP:
            self._stop(req.sound)
            return None

        if req.sound == SoundRequest.SAY:
            self.get_logger().error(
                'SAY is not supported -- aibo has no onboard speech synthesis. '
                'Synthesize to a WAV file yourself (e.g. VOICEVOX) and send PLAY_FILE instead.')
            return None

        if req.command == SoundRequest.PLAY_START:
            self.get_logger().warning(
                'looping is not supported by aibo-sdk (PlayRequest.loop is rejected); playing once instead')

        if req.sound == SoundRequest.PLAY_FILE:
            path = req.arg
            if req.arg2:
                path = os.path.join(get_package_share_directory(req.arg2), req.arg)
            try:
                with open(path, 'rb') as f:
                    wav_data = f.read()
            except OSError as e:
                self.get_logger().error('could not read {}: {}'.format(path, e))
                return None
            return self._play_bytes(wav_data, category_hint='audio_play_bridge', sound=req.sound)

        # req.sound >= 0: aibo has no equivalent of PR2's built-in BACKINGUP/
        # NEEDS_PLUGGING/etc. sounds -- reuse arg as an aibo system sound
        # category instead (e.g. "bark", "barkHappy", "growl").
        category = req.arg or DEFAULT_BUILTIN_CATEGORY
        return self._play_category(category, sound=req.sound)

    # ------------------------------------------------------------------
    # playback
    # ------------------------------------------------------------------
    def _play_category(self, category, sound=None):
        request_id = uuid.uuid4().hex
        with self._lock:
            self._pending[request_id] = _PendingSound(sound)
        self._play_pub.publish(PlayRequest(request_id=request_id, category=category))
        return request_id

    def _play_bytes(self, wav_data, category_hint, sound=None):
        if not self._register_client.wait_for_service(timeout_sec=5.0):
            self.get_logger().error('{} not available'.format(REGISTER_SERVICE))
            return None
        category = '{}_{}'.format(category_hint, uuid.uuid4().hex)
        future = self._register_client.call_async(RegisterCustomSound.Request(
            category=category, client_tag='aibo2_driver', wav_data=list(wav_data), replace=True))
        future.add_done_callback(lambda f, sound=sound: self._on_registered(f, sound))
        # the request_id isn't known synchronously (registration is async);
        # PLAY_STOP by sound value still works once _on_registered runs.
        return None

    def _on_registered(self, future, sound):
        res = future.result()
        if not res.accepted:
            self.get_logger().error('register_custom_sound rejected (error_code={}): {}'.format(
                res.error_code, res.error_message))
            return
        request_id = uuid.uuid4().hex
        with self._lock:
            self._pending[request_id] = _PendingSound(sound, custom_uuid=res.uuid)
        self._play_pub.publish(PlayRequest(request_id=request_id, category=res.category_resolved))

    def _stop(self, sound):
        with self._lock:
            if sound == SoundRequest.ALL:
                request_ids = list(self._pending.keys())
            else:
                request_ids = [rid for rid, p in self._pending.items() if p.sound == sound]
        for request_id in request_ids:
            self._stop_pub.publish(StopRequest(request_id=request_id))

    # ------------------------------------------------------------------
    # cleanup: unregister a custom (file/raw-bytes) sound once it's done
    # ------------------------------------------------------------------
    def _on_audio_status(self, msg):
        if msg.status not in (AudioStatus.STATUS_STOPPED, AudioStatus.STATUS_ERROR, AudioStatus.STATUS_CANCELLED):
            return
        with self._lock:
            pending = self._pending.pop(msg.request_id, None)
        if pending is not None and pending.custom_uuid:
            self._unregister_client.call_async(UnregisterCustomSound.Request(uuid=pending.custom_uuid))
