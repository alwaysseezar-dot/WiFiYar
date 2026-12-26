"""The independent timer reports web outages separately from Worker outages."""
import unittest
from unittest import mock

from tests.support.env import Env
from wifiyar import alerts, watchdog


class WebWatchdogTests(unittest.TestCase):
    def setUp(self):
        self.env = Env(ALERT_WEBHOOK_URL="http://127.0.0.1:9/hook")
        self.addCleanup(self.env.close)
        self.sent = []
        patch = mock.patch.object(
            alerts, "send", lambda cfg, message: self.sent.append(message) or True
        )
        patch.start()
        self.addCleanup(patch.stop)

    def test_web_down_is_reported_once_and_recovery_is_announced(self):
        self.assertEqual(watchdog.check_web(self.env.conn, self.env.cfg, probe=lambda: True), "ok")
        self.assertEqual(
            watchdog.check_web(self.env.conn, self.env.cfg, probe=lambda: False), "confirming-down"
        )
        self.env.clock.advance(max(120, int(self.env.cfg.ALERT_DELAY_S)) + 1)
        self.assertEqual(watchdog.check_web(self.env.conn, self.env.cfg, probe=lambda: False), "alerted")
        self.assertEqual(watchdog.check_web(self.env.conn, self.env.cfg, probe=lambda: False), "still-down")
        self.assertEqual(watchdog.check_web(self.env.conn, self.env.cfg, probe=lambda: True), "recovered")
        self.assertEqual(len(self.sent), 2)
        self.assertIn("سرویس وب", self.sent[0])
        self.assertIn("دوباره سالم شد", self.sent[1])

    def test_a_short_web_flap_is_cleared_without_alerting(self):
        self.assertEqual(
            watchdog.check_web(self.env.conn, self.env.cfg, probe=lambda: False), "confirming-down"
        )
        self.assertEqual(
            watchdog.check_web(self.env.conn, self.env.cfg, probe=lambda: True), "recovered-before-alert"
        )
        self.assertEqual(self.sent, [])

    def test_web_alert_waits_for_a_configured_channel(self):
        self.env.cfg.ALERT_WEBHOOK_URL = ""
        self.assertEqual(
            watchdog.check_web(self.env.conn, self.env.cfg, probe=lambda: False), "no-channel"
        )
        self.env.clock.advance(max(120, int(self.env.cfg.ALERT_DELAY_S)) + 1)
        self.env.cfg.ALERT_WEBHOOK_URL = "https://hooks.example.test/alerts"
        self.assertEqual(watchdog.check_web(self.env.conn, self.env.cfg, probe=lambda: False), "alerted")
        self.assertEqual(len(self.sent), 1)


if __name__ == "__main__":
    unittest.main()
