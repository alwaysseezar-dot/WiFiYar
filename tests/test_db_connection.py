"""Database connection configuration regressions."""
import os
import tempfile
import unittest
from unittest.mock import patch

from wifiyar import db


class DatabaseConnectionTests(unittest.TestCase):
    def test_file_database_uses_wal_and_full_synchronous(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "test.db")
            conn = db.connect(path)
            try:
                self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")
                self.assertEqual(conn.execute("PRAGMA synchronous").fetchone()[0], 2)
                self.assertEqual(conn.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            finally:
                conn.close()

    def test_reopening_existing_wal_database_preserves_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "test.db")
            first = db.connect(path)
            first.close()
            second = db.connect(path)
            try:
                self.assertEqual(second.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")
                second.execute("CREATE TABLE IF NOT EXISTS probe (id INTEGER PRIMARY KEY)")
                second.execute("INSERT INTO probe DEFAULT VALUES")
                self.assertEqual(second.execute("SELECT COUNT(*) FROM probe").fetchone()[0], 1)
            finally:
                second.close()

    def test_request_connection_can_skip_startup_wal_setup(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "test.db")
            first = db.connect(path)
            first.close()
            statements = []
            original_connect = db.sqlite3.connect

            def traced_connect(*args, **kwargs):
                conn = original_connect(*args, **kwargs)
                conn.set_trace_callback(statements.append)
                return conn

            with patch.object(db.sqlite3, "connect", side_effect=traced_connect):
                second = db.connect(path, ensure_wal=False)
                second.close()
            self.assertFalse(any("journal_mode" in sql.lower() for sql in statements))

    def test_busy_timeout_is_configured_by_sqlite_connect(self):
        with tempfile.TemporaryDirectory() as tmp:
            conn = db.connect(os.path.join(tmp, "test.db"))
            try:
                self.assertEqual(conn.execute("PRAGMA busy_timeout").fetchone()[0], 20000)
            finally:
                conn.close()

    def test_memory_database_remains_supported(self):
        conn = db.connect(":memory:")
        try:
            self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0].lower(), "memory")
            conn.execute("CREATE TABLE probe (id INTEGER PRIMARY KEY)")
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
