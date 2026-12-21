"""v5.9.18: a live gateway transaction is reused no matter how old it is (reservation prepay had a 20-minute window), and a NOK callback whose
definitive refusal arrives for a payment parked in verify_pending closes that dead Authority too."""
import datetime, unittest
from tests.test_food_orders import Base as FoodBase
from tests.test_reservation_payment import Base as SiteBase
from wifiyar import util
from wifiyar.payments import service as pay

def ago(minutes):
    return util.iso(util.now() - datetime.timedelta(minutes=minutes))

class TestReservationReusesALiveTransaction(SiteBase):
    def click(self, d):
        return self.e.client().jpost(
            f"/api/v1/public/reservations/{d['public_id']}/pay",
            {"phone": "09121234567", "return_url": "https://cafepi.example/index.html"},
            csrf=False
        )
    def check(self, status, minutes_old):
        d = self.book().get_json()["data"]
        c = self.e.conn
        a = self.e.gw.last_authority()
        n = len(self.e.gw.txs)
        c.execute("UPDATE payments SET status=?,created_at=?", (status, ago(minutes_old)))
        r = self.click(d)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual(len(self.e.gw.txs), n, "no second Authority was opened")
        self.assertEqual(c.execute("SELECT COUNT(*) n FROM payments").fetchone()["n"], 1)
        self.assertIn(a, r.get_data(as_text=True))
    def test_initiated_older_than_20_minutes_is_reused(self):
        self.check("initiated", 45)
    def test_verify_pending_much_older_is_reused(self):
        self.check("verify_pending", 5 * 60)

class TestNokClosesAParkedPayment(FoodBase):
    def parked(self, review=0):
        self.order()
        c = self.e.conn
        c.execute(
            "UPDATE payments SET status='verify_pending',attempts=3,needs_review=?,review_reason=?",
            (review, "out of automatic attempts" if review else None)
        )
        return self.e.gw.last_authority(), c
    def test_definitive_refusal_on_a_verify_pending_payment_closes_the_dead_authority(self):
        a, c = self.parked()
        st = pay.handle_callback(c, self.e.cfg, self.e.gateway, {"Authority": a, "Status": "NOK"})[0]
        self.assertEqual(st, "failed")
        p = c.execute("SELECT * FROM payments").fetchone()
        self.assertEqual(
            (p["status"], p["last_error"], self.fo()["status"]),
            ("failed", pay.EXPIRED_UNPAID, "awaiting_payment")
        )
        self.assertGreater(p["next_check_at"], util.iso(), "still re-checkable later, not immediately")
        n = self.e.gw.verify_calls
        self.e.worker.tick(force=True)
        self.assertEqual(self.e.gw.verify_calls, n, "the dead Authority does not come straight back")
        pay.start_food(c, self.e.cfg, self.e.gateway, self.fo())
        self.assertNotEqual(self.e.gw.last_authority(), a)
    def test_it_also_closes_one_waiting_for_a_human(self):
        a, c = self.parked(review=1)
        pay.handle_callback(c, self.e.cfg, self.e.gateway, {"Authority": a, "Status": "NOK"})
        p = c.execute("SELECT * FROM payments").fetchone()
        self.assertEqual((p["status"], p["needs_review"]), ("failed", 0))
    def test_a_late_real_payment_on_the_closed_authority_is_still_found(self):
        a, c = self.parked()
        pay.handle_callback(c, self.e.cfg, self.e.gateway, {"Authority": a, "Status": "NOK"})
        self.e.gw.pay(a)
        self.cust.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK"})
        self.assertEqual(self.fo()["status"], "paid")
    def test_transient_error_on_nok_leaves_a_parked_payment_alone(self):
        a, c = self.parked()
        self.e.gw.verify_errors = [-10]
        self.assertEqual(
            pay.handle_callback(c, self.e.cfg, self.e.gateway, {"Authority": a, "Status": "NOK"})[0],
            "pending"
        )
        self.assertEqual(c.execute("SELECT status FROM payments").fetchone()["status"], "verify_pending")

if __name__ == "__main__":
    unittest.main()
