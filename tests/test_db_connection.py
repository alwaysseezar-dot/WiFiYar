"""Regression tests for SQLite connection setup and per-request durability settings."""
import os
import tempfile
import unittest
from unittest import mock

from wifiyar import db


class FakeConnection:
    """Small SQLite connection stand-in that records executed PRAGMA statements."""

    def __init__(self):
        self.row_factory = None
        self.statements = []
        self.closed = False

    def execute(self, statement):
        """Record one SQL statement and return this connection."""
        self.statements.append(statement)
        return self

    def close(self):
        """Record connection closure."""
        self.closed = True


class TestDatabaseConnection(unittest.TestCase):
    """Ensure request connections can skip persistent WAL setup without weakening safety."""

    def test_request_connection_skips_wal_setup(self):
        """The request path must retain foreign keys and FULL sync without setting journal mode."""
        fake = FakeConnection()
        with mock.patch.object(db.sqlite3, "connect", return_value=fake):
            conn = db.connect("/tmp/wifiyar-request-test.db", ensure_wal=False)
        self.assertIs(conn, fake)
        self.assertEqual(
            fake.statements,
            ["PRAGMA foreign_keys=ON", "PRAGMA synchronous=FULL"],
        )
        self.assertIs(conn.row_factory, db.sqlite3.Row)

    def test_default_file_connection_enables_wal(self):
        """The default startup path must initialize WAL for a file-backed database."""
        fake = FakeConnection()
        with mock.patch.object(db.sqlite3, "connect", return_value=fake):
            conn = db.connect("/tmp/wifiyar-startup-test.db", ensure_wal=True)
        self.assertIs(conn, fake)
        self.assertEqual(
            fake.statements,
            [
                "PRAGMA foreign_keys=ON",
                "PRAGMA journal_mode=WAL",
                "PRAGMA synchronous=FULL",
            ],
        )

    def test_memory_database_never_runs_wal_setup(self):
        """In-memory SQLite must not be switched into WAL mode."""
        fake = FakeConnection()
        with mock.patch.object(db.sqlite3, "connect", return_value=fake):
            conn = db.connect(":memory:", ensure_wal=True)
        self.assertIs(conn, fake)
        self.assertEqual(
            fake.statements,
            ["PRAGMA foreign_keys=ON", "PRAGMA synchronous=FULL"],
        )

    def test_request_connection_reuses_persistent_wal_mode(self):
        """A request connection must see WAL initialized by the application startup connection."""
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "app.db")
            startup = db.connect(path)
            startup.close()
            request_conn = db.connect(path, ensure_wal=False)
            try:
                self.assertEqual(
                    str(request_conn.execute("PRAGMA journal_mode").fetchone()[0]).lower(),
                    "wal",
                )
                self.assertEqual(request_conn.execute("PRAGMA foreign_keys").fetchone()[0], 1)
                self.assertEqual(request_conn.execute("PRAGMA synchronous").fetchone()[0], 2)
            finally:
                request_conn.close()

    def test_connection_closes_if_setup_fails(self):
        """A PRAGMA failure must not leak the newly opened connection."""
        fake = FakeConnection()

        def fail(statement):
            fake.statements.append(statement)
            raise RuntimeError("pragma failed")

        fake.execute = fail
        with mock.patch.object(db.sqlite3, "connect", return_value=fake):
            with self.assertRaises(RuntimeError):
                db.connect(":memory:", ensure_wal=False)
        self.assertTrue(fake.closed)


if __name__ == "__main__":
    unittest.main()
