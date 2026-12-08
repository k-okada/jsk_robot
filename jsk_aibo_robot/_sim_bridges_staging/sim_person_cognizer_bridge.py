#!/usr/bin/env python3
"""SIM-only stand-in for /cognition/person_cognizer/person_info.

This SIM produces no person/object cognition data at all (no camera-based
person detection pipeline) -- confirmed: /cognition/person_cognizer/
person_info never publishes, so look_for_face/look_at_interest's
ctx.persons always stays empty and those behaviors never apply, regardless
of what's actually visible in the camera.

Also publishes a stimulation_msgs/msg/StimulationInfo HUMAN stimulus (on
/cognition/stimulation_cognizer/stimulation_info) once per tracked person
every STIMULATION_INTERVAL_SEC while they stay visible -- NOT every
PersonInfoArray tick: event_summarizers.py's own docstring says
StimulationInfo is "one message per actual occurrence", and
aibo_event_logger (mongo_record) logs this raw topic unfiltered/undeduped
(unlike event_relay.py's derived EventText, which does dedup) -- so
publishing it at the full 5Hz PersonInfoArray rate floods mongo with one
near-identical HUMAN document per person every 200ms forever. This is what
makes a person being visible in the SIM get logged/captioned/stored via
the real pipeline (event_relay.py -> aibo_event_logger / VQA-capture
trigger -> store_image_description.py), with no aibo_driver-side
special-casing needed at all.

This node fakes it from ground truth instead, the same idea as
sim_stimulus_bridge.py: aibo-sim-isaac already publishes exact world poses
for the robot (/isaac_sim/robot/ground_truth_pose, from quadruped_robot.py)
and for each scripted person (/isaac_sim/manipulable_object/{name}/pose,
from manipulable_object.py) -- this just transforms each person's world
pose into the robot's base_link frame (the same 2D-yaw-rotation math
scenario.py's own _stimulus() uses for its direction_base) and republishes
it as a PersonInfoArray.

face_detection_score is always left `nan` (face not found) on purpose: this
SIM has no actual face-detection vision pipeline either, so there is no
real score to report, and leaving it nan is what correctly makes
look_for_face trigger (its own job is to react to "person visible, face
status unknown/not found" -- see look_for_face.py). Whether the face is
*actually* visible in the rendered camera view at a given neck angle is
then a real, checkable question -- answerable the normal way (VQA caption
on a capture_jpeg grab), not something this bridge should fake an answer to.

Only the characters named in PERSON_NAMES are tracked (hardcoded to this
scene's /person1, /person2 -- no general way to enumerate manipulable
people from outside the Kit process). tracking_id is just the character's
own stage path (e.g. "/person1"), stable for as long as this bridge runs.

Do NOT run this against the real robot -- it has an actual person_cognizer
of its own, and this would just feed it fake ground-truth data instead of
real vision.

Usage: ros2 run aibo_driver sim_person_cognizer_bridge.py
"""

import math

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy

from geometry_msgs.msg import PoseStamped
from human_info_msgs.msg import PersonInfoArray, PersonInfo
from stimulation_msgs.msg import StimulationInfo

PERSON_NAMES = ["/person1", "/person2"]
ROBOT_POSE_TOPIC = "/isaac_sim/robot/ground_truth_pose"
PERSON_INFO_TOPIC = "/cognition/person_cognizer/person_info"
STIMULATION_TOPIC = "/cognition/stimulation_cognizer/stimulation_info"
PUBLISH_HZ = 5.0
STIMULATION_HZ = 0.2  # max rate for the "saw a person" stimulus per
# tracking_id -- well below PUBLISH_HZ on purpose, see module docstring

NAN = float("nan")


def _yaw_from_quat(q):
    w, x, y, z = q.w, q.x, q.y, q.z
    return math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z))


class SimPersonCognizerBridge(Node):

    def __init__(self):
        super().__init__("sim_person_cognizer_bridge")
        qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
        self._robot_pose = None
        self._person_poses = {}
        self._last_stimulus_ns = {}  # tracking_id -> clock.now().nanoseconds

        self.create_subscription(PoseStamped, ROBOT_POSE_TOPIC, self._on_robot_pose, qos)
        for name in PERSON_NAMES:
            topic = "/isaac_sim/manipulable_object/{}/pose".format(name.lstrip("/"))
            self.create_subscription(
                PoseStamped, topic,
                (lambda msg, n=name: self._on_person_pose(n, msg)), qos)

        self._pub = self.create_publisher(PersonInfoArray, PERSON_INFO_TOPIC, 10)
        self._stimulation_pub = self.create_publisher(StimulationInfo, STIMULATION_TOPIC, 10)
        self.create_timer(1.0 / PUBLISH_HZ, self._on_timer)

        self.get_logger().warn(
            "sim_person_cognizer_bridge: faking {} from ground-truth poses ({}) for {} "
            "-- SIM only, do not run this against the real robot".format(
                PERSON_INFO_TOPIC, ROBOT_POSE_TOPIC, PERSON_NAMES))

    def _on_robot_pose(self, msg):
        self._robot_pose = msg

    def _on_person_pose(self, name, msg):
        self._person_poses[name] = msg

    def _on_timer(self):
        if self._robot_pose is None:
            return
        rx = self._robot_pose.pose.position.x
        ry = self._robot_pose.pose.position.y
        rz = self._robot_pose.pose.position.z
        ryaw = _yaw_from_quat(self._robot_pose.pose.orientation)
        c, s = math.cos(-ryaw), math.sin(-ryaw)

        now = self.get_clock().now().to_msg()
        array = PersonInfoArray()
        array.header.stamp = now
        array.header.frame_id = "base_link"

        for name, pose_msg in self._person_poses.items():
            dx = pose_msg.pose.position.x - rx
            dy = pose_msg.pose.position.y - ry
            dz = pose_msg.pose.position.z - rz
            bx = c * dx - s * dy
            by = s * dx + c * dy

            info = PersonInfo()
            info.common.tracking_id = name
            info.common.score = 1.0
            info.common.is_lost = False
            info.common.distance = math.hypot(bx, by)
            info.common.pose_l.header.stamp = now
            info.common.pose_l.header.frame_id = "base_link"
            info.common.pose_l.pose.position.x = bx
            info.common.pose_l.pose.position.y = by
            info.common.pose_l.pose.position.z = dz
            info.common.pose_l.pose.orientation.w = 1.0
            # face_detection_score left nan -- see module docstring
            info.specifics.face_detection_score = NAN
            info.specifics.identification_score = NAN
            info.specifics.identification_status.value = "unidentified"
            array.persons.append(info)

            now_ns = self.get_clock().now().nanoseconds
            last_ns = self._last_stimulus_ns.get(name)
            if last_ns is None or (now_ns - last_ns) / 1e9 >= 1.0 / STIMULATION_HZ:
                self._last_stimulus_ns[name] = now_ns
                stim = StimulationInfo()
                stim.header.stamp = now
                stim.type = StimulationInfo.STIMULATION_TYPE_HUMAN
                stim.human_stimulation.tracking_id = name
                self._stimulation_pub.publish(stim)

        array.num_persons = len(array.persons)
        self._pub.publish(array)


def main():
    rclpy.init()
    node = SimPersonCognizerBridge()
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
