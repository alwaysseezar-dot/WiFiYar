"""Global token guessing alerts are observable without stopping redemption in warn mode."""
import unittest
from tests.support.env import Env
from wifiyar import audit, health
from wifiyar.services import orders


class TokenBrakeHealth(unittest.TestCase):
    def setUp(self):
        self.e = Env(TOKEN_GLOBAL_FAIL_MAX="3", TOKEN_GLOBAL_FAIL_ACTION="warn")
        self.cfg = self.e.cfg

    def tearDown(self):
        self.e.close()

    def failed_redeem(self):
        with self.assertRaises(orders.OrderError):
            orders.redeem_token(self.e.conn, self.cfg, "not-a-real-token")

    def test_warn_mode_degrades_health_once_but_never_blocks_entry(self):
        for _ in range(3):
            self.failed_redeem()
        row = self.e.conn.execute(
            "SELECT status,detail FROM health_state WHERE component='token_guessing'"
        ).fetchone()
        self.assertEqual(row["status"], "degraded")
        self.assertEqual(self.e.conn.execute(
            "SELECT COUNT(*) FROM audit_log WHERE action='token.guessing_suspected'"
        ).fetchone()[0], 1)
        # A later request is still processed and counted, not rejected as busy.
        self.failed_redeem()
        self.assertEqual(self.e.conn.execute(
            "SELECT COUNT(*) FROM audit_log WHERE action='token.guessing_suspected'"
        ).fetchone()[0], 1)

    def test_health_recovers_when_the_ten_minute_window_rolls_over(self):
        for _ in range(3):
            self.failed_redeem()
        self.e.clock.advance(601)
        status = orders.refresh_token_brake(self.e.conn, self.cfg)
        self.assertEqual(status["status"], "ok")
        self.assertEqual(self.e.conn.execute(
            "SELECT COUNT(*) FROM audit_log WHERE action='token.guessing_recovered'"
        ).fetchone()[0], 1)

    def test_corrupt_persisted_health_detail_degrades_instead_of_crashing(self):
        health.set_state(self.e.conn, "corrupt_fixture", "ok", {"healthy": True})
        self.e.conn.execute(
            "UPDATE health_state SET detail=? WHERE component=?",
            ("{broken json", "corrupt_fixture")
        )
        _, components = health.overall(self.e.conn, self.cfg)
        self.assertEqual(components["corrupt_fixture"]["status"], "degraded")
        self.assertEqual(
            components["corrupt_fixture"]["detail"],
            {"error": "invalid stored health detail"}
        )

    def test_block_mode_remains_an_explicit_opt_in(self):
        self.cfg.TOKEN_GLOBAL_FAIL_ACTION = "block"
        for _ in range(3):
            self.failed_redeem()
        with self.assertRaisesRegex(orders.OrderError, "busy"):
            orders.redeem_token(self.e.conn, self.cfg, "not-a-real-token")


if __name__ == "__main__":
    unittest.main()
