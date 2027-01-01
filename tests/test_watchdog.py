"""The watchdog reports a silent worker, which the worker cannot do itself."""
import os
import unittest
from datetime import timedelta
from unittest import mock

from wifiyar import alerts, health, watchdog

from .support.env import Env
from tests.support.web import WebEnv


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


class DashboardWorkerAlertTests(unittest.TestCase):
    """Cover Worker outage visibility for branch-scoped staff."""

    def setUp(self):
        self.env = WebEnv(gateway=False)
        self.env.add_staff("branch-cashier", "cashier", branch_id=1)
        self.client = self.env.client()
        self.addCleanup(self.env.close)

    def test_branch_cashier_warning_tracks_worker_outage_and_recovery(self):
        self.env.worker._progress("last-good-step")
        self.env.clock.advance(health.worker_stale_after(self.env.cfg))
        self.client.staff_login("branch-cashier")

        down = self.client.get("/admin/")
        body = down.get_data(as_text=True)
        self.assertEqual(down.status_code, 200)
        self.assertIn('role="alert"', body)
        self.assertIn("کارهای پس‌زمینه در دسترس نیستند", body)
        self.assertIn("پردازش‌های خودکار ممکن است با تأخیر انجام شوند", body)

        self.env.worker._progress("recovered-step")
        recovered = self.client.get("/admin/")
        self.assertEqual(recovered.status_code, 200)
        self.assertNotIn("کارهای پس‌زمینه در دسترس نیستند", recovered.get_data(as_text=True))



if __name__ == "__main__":
    unittest.main()
