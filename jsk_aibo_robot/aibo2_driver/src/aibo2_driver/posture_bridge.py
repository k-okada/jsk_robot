"""posture_bridge: /posture_target (std_msgs/String, a ChangePosture
posture/feature name such as "Sit") -> /behavior/motion_sequencer/change_posture
(motion_sequencer_msgs/action/ChangePosture)

Posture change (sit/stand/lie down/recover-from-fallen/...) is an action,
not a plain topic, so it can't be driven directly from rqt_publisher the way
locomotion (cmd_vel_bridge.py, plain Twist) or audio (PlayRequest) can --
this exposes it as one, same pattern as approach_bridge.py's
/approach_target -> ApproachObject action bridge.

ChangePosture.Goal has two mutually-exclusive string fields, `posture` (a
named static pose: Stand/Sit/LieDown/Beg/...) and `feature` (a named
transition/mode: Recovery/Relax/Cuddle/...; there is no separate "recover
from fallen" command -- feature="Recovery" on this same action *is* it).
Accept either name on /posture_target and fill whichever field it matches
(POSTURE_NAMES vs FEATURE_NAMES below), so client code/dashboard buttons
don't need to know which bucket a name falls in; send an empty string to
cancel a pending change (same convention as /approach_target).

Parameters:
  quick (bool, default False) - use quick posture transitions when available
"""

from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy

from std_msgs.msg import String
from motion_sequencer_msgs.action import ChangePosture

POSTURE_TARGET_TOPIC = '/posture_target'
CHANGE_POSTURE_ACTION = '/behavior/motion_sequencer/change_posture'

POSTURE_NAMES = {
    ChangePosture.Goal.POSTURE_STAND, ChangePosture.Goal.POSTURE_STAND_FL,
    ChangePosture.Goal.POSTURE_STAND_FR, ChangePosture.Goal.POSTURE_STAND_HL,
    ChangePosture.Goal.POSTURE_STAND_HR, ChangePosture.Goal.POSTURE_SIT,
    ChangePosture.Goal.POSTURE_SIT_FL, ChangePosture.Goal.POSTURE_SIT_FR,
    ChangePosture.Goal.POSTURE_BEG, ChangePosture.Goal.POSTURE_LIEDOWN,
}
FEATURE_NAMES = {
    ChangePosture.Goal.FEATURE_WALK, ChangePosture.Goal.FEATURE_OFF,
    ChangePosture.Goal.FEATURE_RECOVERY, ChangePosture.Goal.FEATURE_CUDDLE,
    ChangePosture.Goal.FEATURE_CUDDLE_RECOVERY, ChangePosture.Goal.FEATURE_CUDDLE_TO_STAND,
    ChangePosture.Goal.FEATURE_RELAX,
}


class PostureBridge(Node):

    def __init__(self):
        super().__init__('posture_bridge')

        self.declare_parameter('quick', False)
        self._quick = self.get_parameter('quick').value

        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE)
        self._goal_handle = None
        self.create_subscription(String, POSTURE_TARGET_TOPIC, self._on_target, qos)
        self._change_posture_client = ActionClient(self, ChangePosture, CHANGE_POSTURE_ACTION)

        self.get_logger().info('{} -> {}'.format(POSTURE_TARGET_TOPIC, CHANGE_POSTURE_ACTION))

    def _on_target(self, msg):
        name = msg.data

        if self._goal_handle is not None:
            self.get_logger().info('canceling previous posture change')
            self._goal_handle.cancel_goal_async()
            self._goal_handle = None

        if not name:
            self.get_logger().info('empty target: canceled, not sending a new goal')
            return

        if name in POSTURE_NAMES:
            goal = ChangePosture.Goal(posture=name, feature='', quick=self._quick)
        elif name in FEATURE_NAMES:
            goal = ChangePosture.Goal(posture='', feature=name, quick=self._quick)
        else:
            self.get_logger().error(
                'unknown posture/feature name: {!r} (posture: {}; feature: {})'.format(
                    name, sorted(POSTURE_NAMES), sorted(FEATURE_NAMES)))
            return

        self.get_logger().info('posture target received: {}'.format(name))

        if not self._change_posture_client.wait_for_server(timeout_sec=10.0):
            self.get_logger().error('{} action server not available'.format(CHANGE_POSTURE_ACTION))
            return

        send_future = self._change_posture_client.send_goal_async(goal)
        send_future.add_done_callback(self._on_goal_response)

    def _on_goal_response(self, future):
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.get_logger().error('goal rejected by {}'.format(CHANGE_POSTURE_ACTION))
            return
        self.get_logger().info('goal accepted')
        self._goal_handle = goal_handle
        result_future = goal_handle.get_result_async()
        result_future.add_done_callback(self._on_result)

    def _on_result(self, future):
        self._goal_handle = None
        result = future.result().result
        if result.success:
            self.get_logger().info('posture change succeeded')
        else:
            self.get_logger().error('posture change failed: {}'.format(result.error_type))
