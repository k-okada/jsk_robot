#!/usr/bin/env python3
"""SIM-only: bridges Isaac's scenario-driven stimulus events into the real
cognition/perception topics aibo's own firmware would normally publish, so
database_talker's event_relay.py (and anything else watching those topics)
gets genuine event-driven triggers in the SIM instead of relying only on
its startup/max-interval fallback.

aibo-sim-isaac's scripts/scenario.py can fire a 'stimulus' action (kind:
speech or touch) from a scripted scene, publishing it as JSON on
/isaac_sim/scenario/stimulus (confirmed: the SIM really does publish this
during a running scenario). Nothing in the SIM or app converts that into
aibo's own event topics though (confirmed: /cognition/stimulation_cognizer/
stimulation_info and /perception/touch/gesture never publish in this SIM,
even with a stimulus actively firing) -- that conversion is this bridge.

speech -> /cognition/stimulation_cognizer/stimulation_info
    (stimulation_msgs/msg/StimulationInfo, type=SPEECH, matching aibo's own
    built-in speech recognizer's path into the cognition layer)
touch  -> both /cognition/stimulation_cognizer/stimulation_info
    (type=TOUCH) and /perception/touch/gesture (touch_msgs/msg/
    TouchGesture) -- event_relay.py watches both independently (see
    aibo_database_logger.launch.xml), matching how a real touch produces
    both a cognition-layer stimulation event and a perception-layer
    gesture detection.

speech also -> /cognition/stimulation_cognizer/stimulation_direction
    (std_msgs/String, JSON: stamp/tracking_id/direction_base/distance/text).
    StimulationInfo.speech_stimulation has no direction field (a real aibo
    has no sound-source-localization hardware either, so this isn't a gap
    in the message -- there's nothing for the real robot to fill it with),
    but scenario.py's own _stimulus() already computes a base_link-frame
    direction_base from the scripted speaker's position, same idea as
    PersonInfo's pose_l that look_for_face/look_at_interest already use
    directly without a TF lookup. A plain JSON side-channel (matching how
    the SIM's own /isaac_sim/scenario/stimulus already works) avoids
    widening stimulation_msgs -- a real interface-package change -- just
    for this SIM-only direction estimate. behavior_manager.py's
    attend_to_stimulus behavior turns the robot toward it.

Not aibo-specific logic beyond the topic/type choice above -- the kind:
speech/touch split and field names come straight from scenario.py's own
stimulus schema.

Usage: run alongside the SIM (scenario actively firing stimulus events)
and aibo_database_logger's event_relay.py:
    ros2 run aibo_driver sim_stimulus_bridge.py
"""

import json

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from std_msgs.msg import String

from stimulation_msgs.msg import StimulationInfo
from touch_msgs.msg import TouchGesture

STIMULUS_TOPIC = "/isaac_sim/scenario/stimulus"
STIMULATION_INFO_TOPIC = "/cognition/stimulation_cognizer/stimulation_info"
TOUCH_GESTURE_TOPIC = "/perception/touch/gesture"
STIMULATION_DIRECTION_TOPIC = "/cognition/stimulation_cognizer/stimulation_direction"

# scenario.py's stimulus 'where' strings -> TouchGesture.where_flags index
# (fixed order: head, chin, back)
WHERE_INDEX = {"head": 0, "chin": 1, "back": 2}

# scenario.py's stimulus 'gesture' strings -> TouchGesture.GESTURE_* constants
GESTURE_ID = {
    "tap": TouchGesture.GESTURE_TAP,
    "pet_short": TouchGesture.GESTURE_PET_SHORT,
    "pet_long": TouchGesture.GESTURE_PET_LONG,
    "scratch": TouchGesture.GESTURE_SCRATCH,
    "hold": TouchGesture.GESTURE_HOLD,
    "hug": TouchGesture.GESTURE_HUG,
    "lift": TouchGesture.GESTURE_LIFT,
}


class SimStimulusBridge(Node):

    def __init__(self):
        super().__init__("sim_stimulus_bridge")
        qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.create_subscription(String, STIMULUS_TOPIC, self._on_stimulus, qos)
        self._stim_pub = self.create_publisher(StimulationInfo, STIMULATION_INFO_TOPIC, 10)
        self._touch_pub = self.create_publisher(TouchGesture, TOUCH_GESTURE_TOPIC, 10)
        self._direction_pub = self.create_publisher(String, STIMULATION_DIRECTION_TOPIC, 10)
        self.get_logger().warn(
            "sim_stimulus_bridge: {} -> {} (speech/touch), {} (touch only), {} (speech only) "
            "-- SIM only, do not run this against the real robot".format(
                STIMULUS_TOPIC, STIMULATION_INFO_TOPIC, TOUCH_GESTURE_TOPIC, STIMULATION_DIRECTION_TOPIC))

    def _on_stimulus(self, msg):
        try:
            data = json.loads(msg.data)
        except (ValueError, TypeError):
            self.get_logger().warn("sim_stimulus_bridge: non-JSON stimulus, ignored: {!r}".format(msg.data))
            return

        kind = data.get("kind")
        source = data.get("source", "")
        now = self.get_clock().now().to_msg()

        if kind == "speech":
            text = data.get("text", "")
            if not text:
                return
            info = StimulationInfo()
            info.header.stamp = now
            info.type = StimulationInfo.STIMULATION_TYPE_SPEECH
            info.speech_stimulation.transcript = text
            info.speech_stimulation.confidence = 1.0
            info.speech_stimulation.tracking_id = source
            self._stim_pub.publish(info)
            self.get_logger().info("sim_stimulus_bridge: speech -> {!r}".format(text))

            direction_base = data.get("direction_base")
            if direction_base is not None:
                payload = {
                    "stamp": data.get("sim_time"),
                    "tracking_id": source,
                    "direction_base": direction_base,
                    "distance": data.get("distance"),
                    "text": text,
                }
                self._direction_pub.publish(String(data=json.dumps(payload, ensure_ascii=False)))

        elif kind == "touch":
            where = data.get("where", "head")
            gesture = data.get("gesture", "pet_short")
            info = StimulationInfo()
            info.header.stamp = now
            info.type = StimulationInfo.STIMULATION_TYPE_TOUCH
            info.touch_stimulation.where_flags = [i == WHERE_INDEX.get(where, 0) for i in range(3)]
            info.touch_stimulation.tracking_id = source
            self._stim_pub.publish(info)

            gesture_msg = TouchGesture()
            gesture_msg.header.stamp = now
            gesture_msg.event_type = TouchGesture.EVENT_END  # one-shot: already a completed gesture
            gesture_msg.where_flags = info.touch_stimulation.where_flags
            gesture_msg.where_scores = [1.0 if f else 0.0 for f in gesture_msg.where_flags]
            gesture_msg.gesture_id = GESTURE_ID.get(gesture, TouchGesture.GESTURE_UNKNOWN)
            gesture_msg.strength = TouchGesture.STRENGTH_WEAK
            gesture_msg.confidence = 1.0
            gesture_msg.t_start = now
            self._touch_pub.publish(gesture_msg)
            self.get_logger().info(
                "sim_stimulus_bridge: touch -> where={} gesture={}".format(where, gesture))

        else:
            self.get_logger().info(
                "sim_stimulus_bridge: stimulus kind {!r} has no bridge yet, ignored".format(kind))


def main():
    rclpy.init()
    node = SimStimulusBridge()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
