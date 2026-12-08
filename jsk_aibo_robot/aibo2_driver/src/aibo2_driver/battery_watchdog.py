"""battery_watchdog: watches /system/battery_state (sensor_msgs/BatteryState)
and reacts to low-battery thresholds:

- crossing below `low_threshold` (default 0.30 = 30%): barks a few times and
  logs a WARN
- crossing below `critical_threshold` (default 0.10 = 10%): barks again and
  logs an ERROR, then publishes `aii_charging_stand` to /approach_target
  (approach_bridge.py) to walk back to the charging dock -- approach_bridge
  itself searches automatically if the dock isn't visible yet
- once power_supply_status reports CHARGING/FULL again: cancels any
  in-progress approach (empty string to /approach_target) and resets both
  thresholds, so a later discharge can re-trigger them

Only reacts on a downward *crossing*, not on every message already below a
threshold, so it doesn't bark/re-trigger the approach every tick while
sitting at a low level.

Parameters:
  low_threshold (double, default 0.30) - fraction [0.0-1.0]
  critical_threshold (double, default 0.10) - fraction [0.0-1.0]
  bark_count (int, default 3) - how many barks per threshold crossing
  bark_pause_sec (double, default 1.5) - seconds between barks
"""

import uuid

from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy

from sensor_msgs.msg import BatteryState
from std_msgs.msg import String
from audio_interfaces.msg import PlayRequest

BATTERY_STATE_TOPIC = '/system/battery_state'
APPROACH_TARGET_TOPIC = '/approach_target'
PLAY_TOPIC = '/system/audio_ctrl/play'
CHARGING_STAND_CLASS = 'aii_charging_stand'

CHARGING_STATUSES = (BatteryState.POWER_SUPPLY_STATUS_CHARGING, BatteryState.POWER_SUPPLY_STATUS_FULL)


class BatteryWatchdog(Node):

    def __init__(self):
        super().__init__('battery_watchdog')
        self.declare_parameter('low_threshold', 0.30)
        self.declare_parameter('critical_threshold', 0.10)
        self.declare_parameter('bark_count', 3)
        self.declare_parameter('bark_pause_sec', 1.5)

        self._low_threshold = self.get_parameter('low_threshold').value
        self._critical_threshold = self.get_parameter('critical_threshold').value
        self._bark_count = self.get_parameter('bark_count').value
        self._bark_pause_sec = self.get_parameter('bark_pause_sec').value

        self._below_low = False
        self._below_critical = False
        self._bark_timer = None
        self._barks_remaining = 0

        battery_qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                                  durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self._bark_pub = self.create_publisher(PlayRequest, PLAY_TOPIC, 10)
        self._approach_pub = self.create_publisher(String, APPROACH_TARGET_TOPIC, 10)
        self.create_subscription(BatteryState, BATTERY_STATE_TOPIC, self._on_battery_state, battery_qos)

    def _on_battery_state(self, msg):
        charging = msg.power_supply_status in CHARGING_STATUSES

        if charging:
            if self._below_low or self._below_critical:
                self.get_logger().info('charging detected, canceling approach and resetting battery thresholds')
                self._approach_pub.publish(String(data=''))
            self._below_low = False
            self._below_critical = False
            return

        pct = msg.percentage

        if pct < self._critical_threshold and not self._below_critical:
            self._below_critical = True
            self._below_low = True  # critical implies low
            self.get_logger().error('battery critical: {:.0f}% -- heading back to the charging dock'.format(pct * 100))
            self._start_barking()
            self._approach_pub.publish(String(data=CHARGING_STAND_CLASS))
        elif pct < self._low_threshold and not self._below_low:
            self._below_low = True
            self.get_logger().warn('battery low: {:.0f}%'.format(pct * 100))
            self._start_barking()

    def _start_barking(self):
        if self._bark_timer is not None:
            self._bark_timer.cancel()
            self._bark_timer = None
        self._barks_remaining = self._bark_count
        self._bark_once()
        if self._barks_remaining > 0:
            self._bark_timer = self.create_timer(self._bark_pause_sec, self._bark_once)

    def _bark_once(self):
        self._barks_remaining -= 1
        self._bark_pub.publish(PlayRequest(request_id=uuid.uuid4().hex, category='bark'))
        if self._barks_remaining <= 0 and self._bark_timer is not None:
            self._bark_timer.cancel()
            self._bark_timer = None
