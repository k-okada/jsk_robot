"""look_at_bridge: /look_at_point, /clicked_point (geometry_msgs/PointStamped)
    -> /behavior/neck_controller/move_neck (neck_controller_msgs/action/MoveNeck)

rviz2's stock "Publish Point" tool publishes PointStamped on /clicked_point,
so clicking a point in rviz turns the robot's head/eyes toward it -- the
same "stock rviz tool -> aibo-sdk action" pattern nav2_bridge uses for "2D
Nav Goal". Only target_type=POSITION is bridged (not OBJECT/PERSON/
VPS_MARKER/GREEN_BALL tracking-by-uuid, which has no natural standard-ROS
input type); send to /look_at_point for an explicit, non-rviz-specific name.

Parameters:
  request_seconds (double, default 3.0) - how long to hold the gaze once it starts [s]
  timeout_seconds (double, default 5.0) - give up if motion hasn't started by then [s]
  priority        (int, default MoveNeck.Goal.PRIORITY_BASE_MOVE_NORMAL) - 10 (min) to 90 (max)
  speed           (double, default 0.0) - angular speed [deg/s] (0 = aibo-sdk's own default)
"""

from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy

from geometry_msgs.msg import PointStamped
from neck_controller_msgs.action import MoveNeck

GOAL_TOPICS = ['/look_at_point', '/clicked_point']
MOVE_NECK_ACTION = '/behavior/neck_controller/move_neck'


class LookAtBridge(Node):

    def __init__(self):
        super().__init__('look_at_bridge')

        self.declare_parameter('request_seconds', 3.0)
        self.declare_parameter('timeout_seconds', 5.0)
        self.declare_parameter('priority', MoveNeck.Goal.PRIORITY_BASE_MOVE_NORMAL)
        self.declare_parameter('speed', 0.0)
        self._request_seconds = self.get_parameter('request_seconds').value
        self._timeout_seconds = self.get_parameter('timeout_seconds').value
        self._priority = self.get_parameter('priority').value
        self._speed = self.get_parameter('speed').value

        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE)
        self._goal_seq = 0
        self._goal_handle = None
        for topic in GOAL_TOPICS:
            self.create_subscription(PointStamped, topic, self._on_point, qos)
        self._move_neck_client = ActionClient(self, MoveNeck, MOVE_NECK_ACTION)

        self.get_logger().info('{} -> {}'.format(', '.join(GOAL_TOPICS), MOVE_NECK_ACTION))

    def _on_point(self, point):
        self.get_logger().info(
            'look-at point received: frame={} x={:.2f} y={:.2f} z={:.2f}'.format(
                point.header.frame_id, point.point.x, point.point.y, point.point.z))

        if not self._move_neck_client.wait_for_server(timeout_sec=10.0):
            self.get_logger().error('{} action server not available'.format(MOVE_NECK_ACTION))
            return

        if self._goal_handle is not None:
            self._goal_handle.cancel_goal_async()
            self._goal_handle = None

        self._goal_seq += 1
        goal = MoveNeck.Goal()
        goal.seqid = 'look_at_bridge_goal_{}'.format(self._goal_seq)
        goal.tag = 'look_at_bridge'
        goal.timeout_seconds = self._timeout_seconds
        goal.request_seconds = self._request_seconds
        goal.priority = self._priority
        goal.target_type = MoveNeck.Goal.TARGET_TYPE_POSITION
        goal.position = point.point
        goal.frame_id = point.header.frame_id
        goal.w = self._speed

        send_future = self._move_neck_client.send_goal_async(goal)
        send_future.add_done_callback(self._on_goal_response)

    def _on_goal_response(self, future):
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.get_logger().error('goal rejected by {}'.format(MOVE_NECK_ACTION))
            return
        self._goal_handle = goal_handle
        result_future = goal_handle.get_result_async()
        result_future.add_done_callback(self._on_result)

    def _on_result(self, future):
        self._goal_handle = None
        result = future.result().result
        if result.success:
            self.get_logger().info('look-at finished')
        else:
            self.get_logger().error('look-at failed: {}'.format(result.error_type))
