"""Regression tests for batching the portal's fixed-window rate-limit writes."""
import sqlite3
import unittest
from unittest import mock

from wifiyar import db, security


class TestBatchedRateLimits(unittest.TestCase):
    """Check that batched checks preserve fixed-window semantics and short-circuit order."""

    def setUp(self):
        """Create an isolated migrated database."""
        self.conn = db.connect(":memory:")
        db.migrate(self.conn)

    def tearDown(self):
        """Close the isolated database."""
        self.conn.close()

    def count(self, key):
        """Return the count for a key in the current rate-limit window."""
        row = self.conn.execute(
            "SELECT count FROM rate_limits WHERE key=? ORDER BY window_start DESC LIMIT 1",
            (key,),
        ).fetchone()
        return row["count"] if row else 0

    def test_allowed_checks_increment_every_key(self):
        """Every check is counted when all limits permit the request."""
        allowed = security.rate_limits(
            self.conn,
            [("device", 2, 60), ("phone", 2, 60), ("ip", 60, 60)],
        )
        self.assertTrue(allowed)
        self.assertEqual((self.count("device"), self.count("phone"), self.count("ip")), (1, 1, 1))

    def test_rejected_check_stops_before_later_keys(self):
        """A rejected earlier key is counted, but later keys remain untouched."""
        checks = [("device", 1, 60), ("phone", 5, 60), ("ip", 60, 60)]
        self.assertTrue(security.rate_limits(self.conn, checks))
        self.assertFalse(security.rate_limits(self.conn, checks))
        self.assertEqual(self.count("device"), 2)
        self.assertEqual(self.count("phone"), 1)
        self.assertEqual(self.count("ip"), 1)

    def test_single_rate_limit_counts_and_rejects_without_losing_the_increment(self):
        """The single-key API preserves the fixed-window threshold and records rejected attempts."""
        self.assertTrue(security.rate_limit(self.conn, "single", 1, 60))
        self.assertFalse(security.rate_limit(self.conn, "single", 1, 60))
        self.assertEqual(self.count("single"), 2)

    def test_old_sqlite_fallback_preserves_short_circuit_and_single_limit(self):
        """The compatibility path keeps identical behavior when RETURNING is unavailable."""
        with mock.patch.object(security, "_SQLITE_HAS_RETURNING", False):
            self.assertTrue(security.rate_limit(self.conn, "legacy-single", 1, 60))
            self.assertFalse(security.rate_limit(self.conn, "legacy-single", 1, 60))
            checks = [("legacy-device", 1, 60), ("legacy-phone", 5, 60)]
            self.assertTrue(security.rate_limits(self.conn, checks))
            self.assertFalse(security.rate_limits(self.conn, checks))
        self.assertEqual(self.count("legacy-single"), 2)
        self.assertEqual(self.count("legacy-device"), 2)
        self.assertEqual(self.count("legacy-phone"), 1)

    def test_sqlite_returning_feature_detection_matches_runtime(self):
        """Never emit RETURNING SQL on SQLite builds that do not support it."""
        self.assertEqual(
            security._SQLITE_HAS_RETURNING,
            sqlite3.sqlite_version_info >= (3, 35, 0),
        )

    def test_empty_check_list_is_allowed(self):
        """No configured checks means the request is allowed."""
        self.assertTrue(security.rate_limits(self.conn, []))


if __name__ == "__main__":
    unittest.main()
