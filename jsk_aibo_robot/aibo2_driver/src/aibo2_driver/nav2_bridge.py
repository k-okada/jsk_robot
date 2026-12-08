"""nav2_bridge: /goal_pose, /move_base_simple/goal (geometry_msgs/PoseStamped)
    -> /behavior/move_controller/navigate_to_pose
       (move_controller_msgs/action/NavigateToPose)

rviz2's stock "2D Nav Goal" tool just publishes a PoseStamped (topic name
depends on rviz2 version, both are subscribed here). aibo's own
NavigateToPose is richer than the standard nav2_msgs one (it also carries
gaze/movement-style parameters), so this fills those with sensible defaults
and forwards the goal.

Parameters:
  distance_tolerance (double, default 0.15) - nav goal acceptance radius [m]
  speed              (double, default TargetMove.TARGET_SPEED_NORMAL_TROT) - nav linear speed [m/s]
  gait               (string, default 'auto') - nav goal gait
"""

from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy

from geometry_msgs.msg import PoseStamped
from move_controller_msgs.action import NavigateToPose
from move_controller_msgs.msg import TargetLook, TargetMove

GOAL_TOPICS = ['/goal_pose', '/move_base_simple/goal']
NAVIGATE_ACTION = '/behavior/move_controller/navigate_to_pose'


class Nav2Bridge(Node):

    def __init__(self):
        super().__init__('nav2_bridge')

        self.declare_parameter('distance_tolerance', 0.15)
        self.declare_parameter('speed', float(TargetMove.TARGET_SPEED_NORMAL_TROT))
        self.declare_parameter('gait', TargetMove.GAIT_AUTO)
        self._distance_tolerance = self.get_parameter('distance_tolerance').value
        self._speed = self.get_parameter('speed').value
        self._gait = self.get_parameter('gait').value

        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE)

        self._goal_seq = 0
        self._goal_handle = None
        for topic in GOAL_TOPICS:
            self.create_subscription(PoseStamped, topic, self._on_goal_pose, qos)
        self._nav_client = ActionClient(self, NavigateToPose, NAVIGATE_ACTION)

        self.get_logger().info('{} -> {}'.format(', '.join(GOAL_TOPICS), NAVIGATE_ACTION))

    def _on_goal_pose(self, pose):
        self.get_logger().info(
            'goal received: frame={} x={:.2f} y={:.2f}'.format(
                pose.header.frame_id, pose.pose.position.x, pose.pose.position.y))

        if not self._nav_client.wait_for_server(timeout_sec=10.0):
            self.get_logger().error('{} action server not available'.format(NAVIGATE_ACTION))
            return

        if self._goal_handle is not None:
            self.get_logger().info('canceling previous goal for the new one')
            self._goal_handle.cancel_goal_async()
            self._goal_handle = None

        self._goal_seq += 1
        goal = NavigateToPose.Goal()
        goal.seqid = 'nav2_bridge_goal_{}'.format(self._goal_seq)
        goal.timeout_sec = NavigateToPose.Goal.TIMEOUT_SEC_ENDLESS
        goal.goal_pose = pose
        goal.target_look = TargetLook(mode=TargetLook.MODE_DEFAULT)
        goal.offset_to_goal_pose.pose.orientation.w = 1.0
        goal.approach_distance_to_goal = 0.0
        goal.distance_tolerance = self._distance_tolerance
        goal.heading_tolerance = NavigateToPose.Goal.HEADING_TOLERANCE_DEFAULT
        goal.target_move = TargetMove(
            target_speed=self._speed,
            gait=self._gait,
            goal_heading_mode=TargetMove.GOAL_HEADING_MODE_SPECIFIED,
            move_type=TargetMove.MOVE_TYPE_DEFAULT,
        )

        send_future = self._nav_client.send_goal_async(goal, feedback_callback=self._on_nav_feedback)
        send_future.add_done_callback(self._on_nav_goal_response)

    def _on_nav_feedback(self, feedback_msg):
        self.get_logger().debug('nav feedback: {}'.format(feedback_msg.feedback))

    def _on_nav_goal_response(self, future):
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.get_logger().error('goal rejected by {}'.format(NAVIGATE_ACTION))
            return
        self.get_logger().info('goal accepted')
        self._goal_handle = goal_handle
        result_future = goal_handle.get_result_async()
        result_future.add_done_callback(self._on_nav_result)

    def _on_nav_result(self, future):
        self._goal_handle = None
        result = future.result().result
        if result.result.success:
            self.get_logger().info('navigation succeeded')
        else:
            self.get_logger().error('navigation failed: {}'.format(result.result.error_type))
