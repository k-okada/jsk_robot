"""object_recognition_bridge: converts aibo-sdk's raw object detection
(perception_msgs/Objects on /perception/object/object -- bounding box +
category + score per detected person/cat/dog/aibo toy/general object, in
normalized image coordinates) to opencv_apps' own dnn_object_detection
format (opencv_apps/DetectionArrayStamped, pixel coordinates), so existing
opencv_apps-based tooling/consumers work against aibo's own detector
unmodified.

tracking_id (int64, SDK's own numbering, 0=invalid) is carried through as
Detection.id; Detection.data and Detection.corners (code/marker-only fields
in opencv_apps' own usage) are left empty, there's no aibo equivalent.
"""

from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy

from opencv_apps.msg import Detection, DetectionArrayStamped
from perception_msgs.msg import Objects

from aibo2_driver.perception_convert import bbox_to_rect

OBJECT_TOPIC = '/perception/object/object'
DETECTION_TOPIC = '~/detections'


class ObjectRecognitionBridge(Node):

    def __init__(self):
        super().__init__('object_recognition_bridge')
        qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
        self._pub = self.create_publisher(DetectionArrayStamped, DETECTION_TOPIC, 10)
        self.create_subscription(Objects, OBJECT_TOPIC, self._on_objects, qos)
        self.get_logger().info('{} -> {}'.format(OBJECT_TOPIC, DETECTION_TOPIC))

    def _on_objects(self, msg):
        width = msg.camera_info.width
        height = msg.camera_info.height
        out = DetectionArrayStamped(header=msg.header)
        for obj in msg.objects:
            out.detections.append(Detection(
                label=obj.category,
                id=int(obj.tracking_id) if obj.tracking_id <= 0x7fffffff else -1,
                score=obj.category_score,
                rect=bbox_to_rect(obj.detection_2d, width, height),
            ))
        self._pub.publish(out)
