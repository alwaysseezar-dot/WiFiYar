"""Alpha 3 regression tests for queue retry scheduling after slow RouterOS failures."""
import unittest
from datetime import timedelta
from unittest.mock import patch

from tests.support.env import Env
from wifiyar import util
from wifiyar.routeros.api import RouterOSConnectionError
from wifiyar.sync import queue


class TestQueueBackoffAfterSlowFailure(unittest.TestCase):
    """A slow command must not consume its own retry backoff before it fails."""

    def setUp(self):
        self.env = Env()
        self.first_account = self.env.customer("09120000101")
        self.second_account = self.env.customer("09120000102")
        queue.enqueue(
            self.env.conn, self.env.router_id, "sync_account", self.first_account
        )
        queue.enqueue(
            self.env.conn, self.env.router_id, "sync_account", self.second_account
        )

    def tearDown(self):
        self.env.close()

    def test_retry_and_same_router_deferral_start_after_the_slow_failure(self):
        def slow_timeout(_conn, _cfg, _pool, _router, command):
            if command["account_id"] == self.first_account:
                self.env.clock.advance(20)
                raise RouterOSConnectionError("simulated delayed RouterOS timeout")
            self.fail("the second command should be deferred after the router fails")

        with patch.object(queue, "_execute", side_effect=slow_timeout):
            stats = queue.run_due(self.env.conn, self.env.cfg, self.env.pool)

        self.assertEqual((stats["retry"], stats["deferred"]), (1, 1))
        rows = self.env.conn.execute(
            "SELECT account_id,status,updated_at,next_attempt_at "
            "FROM router_commands ORDER BY id"
        ).fetchall()
        self.assertEqual([row["status"] for row in rows], ["pending", "pending"])

        failure_time = self.env.clock.t
        minimum_retry = failure_time + timedelta(seconds=10)
        retry_at = util.parse(rows[0]["next_attempt_at"])
        deferred_at = util.parse(rows[1]["next_attempt_at"])
        self.assertGreaterEqual(
            retry_at,
            minimum_retry,
            "the failed command's exponential backoff must start at failure time",
        )
        self.assertGreaterEqual(
            deferred_at,
            minimum_retry,
            "commands deferred for the failed router must not be immediately due",
        )
