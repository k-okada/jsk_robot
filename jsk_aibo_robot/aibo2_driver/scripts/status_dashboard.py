#!/usr/bin/env python3
"""Publish Aii's internal state (CPU/GPU/throttled/multi-sensor temperature/
battery/subsystem/sensor-stream health) as /diagnostics, each as its own
status line, and log a one-line summary roughly once a minute.

Subscribes to:
- /system/resource_status (1Hz, best-effort): CPU%, GPU%, SoC temp,
  thermal_throttled
- /cognition/vital_cognizer/vital_info (reliable, aibo-sdk's VitalInfo):
  battery_info.battery_level (live %, replacing the ~1/min CSV figure below)
  and pm_thermal_info's main_board/charger_terminal/charger_board/
  battery_cell temperatures -- sensors resource_status doesn't carry at all
- /system/diagnostics (best-effort): aibo-sdk's own self-reported subsystem
  alive/dead (autonomy/navigation/object_approach/head_camera/etc) -- the
  authoritative "is this module alive" signal. The "subsystems" status's
  message carries aibo-sdk's own per-entry text verbatim for anything not
  OK (e.g. "head_camera: no data for 581.7s"), not a generic "N dead".
and tails ~/.api_app/system_history.csv (~1/min) for network_drop_percent,
the one figure neither of the above carries.

Only /system/resource_status's soc_temperature feeds the existing
WARN(90C)/ERROR(97C)/thermal_throttled danger logic -- there's no
established safe range for main_board/charger_terminal/charger_board/
battery_cell yet, so those four are reported as plain OK/informational
readings, not alarmed on.

diagnostics_bridge.py already merges /system/diagnostics and the raw
/system/sensor_bridge/diagnostics entries into /diagnostics directly, so
their full per-stream detail is already in robot_monitor/rqt_runtime_monitor
without any code here -- this node adds the summarized, at-a-glance view
alongside that detail, on the same /diagnostics topic.

Usage:
    source /opt/ros/jazzy/setup.bash
    source /home/k-okada/catkin_ws/ws_aibo2/install/setup.bash
    export ROS_DOMAIN_ID=82 RMW_IMPLEMENTATION=rmw_fastrtps_cpp \
           ROS_SECURITY_ENABLE=true ROS_SECURITY_STRATEGY=Enforce \
           ROS_SECURITY_KEYSTORE=/home/k-okada/catkin_ws/ws_aibo2/src/aibo-sdk/setup-tool/keystore \
           ROS_SECURITY_ENCLAVE_OVERRIDE=/sdk_user
    ros2 run aibo2_driver status_dashboard.py
"""
import csv
import os
import time

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
from std_msgs.msg import Header
from system_status_msgs.msg import ResourceStatus
from vital_msgs.msg import VitalInfo

BEST_EFFORT_QOS = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)

HISTORY_CSV = os.path.expanduser('~/.api_app/system_history.csv')
BATTERY_CELL_DISABLED = -1.0

DANGER = 97.0
WARN = 85.0
TEMP_WARN = 90.0

LOG_SUMMARY_PERIOD_SEC = 60.0


def read_latest_network_drop():
    """Only network_drop_percent is pulled from this CSV now -- battery% has
    a much fresher source (VitalInfo, see below)."""
    if not os.path.exists(HISTORY_CSV):
        return None
    try:
        with open(HISTORY_CSV, 'r') as f:
            last = None
            for row in csv.reader(f):
                if row:
                    last = row
            if last is None:
                return None
            ts, _battery, _cpu, _gpu, _temp, drop = last
            return {'ts': float(ts), 'drop': float(drop)}
    except Exception:
        return None


def level_for(value, danger=DANGER, warn=WARN):
    if value >= danger:
        return DiagnosticStatus.ERROR
    if value >= warn:
        return DiagnosticStatus.WARN
    return DiagnosticStatus.OK


def summarize_subsystems(status_list):
    """aibo-sdk's own /system/diagnostics: each entry is already one
    subsystem (autonomy, navigation, head_camera, ...) self-reporting
    alive/dead -- the authoritative signal, no heuristics needed here.
    """
    dead = [s for s in status_list if s.level != DiagnosticStatus.OK]
    level = DiagnosticStatus.ERROR if dead else DiagnosticStatus.OK
    return level, dead


class StatusDiagnostics(Node):
    def __init__(self):
        super().__init__('status_diagnostics')
        self.pub = self.create_publisher(DiagnosticArray, '/diagnostics', 10)
        self.sub = self.create_subscription(
            ResourceStatus, '/system/resource_status', self.cb, BEST_EFFORT_QOS)
        self.vital_sub = self.create_subscription(
            VitalInfo, '/cognition/vital_cognizer/vital_info', self.vital_cb, 10)
        self.subsystems_sub = self.create_subscription(
            DiagnosticArray, '/system/diagnostics',
            self.subsystems_cb, BEST_EFFORT_QOS)
        self.latest_vital = None
        self.latest_subsystems = []
        self.last_summary_log = 0.0

    def vital_cb(self, msg):
        self.latest_vital = msg

    def subsystems_cb(self, msg):
        self.latest_subsystems = list(msg.status)

    def cb(self, msg):
        cpu = msg.cpu_percent
        gpu = msg.gpu_percent
        temp = msg.soc_temperature
        throttled = msg.thermal_throttled
        drop_hist = read_latest_network_drop()
        header = Header(stamp=msg.stamp, frame_id='')

        statuses = [
            DiagnosticStatus(
                level=level_for(cpu), name='cpu usage', message=f'{cpu:.1f}%',
                values=[KeyValue(key='CPU (%)', value=f'{cpu:.2f}')],
            ),
            DiagnosticStatus(
                level=level_for(gpu), name='gpu usage', message=f'{gpu:.1f}%',
                values=[KeyValue(key='GPU (%)', value=f'{gpu:.2f}')],
            ),
            DiagnosticStatus(
                level=DiagnosticStatus.ERROR if throttled else DiagnosticStatus.OK,
                name='throttled', message=str(throttled),
                values=[KeyValue(key='Thermal Throttled', value=str(throttled))],
            ),
            DiagnosticStatus(
                level=level_for(temp, danger=DANGER, warn=TEMP_WARN),
                name='temperature soc', message=f'{temp:.1f}C',
                values=[KeyValue(key='SoC Temperature (C)', value=f'{temp:.2f}')],
            ),
        ]

        vital = self.latest_vital
        if vital is not None:
            pm = vital.pm_thermal_info
            for key, label, value in [
                ('temperature main_board', 'Main Board Temperature (C)', pm.main_board),
                ('temperature charger_terminal', 'Charger Terminal Temperature (C)', pm.charger_terminal),
                ('temperature charger_board', 'Charger Board Temperature (C)', pm.charger_board),
            ]:
                statuses.append(DiagnosticStatus(
                    level=DiagnosticStatus.OK, name=key, message=f'{value:.1f}C',
                    values=[KeyValue(key=label, value=f'{value:.2f}')],
                ))
            battery_cell = pm.battery_cell
            if battery_cell == BATTERY_CELL_DISABLED:
                statuses.append(DiagnosticStatus(
                    level=DiagnosticStatus.OK, name='temperature battery', message='disabled',
                    values=[KeyValue(key='Battery Cell Temperature (C)', value='disabled')],
                ))
            else:
                statuses.append(DiagnosticStatus(
                    level=DiagnosticStatus.OK, name='temperature battery', message=f'{battery_cell:.1f}C',
                    values=[KeyValue(key='Battery Cell Temperature (C)', value=f'{battery_cell:.2f}')],
                ))

            bi = vital.battery_info
            batt_values = [
                KeyValue(key='Battery (%)', value=str(bi.battery_level)),
                KeyValue(key='AC Connected', value=str(bi.ac_on)),
                KeyValue(key='Charging', value=str(bi.charging)),
                KeyValue(key='Full', value=str(bi.is_full)),
            ]
            if drop_hist is not None:
                batt_values.append(KeyValue(key='Network Drop (%)', value=f"{drop_hist['drop']:.1f}"))
                batt_values.append(KeyValue(key='Network Drop Age (s)', value=f"{time.time() - drop_hist['ts']:.0f}"))
            statuses.append(DiagnosticStatus(
                level=DiagnosticStatus.OK, name='battery', message=f'{bi.battery_level}%',
                values=batt_values,
            ))

        subsys_level, dead = summarize_subsystems(self.latest_subsystems)
        if self.latest_subsystems:
            statuses.append(DiagnosticStatus(
                level=subsys_level, name='subsystems',
                message='all alive' if not dead else '; '.join(f'{s.name}: {s.message}' for s in dead),
                values=[KeyValue(key=s.name, value=s.message) for s in self.latest_subsystems],
            ))

        array = DiagnosticArray(header=header, status=statuses)
        self.pub.publish(array)

        now = time.monotonic()
        if now - self.last_summary_log >= LOG_SUMMARY_PERIOD_SEC:
            self.last_summary_log = now
            batt_str = f", battery={vital.battery_info.battery_level}%" if vital is not None else ''
            if self.latest_subsystems:
                subsys_str = ", subsystems=all alive" if not dead \
                    else ", subsystems: " + '; '.join(f'{s.name}: {s.message}' for s in dead)
            else:
                subsys_str = ''
            self.get_logger().info(
                f"cpu={cpu:.1f}% gpu={gpu:.1f}% temp={temp:.1f}C "
                f"throttled={throttled}{batt_str}{subsys_str}"
            )


def main():
    rclpy.init()
    node = StatusDiagnostics()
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
