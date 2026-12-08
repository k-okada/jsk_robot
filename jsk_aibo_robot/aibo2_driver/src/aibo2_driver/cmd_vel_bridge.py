"""cmd_vel_bridge: /cmd_vel (geometry_msgs/Twist)
    -> /control/motion_integrator/{move_go_straight,move_turn_gravity,move_slalom}

aibo has no continuous velocity command; the closest safe primitives are
one-shot "move this far/this many degrees, then stop" messages. This fakes
continuous teleop by re-issuing a short move on every tick, sized from the
latest Twist - the same trick used for other legged/non-holonomic platforms
without a native cmd_vel API.

IMPORTANT: this only subscribes to plain Twist, not TwistStamped.
rqt_robot_steering has a "Stamped" checkbox that switches which one it
publishes (and defaults to checked -- `self._use_stamped = True` in its own
__init__, before any saved setting is restored); if that's checked, this
node receives nothing at all, while `ros2 topic info -v /cmd_vel` still
shows a connected publisher+subscriber pair the whole time (same topic
name, mismatched type -- `ros2 topic info -v` is what actually reveals the
mismatch: `Type: ['geometry_msgs/msg/Twist', 'geometry_msgs/msg/TwistStamped']`).
Confirmed this was the live cause of cmd_vel "not working" once already.
A second subscription of TwistStamped on the same topic name was tried as a
fix and rejected outright by rcl at construction time -- *any* two
subscriptions (even across different Node objects) sharing one topic name
but different types are refused within a single Context/process, not just
within one node (`RCLError: ... existing topic name ... with incompatible
type`) -- confirmed by a standalone reproduction, so this can't be made
simultaneously-dual-type without a second rclpy.Context (its own DDS
participant), which isn't worth the complexity for what Robot Steering's
own "Stamped" checkbox already controls directly. The checkbox must stay
unchecked for this bridge to see anything; `resource/aibo2_dashboard.perspective`
already ships with `stamped: False` baked in for exactly this reason.

NOTE: /control/motion_integrator/* is the direct, low-level MP input (per
aibo-sdk's api.md); /behavior/motion_safety_monitor/* looks similarly named
but is motion_safety_monitor's own *output* (its cliff/obstacle-adjusted
re-publish of whatever reached it through the sequencer/safety chain), not
something a client publishes to -- publishing there is a silent no-op since
nothing subscribes to it as a command. Going directly to motion_integrator
also means cliff/obstacle safety monitoring and motion_sequencer resource
arbitration are bypassed, same as any other /control/motion_integrator/*
use -- fine for short supervised teleop, but /behavior/move_controller/*
(navigate_to_pose/arc/stop_move, see nav2_bridge.py) remains the
safety-monitored path for unsupervised or goal-directed motion.

Parameters:
  cmd_vel_rate    (double, default 5.0) - cmd_vel re-issue rate [Hz]
  cmd_vel_timeout (double, default 0.5) - stop re-issuing if cmd_vel goes quiet for this long [s]
"""

import math

from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy

from geometry_msgs.msg import Twist
from motion_controller_msgs.msg import MoveGoStraight, MoveTurnGravity, MoveSlalom

CMD_VEL_TOPIC_GO_STRAIGHT = '/control/motion_integrator/move_go_straight'
CMD_VEL_TOPIC_TURN_GRAVITY = '/control/motion_integrator/move_turn_gravity'
CMD_VEL_TOPIC_SLALOM = '/control/motion_integrator/move_slalom'

LINEAR_EPS = 0.02   # m/s
ANGULAR_EPS = 0.02  # rad/s


class CmdVelBridge(Node):

    def __init__(self):
        super().__init__('cmd_vel_bridge')

        self.declare_parameter('cmd_vel_rate', 5.0)
        self.declare_parameter('cmd_vel_timeout', 0.5)
        cmd_vel_rate = self.get_parameter('cmd_vel_rate').value
        self._cmd_vel_timeout = self.get_parameter('cmd_vel_timeout').value
        self._cmd_vel_dt = 1.0 / cmd_vel_rate

        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE)

        self._last_twist = None
        self._last_twist_stamp = None
        self._cmd_seq = 0
        self.create_subscription(Twist, '/cmd_vel', self._on_cmd_vel, qos)
        self._pub_straight = self.create_publisher(MoveGoStraight, CMD_VEL_TOPIC_GO_STRAIGHT, qos)
        self._pub_turn = self.create_publisher(MoveTurnGravity, CMD_VEL_TOPIC_TURN_GRAVITY, qos)
        self._pub_slalom = self.create_publisher(MoveSlalom, CMD_VEL_TOPIC_SLALOM, qos)
        self.create_timer(self._cmd_vel_dt, self._on_cmd_vel_tick)

        self.get_logger().info(
            '/cmd_vel -> {}, {}, {} at {:.1f} Hz'.format(
                CMD_VEL_TOPIC_GO_STRAIGHT, CMD_VEL_TOPIC_TURN_GRAVITY, CMD_VEL_TOPIC_SLALOM,
                cmd_vel_rate))

    def _on_cmd_vel(self, twist):
        self._last_twist = twist
        self._last_twist_stamp = self.get_clock().now()

    def _next_cmd_tag(self):
        self._cmd_seq += 1
        return 'cmd_vel_bridge_{}'.format(self._cmd_seq)

    def _on_cmd_vel_tick(self):
        if self._last_twist is None:
            return
        age = (self.get_clock().now() - self._last_twist_stamp).nanoseconds / 1e9
        if age > self._cmd_vel_timeout:
            return

        vx = self._last_twist.linear.x
        wz = self._last_twist.angular.z
        dt = self._cmd_vel_dt
        stamp = self.get_clock().now().to_msg()
        tag = self._next_cmd_tag()

        if abs(wz) < ANGULAR_EPS and abs(vx) >= LINEAR_EPS:
            self._pub_straight.publish(MoveGoStraight(
                stamp=stamp, tag=tag, distance=vx * dt, speed=abs(vx),
                gait=MoveGoStraight.KEEP))
        elif abs(vx) < LINEAR_EPS and abs(wz) >= ANGULAR_EPS:
            self._pub_turn.publish(MoveTurnGravity(
                stamp=stamp, tag=tag, degree=math.degrees(wz * dt), speed=math.degrees(abs(wz)),
                gait=MoveTurnGravity.KEEP))
        elif abs(vx) >= LINEAR_EPS and abs(wz) >= ANGULAR_EPS:
            self._pub_slalom.publish(MoveSlalom(
                stamp=stamp, tag=tag, radius=vx / wz, degree=math.degrees(wz * dt)))
        # else: both ~0, nothing to send
