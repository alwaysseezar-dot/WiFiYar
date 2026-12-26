"""Regression tests for the concurrency and worker-lease findings R-01, R-05 and R-06."""
import glob
import os
import shutil
import sqlite3
import tempfile
import threading
import unittest
from contextlib import contextmanager
from datetime import timedelta
from unittest import mock

from tests.support.env import Env
from wifiyar import db, util
from wifiyar.sync import queue, reconcile


class TestConcurrentUsageBooking(unittest.TestCase):
    def setUp(self):
        self.env = Env()
        self.account_id = self.env.customer()
        self.router = dict(self.env.routerrow())
        reconcile.ensure_ra(self.env.conn, self.router, self.account_id)

    def tearDown(self):
        self.env.close()

    def test_two_workers_do_not_book_the_same_counter_delta_twice(self):
        stale_ra = dict(reconcile.get_ra(self.env.conn, self.router, self.account_id))
        router_user = {"uptime_s": 12, "bytes_in": 120, "bytes_out": 240}
        barrier = threading.Barrier(2)
        results, errors = [], []
        real_tx = reconcile.tx

        @contextmanager
        def synchronized_tx(conn):
            barrier.wait(timeout=10)
            with real_tx(conn):
                yield conn

        def worker():
            conn = db.connect(self.env.cfg.DB_PATH, ensure_wal=False)
            try:
                results.append(reconcile.book_usage(conn, self.router, stale_ra, router_user))
            except BaseException as exc:
                errors.append(exc)
            finally:
                conn.close()

        with mock.patch.object(reconcile, "tx", synchronized_tx):
            threads = [threading.Thread(target=worker) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=15)

        self.assertFalse(any(thread.is_alive() for thread in threads), "worker thread did not finish")
        self.assertEqual(errors, [])
        self.assertEqual(sorted(results), [(0, 0), (12, 360)])
        usage = self.env.conn.execute(
            "SELECT COALESCE(SUM(seconds),0) seconds, COALESCE(SUM(bytes_in),0) bytes_in, "
            "COALESCE(SUM(bytes_out),0) bytes_out, COUNT(*) rows FROM usage_records "
            "WHERE account_id=? AND router_id=?",
            (self.account_id, self.router["id"])
        ).fetchone()
        self.assertEqual((usage["seconds"], usage["bytes_in"], usage["bytes_out"]), (12, 120, 240))
        self.assertEqual(usage["rows"], 1)
        baseline = reconcile.get_ra(self.env.conn, self.router, self.account_id)
        self.assertEqual(
            (baseline["last_uptime_s"], baseline["last_bytes_in"], baseline["last_bytes_out"]),
            (12, 120, 240)
        )


class TestConcurrentSessionSync(unittest.TestCase):
    def setUp(self):
        self.env = Env()
        self.account_id = self.env.customer()
        self.router = dict(self.env.routerrow())
        reconcile.ensure_ra(self.env.conn, self.router, self.account_id)

    def tearDown(self):
        self.env.close()

    def test_two_workers_do_not_insert_duplicate_open_router_session(self):
        active = [{
            "id": "*1",
            "user": f"{self.router['user_prefix']}{self.account_id}",
            "ip": "10.5.0.10",
            "mac": "AA:BB:CC:00:00:01",
            "bytes_in": 100,
            "bytes_out": 200,
            "uptime_s": 30
        }]
        barrier = threading.Barrier(2)
        errors = []
        real_tx = reconcile.tx

        @contextmanager
        def synchronized_tx(conn):
            barrier.wait(timeout=10)
            with real_tx(conn):
                yield conn

        def worker():
            conn = db.connect(self.env.cfg.DB_PATH, ensure_wal=False)
            try:
                reconcile.sync_sessions(conn, self.router, active)
            except BaseException as exc:
                errors.append(exc)
            finally:
                conn.close()

        with mock.patch.object(reconcile, "tx", synchronized_tx):
            threads = [threading.Thread(target=worker) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=15)

        self.assertFalse(any(thread.is_alive() for thread in threads), "worker thread did not finish")
        self.assertEqual(errors, [])
        rows = self.env.conn.execute(
            "SELECT COUNT(*) n FROM sessions WHERE router_id=? AND router_session_id='*1' "
            "AND ended_at IS NULL",
            (self.router["id"],)
        ).fetchone()
        self.assertEqual(rows["n"], 1)


class TestStaleQueueLeaseRecovery(unittest.TestCase):
    def setUp(self):
        self.env = Env()
        self.account_id = self.env.customer()
        self.router = dict(self.env.routerrow())

    def tearDown(self):
        self.env.close()

    def _stale_running_command(self, max_attempts):
        queue.enqueue(self.env.conn, self.router["id"], "sync_account", self.account_id)
        row = self.env.conn.execute(
            "SELECT * FROM router_commands ORDER BY id DESC LIMIT 1"
        ).fetchone()
        old = util.iso(util.now() - timedelta(minutes=6))
        self.env.conn.execute(
            "UPDATE router_commands SET status='running',attempts=0,max_attempts=?,"
            "updated_at=?,next_attempt_at=? WHERE id=?",
            (max_attempts, old, old, row["id"])
        )
        return row["id"]

    def test_expired_lease_consumes_attempt_and_obeys_max_attempts(self):
        command_id = self._stale_running_command(max_attempts=1)
        stats = queue.run_due(self.env.conn, self.env.cfg, self.env.pool)
        row = self.env.conn.execute(
            "SELECT status,attempts,last_error FROM router_commands WHERE id=?", (command_id,)
        ).fetchone()
        self.assertEqual((row["status"], row["attempts"]), ("dead", 1))
        self.assertIn("outcome may be unknown", row["last_error"])
        self.assertEqual(stats["dead"], 1)

    def test_recovered_command_waits_for_backoff_before_retry(self):
        command_id = self._stale_running_command(max_attempts=3)
        stats = queue.run_due(self.env.conn, self.env.cfg, self.env.pool)
        row = self.env.conn.execute(
            "SELECT status,attempts,next_attempt_at FROM router_commands WHERE id=?", (command_id,)
        ).fetchone()
        self.assertEqual((row["status"], row["attempts"]), ("pending", 1))
        self.assertGreater(util.parse(row["next_attempt_at"]), util.now())
        self.assertEqual(stats["recovered"], 1)


class TestOpenSessionIdentityMigration(unittest.TestCase):
    def test_repository_migration_versions_are_unique(self):
        files = sorted(glob.glob(os.path.join(db.MIGRATIONS_DIR, "*.sql")))
        versions = {}
        for path in files:
            version = int(os.path.basename(path).split("_")[0])
            versions.setdefault(version, []).append(os.path.basename(path))
        duplicates = {version: names for version, names in versions.items() if len(names) > 1}
        migration_names = [os.path.basename(path) for path in files]
        message = (
            f"Duplicate migration version numbers: {duplicates}; "
            f"migration files: {migration_names}"
        )
        self.assertEqual(duplicates, {}, message)

    def test_legacy_duplicate_open_rows_are_closed_before_unique_index_is_created(self):
        with tempfile.TemporaryDirectory() as directory:
            original_migrations = db.MIGRATIONS_DIR
            base_migrations = os.path.join(directory, "base")
            extra_migrations = os.path.join(directory, "extra")
            os.makedirs(base_migrations)
            os.makedirs(extra_migrations)
            conn = None
            try:
                db.MIGRATIONS_DIR = base_migrations
                with open(
                    os.path.join(base_migrations, "0001_initial.sql"), "w", encoding="utf-8"
                ) as file:
                    file.write(
                        "CREATE TABLE sessions (id INTEGER PRIMARY KEY, router_id INTEGER NOT NULL, "
                        "hs_user TEXT NOT NULL, router_session_id TEXT, mac TEXT, started_at TEXT NOT NULL, "
                        "ended_at TEXT, end_reason TEXT);"
                    )
                migration_path = os.path.join(
                    original_migrations, "0033_unique_open_router_session.sql"
                )
                shutil.copyfile(
                    migration_path,
                    os.path.join(extra_migrations, "0033_unique_open_router_session.sql")
                )
                conn = db.connect(os.path.join(directory, "legacy.sqlite"))
                db.migrate(conn)
                conn.executemany(
                    "INSERT INTO sessions(router_id,hs_user,router_session_id,mac,started_at) "
                    "VALUES(1,?,?,?,?)",
                    [
                        ("wy1", "*1", "AA:BB:CC:00:00:01", util.iso()),
                        ("wy1", "*1", "AA:BB:CC:00:00:01", util.iso()),
                        ("wy2", None, "AA:BB:CC:00:00:02", util.iso()),
                        ("wy2", None, "AA:BB:CC:00:00:02", util.iso())
                    ]
                )
                self.assertEqual(
                    db.migrate(conn, extra_migrations), ["0033_unique_open_router_session.sql"]
                )
                rows = conn.execute(
                    "SELECT ended_at,end_reason,router_session_id,hs_user FROM sessions ORDER BY id"
                ).fetchall()
                self.assertEqual(sum(row["ended_at"] is None for row in rows), 2)
                self.assertEqual(
                    sum(row["end_reason"] == "duplicate_recovered" for row in rows), 2
                )
                fallback = conn.execute(
                    "SELECT router_session_id FROM sessions WHERE hs_user='wy2' AND ended_at IS NULL"
                ).fetchone()
                self.assertEqual(
                    fallback["router_session_id"], "fallback:wy2:AA:BB:CC:00:00:02"
                )
                with self.assertRaises(sqlite3.IntegrityError):
                    conn.execute(
                        "INSERT INTO sessions(router_id,hs_user,router_session_id,mac,started_at) "
                        "VALUES(1,'wy1','*1','AA:BB:CC:00:00:01',?)",
                        (util.iso(),)
                    )
            finally:
                if conn is not None:
                    conn.close()
                db.MIGRATIONS_DIR = original_migrations
