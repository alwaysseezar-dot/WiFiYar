"""v5.9.17: manual review decisions are atomic (no double fulfilment / double ledger), reservation prepay opens ONE gateway transaction under
concurrency, group Telegram buttons need a staff identity, Status=NOK with a definitive refusal closes the dead Authority, and -50 on an
'initiated' payment is re-asked instead of being swept to failed."""
import threading, unittest
from tests.test_food_orders import Base as FoodBase
from tests.test_reservation_payment import Base as SiteBase
from wifiyar import db, util
from wifiyar.payments import service as pay
from wifiyar.services import prepay

def conn_for(e):
    return db.connect(e.cfg.DB_PATH)

class TestManualReviewIsAtomic(FoodBase):
    def flagged(self):
        self.order()
        c = self.e.conn
        c.execute("UPDATE payments SET status='verify_pending',needs_review=1,review_reason='t'")
        return c.execute("SELECT * FROM payments").fetchone()
    def test_two_simultaneous_accepts_fulfil_once(self):
        p = self.flagged()
        res = []
        def go():
            cn = conn_for(self.e)
            try:
                res.append(
                    pay.review_resolve(cn, self.e.cfg, self.e.gateway, p["id"], "accept", "bank panel ok")
                )
            except pay.PaymentError as ex:
                res.append("err")
            finally:
                cn.close()
        ts = [threading.Thread(target=go) for _ in range(6)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        c = self.e.conn
        self.assertEqual(res.count("accepted"), 1, res)
        self.assertEqual(c.execute("SELECT status,needs_review FROM payments").fetchone()[:], ("verified", 0))
        self.assertEqual(
            c.execute("SELECT COUNT(*) n FROM audit_log WHERE action='payment.duplicate'").fetchone()["n"],
            0,
            "a double click is not a duplicate payment"
        )
    def test_finishing_a_stale_copy_of_a_verified_payment_does_nothing(self):
        p = self.flagged()
        c = self.e.conn
        fo = pay._subject(c, p)
        self.assertEqual(pay._finish_paid(c, self.e.cfg, p, fo, "R1", None)[2], True)
        st, _o, did = pay._finish_paid(c, self.e.cfg, p, fo, "R2", None)                      # `p` is stale: the worker / another click got there first
        row = c.execute("SELECT * FROM payments").fetchone()
        self.assertEqual((st, did, row["transaction_id"], row["needs_review"]), ("success", False, "R1", 0))
    def test_reject_cannot_flip_a_payment_the_worker_verified(self):
        p = self.flagged()
        c = self.e.conn
        pay._finish_paid(c, self.e.cfg, p, pay._subject(c, p), "R1", None)
        with self.assertRaises(pay.PaymentError):
            pay.review_resolve(c, self.e.cfg, self.e.gateway, p["id"], "reject", "not paid")
        self.assertEqual(
            (c.execute("SELECT status FROM payments").fetchone()["status"], self.fo()["status"]),
            ("verified", "paid")
        )
    def test_gateway_proof_wins_over_a_racing_reject(self):
        # the worker is mid-verify...
        p = self.flagged()
        c = self.e.conn
        c.execute("UPDATE payments SET status='verifying',needs_review=0")
        # ...a reject lands first
        c.execute("UPDATE payments SET status='failed' WHERE id=?", (p["id"],))
        c.execute("UPDATE food_orders SET status='failed'")
        pay._finish_paid(c, self.e.cfg, p, pay._subject(c, p), "R1",
            None)                                                 # ...then the gateway confirms the money
        self.assertEqual(
            (c.execute("SELECT status FROM payments").fetchone()["status"], self.fo()["status"]),
            ("verified", "paid")
        )

class TestReservationPaymentOnce(SiteBase):
    def test_deposit_is_posted_once_even_if_fulfil_runs_twice(self):
        self.book()
        a = self.e.gw.last_authority()
        self.e.gw.pay(a)
        self.site.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK"})
        c = self.e.conn
        p = c.execute("SELECT * FROM payments").fetchone()
        r = c.execute("SELECT * FROM reservations").fetchone()
        prepay.fulfil(c, self.e.cfg, p)
        pay._finish_paid(c, self.e.cfg, p, r, "X", None)
        self.assertEqual(
            (
                c.execute("SELECT COUNT(*) n FROM ledger_transactions WHERE kind='deposit'").fetchone()["n"],
                self.row()["paid_amount"],
                self.net("2100")
            ),
            (1, 200000, 200000)
        )
    def test_double_click_opens_one_gateway_transaction(self):
        d = self.book().get_json()["data"]
        self.e.conn.execute("DELETE FROM payments")
        n = len(self.e.gw.txs)
        res = []
        def go():
            r = self.site.__class__ and self.e.client().jpost(
                f"/api/v1/public/reservations/{d['public_id']}/pay",
                {"phone": "09121234567", "return_url": "https://cafepi.example/index.html"},
                csrf=False
            )
            res.append(r.status_code)
        ts = [threading.Thread(target=go) for _ in range(6)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(len(self.e.gw.txs) - n, 1, "only the claim holder talks to the gateway")
        self.assertTrue(all(c in (200, 409) for c in res), res)
        self.assertIn(200, res)
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) n FROM payments WHERE authority LIKE 'pending:%'"
            ).fetchone()["n"],
            0
        )

class TestNokAndMismatchStates(FoodBase):
    def test_nok_with_definitive_refusal_closes_the_dead_authority_and_a_new_purchase_gets_a_fresh_one(self):
        self.order()
        a = self.e.gw.last_authority()
        c = self.e.conn
        st = pay.handle_callback(c, self.e.cfg, self.e.gateway, {"Authority": a, "Status": "NOK"})[0]
        self.assertEqual(st, "failed")
        self.assertEqual(
            (c.execute("SELECT status,last_error FROM payments").fetchone()[:], self.fo()["status"]),
            (("failed", pay.EXPIRED_UNPAID), "awaiting_payment")
        )
        pay.start_food(c, self.e.cfg, self.e.gateway, self.fo())
        self.assertNotEqual(self.e.gw.last_authority(), a, "a fresh Authority, not the dead one")
    def test_late_payment_on_a_nok_closed_authority_is_still_found(self):
        self.order()
        a = self.e.gw.last_authority()
        c = self.e.conn
        pay.handle_callback(c, self.e.cfg, self.e.gateway, {"Authority": a, "Status": "NOK"})
        self.e.gw.pay(a)
        self.cust.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK"})
        self.assertEqual(self.fo()["status"], "paid")
    def test_mismatch_on_an_initiated_payment_survives_the_ttl_and_is_re_asked(self):
        self.order()
        c = self.e.conn
        self.e.gw.verify_errors = [-50]
        self.e.clock.advance(4 * 60)
        self.e.worker.tick(force=True)
        p = c.execute("SELECT * FROM payments").fetchone()
        self.assertEqual((p["status"], p["needs_review"]), ("verify_pending", 1))
        self.e.clock.advance(61 * 60)
        self.e.worker.tick(force=True)
        self.assertEqual(
            (c.execute("SELECT status FROM payments").fetchone()["status"], self.fo()["status"]),
            ("verify_pending", "awaiting_payment"),
            "money may have moved: not failed, not expired"
        )

if __name__ == "__main__":
    unittest.main()
