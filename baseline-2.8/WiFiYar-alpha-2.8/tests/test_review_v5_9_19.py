"""v5.9.19: stale gateway answers never overwrite a newer decision; one live payment per reservation; excess money counted in held(); the hotspot
password is only posted to the router's own address."""
import re, unittest
from tests.test_reservation_payment import Base
from tests.test_waiting_connect import Base as ConnBase, MAC, IP
from wifiyar import util
from wifiyar.db import tx
from wifiyar.payments import service as ps
from wifiyar.payments.base import GatewayUnavailable, VerifyResult
from wifiyar.services import prepay

class TestStaleGatewayAnswers(Base):
    def verify_with(self, action, reply):
        self.book()
        c = self.e.conn
        c.execute("UPDATE payments SET needs_review=1,review_reason='t'")
        pay = c.execute("SELECT * FROM payments").fetchone()
        gw = self.e.gateway
        orig = gw.verify
        def v(a, amt):
            action(pay["id"])
            if isinstance(reply, Exception):
                raise reply
            return reply
        gw.verify = v
        try:
            return ps._verify_and_fulfil(c, self.e.cfg, gw, pay)
        finally:
            gw.verify = orig
    def decide(self, what):
        return lambda i: ps.review_resolve(
            self.e.conn, self.e.cfg, self.e.gateway, i, what, "checked bank panel"
        )
    def st(self):
        return self.e.conn.execute("SELECT status,needs_review FROM payments").fetchone()
    def test_manual_reject_is_final_even_if_the_old_answer_was_a_transient_error(self):
        res = self.verify_with(self.decide("reject"), GatewayUnavailable("net"))
        self.assertEqual((self.st()["status"], res[0]), ("failed", "failed"))
    def test_manual_accept_is_not_reopened_by_a_transient_error(self):
        res = self.verify_with(self.decide("accept"), GatewayUnavailable("net"))
        self.assertEqual((self.st()["status"], res[0]), ("verified", "success"))
    def test_manual_accept_is_not_failed_by_an_old_definitive_refusal(self):
        res = self.verify_with(self.decide("accept"), VerifyResult(False, code=-51, message="x"))
        self.assertEqual(
            (self.st()["status"], res[0], self.row()["paid_amount"]), ("verified", "success", 200000)
        )
    def test_manual_accept_is_not_reopened_by_an_old_amount_mismatch(self):
        res = self.verify_with(self.decide("accept"), VerifyResult(False, code=-50, message="x"))
        self.assertEqual((self.st()["status"], self.st()["needs_review"], res[0]), ("verified", 0, "success"))
    def test_nok_callback_while_verifying_is_not_reported_as_failed(self):
        self.book()
        pay = self.e.conn.execute("SELECT * FROM payments").fetchone()
        gw = self.e.gateway
        def v(a, amt):
            self.e.conn.execute("UPDATE payments SET status='verifying' WHERE id=?", (pay["id"],))
            return VerifyResult(False, code=-51, message="x")
        gw.verify = v
        st, _o, _d = ps.handle_callback(
            self.e.conn, self.e.cfg, gw, {"Authority": pay["authority"], "Status": "NOK"}
        )
        self.assertEqual(st, "pending")

class TestOneLivePaymentAndExcess(Base):
    def test_a_different_amount_closes_the_untouched_authority_and_opens_the_right_one(self):      # v5.9.20: the customer must never be sent to a bank page for another amount
        self.book()
        r = self.row()
        c = self.e.conn
        url1 = self.e.gateway.redirect_url(
            c.execute("SELECT authority FROM payments").fetchone()["authority"]
        )
        url2, amt = prepay.start_ex(c, self.e.cfg, self.e.gateway, r, 150000)
        self.assertNotEqual(url1, url2)
        self.assertEqual(amt, 150000)
        rows = c.execute("SELECT amount,status,last_error FROM payments ORDER BY id").fetchall()
        self.assertEqual(
            [(x["amount"], x["status"]) for x in rows], [(200000, "failed"), (150000, "initiated")]
        )
        self.assertEqual(rows[0]["last_error"], ps.EXPIRED_UNPAID)
        self.assertEqual(
            c.execute(
                "SELECT COUNT(*) n FROM payments WHERE status IN ('initiated','verify_pending','verifying')"
            ).fetchone()["n"],
            1
        )
    def test_duplicate_payment_keeps_held_equal_to_the_ledger_and_checkin_charges_nothing_extra(self):
        self.book()
        self.pay_at_gateway()
        r = self.row()
        c = self.e.conn
        self.assertEqual(prepay.held(r), 200000)
        with tx(c):
            pid = c.execute(
                "INSERT INTO payments(reservation_id,gateway,authority,amount,gateway_amount,status,created_at,updated_at) VALUES(?,?,?,?,?,'verified',?,?)",
                (r["id"], "zarinpal", "A_dup", 50000, 500000, util.iso(), util.iso())
            ).lastrowid
            prepay.fulfil(c, self.e.cfg, c.execute("SELECT * FROM payments WHERE id=?", (pid,)).fetchone())
        r = self.row()
        self.assertEqual(
            (r["paid_amount"], r["excess_amount"], r["refunded_amount"], prepay.held(r)),
            (200000, 50000, 50000, 200000)
        )
        self.assertEqual(self.net("2100"), prepay.held(r))
    def test_partial_deposit_then_full_payment(self):
        self.book()
        r = self.row()
        c = self.e.conn
        c.execute("UPDATE reservations SET paid_amount=60000 WHERE id=?", (r["id"],))
        with tx(c):
            pid = c.execute(
                "INSERT INTO payments(reservation_id,gateway,authority,amount,gateway_amount,status,created_at,updated_at) VALUES(?,?,?,?,?,'verified',?,?)",
                (r["id"], "zarinpal", "A_full", 200000, 2000000, util.iso(), util.iso())
            ).lastrowid
            prepay.fulfil(c, self.e.cfg, c.execute("SELECT * FROM payments WHERE id=?", (pid,)).fetchone())
        r = self.row()
        self.assertEqual((r["paid_amount"], r["excess_amount"], r["refunded_amount"]), (200000, 60000, 60000))
        self.assertEqual(prepay.held(r), 200000)

class TestHotspotLoginUrl(ConnBase):
    def page(self, login_url):
        self.credit()
        self.e.conn.execute("UPDATE routers SET login_mode='form'")
        self.e.router.add_host(MAC, IP)
        w = self.e.client()
        w.portal_entry(mac=MAC, ip=IP, login_url=login_url)
        return w.post(
            "/portal/login", {"phone": "09121110000", "password": "customer-pass-1"}
        ).get_data(as_text=True)
    def test_a_crafted_login_url_never_receives_the_hotspot_password(self):
        html = self.page("https://evil.example/collect")
        self.assertNotIn("evil.example", html)
        self.assertNotIn('id="hs-login"', html)
    def test_a_private_address_that_is_not_the_routers_is_refused(self):      # v5.9.20: "private" is not "the router's": another guest's device is private too
        html = self.page("http://10.5.0.1/login")
        self.assertNotIn('id="hs-login"', html)
        self.assertNotIn("10.5.0.1", html)
    def test_the_routers_own_host_works(self):
        html = self.page("http://127.0.0.1/login")
        self.assertEqual(
            re.findall(r'<form id="hs-login"[^>]*action="([^"]+)"', html), ["http://127.0.0.1/login"]
        )
    def test_a_public_ip_is_refused(self):
        self.assertNotIn('id="hs-login"', self.page("http://8.8.8.8/login"))
if __name__ == "__main__":
    unittest.main()
