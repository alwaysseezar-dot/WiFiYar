"""v5.9.32: worker lock (folder not there yet, symlinked database, lock errors that are not "busy", WORKER_LOCK_REQUIRED + health row), a failed scheduled backup is retried
soon, the last-backup time comes from the manifest, and allocate_usage keeps its books exact (property test)."""
import errno, os, random, signal, tempfile, types, unittest
import unittest.mock as mock
from datetime import timedelta
from tests.support.env import Env
from tests.test_wallet import Base as WalletBase
from wifiyar import util, backup, worker as wk
from wifiyar.config import Config
from wifiyar.services import credits


class TestLockPath(unittest.TestCase):
    def cfg(self, path):
        return types.SimpleNamespace(DB_PATH=path)

    def test_a_folder_that_does_not_exist_yet_is_created_and_locked(self):
        d = tempfile.mkdtemp()
        a = wk.single_instance(self.cfg(os.path.join(d, "new", "deeper", "w.db")))
        self.assertEqual(a.state, "held")
        self.assertEqual(wk.single_instance(self.cfg(os.path.join(d, "new", "deeper", "w.db"))).state, "busy")
        a.release()

    def test_the_same_database_through_a_file_symlink_is_one_lock(self):
        d = tempfile.mkdtemp()
        real, link = os.path.join(d, "real.db"), os.path.join(d, "link.db")
        open(real, "w").close()
        os.symlink(real, link)
        a = wk.single_instance(self.cfg(real))
        self.assertEqual(a.state, "held")
        self.assertEqual(wk.single_instance(self.cfg(link)).state, "busy")
        a.release()

    def test_the_same_database_through_a_folder_symlink_is_one_lock(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "real"))
        os.symlink(os.path.join(d, "real"), os.path.join(d, "link"))
        a = wk.single_instance(self.cfg(os.path.join(d, "real", "w.db")))
        self.assertEqual(wk.single_instance(self.cfg(os.path.join(d, "link", "w.db"))).state, "busy")
        a.release()


@unittest.skipIf(os.name == "nt", "flock errors are a POSIX matter")
class TestLockErrors(unittest.TestCase):
    def state_for(self, code):
        d = tempfile.mkdtemp()
        with mock.patch("fcntl.flock", side_effect=OSError(code, os.strerror(code))):
            r = wk.single_instance(types.SimpleNamespace(DB_PATH=os.path.join(d, "w.db")))
        return r

    def test_only_a_taken_lock_means_another_worker(self):
        for code in (errno.EAGAIN, errno.EWOULDBLOCK, errno.EACCES):
            self.assertEqual(self.state_for(code).state, "busy", code)

    def test_a_file_system_that_cannot_lock_is_not_another_worker(self):
        for code in (errno.ENOLCK, errno.EOPNOTSUPP, errno.EIO, errno.ENOSYS):
            r = self.state_for(code)
            self.assertEqual(r.state, "unavailable", code)
            self.assertIn("does not support locking", r.reason)


class TestLockPolicy(unittest.TestCase):
    def setUp(self):
        self.e = Env()
        self.unavailable = wk.InstanceLock("unavailable", reason="test: no locking here")
        self.cfg = self.e.cfg

    def tearDown(self):
        self.e.close()

    def run_once(self):
        """run_forever up to its first loop turn, then a SIGTERM ends it."""
        def sleep_then_stop(_):
            os.kill(os.getpid(), signal.SIGTERM)
        with mock.patch.object(
            wk, "single_instance", return_value=self.unavailable
        ), mock.patch.object(wk.time, "sleep", sleep_then_stop):
            return wk.run_forever(self.cfg)

    def health_row(self):
        from wifiyar import db
        c = db.connect(self.cfg.DB_PATH)
        try:
            return c.execute(
                "SELECT status,detail FROM health_state WHERE component='worker_lock'"
            ).fetchone()
        finally:
            c.close()

    def test_default_is_to_start_with_a_loud_health_warning(self):
        self.cfg.WORKER_LOCK_REQUIRED = False
        self.run_once()
        row = self.health_row()
        self.assertEqual(row["status"], "degraded")
        self.assertIn("no locking here", row["detail"])

    def test_required_means_refuse_to_start(self):
        self.cfg.WORKER_LOCK_REQUIRED = True
        with mock.patch.object(wk, "single_instance", return_value=self.unavailable):
            self.assertEqual(wk.run_forever(self.cfg), wk.EXIT_LOCK_UNAVAILABLE)

    def test_a_normal_start_records_an_ok_row(self):
        def sleep_then_stop(_):
            os.kill(os.getpid(), signal.SIGTERM)
        with mock.patch.object(wk.time, "sleep", sleep_then_stop):
            wk.run_forever(self.cfg)
        self.assertEqual(self.health_row()["status"], "ok")

    def test_option_and_unit(self):
        self.assertFalse(Config(env={"SECRET_KEY": "k" * 40}).WORKER_LOCK_REQUIRED)
        self.assertTrue(
            Config(env={"SECRET_KEY": "k" * 40, "WORKER_LOCK_REQUIRED": "1"}).WORKER_LOCK_REQUIRED
        )
        unit = open("deploy/wifiyar-worker.service", encoding="utf-8").read()
        self.assertIn(
            "RestartPreventExitStatus=%d %d" % (wk.EXIT_ALREADY_RUNNING, wk.EXIT_LOCK_UNAVAILABLE), unit
        )


class TestFailedBackupIsRetriedSoon(unittest.TestCase):
    def setUp(self):
        self.e = Env()
        self.w = self.e.worker
        self.w._last["backup"] = util.now() - timedelta(hours=self.e.cfg.BACKUP_INTERVAL_HOURS)
        self.calls = []
        self.real = backup.create

    def tearDown(self):
        backup.create = self.real
        self.e.close()

    def test_retry_after_the_short_interval_not_after_a_whole_one(self):
        def failing(*a, **k):
            self.calls.append(util.now())
            raise OSError("disk full")
        backup.create = failing
        self.w.tick()
        self.assertEqual(len(self.calls), 1)
        self.e.clock.advance(10 * 60)
        self.w.tick()
        self.assertEqual(len(self.calls), 1)      # too soon (BACKUP_RETRY_MINUTES)
        self.e.clock.advance(25 * 60)
        self.w.tick()
        self.assertEqual(len(self.calls), 2)      # 35 minutes after the first failure
        self.e.clock.advance(31 * 60)
        self.w.tick()
        self.assertEqual(len(self.calls), 3)

    def test_success_restarts_the_full_interval(self):
        backup.create = lambda *a, **k: self.calls.append(util.now()) or {"ok": True}
        self.w.tick()
        self.assertEqual(len(self.calls), 1)
        self.e.clock.advance(3600 * 5)
        self.w.tick()
        self.assertEqual(len(self.calls), 1)
        self.e.clock.advance(3600 * 20)
        self.w.tick()
        self.assertEqual(len(self.calls), 2)

    def test_recovery_after_failures(self):
        state = {"fail": True}
        def flaky(*a, **k):
            self.calls.append(1)
            if state["fail"]:
                raise OSError("disk full")
            return {"ok": True}
        backup.create = flaky
        self.w.tick()
        state["fail"] = False
        self.e.clock.advance(31 * 60)
        self.w.tick()
        self.assertEqual(len(self.calls), 2)
        self.e.clock.advance(31 * 60)
        self.w.tick()
        self.assertEqual(len(self.calls), 2)      # done: the interval runs from the success


class TestBackupTimeFromManifest(unittest.TestCase):
    def setUp(self):
        self.e = Env()

    def tearDown(self):
        self.e.close()

    def test_the_manifest_beats_the_file_time(self):
        info = backup.create(self.e.cfg, "manual", self.e.conn)
        path = [f for f in os.listdir(self.e.cfg.BACKUP_DIR) if f.endswith(".db")][0]
        full = os.path.join(self.e.cfg.BACKUP_DIR, path)
        os.utime(full, (1000000000, 1000000000))      # copied from another machine / wrong clock: the file time is nonsense
        got = backup.last_backup_at(self.e.cfg)
        self.assertEqual(got.replace(microsecond=0), util.parse(info["created_at"]).replace(microsecond=0))

    def test_without_a_manifest_the_file_time_is_the_fallback(self):
        os.makedirs(self.e.cfg.BACKUP_DIR, exist_ok=True)
        f = os.path.join(self.e.cfg.BACKUP_DIR, "wifiyar-x.db")
        open(f, "w").close()
        os.utime(f, (1700000000, 1700000000))
        self.assertEqual(int(backup.last_backup_at(self.e.cfg).timestamp()), 1700000000)

    def test_a_broken_manifest_does_not_crash(self):
        os.makedirs(self.e.cfg.BACKUP_DIR, exist_ok=True)
        f = os.path.join(self.e.cfg.BACKUP_DIR, "wifiyar-y.db")
        open(f, "w").close()
        open(f + ".json", "w").write("{not json")
        self.assertIsNotNone(backup.last_backup_at(self.e.cfg))


class TestAllocateUsageKeepsExactBooks(WalletBase):
    def test_random_allocations_conserve_every_second_and_byte(self):
        c, aid = self.e.conn, self.aid
        for i in range(500):
            rnd = random.Random(i)
            c.execute("DELETE FROM usage_records")
            c.execute("DELETE FROM credit_grants")
            for _ in range(rnd.randint(1, 4)):
                ts = rnd.choice([None, rnd.randint(1, 50), rnd.randint(1, 5000)])
                db_ = rnd.choice([None, rnd.randint(1, 50), rnd.randint(1, 10**7)])
                if ts is None and db_ is None:
                    ts = rnd.randint(1, 100)
                c.execute(
                    "INSERT INTO credit_grants(account_id,source,plan_name,time_total_s,time_left_s,data_total_b,data_left_b,devices,created_at,time_mode,start_mode,down_kbps,up_kbps)"
                    " VALUES(?,?,?,?,?,?,?,?,?,?,?,0,0)",
                    (aid, "cashier", "p", ts, ts, db_, db_, 1, util.iso(), "connected", "purchase")
                )
            secs = rnd.choice([0, 1, 3, 7, 40, 600, 9000])
            bi = rnd.choice([0, 1, 5, 999, 123456, 8 * 10**6])
            bo = rnd.choice([0, 1, 7, 4242, 10**6])
            if secs == bi == bo == 0:
                continue
            credits.allocate_usage(c, aid, 1, secs, bi, bo)
            rows = c.execute("SELECT * FROM usage_records").fetchall()
            self.assertEqual(
                (sum(x["seconds"] for x in rows), sum(x["bytes_in"] for x in rows), sum(x["bytes_out"] for x in rows)),
                (secs, bi, bo), i
            )
            for g in c.execute("SELECT * FROM credit_grants"):
                self.assertTrue(g["time_left_s"] is None or g["time_left_s"] >= 0, i)
                self.assertTrue(g["data_left_b"] is None or g["data_left_b"] >= 0, i)
                if g["status"] == "active":
                    self.assertNotEqual(g["time_left_s"], 0, i)
                    self.assertNotEqual(g["data_left_b"], 0, i)


if __name__ == "__main__":
    unittest.main()
