"""idling_motion_bridge: enables/disables aibo-sdk's idling motion once at
startup, via /intention/motion_sommelier/enable
(motion_sommelier_msgs/srv/EnableIdlingMotion). Retries periodically (same
non-blocking timer pattern as language_bridge) since aibo-sdk's intention
node can come up after this bridge does.

Parameters:
  idling_motion (bool, default True) - enable (True) / disable (False) the
    idling motion
"""

from rclpy.node import Node

from motion_sommelier_msgs.srv import EnableIdlingMotion

ENABLE_SERVICE = '/intention/motion_sommelier/enable'
RETRY_PERIOD_SEC = 5.0


class IdlingMotionBridge(Node):

    def __init__(self):
        super().__init__('idling_motion_bridge')
        self.declare_parameter('idling_motion', True)

        self._enable = self.get_parameter('idling_motion').value
        self._warned = False
        self._client = self.create_client(EnableIdlingMotion, ENABLE_SERVICE)
        self._retry_timer = self.create_timer(RETRY_PERIOD_SEC, self._try_set_enabled)
        self._try_set_enabled()

    def _try_set_enabled(self):
        if not self._client.service_is_ready():
            if not self._warned:
                self.get_logger().warn(
                    '{} not available yet, will keep retrying in the background'.format(ENABLE_SERVICE))
                self._warned = True
            else:
                self.get_logger().debug('{} still not available, retrying'.format(ENABLE_SERVICE))
            return
        self._retry_timer.cancel()
        future = self._client.call_async(EnableIdlingMotion.Request(enable=self._enable))
        future.add_done_callback(self._on_response)

    def _on_response(self, future):
        res = future.result()
        if res.success:
            self.get_logger().info('idling motion: {}'.format('enabled' if self._enable else 'disabled'))
        else:
            self.get_logger().error('failed to set idling motion enable={}'.format(self._enable))
