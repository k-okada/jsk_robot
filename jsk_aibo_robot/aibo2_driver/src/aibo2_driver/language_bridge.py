"""language_bridge: sets aibo-sdk's speech recognition language once at
startup, via /perception/speech/switch_language. Retries periodically (via a
non-blocking timer, rather than a one-shot blocking wait) since aibo-sdk's
perception/speech node can come up after this bridge does.

Parameters:
  language (string, default 'ja-JP') - speech recognition language
"""

from rclpy.node import Node

from perception_msgs.srv import SwitchSpeechRecogLanguage

SWITCH_LANGUAGE_SERVICE = '/perception/speech/switch_language'
RETRY_PERIOD_SEC = 5.0


class LanguageBridge(Node):

    def __init__(self):
        super().__init__('language_bridge')
        self.declare_parameter('language', 'ja-JP')

        self._language = self.get_parameter('language').value
        self._warned = False
        self._switch_language_client = self.create_client(SwitchSpeechRecogLanguage, SWITCH_LANGUAGE_SERVICE)
        self._retry_timer = self.create_timer(RETRY_PERIOD_SEC, self._try_switch_language)
        self._try_switch_language()

    def _try_switch_language(self):
        if not self._switch_language_client.service_is_ready():
            # only the first miss is worth a WARN; this is a background
            # retry, not something stalling startup, so keep it quiet after
            # that (debug level) rather than spamming one WARN per retry
            if not self._warned:
                self.get_logger().warn(
                    '{} not available yet, will keep retrying in the background'.format(SWITCH_LANGUAGE_SERVICE))
                self._warned = True
            else:
                self.get_logger().debug('{} still not available, retrying'.format(SWITCH_LANGUAGE_SERVICE))
            return
        self._retry_timer.cancel()
        future = self._switch_language_client.call_async(
            SwitchSpeechRecogLanguage.Request(language=self._language))
        future.add_done_callback(self._on_switch_language_response)

    def _on_switch_language_response(self, future):
        res = future.result()
        if res.success:
            self.get_logger().info('speech recognition language: {}'.format(res.current_language))
        else:
            self.get_logger().error(
                'failed to switch speech recognition language (result={}): {}'.format(res.result, res.message))
