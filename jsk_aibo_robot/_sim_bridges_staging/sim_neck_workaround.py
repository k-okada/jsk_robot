#!/usr/bin/env python3
"""DO NOT RUN THIS (kept for reference only -- see below): SIM-only stand-in
for /behavior/neck_controller/move_neck.

In the aibo-sim-isaac simulator (confirmed on the 5.1.0 build this was
written against), move_neck doesn't work at all: the action server is
discoverable and accepts the connection, but never responds to a goal's
get_result.

Three approaches were tried, all confirmed NOT to fix it, kept here only as
a record (see git history for the full code of each):
  1. Write a motion-clip CSV and play it via
     /behavior/motion_player/play_the_csv: that path depends on
     motion_player_node, which isn't part of this SIM build's reduced
     bringup (aii_bringup.launch.py with most sub-bringups disabled) at
     all, and even once started standalone, failed with
     error_type=PREPARE_MOTION_RESOURCE_FAILED.
  2. A plain rclpy.action.ActionServer registered under move_neck's own
     name: the underlying /control/motion_integrator/look_at publish it
     used DID move the neck (confirmed via /sensor/joint_states), but
     having it running alongside the SIM's own (non-responsive) move_neck
     action server left two servers under one name -- rclpy's
     ActionClient logged repeated "Ignoring unexpected result response.
     There may be more than one action server for the action ..." and
     callers still saw their goals time out.
  3. The code below: hand-roll just the two ROS2 services an action is
     built from (send_goal, get_result) with plain rclpy Service servers,
     on the theory that approach 2's warning was specific to
     rclpy.action.ActionServer's own goal-handle bookkeeping rather than
     an inherent property of two DDS services sharing one name -- and
     confirmed working cleanly (87+ goals, zero warnings) under the SIM's
     own autonomous move_neck traffic (something inside the app bringup
     issues its own idle move_neck goals independent of anything in this
     workspace). But as soon as behavior_manager's own ActionClient also
     started sending goals through the *action* (not just this bridge
     receiving someone else's), the exact same "Ignoring unexpected result
     response ... more than one action server" warning came back, with
     goals timing out again. So the theory was wrong: the SIM's own broken
     server evidently still answers send_goal (just never get_result), and
     whichever of the two servers answers send_goal first is who a given
     client ends up expecting the result from -- a race with no way to
     unregister or silence the SIM's own server from outside its process,
     regardless of how the second one is implemented.

BehaviorAPI.look_at_direction calls /control/motion_integrator/look_at
directly instead (see its own docstring); that is the actual fix in use.
This file is kept only as a record of the three approaches that didn't pan
out, in case /behavior/neck_controller/move_neck itself gets fixed upstream
and makes this worth revisiting properly.

(Implementation note on approach 3, for that future revisit: goal handling
happened synchronously inside the send_goal service callback -- publish the
look_at message, sleep for the hold duration, record the result -- rather
than in a separate execute step, with get_result just reading back what
send_goal already recorded.)

Only target_type POSITION is supported; PERSON/OBJECT/VPS_MARKER/GREEN_BALL
are rejected immediately (TARGET_NOT_FOUND) since this SIM doesn't produce
person/object cognition data to track by uuid anyway (see README's
documented camera-recognition limitation).

Do NOT run this against the real robot -- its own move_neck already works
correctly, and a second server answering the same name there would only
add risk for no benefit. This is strictly a workaround to unblock SIM-side
testing (e.g. behavior_manager's wander -> look_at_direction) until the
SIM's own neck_controller is fixed upstream.

Usage: run alongside aibo_driver + behavior_manager when connected to the
SIM, from inside the Humble bridge container (ws_aibo2_humble):
    ros2 run aibo_driver sim_neck_workaround.py
"""

import time
import traceback

import rclpy
from rclpy.node import Node
from rclpy.executors import MultiThreadedExecutor
from rclpy.callback_groups import ReentrantCallbackGroup

from action_msgs.msg import GoalStatus, GoalStatusArray, GoalInfo
from neck_controller_msgs.action import MoveNeck
from motion_controller_msgs.msg import LookAt

MOVE_NECK_ACTION = "/behavior/neck_controller/move_neck"
LOOK_AT_TOPIC = "/control/motion_integrator/look_at"

SendGoalService = MoveNeck.Impl.SendGoalService
GetResultService = MoveNeck.Impl.GetResultService

# A goal's own request_seconds is clamped into this range before being used
# as both the LookAt interpolation duration and how long the send_goal
# callback blocks -- a caller blocking on the result
# (BehaviorAPI._send_goal_blocking) gets a result timed roughly like the
# real action would, rather than an instant one that races ahead of the
# neck actually finishing its move.
MIN_HOLD_SECONDS = 0.2
MAX_HOLD_SECONDS = 5.0


class SimNeckWorkaround(Node):

    def __init__(self):
        super().__init__("sim_neck_workaround")
        self._look_at_pub = self.create_publisher(LookAt, LOOK_AT_TOPIC, 10)
        self._status_pub = self.create_publisher(
            GoalStatusArray, MOVE_NECK_ACTION + "/_action/status", 10)
        # goal_id (bytes) -> MoveNeck.Result, filled in by send_goal before
        # it returns accepted=True, read back by get_result
        self._results = {}

        cbg = ReentrantCallbackGroup()
        self.create_service(
            SendGoalService, MOVE_NECK_ACTION + "/_action/send_goal",
            self._handle_send_goal, callback_group=cbg)
        self.create_service(
            GetResultService, MOVE_NECK_ACTION + "/_action/get_result",
            self._handle_get_result, callback_group=cbg)

        self.get_logger().warn(
            "sim_neck_workaround: standing in for {} via hand-rolled send_goal/"
            "get_result services (and {}) -- SIM only, do not run this against "
            "the real robot".format(MOVE_NECK_ACTION, LOOK_AT_TOPIC))

    def _handle_send_goal(self, request, response):
        try:
            return self._handle_send_goal_inner(request, response)
        except Exception:
            self.get_logger().error(
                "sim_neck_workaround: send_goal crashed:\n{}".format(traceback.format_exc()))
            response.accepted = False
            return response

    def _handle_send_goal_inner(self, request, response):
        goal = request.goal
        goal_id_bytes = bytes(request.goal_id.uuid)

        if goal.target_type != MoveNeck.Goal.TARGET_TYPE_POSITION:
            self.get_logger().warn(
                "sim_neck_workaround: target_type {!r} not supported (POSITION "
                "only), rejecting".format(goal.target_type))
            response.accepted = False
            return response

        hold = min(max(goal.request_seconds, MIN_HOLD_SECONDS), MAX_HOLD_SECONDS)

        msg = LookAt()
        msg.tag = "sim_neck_workaround"
        msg.mode = LookAt.LINEAR_TIME
        msg.duration = hold
        msg.coordinate = LookAt.BODY
        msg.position = [goal.position.x, goal.position.y, goal.position.z]
        msg.rotation = 0.0
        self._look_at_pub.publish(msg)
        self.get_logger().info(
            "sim_neck_workaround: looking at ({:.3f}, {:.3f}, {:.3f})".format(
                goal.position.x, goal.position.y, goal.position.z))

        self._publish_status(request.goal_id, GoalStatus.STATUS_EXECUTING)
        time.sleep(hold)

        result = MoveNeck.Result()
        result.success = True
        result.error_type = ""
        self._results[goal_id_bytes] = result
        self._publish_status(request.goal_id, GoalStatus.STATUS_SUCCEEDED)

        response.accepted = True
        response.stamp = self.get_clock().now().to_msg()
        return response

    def _handle_get_result(self, request, response):
        goal_id_bytes = bytes(request.goal_id.uuid)
        result = self._results.pop(goal_id_bytes, None)
        if result is None:
            # send_goal for this goal_id either never ran or already had its
            # result collected -- nothing to report
            response.status = GoalStatus.STATUS_UNKNOWN
            response.result = MoveNeck.Result()
            return response
        response.status = GoalStatus.STATUS_SUCCEEDED
        response.result = result
        return response

    def _publish_status(self, goal_id, status):
        msg = GoalStatusArray()
        entry = GoalStatus()
        entry.goal_info = GoalInfo(goal_id=goal_id)
        entry.status = status
        msg.status_list = [entry]
        self._status_pub.publish(msg)


def main():
    rclpy.init()
    node = SimNeckWorkaround()
    executor = MultiThreadedExecutor()
    executor.add_node(node)
    try:
        executor.spin()
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
