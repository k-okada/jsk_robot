"""Shared conversions from aibo-sdk's normalized-image-coordinate perception_msgs
geometry (BoundingBox2DStamped, Keypoint2D) to opencv_apps' pixel-coordinate
geometry (Rect, Point2D, Keypoint), used by both object_recognition_bridge.py
and human_recognition_bridge.py.
"""

from opencv_apps.msg import Keypoint, Rect


def bbox_to_rect(bbox, image_width, image_height):
    "perception_msgs/BoundingBox2DStamped (normalized, center+size) -> opencv_apps/Rect (pixels, center+size)."
    center = bbox.bbox.center.position
    return Rect(
        x=center.x * image_width,
        y=center.y * image_height,
        width=bbox.bbox.size_x * image_width,
        height=bbox.bbox.size_y * image_height,
    )


def keypoint2d_to_keypoint(kp, image_width, image_height):
    "perception_msgs/Keypoint2D (normalized) -> opencv_apps/Keypoint (pixels)."
    return Keypoint(
        name=_body_part_name(kp.key),
        x=kp.point.x * image_width,
        y=kp.point.y * image_height,
        visibility=kp.score,
        presence=kp.existence,
    )


def _body_part_name(key):
    "'BODY_PARTS_ID_LEFT_SHOULDER' -> 'left_shoulder', matching opencv_apps dnn_pose_estimation's own naming style."
    prefix = 'BODY_PARTS_ID_'
    if key.startswith(prefix):
        key = key[len(prefix):]
    return key.lower()
