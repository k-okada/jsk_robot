"""human_recognition_bridge: converts aibo-sdk's per-person face and body-
skeleton estimates (perception_msgs/Humans on /perception/human/human_pose --
rectified, 3D-lifted) to opencv_apps' own formats, so existing opencv_apps
tooling/consumers work against aibo's own perception unmodified:

  - face_detection's FaceArrayStamped (one Face per tracked person's face)
  - dnn_pose_estimation's SkeletonArrayStamped (one Skeleton per tracked
    person's body; hand skeletons are NOT bridged -- aibo-sdk only exposes
    hand keypoints in 3D (HandBone.keypoints_optical_frame/camera_link),
    with no 2D keypoint list to convert, unlike BodyBone's body_parts_2d)

label/confidence on the Face side and label/id/score on the Skeleton side
are filled from the same per-person detection score and tracking_id --
aibo-sdk's raw perception layer doesn't resolve a person's name (that's
/cognition/person_cognizer/person_info, a separate, identified/tracked
layer this bridge does not read).
"""

from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy

from opencv_apps.msg import Face, FaceArrayStamped, Skeleton, SkeletonArrayStamped
from perception_msgs.msg import Humans

from aibo2_driver.perception_convert import bbox_to_rect, keypoint2d_to_keypoint

HUMAN_POSE_TOPIC = '/perception/human/human_pose'
FACE_TOPIC = '~/faces'
SKELETON_TOPIC = '~/skeletons'


class HumanRecognitionBridge(Node):

    def __init__(self):
        super().__init__('human_recognition_bridge')
        qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
        self._face_pub = self.create_publisher(FaceArrayStamped, FACE_TOPIC, 10)
        self._skeleton_pub = self.create_publisher(SkeletonArrayStamped, SKELETON_TOPIC, 10)
        self.create_subscription(Humans, HUMAN_POSE_TOPIC, self._on_humans, qos)
        self.get_logger().info('{} -> {}, {}'.format(HUMAN_POSE_TOPIC, FACE_TOPIC, SKELETON_TOPIC))

    def _on_humans(self, msg):
        width = msg.camera_info.width
        height = msg.camera_info.height

        faces = FaceArrayStamped(header=msg.header)
        skeletons = SkeletonArrayStamped(header=msg.header)
        for human in msg.humans:
            face = human.face
            if face.uuid:
                faces.faces.append(Face(
                    face=bbox_to_rect(face.detection_2d, width, height),
                    label=face.uuid,
                    confidence=face.detection_confidence,
                ))

            body = human.body_bone
            if body.tracking_id > 0:
                tracking_id = body.tracking_id if body.tracking_id <= 0x7fffffff else -1
                skeletons.skeletons.append(Skeleton(
                    label='person',
                    id=tracking_id,
                    score=body.detection_score,
                    rect=bbox_to_rect(body.detection_2d, width, height),
                    keypoints=[keypoint2d_to_keypoint(kp, width, height)
                               for kp in body.body_parts_2d.keypoints],
                ))

        self._face_pub.publish(faces)
        self._skeleton_pub.publish(skeletons)
