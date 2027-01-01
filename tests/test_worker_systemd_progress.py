"""The systemd watchdog is fed only after durable application progress."""
import json
import socket
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.support.env import Env
from wifiyar import health
from wifiyar.worker import Worker
from wifiyar import systemd_notify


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
        self.env.worker._progress("initial_heartbeat")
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

    def test_sidecar_progress_keeps_health_current_without_sqlite_heartbeat(self):
        self.env.worker._progress("before_long_operation")
        self.env.clock.advance(health.WORKER_STALE_MIN_S + 1)
        next_mono = self.env.worker._progress_marker_last_mono + 11
        with mock.patch("wifiyar.worker.time.monotonic", return_value=next_mono):
            self.env.worker._progress("inside_long_sqlite_operation", persist=False)
        _, components = health.overall(self.env.conn, self.env.cfg)
        self.assertEqual(components["worker"]["status"], "ok")

    def test_restarting_worker_object_does_not_refresh_old_progress(self):
        self.env.worker._progress("last_completed_step")
        previous = health.worker_progress_at(self.env.conn, self.env.cfg)
        self.env.clock.advance(health.WORKER_STALE_MIN_S + 1)

        Worker(self.env.cfg, self.env.conn, pool=self.env.pool)

        self.assertEqual(health.worker_progress_at(self.env.conn, self.env.cfg), previous)
        _, components = health.overall(self.env.conn, self.env.cfg)
        self.assertEqual(components["worker"]["status"], "down")

    def test_worker_becomes_stale_when_database_and_sidecar_progress_stop(self):
        self.env.worker._progress("last_step")
        self.env.clock.advance(health.WORKER_STALE_MIN_S + 1)
        _, components = health.overall(self.env.conn, self.env.cfg)
        self.assertEqual(components["worker"]["status"], "down")

    def test_worker_does_not_feed_watchdog_when_heartbeat_write_fails(self):
        with mock.patch("wifiyar.worker.health.heartbeat", side_effect=RuntimeError("database unavailable")):
            with mock.patch("wifiyar.worker.systemd_notify.notify") as notify:
                self.env.worker._progress("test_step")
        notify.assert_not_called()

    def test_health_and_alerts_share_the_restart_grace_period(self):
        limit = health.worker_stale_after(self.env.cfg)
        self.assertGreaterEqual(limit, health.WORKER_STALE_MIN_S)
        self.assertEqual(limit, 720)


class SystemdNotificationTransportTests(unittest.TestCase):
    def test_notifications_support_filesystem_and_abstract_sockets(self):
        cases = (
            ("filesystem", lambda path: (path, path)),
            ("abstract", lambda _path: ("\0wifiyar-test-notify", "@wifiyar-test-notify")),
        )
        with tempfile.TemporaryDirectory() as directory:
            for name, addresses in cases:
                with self.subTest(socket_type=name):
                    bind_address, env_address = addresses(str(Path(directory) / "notify.sock"))
                    server = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
                    try:
                        server.bind(bind_address)
                        message = "WATCHDOG=1" if name == "filesystem" else "READY=1"
                        self.assertTrue(systemd_notify.notify(message, {"NOTIFY_SOCKET": env_address}))
                        self.assertEqual(server.recv(128), message.encode())
                    finally:
                        server.close()

    def test_missing_or_unavailable_socket_is_a_safe_noop(self):
        self.assertFalse(systemd_notify.notify("WATCHDOG=1", environ={}))
        self.assertFalse(
            systemd_notify.notify(
                "WATCHDOG=1",
                {"NOTIFY_SOCKET": "/tmp/wifiyar-notify-socket-that-does-not-exist"},
            )
        )


if __name__ == "__main__":
    unittest.main()
