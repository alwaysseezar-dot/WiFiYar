"""The systemd watchdog is fed only after durable application progress."""
import json
import unittest
from unittest import mock

from tests.support.env import Env
from wifiyar import health


class WorkerSystemdProgressTests(unittest.TestCase):
    def setUp(self):
        self.env = Env()
        self.addCleanup(self.env.close)

    def test_worker_progress_refreshes_database_heartbeat_and_systemd_watchdog(self):
        with mock.patch("wifiyar.worker.systemd_notify.notify") as notify:
            self.env.worker._progress("test_step")
        row = self.env.conn.execute(
            "SELECT status,detail FROM health_state WHERE component='worker'"
        ).fetchone()
        self.assertEqual(row["status"], "ok")
        self.assertEqual(json.loads(row["detail"])["step"], "test_step")
        marker = self.env.dir + "/.wifiyar-worker-progress.json"
        with open(marker, encoding="utf-8") as stream:
            self.assertEqual(json.load(stream)["step"], "test_step")
        notify.assert_called_once_with("WATCHDOG=1")

    def test_progress_callbacks_can_update_marker_without_writing_sqlite(self):
        before = self.env.conn.execute(
            "SELECT detail FROM health_state WHERE component='worker'"
        ).fetchone()["detail"]
        with mock.patch("wifiyar.worker.systemd_notify.notify") as notify:
            self.env.worker._progress("long_backup", persist=False)
        after = self.env.conn.execute(
            "SELECT detail FROM health_state WHERE component='worker'"
        ).fetchone()["detail"]
        self.assertEqual(after, before)
        notify.assert_called_once_with("WATCHDOG=1")

    def test_worker_does_not_feed_watchdog_when_heartbeat_write_fails(self):
        with mock.patch("wifiyar.worker.health.heartbeat", side_effect=RuntimeError("database unavailable")):
            with mock.patch("wifiyar.worker.systemd_notify.notify") as notify:
                self.env.worker._progress("test_step")
        notify.assert_not_called()

    def test_health_and_alerts_share_the_restart_grace_period(self):
        limit = health.worker_stale_after(self.env.cfg)
        self.assertGreaterEqual(limit, health.WORKER_STALE_MIN_S)
        self.assertEqual(limit, 720)


if __name__ == "__main__":
    unittest.main()
