"""A reservation paid FROM the customer's credit (signed in on the website with their password): confirmed at once, ledger and wallet agree, a cancellation gives the money back to the credit
at once - never a manual refund, never a cash movement."""
import unittest
from datetime import timedelta
from wifiyar import util
from tests.test_reservation_payment import Base
from wifiyar.services import ledger, shifts, wallet

PHONE = "09125550123"

class TestPayReservationFromCredit(Base):
    def setUp(self):
        super().setUp()
        r = self.site.jpost(
            "/api/v1/public/register",
            {"username": "reservation-wallet-a", "name": "سارا", "phone": PHONE, "password": "customer-pass-1"},
            csrf=False
        )
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        self.tok = r.get_json()["data"]["access_token"]
        self.aid = self.e.conn.execute("SELECT id FROM accounts WHERE phone=?", (PHONE,)).fetchone()["id"]
        self.h = {"Authorization": f"Bearer {self.tok}"}
        self.cash = self.e.conn.execute("SELECT * FROM staff WHERE username='cash'").fetchone()
    def credit(self, amount=500000):
        wallet.topup_counter(
            self.e.conn, self.e.cfg, account_id=self.aid, amount=amount, method="cash", staff=self.cash
        )
    def bal(self_, code=None):
        return wallet.balance(self_.e.conn, self_.aid) if code is None else Base.bal(self_, code)
    def create(self, wallet_pay=True, hours=2, people=2, hour=18, days=1):
        body = {"resource": "r1", "start": self.at(hour, days), "hours": hours, "people": people}
        if wallet_pay:
            body["pay_with"] = "wallet"
        return self.site.jpost("/api/v1/customer/reservations", body, headers=self.h, csrf=False)
    def pay(self, pid):
        return self.site.jpost(
            f"/api/v1/customer/reservations/{pid}/pay-wallet", {}, headers=self.h, csrf=False
        )
    def row(self):
        return self.e.conn.execute("SELECT * FROM reservations ORDER BY id DESC").fetchone()
    def net(self, code, side="debit"):
        b = {r["account"]: r for r in ledger.trial_balance(self.e.conn)}.get(code, {"debit": 0, "credit": 0})
        return b["debit"] - b["credit"] if side == "debit" else b["credit"] - b["debit"]
    def ok(self):
        self.assertTrue(wallet.ledger_matches(self.e.conn))
        self.assertEqual(sum(r["debit"] - r["credit"] for r in ledger.trial_balance(self.e.conn)), 0)

    def test_pay_confirms_the_booking_and_everything_balances(self):
        self.credit()
        self.assertEqual(
            self.site.get("/api/v1/customer/wallet", headers=self.h).get_json()["data"],
            {"enabled": True, "balance": 500000}
        )
        r = self.create()
        self.assertEqual(r.status_code, 201)
        d = r.get_json()["data"]
        self.assertNotIn("url", d["payment"], "no bank link is made when the credit will pay")
        self.assertTrue(d["awaiting_payment"])
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) c FROM payments").fetchone()["c"], 0)
        self.assertEqual(self.bal(), 500000, "nothing is taken until the customer pays")
        p = self.pay(d["public_id"])
        self.assertEqual(p.status_code, 200, p.get_data(as_text=True))
        pd = p.get_json()["data"]
        self.assertEqual(
            (pd["status"], pd["paid_amount"], pd["paid_from"], pd["wallet_balance"]),
            ("confirmed", d["amount"], "wallet", 500000 - d["amount"])
        )
        row = self.row()
        self.assertEqual(
            (row["status"], row["awaiting_payment"], row["paid_amount"], row["paid_from"]),
            ("confirmed", 0, d["amount"], "wallet")
        )
        self.assertEqual(
            (self.net("2120", "credit"), self.net("2100", "credit"), self.net("1200"), self.net("1100")),
            (500000 - d["amount"], d["amount"], 0, 500000),
            "credit used up, deposit held, gateway untouched"
        )
        self.ok()
        self.assertEqual(
            shifts.current(self.e.conn, self.cash["id"])["expected_cash"],
            500000,
            "only the cash top-up is drawer money"
        )
    def test_a_second_call_never_charges_twice(self):
        self.credit()
        d = self.create().get_json()["data"]
        self.pay(d["public_id"])
        again = self.pay(d["public_id"])
        self.assertEqual(again.status_code, 422)
        self.assertEqual(self.bal(), 500000 - d["amount"])
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) c FROM wallet_entries WHERE kind='spend_reservation'"
            ).fetchone()["c"],
            1
        )
        self.ok()
    def test_not_enough_credit_keeps_the_hold_and_takes_nothing(self):
        self.credit(50000)
        d = self.create().get_json()["data"]
        p = self.pay(d["public_id"])
        self.assertEqual(p.status_code, 422)
        self.assertIn("اعتبار کافی نیست", p.get_json()["error"]["message"])
        self.assertEqual(
            (self.bal(), self.row()["status"], self.row()["awaiting_payment"]), (50000, "pending", 1)
        )
        self.credit(500000)
        self.assertEqual(
            self.pay(d["public_id"]).status_code, 200, "after topping up the same booking can still be paid"
        )
        self.ok()
    def test_free_cancellation_returns_the_money_to_the_credit_at_once(self):
        self.credit()
        d = self.create().get_json()["data"]
        self.pay(d["public_id"])
        c = self.site.jpost(
            f"/api/v1/customer/reservations/{d['public_id']}/cancel", {}, headers=self.h, csrf=False
        )
        self.assertEqual(c.status_code, 200, c.get_data(as_text=True))
        rf = self.e.conn.execute("SELECT * FROM reservation_refunds").fetchone()
        self.assertEqual(
            (rf["status"], rf["method"], rf["done_by"], rf["amount"]),
            ("done", "wallet", None, d["amount"]),
            "done by the system, nobody had to pay anything"
        )
        self.assertEqual(self.bal(), 500000)
        self.assertEqual(
            (
                self.net("2100", "credit"),
                self.net("2110", "credit"),
                self.net("2120", "credit"),
                self.net("1100")
            ),
            (0, 0, 500000, 500000)
        )
        self.ok()
        self.assertEqual(shifts.current(self.e.conn, self.cash["id"])["refunds_total"], 0)
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) c FROM reservation_refunds WHERE status='due'"
            ).fetchone()["c"],
            0
        )
    def test_a_late_cancellation_keeps_the_policy_fee_and_credits_the_rest(self):
        from wifiyar import settings as S
        # Simulate a reservation created outside the internal no-fee window; the visit is still near.
        S.set_many(self.e.conn, {"cancel_late_fee_percent": 50, "min_notice_minutes": 0}, "t")
        self.credit()
        d = self.create(hour=13, days=0, hours=1).get_json()["data"]
        self.assertEqual(d["status"], "pending", d)
        self.pay(d["public_id"])
        self.e.conn.execute(
            "UPDATE reservations SET created_at=? WHERE id=?",
            (util.iso(util.now() - timedelta(days=8)), self.row()["id"])
        )
        self.site.jpost(
            f"/api/v1/customer/reservations/{d['public_id']}/cancel", {}, headers=self.h, csrf=False
        )
        fee = d["amount"] // 2
        self.assertEqual(
            (self.bal(), self.net("4020", "credit")),
            (500000 - fee, fee),
            "the fee stays as revenue, the rest is credit again"
        )
        self.ok()
    def test_other_customers_guests_and_the_switch(self):
        self.credit()
        d = self.create().get_json()["data"]
        self.assertIn(
            self.site.jpost(
                f"/api/v1/customer/reservations/{d['public_id']}/pay-wallet", {}, csrf=False
            ).status_code,
            (401, 403),
            "no token"
        )
        o = self.site.jpost(
            "/api/v1/public/register",
            {"username": "reservation-wallet-b", "name": "دیگری", "phone": "09125559999", "password": "customer-pass-2"},
            csrf=False
        ).get_json()["data"]["access_token"]
        self.assertEqual(
            self.site.jpost(
                f"/api/v1/customer/reservations/{d['public_id']}/pay-wallet",
                {},
                headers={"Authorization": f"Bearer {o}"},
                csrf=False
            ).status_code,
            404,
            "somebody else's booking"
        )
        self.staff_client = self.e.client()
        self.staff_client.staff_login("own")
        self.staff_client.jpost("/api/v1/settings", {"wallet_enabled": False}, method="put")
        self.assertEqual(self.pay(d["public_id"]).status_code, 422)
        self.assertEqual(self.bal(), 500000)
        r2 = self.create(hour=14)
        self.assertIn(
            "url",
            r2.get_json()["data"]["payment"],
            "with the credit switched off the normal bank link is made"
        )
        self.ok()
    def test_booking_without_choosing_credit_still_goes_to_the_bank(self):
        self.credit()
        d = self.create(wallet_pay=False).get_json()["data"]
        self.assertTrue(d["payment"]["url"].startswith("https://pay.example"))
        self.assertEqual(self.bal(), 500000)

if __name__ == "__main__":
    unittest.main()
