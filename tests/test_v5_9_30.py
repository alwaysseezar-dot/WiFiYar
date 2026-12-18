"""v5.9.30: the scheduled-backup interval survives worker restarts, a second worker on the same database refuses to start,
and one router failing in an unexpected way does not stop the polling of the others."""
import os, types, unittest
from datetime import timedelta
from tests.support.env import Env
from wifiyar import util, backup, routers, worker as wk
from wifiyar.routeros.api import RouterOSError
from wifiyar.sync import reconcile


class TestBackupClockSurvivesRestarts(unittest.TestCase):
    def setUp(self):
        self.e = Env()
        self.marker = os.path.join(self.e.cfg.BACKUP_DIR, ".worker_first_start")

    def tearDown(self):
        self.e.close()

    def test_first_start_is_remembered(self):
        first = self.e.worker._last["backup"]
        self.assertTrue(os.path.exists(self.marker))
        self.e.clock.advance(3600)
        again = wk.Worker(self.e.cfg, self.e.conn, self.e.pool)
        self.assertEqual(again._last["backup"], first)      # a restart an hour later does NOT start the interval again

    def test_a_worker_restarted_daily_still_reaches_its_first_backup(self):
        w = wk.Worker(self.e.cfg, self.e.conn, self.e.pool)
        for _ in range(3):
            self.e.clock.advance(10 * 3600)
            w = wk.Worker(self.e.cfg, self.e.conn, self.e.pool)      # restart every 10 h; the interval is 24 h
        self.assertTrue(w._due("backup", self.e.cfg.BACKUP_INTERVAL_HOURS * 3600, False))

    def test_the_newest_backup_file_counts(self):
        os.makedirs(self.e.cfg.BACKUP_DIR, exist_ok=True)
        f = os.path.join(self.e.cfg.BACKUP_DIR, "wifiyar-20261101-080000.db")
        open(f, "w").close()
        t = util.now() - timedelta(hours=2)
        os.utime(f, (t.timestamp(), t.timestamp()))
        w = wk.Worker(self.e.cfg, self.e.conn, self.e.pool)
        self.assertEqual(w._last["backup"].replace(microsecond=0), t.replace(microsecond=0))
        self.assertFalse(w._due("backup", 24 * 3600, False))

    def test_an_overdue_backup_is_due_at_the_first_tick(self):
        os.makedirs(self.e.cfg.BACKUP_DIR, exist_ok=True)
        f = os.path.join(self.e.cfg.BACKUP_DIR, "wifiyar-20261029-080000.db")
        open(f, "w").close()
        t = util.now() - timedelta(days=3)
        os.utime(f, (t.timestamp(), t.timestamp()))
        self.assertTrue(wk.Worker(self.e.cfg, self.e.conn, self.e.pool)._due("backup", 24 * 3600, False))

    def test_a_marker_in_an_unwritable_place_does_not_break_the_worker(self):
        cfg = types.SimpleNamespace(BACKUP_DIR="/proc/nope/backups", DB_PATH="x.db")
        self.assertIsNotNone(backup.first_start_marker(cfg))


class TestSingleInstance(unittest.TestCase):
    def setUp(self):
        self.e = Env()

    def tearDown(self):
        self.e.close()

    def test_a_second_worker_is_refused_until_the_first_lets_go(self):
        first = wk.single_instance(self.e.cfg)
        self.assertEqual(first.state, "held")
        self.assertEqual(wk.single_instance(self.e.cfg).state, "busy")
        first.release()
        again = wk.single_instance(self.e.cfg)
        self.assertEqual(again.state, "held")
        again.release()

    def test_run_forever_exits_with_the_reserved_code(self):
        held = wk.single_instance(self.e.cfg)
        try:
            self.assertEqual(wk.run_forever(self.e.cfg), wk.EXIT_ALREADY_RUNNING)
        finally:
            held.release()

    def test_no_lock_possible_means_start_anyway(self):
        self.assertEqual(
            wk.single_instance(types.SimpleNamespace(DB_PATH="/proc/nope/x.db")).state, "unavailable"
        )
        self.assertEqual(wk.single_instance(types.SimpleNamespace(DB_PATH=":memory:")).state, "none")

    def test_the_systemd_unit_does_not_restart_the_refused_copy(self):
        unit = open("deploy/wifiyar-worker.service", encoding="utf-8").read()
        self.assertIn("RestartPreventExitStatus=%d" % wk.EXIT_ALREADY_RUNNING, unit)


class TestOneRouterFailingDoesNotStopTheOthers(unittest.TestCase):
    def setUp(self):
        self.e = Env()
        routers.create_router(self.e.conn, self.e.cfg, branch_id=1, code="r2", name="Router 2",
            host="127.0.0.1", port=self.e.router.port,
                              use_tls=False, username="api", password="s3cret")
        self.real = reconcile.poll_router

    def tearDown(self):
        reconcile.poll_router = self.real
        self.e.close()

    def status(self, code):
        return self.e.conn.execute("SELECT status,last_error FROM routers WHERE code=?", (code,)).fetchone()

    def test_an_unexpected_error_marks_that_router_and_the_next_one_is_still_polled(self):
        def fake(conn, cfg, adapter, r):
            if r["code"] == "r1":
                raise RuntimeError("malformed answer")
            return {"ok": True}
        reconcile.poll_router = fake
        res = self.e.worker.poll_all()
        self.assertIn("error", res["r1"])
        self.assertEqual(res["r2"], {"ok": True})
        st = self.status("r1")
        self.assertEqual(st["status"], "down")
        self.assertTrue(st["last_error"].startswith("internal error: RuntimeError"))

    def test_a_router_error_still_works_as_before(self):
        def fake(conn, cfg, adapter, r):
            if r["code"] == "r1":
                raise RouterOSError("connection refused")
            return {"ok": True}
        reconcile.poll_router = fake
        res = self.e.worker.poll_all()
        self.assertEqual((res["r1"], res["r2"]), ({"error": "connection refused"}, {"ok": True}))
        self.assertEqual(self.status("r1")["last_error"], "connection refused")


if __name__ == "__main__":
    unittest.main()
