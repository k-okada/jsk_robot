"""spinal_reflex_bridge: enables/disables aibo-sdk's spinal reflex once at
startup, via /intention/spinal_reflex/enable
(spinal_msgs/srv/SpinalEnable). Retries periodically (same non-blocking
timer pattern as language_bridge) since aibo-sdk's intention node can come
up after this bridge does.

Parameters:
  spinal_reflex (bool, default True) - enable (True) / disable (False) the
    spinal reflex
  spinal_reflex_exclude_system_reaction (bool, default True) - only
    meaningful when spinal_reflex=False: whether cuddle (pick up/put down)
    posture transitions keep running even while the reflex itself is
    disabled
"""

from rclpy.node import Node

from spinal_msgs.srv import SpinalEnable

ENABLE_SERVICE = '/intention/spinal_reflex/enable'
RETRY_PERIOD_SEC = 5.0


class SpinalReflexBridge(Node):

    def __init__(self):
        super().__init__('spinal_reflex_bridge')
        self.declare_parameter('spinal_reflex', True)
        self.declare_parameter('spinal_reflex_exclude_system_reaction', True)

        self._enable = self.get_parameter('spinal_reflex').value
        self._exclude_system_reaction = self.get_parameter('spinal_reflex_exclude_system_reaction').value
        self._warned = False
        self._client = self.create_client(SpinalEnable, ENABLE_SERVICE)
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
        future = self._client.call_async(SpinalEnable.Request(
            enable=self._enable, exclude_system_reaction=self._exclude_system_reaction))
        future.add_done_callback(self._on_response)

    def _on_response(self, future):
        res = future.result()
        if res.success:
            self.get_logger().info('spinal reflex: {}'.format('enabled' if self._enable else 'disabled'))
        else:
            self.get_logger().error('failed to set spinal reflex enable={}'.format(self._enable))
