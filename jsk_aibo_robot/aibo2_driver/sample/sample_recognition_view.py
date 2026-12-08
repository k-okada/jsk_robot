#!/usr/bin/env python3
"""sample_recognition_view: overlay object_recognition_bridge/
human_recognition_bridge output on the live head camera feed, to sanity-
check the recognition bridges visually instead of just reading topic dumps.

Subscribes directly to aibo-sdk's own /sensor/head_rgb/image_color/
compressed (sensor_msgs/CompressedImage, JPEG) -- decoded with cv2.imdecode,
no cv_bridge needed for that part -- and draws the latest opencv_apps
Detection/Face/Skeleton rects on top of each new frame. For a Skeleton, each
keypoint above KEYPOINT_PRESENCE_THRESHOLD is drawn as a dot AND connected to
its neighbors along SKELETON_BONES (standard COCO/OpenPose limb topology), so
it reads as a stick-figure skeleton rather than a scatter of isolated joints.

The annotated frame is always republished too, both as a plain
sensor_msgs/Image on /recognition_view/image (cv_bridge, bgr8) and, since
re-encoding the already-decoded frame with cv2.imencode is nearly free, as
a sensor_msgs/CompressedImage (JPEG) on /recognition_view/image/compressed
(the image_transport naming convention, though this just publishes it
directly rather than running a republish node) -- this is what makes it
usable as the "annotated camera view" panel of the rqt dashboard, viewed
with `ros2 run rqt_image_view rqt_image_view --args /recognition_view/image`,
instead of only being a standalone debugging tool.

Usage:
    ./sample_recognition_view.py                  # publish + cv2.imshow window
    ./sample_recognition_view.py --no-display      # publish only, no window (for SSH/headless use)
    ./sample_recognition_view.py --save-dir /tmp/frames  # also write frames to disk
"""

import argparse
import os

import cv2
import numpy as np

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from cv_bridge import CvBridge

from sensor_msgs.msg import CompressedImage, Image
from opencv_apps.msg import DetectionArrayStamped, FaceArrayStamped, SkeletonArrayStamped

IMAGE_TOPIC = '/sensor/head_rgb/image_color/compressed'
DETECTIONS_TOPIC = '/object_recognition_bridge/detections'
FACES_TOPIC = '/human_recognition_bridge/faces'
SKELETONS_TOPIC = '/human_recognition_bridge/skeletons'
VIEW_TOPIC = '/recognition_view/image'
VIEW_COMPRESSED_TOPIC = '/recognition_view/image/compressed'  # image_transport convention

DETECTION_COLOR = (0, 255, 0)
FACE_COLOR = (255, 0, 0)
SKELETON_COLOR = (0, 165, 255)
KEYPOINT_PRESENCE_THRESHOLD = 0.3

# Bone (limb) connections between named keypoints, standard COCO/OpenPose
# topology -- aibo-sdk's BodyBone only ever estimates the COCO 17 points (see
# human_recognition_bridge's docstring), so hand/foot keypoints (thumb/index/
# pinky, big_toe/small_toe/heel) are always absent/low-presence and simply
# never draw a line here. Names match perception_convert.py's
# _body_part_name() output (e.g. 'BODY_PARTS_ID_LEFT_SHOULDER' -> 'left_shoulder').
SKELETON_BONES = [
    ('nose', 'neck'),
    ('nose', 'right_eye'), ('right_eye', 'right_ear'),
    ('nose', 'left_eye'), ('left_eye', 'left_ear'),
    ('neck', 'right_shoulder'), ('right_shoulder', 'right_elbow'), ('right_elbow', 'right_wrist'),
    ('neck', 'left_shoulder'), ('left_shoulder', 'left_elbow'), ('left_elbow', 'left_wrist'),
    ('right_shoulder', 'left_shoulder'),
    ('neck', 'right_hip'), ('right_hip', 'right_knee'), ('right_knee', 'right_ankle'),
    ('neck', 'left_hip'), ('left_hip', 'left_knee'), ('left_knee', 'left_ankle'),
    ('right_hip', 'left_hip'),
]


def _draw_rect(img, rect, label, color):
    x0 = int(rect.x - rect.width / 2)
    y0 = int(rect.y - rect.height / 2)
    x1 = int(rect.x + rect.width / 2)
    y1 = int(rect.y + rect.height / 2)
    cv2.rectangle(img, (x0, y0), (x1, y1), color, 2)
    if label:
        cv2.putText(img, label, (x0, max(0, y0 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)


def _draw_skeleton(img, skeleton, color):
    _draw_rect(img, skeleton.rect, skeleton.label, color)
    by_name = {kp.name: kp for kp in skeleton.keypoints if kp.presence > KEYPOINT_PRESENCE_THRESHOLD}
    for name_a, name_b in SKELETON_BONES:
        a, b = by_name.get(name_a), by_name.get(name_b)
        if a is not None and b is not None:
            cv2.line(img, (int(a.x), int(a.y)), (int(b.x), int(b.y)), color, 2)
    for kp in by_name.values():
        cv2.circle(img, (int(kp.x), int(kp.y)), 3, color, -1)


class RecognitionView(Node):

    def __init__(self, save_dir, display):
        super().__init__('sample_recognition_view')
        self._save_dir = save_dir
        if save_dir:
            os.makedirs(save_dir, exist_ok=True)
        self._display = display
        self._frame_count = 0
        self._detections = None
        self._faces = None
        self._skeletons = None
        self._bridge = CvBridge()

        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.create_subscription(CompressedImage, IMAGE_TOPIC, self._on_image, qos)
        self.create_subscription(DetectionArrayStamped, DETECTIONS_TOPIC, self._on_detections, qos)
        self.create_subscription(FaceArrayStamped, FACES_TOPIC, self._on_faces, qos)
        self.create_subscription(SkeletonArrayStamped, SKELETONS_TOPIC, self._on_skeletons, qos)
        self._view_pub = self.create_publisher(Image, VIEW_TOPIC, qos)
        self._view_compressed_pub = self.create_publisher(CompressedImage, VIEW_COMPRESSED_TOPIC, qos)
        self.get_logger().info('{} (+ {}, {}, {}) -> {}, {}{}'.format(
            IMAGE_TOPIC, DETECTIONS_TOPIC, FACES_TOPIC, SKELETONS_TOPIC, VIEW_TOPIC,
            VIEW_COMPRESSED_TOPIC,
            ' + cv2.imshow' if display else '') +
            (', also saving to {}'.format(save_dir) if save_dir else ''))

    def _on_detections(self, msg):
        self._detections = msg

    def _on_faces(self, msg):
        self._faces = msg

    def _on_skeletons(self, msg):
        self._skeletons = msg

    def _on_image(self, msg):
        img = cv2.imdecode(np.frombuffer(bytes(msg.data), dtype=np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            self.get_logger().warning('failed to decode frame')
            return

        if self._detections is not None:
            for d in self._detections.detections:
                _draw_rect(img, d.rect, '{} {:.2f}'.format(d.label, d.score), DETECTION_COLOR)
        if self._faces is not None:
            for f in self._faces.faces:
                _draw_rect(img, f.face, '{:.2f}'.format(f.confidence), FACE_COLOR)
        if self._skeletons is not None:
            for s in self._skeletons.skeletons:
                _draw_skeleton(img, s, SKELETON_COLOR)

        out_msg = self._bridge.cv2_to_imgmsg(img, encoding='bgr8')
        out_msg.header = msg.header
        self._view_pub.publish(out_msg)

        ok, encoded = cv2.imencode('.jpg', img)
        if ok:
            compressed_msg = CompressedImage()
            compressed_msg.header = msg.header
            compressed_msg.format = 'jpeg'
            compressed_msg.data = encoded.tobytes()
            self._view_compressed_pub.publish(compressed_msg)

        if self._save_dir:
            path = os.path.join(self._save_dir, 'frame_{:06d}.jpg'.format(self._frame_count))
            cv2.imwrite(path, img)
            self._frame_count += 1
        if self._display:
            cv2.imshow('aibo2_driver: recognition view', img)
            cv2.waitKey(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--save-dir', help='also write frames here as JPEGs')
    parser.add_argument('--no-display', action='store_true',
                        help='skip the cv2.imshow window (for running headless/over SSH); '
                             'publishing to {} happens either way'.format(VIEW_TOPIC))
    args = parser.parse_args()

    rclpy.init()
    node = RecognitionView(args.save_dir, display=not args.no_display)
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        cv2.destroyAllWindows()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
