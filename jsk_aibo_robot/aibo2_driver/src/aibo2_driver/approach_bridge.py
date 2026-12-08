"""approach_bridge: /approach_target (std_msgs/String, a recognizer class
name such as "Person") -> /behavior/approach_object/approach_object
(move_controller_msgs/action/ApproachObject)

High-level "walk up to the nearest X" command: finds the target in the
recognition results and walks toward it, re-planning if it moves, searching
automatically if it isn't visible yet. Only target_class_name is exposed
here (not target_id / target_landmarks, for individual-/part-tracking); send
an empty string to cancel the current approach.

Parameters:
  approach_distance   (double, default 0.5) - stop this far short of the target [m]
  distance_tolerance  (double, default 0.15) - acceptance radius [m]
  lost_timeout_sec    (double, default 10.0) - give up if the target stays lost this long [s]
                                                (<= 0 means never give up)
  timeout_sec         (double, default 30.0) - give up after this long regardless [s]
                                                (<= 0 means unlimited)
  speed               (double, default TargetMove.TARGET_SPEED_NORMAL_TROT) - approach speed [m/s]
  gait                (string, default 'auto') - approach gait
"""

from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy

from std_msgs.msg import String
from move_controller_msgs.action import ApproachObject
from move_controller_msgs.msg import TargetMove, TargetObject

APPROACH_TARGET_TOPIC = '/approach_target'
APPROACH_ACTION = '/behavior/approach_object/approach_object'


class ApproachBridge(Node):

    def __init__(self):
        super().__init__('approach_bridge')

        self.declare_parameter('approach_distance', 0.5)
        self.declare_parameter('distance_tolerance', 0.15)
        self.declare_parameter('lost_timeout_sec', 10.0)
        self.declare_parameter('timeout_sec', 30.0)
        self.declare_parameter('speed', float(TargetMove.TARGET_SPEED_NORMAL_TROT))
        self.declare_parameter('gait', TargetMove.GAIT_AUTO)
        self._approach_distance = self.get_parameter('approach_distance').value
        self._distance_tolerance = self.get_parameter('distance_tolerance').value
        self._lost_timeout_sec = self.get_parameter('lost_timeout_sec').value
        self._timeout_sec = self.get_parameter('timeout_sec').value
        self._speed = self.get_parameter('speed').value
        self._gait = self.get_parameter('gait').value

        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE)
        self._goal_seq = 0
        self._goal_handle = None
        self.create_subscription(String, APPROACH_TARGET_TOPIC, self._on_target, qos)
        self._approach_client = ActionClient(self, ApproachObject, APPROACH_ACTION)

        self.get_logger().info('{} -> {}'.format(APPROACH_TARGET_TOPIC, APPROACH_ACTION))

    def _on_target(self, msg):
        class_name = msg.data

        if self._goal_handle is not None:
            self.get_logger().info('canceling previous approach')
            self._goal_handle.cancel_goal_async()
            self._goal_handle = None

        if not class_name:
            self.get_logger().info('empty target: canceled, not sending a new goal')
            return

        self.get_logger().info('approach target received: {}'.format(class_name))

        if not self._approach_client.wait_for_server(timeout_sec=10.0):
            self.get_logger().error('{} action server not available'.format(APPROACH_ACTION))
            return

        self._goal_seq += 1
        goal = ApproachObject.Goal()
        goal.seqid = 'approach_bridge_goal_{}'.format(self._goal_seq)
        goal.timeout_sec = int(self._timeout_sec) if self._timeout_sec > 0 else ApproachObject.Goal.TIMEOUT_SEC_ENDLESS
        goal.target_object = TargetObject(
            target_class_name=class_name,
            lost_timeout_sec=int(self._lost_timeout_sec) if self._lost_timeout_sec > 0
            else TargetObject.LOST_TIMEOUT_SEC_ENDLESS,
        )
        goal.offset_to_object_pose.pose.orientation.w = 1.0
        goal.approach_distance = self._approach_distance
        goal.distance_tolerance = self._distance_tolerance
        goal.heading_tolerance = ApproachObject.Goal.HEADING_TOLERANCE_DEFAULT
        goal.target_move = TargetMove(
            target_speed=self._speed,
            gait=self._gait,
            goal_heading_mode=TargetMove.GOAL_HEADING_MODE_SPECIFIED,
            move_type=TargetMove.MOVE_TYPE_DEFAULT,
        )

        send_future = self._approach_client.send_goal_async(goal)
        send_future.add_done_callback(self._on_goal_response)

    def _on_goal_response(self, future):
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.get_logger().error('goal rejected by {}'.format(APPROACH_ACTION))
            return
        self.get_logger().info('goal accepted')
        self._goal_handle = goal_handle
        result_future = goal_handle.get_result_async()
        result_future.add_done_callback(self._on_result)

    def _on_result(self, future):
        self._goal_handle = None
        result = future.result().result
        if result.result.success:
            self.get_logger().info('approach succeeded')
        else:
            self.get_logger().error('approach failed: {}'.format(result.result.error_type))
