"""The watchdog reports a silent worker, which the worker cannot do itself."""
import unittest
from datetime import timedelta
from unittest import mock

from wifiyar import alerts, watchdog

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
        progress = __import__("wifiyar.health", fromlist=["worker_progress_at"]).worker_progress_at(
            self.e.conn, self.e.cfg
        )
        self.e.clock.t = progress + timedelta(seconds=__import__("wifiyar.health", fromlist=["worker_stale_after"]).worker_stale_after(
            self.e.cfg
        ))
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


if __name__ == "__main__":
    unittest.main()
