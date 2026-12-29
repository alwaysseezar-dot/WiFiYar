"""The watchdog reports a silent worker, which the worker cannot do itself."""
import os
import unittest
from datetime import timedelta
from unittest import mock

from wifiyar import alerts, health, watchdog

from .support.env import Env


class Watchdog(unittest.TestCase):
    def setUp(self):
        self.e = Env(ALERT_WEBHOOK_URL="http://127.0.0.1:9/hook")
        self.addCleanup(self.e.close)
        self.sent = []
        self.ok = True
        patch = mock.patch.object(alerts, "send", lambda cfg, text: self.sent.append(text) or self.ok)
        patch.start()
        self.addCleanup(patch.stop)

    def run_check(self):
        return watchdog.check(self.e.conn, self.e.cfg)

    def test_one_alert_while_down_and_one_on_recovery(self):
        self.e.worker.tick()
        self.sent.clear()
        self.assertEqual(self.run_check(), "ok")
        self.e.clock.advance(watchdog.MIN_SILENCE_S + 1)
        self.assertEqual(self.run_check(), "alerted")
        self.assertEqual(self.run_check(), "still-down")
        self.e.worker.tick()
        self.sent = self.sent[:1]
        self.assertEqual(self.run_check(), "recovered")
        self.assertEqual(len(self.sent), 2)

    def test_worker_alert_triggers_at_exact_stale_threshold(self):
        self.e.worker.tick()
        progress = health.worker_progress_at(self.e.conn, self.e.cfg)
        self.e.clock.t = progress + timedelta(
            seconds=health.worker_stale_after(self.e.cfg)
        )
        self.assertEqual(self.run_check(), "alerted")

    def test_a_failed_delivery_is_tried_again(self):
        self.ok = False
        self.assertEqual(self.run_check(), "send-failed")  # the worker never reported
        self.ok = True
        self.assertEqual(self.run_check(), "alerted")

    def test_nothing_is_recorded_without_a_channel(self):
        self.e.cfg.ALERT_WEBHOOK_URL = ""
        self.assertEqual(self.run_check(), "no-channel")
        self.assertEqual(self.sent, [])

    def test_web_probe_uses_the_same_configured_staging_listener(self):
        with mock.patch.dict(os.environ, {"WIFIYAR_WEB_BIND": "127.0.0.1:8001"}):
            with mock.patch.object(watchdog.requests, "get") as get:
                get.return_value.status_code = 200
                self.assertTrue(watchdog._web_is_live())
        get.assert_called_once_with(
            "http://127.0.0.1:8001/live",
            timeout=(1, 3),
            allow_redirects=False,
        )


if __name__ == "__main__":
    unittest.main()
