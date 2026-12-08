"""diagnostics_bridge: merges aibo-sdk's own (already-standard-typed)
diagnostic_msgs topics into one combined /diagnostics, so generic ROS
diagnostics tooling works without having to know aibo-sdk's own topic
layout:

- /system/diagnostics (DiagnosticArray): autonomy/navigation/sensor-alive
  summary, as shown in api_app's web System tab
- /system/sensor_bridge/diagnostics (DiagnosticArray): per-stream fps/demand
  detail for every sensor_bridge output
- /behavior/approach_object/status, /behavior/move_controller/status
  (DiagnosticStatus, one status each): behavior action server health

Mostly no conversion needed -- aibo-sdk already publishes standard
diagnostic_msgs types throughout, it just doesn't merge them onto the
conventional single /diagnostics topic that tools expect. The one exception
is two confirmed aibo-sdk-side false positives this bridge corrects before
merging (see SENSOR_BRIDGE_DISABLED_BY_DEFAULT and _on_status below) --
both ERROR levels that don't indicate an actual problem on this robot.

Once merged, /diagnostics already works directly with rqt_runtime_monitor
(Plugins > Robot Tools > Runtime Monitor, no extra setup). For
rqt_robot_monitor specifically, it hardcodes /diagnostics_agg, which only
diagnostic_aggregator (not /diagnostics itself) produces -- see this
package's README Dashboard section for the apt install + Analyzers config
needed for that.
"""

from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus

from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy

SOURCE_ARRAY_TOPICS = ['/system/diagnostics', '/system/sensor_bridge/diagnostics']
SOURCE_STATUS_TOPICS = ['/behavior/approach_object/status', '/behavior/move_controller/status']
MERGED_TOPIC = '/diagnostics'

# sensor_bridge/diagnostics streams that are OFF by default on aibo-sdk
# (need an explicit publish_mono / publish_depth_compressed /
# publish_registered_depth_compressed set via /rs/sensor/*/set_config, which
# nothing in this workspace ever calls) -- demand=active + 0 fps here isn't
# a failure, it's aibo-sdk correctly reporting "something subscribed, but
# this feature was never turned on". Confirmed via docs/api/api.md and by
# checking nothing here calls those set_config services; if that ever
# changes for one of these, drop it from this set.
SENSOR_BRIDGE_DISABLED_BY_DEFAULT = {
    'sensor_bridge/body.image_mono',
    'sensor_bridge/head.depth_compressed',
    'sensor_bridge/head.depth_rect_image',
    'sensor_bridge/head.registered_depth_compressed',
}


class DiagnosticsBridge(Node):

    def __init__(self):
        super().__init__('diagnostics_bridge')

        self._latest_arrays = {topic: [] for topic in SOURCE_ARRAY_TOPICS}
        self._latest_statuses = {topic: None for topic in SOURCE_STATUS_TOPICS}

        # Subscriptions: best-effort, so a mismatched reliability setting on
        # any one aibo-sdk source topic can't stop the others from coming
        # through (a best-effort subscriber matches either a best-effort or
        # a reliable publisher).
        sub_qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
        for topic in SOURCE_ARRAY_TOPICS:
            self.create_subscription(
                DiagnosticArray, topic,
                lambda msg, t=topic: self._on_array(t, msg), sub_qos)
        for topic in SOURCE_STATUS_TOPICS:
            self.create_subscription(
                DiagnosticStatus, topic,
                lambda msg, t=topic: self._on_status(t, msg), sub_qos)

        # Publisher: reliable, to match rqt_runtime_monitor/rqt_robot_monitor/
        # diagnostic_aggregator's own subscriptions, which all default to
        # reliable -- a best-effort publisher is incompatible with those and
        # silently never delivers anything (no error on either side).
        pub_qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE)
        self._pub = self.create_publisher(DiagnosticArray, MERGED_TOPIC, pub_qos)
        self._timer = self.create_timer(1.0, self._publish_merged)
        self.get_logger().info('{} -> {}'.format(
            ', '.join(SOURCE_ARRAY_TOPICS + SOURCE_STATUS_TOPICS), MERGED_TOPIC))

    def _on_array(self, topic, msg):
        statuses = list(msg.status)
        if topic == '/system/sensor_bridge/diagnostics':
            statuses = [self._fix_disabled_by_default(s) for s in statuses]
        self._latest_arrays[topic] = statuses

    def _fix_disabled_by_default(self, status):
        if status.name not in SENSOR_BRIDGE_DISABLED_BY_DEFAULT or status.level == DiagnosticStatus.OK:
            return status
        return DiagnosticStatus(
            level=DiagnosticStatus.OK,
            message='{} (feature disabled by default, not a fault)'.format(status.message),
            hardware_id=status.hardware_id, values=status.values, name=status.name,
        )

    def _on_status(self, topic, msg):
        # aibo-sdk gives both of these the identical literal name
        # "move_controller status" (not a bridge bug -- confirmed via direct
        # echo of each source topic), which would otherwise make the two
        # indistinguishable, and collide under the same path in any
        # diagnostics tree. Prefix with the action name, taken from the
        # topic itself, to tell them apart.
        level = msg.level
        message = msg.message
        if topic == '/behavior/approach_object/status' and level != DiagnosticStatus.OK:
            # Confirmed aibo-sdk-side mislabeling (see README): this source
            # reports level=ERROR even while its own values say status:
            # active. Trust the values, not aibo-sdk's own level, here.
            if any(kv.key == 'status' and kv.value == 'active' for kv in msg.values):
                level = DiagnosticStatus.OK
                message = '{} (level corrected: aibo-sdk mislabels this ERROR while active)'.format(message)
        tagged = DiagnosticStatus(
            level=level, message=message, hardware_id=msg.hardware_id,
            values=msg.values,
            name='{}: {}'.format(topic.split('/')[2], msg.name))
        self._latest_statuses[topic] = tagged

    def _publish_merged(self):
        merged = DiagnosticArray()
        merged.header.stamp = self.get_clock().now().to_msg()
        for statuses in self._latest_arrays.values():
            merged.status.extend(statuses)
        for status in self._latest_statuses.values():
            if status is not None:
                merged.status.append(status)
        if merged.status:
            self._pub.publish(merged)


def main():
    import rclpy
    rclpy.init()
    node = DiagnosticsBridge()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
