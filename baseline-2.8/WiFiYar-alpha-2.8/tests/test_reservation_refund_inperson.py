"""Deposit refunds of cancelled reservations are paid back IN PERSON by a manager: the method is recorded, the money leaves the right ledger account and the
cash drawer of the person who paid, and nothing can be paid twice."""
import unittest
from tests.test_reservation_payment import Base
from wifiyar.services import ledger, shifts

class TestInPersonRefund(Base):
    def due(self):
        d = self.book().get_json()["data"]
        self.pay_at_gateway()
        self.site.jpost(
            f"/api/v1/public/reservations/{d['public_id']}/cancel", {"phone": "09121234567"}, csrf=False
        )
        return self.e.conn.execute("SELECT * FROM reservation_refunds").fetchone()
    def staffc(self, u):
        c = self.e.client()
        c.staff_login(u)
        return c
    def net(self, code, side="debit"):
        b = self.bal(code)
        return b["debit"] - b["credit"] if side == "debit" else b["credit"] - b["debit"]
    def sid(self, u):
        return self.e.conn.execute("SELECT id FROM staff WHERE username=?", (u,)).fetchone()["id"]
    def rf(self):
        return self.e.conn.execute("SELECT * FROM reservation_refunds").fetchone()

    def test_cash_refund_leaves_the_drawer_shift(self):
        shifts.cash_move(
            self.e.conn,
            self.e.conn.execute("SELECT * FROM staff WHERE username='mgr'").fetchone(),
            "in",
            500000,
            "خرد اول کار"
        )
        rf = self.due()
        self.assertEqual((rf["amount"], rf["status"]), (200000, "due"))
        m = self.staffc("mgr")
        page = m.get("/admin/reservations").get_data(as_text=True)
        self.assertIn("کارت‌به‌کارت", page)
        self.assertIn("حضوری", page)
        self.assertEqual(
            m.post(
                f"/admin/reservation-refunds/{rf['id']}/done", {"method": "cash"}, page="/admin/reservations"
            ).status_code,
            302
        )
        r = self.rf()
        self.assertEqual((r["status"], r["method"], r["done_by"]), ("done", "cash", self.sid("mgr")))
        self.assertEqual(
            (self.net("2110", "credit"), self.net("1100"), self.net("1200")),
            (0, -200000, 200000),
            "liability cleared, cash drawer down; the customer's original online payment stays in gateway clearing until the bank settles it"
        )
        cur = shifts.current(self.e.conn, self.sid("mgr"))
        self.assertEqual((cur["refunds"]["cash"], cur["expected_cash"]), (200000, 300000))
        self.assertEqual(
            shifts.current(self.e.conn, self.sid("own"))["refunds_total"],
            200000,
            "the whole drawer carries it, whoever paid"
        )
        st = self.e.conn.execute("SELECT * FROM staff WHERE username='mgr'").fetchone()
        # a typo beyond what was paid out is still refused
        with self.assertRaises(shifts.ShiftError):
            shifts.close(self.e.conn, self.e.cfg, st, -300000)
        sh = shifts.close(self.e.conn, self.e.cfg, st, 300000)
        self.assertEqual(sh["difference"], 0)
        self.assertEqual(sh["refunds_total"], 200000)
        self.assertEqual(
            shifts.current(self.e.conn, self.sid("mgr"))["refunds_total"], 0, "consumed exactly once"
        )
        self.assertEqual(sum(x["debit"] - x["credit"] for x in ledger.trial_balance(self.e.conn)), 0)
    def test_card_reader_uses_its_own_account(self):
        rf = self.due()
        self.staffc("mgr").post(
            f"/admin/reservation-refunds/{rf['id']}/done", {"method": "pos"}, page="/admin/reservations"
        )
        self.assertEqual((self.net("1110"), self.rf()["method"], self.net("1100")), (-200000, "pos", 0))
    def test_gateway_panel_is_still_available_and_is_the_default_for_old_api_clients(self):
        rf = self.due()
        m = self.staffc("mgr")
        r = m.jpost(f"/api/v1/reservation-refunds/{rf['id']}/done", {})
        self.assertEqual((r.status_code, r.get_json()["data"]["method"]), (200, "gateway"))
        self.assertEqual((self.net("2110", "credit"), self.net("1200")), (0, 0))
        self.assertEqual(
            shifts.current(self.e.conn, self.sid("mgr"))["expected_cash"],
            0,
            "a gateway-panel refund never touches the drawer"
        )
    def test_bad_method_cashier_and_double_payout_are_refused(self):
        rf = self.due()
        m = self.staffc("mgr")
        c = self.staffc("cash")
        self.assertEqual(
            m.jpost(f"/api/v1/reservation-refunds/{rf['id']}/done", {"method": "bitcoin"}).status_code, 422
        )
        m.post(
            f"/admin/reservation-refunds/{rf['id']}/done", {"method": "bitcoin"}, page="/admin/reservations"
        )
        self.assertEqual(self.rf()["status"], "due")
        self.assertEqual(
            c.post(
                f"/admin/reservation-refunds/{rf['id']}/done", {"method": "cash"}, page="/admin/reservations"
            ).status_code,
            403
        )
        self.assertEqual(self.rf()["status"], "due")
        self.assertEqual(
            m.jpost(f"/api/v1/reservation-refunds/{rf['id']}/done", {"method": "cash"}).status_code, 200
        )
        self.assertEqual(
            m.jpost(f"/api/v1/reservation-refunds/{rf['id']}/done", {"method": "cash"}).status_code, 409
        )
        self.assertEqual(self.net("1100"), -200000, "paid once")
    def test_api_list_shows_the_method(self):
        rf = self.due()
        m = self.staffc("mgr")
        m.jpost(f"/api/v1/reservation-refunds/{rf['id']}/done", {"method": "transfer"})
        row = m.get("/api/v1/reservation-refunds?status=done").get_json()["data"][0]
        self.assertEqual(row["method"], "transfer")

if __name__ == "__main__":
    unittest.main()
