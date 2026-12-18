"""A customer who really paid must never be marked 'failed' because the gateway answered verify with a transient/administrative error.
Only the definitive refusals (-50 amount mismatch, -51 payment failed, -54 invalid authority) end a payment; everything else is retried by the worker."""
import unittest
from tests.test_food_orders import Base

class TestVerifyErrorCodes(Base):
    def test_transient_verify_error_after_paid_callback_is_retried_and_fulfilled(self):
        # e.g. server IP not allowed yet / temporary merchant problem
        self.order()
        self.e.gw.verify_errors = [-10]
        self.pay()
        p = self.e.conn.execute("SELECT status FROM payments").fetchone()
        self.assertEqual(p["status"], "verify_pending")
        self.assertEqual(self.fo()["status"], "awaiting_payment", "the order must stay open, not failed")
        self.e.worker.tick(force=True)                                    # worker reconciliation: verify again, now it answers normally
        self.assertEqual(self.e.conn.execute("SELECT status FROM payments").fetchone()["status"], "verified")
        self.assertNotIn(self.fo()["status"], ("awaiting_payment", "failed"))
        self.assertIsNotNone(self.fo()["number"])

    def test_definitive_refusal_still_fails_the_order(self):
        self.order()
        self.e.gw.verify_errors = [-51]
        self.pay()
        self.assertEqual(self.e.conn.execute("SELECT status FROM payments").fetchone()["status"], "failed")
        self.assertEqual(self.fo()["status"], "failed")

if __name__ == "__main__":
    unittest.main()
