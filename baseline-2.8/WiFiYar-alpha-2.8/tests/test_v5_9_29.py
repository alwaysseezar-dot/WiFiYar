"""v5.9.29 (from the 5.9.28 review by the project owner): a part-payment (or a paid booking waiting for approval) does not hold a slot as if money were in doubt; sweep and reconcile share ONE expiry rule;
the review clock is also set for payments flagged by the expired-payment re-check, so the "waiting for a human" alarm can fire."""
import unittest
from datetime import timedelta
from tests.test_reservation_payment import Base as SiteBase
from tests.test_food_orders import Base as FoodBase
from wifiyar import util, health
from wifiyar.payments import service as ps
from wifiyar.services import reservations as resv, prepay

class TestExpiryRule(SiteBase):
    def far(self):
        return util.iso(util.now() + timedelta(days=10))
    def part_paid(self):
        self.settings(prepay_mode=2, deposit_percent=50)
        self.book()
        r = self.row()
        c = self.e.conn
        c.execute(
            "INSERT INTO payments(reservation_id,gateway,authority,amount,gateway_amount,status,created_at,updated_at) VALUES(?,?,?,?,?,'verified',?,?)",
            (r["id"], "zarinpal", "A_part", 40000, 400000, util.iso(), util.iso())
        )
        prepay.fulfil(c, self.e.cfg, c.execute("SELECT * FROM payments WHERE authority='A_part'").fetchone())
        self.assertEqual(self.row()["awaiting_payment"], 1)
        return r
    def test_a_part_payment_expires_with_the_pay_window_and_goes_back(self):
        r = self.part_paid()
        self.e.clock.advance(3 * 3600)
        self.e.worker.tick(force=True)
        self.assertEqual(self.row()["status"], "cancelled")
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COALESCE(SUM(amount),0) n FROM reservation_refunds WHERE reservation_id=?", (r["id"],)
            ).fetchone()["n"],
            40000
        )
    def test_a_paid_booking_waiting_for_approval_still_expires_after_the_hold(self):
        self.book()
        r = self.row()
        c = self.e.conn
        c.execute("UPDATE payments SET status='verified'")
        c.execute("UPDATE reservations SET awaiting_payment=0,paid_amount=amount,pay_by=NULL")
        self.e.clock.advance(3 * 3600)
        self.e.worker.tick(force=True)
        self.assertEqual(self.row()["status"], "cancelled")
    def test_money_in_flight_still_keeps_the_slot_in_the_real_worker_tick(self):
        self.book()
        self.e.conn.execute("UPDATE payments SET status='verify_pending',next_check_at=?", (self.far(),))
        self.e.clock.advance(3 * 3600)
        self.e.worker.tick(force=True)
        self.assertEqual(self.row()["status"], "pending")
    def test_reconcile_alone_and_sweep_alone_agree(self):
        self.book()
        c = self.e.conn
        c.execute("UPDATE payments SET status='verifying',updated_at=?", (self.far(),))
        self.e.clock.advance(3 * 3600)
        ps.reconcile(c, self.e.cfg, self.e.gateway)
        self.assertEqual(self.row()["status"], "pending")
        resv.sweep(c, self.e.cfg)
        self.assertEqual(self.row()["status"], "pending")
        c.execute("UPDATE payments SET status='failed',last_error='x'")
        ps.reconcile(c, self.e.cfg, self.e.gateway)
        self.assertEqual(self.row()["status"], "cancelled")
    def test_doubt_ends_with_the_visit(self):      # an item stuck in review cannot keep a past booking alive forever
        self.book()
        r = self.row()
        c = self.e.conn
        c.execute("UPDATE payments SET status='verify_pending',next_check_at=?", (self.far(),))
        c.execute("UPDATE reservations SET pay_by=?", (self.far(),))
        self.e.clock.advance((util.parse(r["ends_at"]) - util.now()).total_seconds() + 60)
        self.e.worker.tick(force=True)
        self.assertEqual(self.row()["status"], "cancelled")

class TestReviewClockOnTheExpiredPath(FoodBase):
    def flag_via_expired_checks(self):
        self.order()
        c = self.e.conn
        self.e.clock.advance(61 * 60)
        self.e.worker.tick(force=True)
        self.e.gw.verify_errors = [-10] * 80
        for _ in range(4):
            self.e.clock.advance(31 * 60)
            self.e.worker.tick(force=True)
        return c
    def state(self, c):
        return health.overall(c, self.e.cfg)[1]["payment_review"]
    def test_the_clock_is_set_and_survives_the_six_hour_rechecks_so_the_alarm_fires(self):
        c = self.flag_via_expired_checks()
        p = c.execute("SELECT * FROM payments").fetchone()
        self.assertEqual(p["needs_review"], 1)
        self.assertIsNotNone(p["review_since"])
        first = p["review_since"]
        self.assertEqual(self.state(c)["status"], "ok")
        for _ in range(30):
            self.e.clock.advance(3600)
            self.e.worker.tick(force=True)
        p = c.execute("SELECT * FROM payments").fetchone()
        self.assertEqual(p["review_since"], first, "re-checks do not restart the waiting time")
        st = self.state(c)
        self.assertEqual((st["status"], st["detail"]["older_than_24h"]), ("degraded", 1))
    def test_a_settled_item_clears_the_clock(self):
        # the bank now answers: unpaid
        c = self.flag_via_expired_checks()
        self.e.gw.verify_errors = []
        self.e.clock.advance(7 * 3600)
        self.e.worker.tick(force=True)
        p = c.execute("SELECT * FROM payments").fetchone()
        self.assertEqual((p["needs_review"], p["review_since"]), (0, None))
    def test_a_late_payment_found_clears_it_too(self):
        c = self.flag_via_expired_checks()
        self.e.gw.verify_errors = []
        self.e.gw.pay(self.e.gw.last_authority())
        self.e.clock.advance(7 * 3600)
        self.e.worker.tick(force=True)
        p = c.execute("SELECT * FROM payments").fetchone()
        self.assertEqual((p["status"], p["needs_review"], p["review_since"]), ("verified", 0, None))

class TestOneBadReservationDoesNotBlockTheOthers(SiteBase):
    def test_the_others_still_expire(self):
        self.settings(prepay_mode=2, deposit_percent=100)
        self.assertEqual(self.book(hour=10).status_code, 201)
        self.assertEqual(self.book(hour=14).status_code, 201)
        c = self.e.conn
        c.execute("UPDATE reservations SET pay_by=?", (util.iso(util.now() - timedelta(minutes=1)),))
        c.execute("UPDATE payments SET status='failed'")
        ids = [r["id"] for r in c.execute("SELECT id FROM reservations ORDER BY id")]
        real = resv.decide
        def flaky(conn, cfg, rid, *a, **kw):
            if rid == ids[0]:
                raise RuntimeError("bad data")
            return real(conn, cfg, rid, *a, **kw)
        resv.decide = flaky
        try:
            n = resv.expire_unpaid(c, self.e.cfg)
        finally:
            resv.decide = real
        st = {r["id"]: r["status"] for r in c.execute("SELECT id,status FROM reservations")}
        self.assertEqual((n, st[ids[0]], st[ids[1]]), (1, "pending", "cancelled"))

if __name__ == "__main__":
    unittest.main()
