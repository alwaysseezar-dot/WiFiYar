"""Order and reservation refunds share the same payout lifecycle and ledger constraints."""
import unittest, uuid
from tests.support.web import WebEnv
from tests.test_reservation_payment import Base as ReservationPaymentBase
from wifiyar.services import ledger, orders, shifts


class Base(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False, SHIFT_REQUIRED="1")
        self.pid = self.e.plan(price=10000)
        self.mgid, self.c1id = self.e.add_staff("mg", "manager"), self.e.add_staff("c1", "cashier")
        self.mg, self.c1 = self.e.staff(self.mgid), self.e.staff(self.c1id)
        shifts.open_shift(self.e.conn, self.e.cfg, self.c1, 0, "")
    def tearDown(self):
        self.e.close()
    def sale(self, method="cash", account_id=None):
        return orders.sell_at_cashier(
            self.e.conn,
            self.e.cfg,
            self.c1,
            plan_id=self.pid,
            payment_method=method,
            kind="token",
            account_id=account_id,
            idem_key=uuid.uuid4().hex
        )[0]
    def net(self, code, side="debit"):
        rows = {r["account"]: r for r in ledger.trial_balance(self.e.conn)}
        b = rows.get(code, {"debit": 0, "credit": 0})
        return b["debit"] - b["credit"] if side == "debit" else b["credit"] - b["debit"]
    def refund_row(self, rid):
        return self.e.conn.execute("SELECT * FROM refunds WHERE id=?", (rid,)).fetchone()
    def login(self, u):
        c = self.e.client()
        c.staff_login(u)
        return c


class TestDueRefund(Base):
    def test_a_gateway_refund_waits_as_due_and_nothing_is_paid_out_in_the_books_yet(self):
        o = self.sale("pos")
        rid, _ = orders.refund_order(
            self.e.conn, o["id"], 3000, "customer asked", "gateway", self.mg, False, cfg=self.e.cfg
        )
        row = self.refund_row(rid)
        self.assertEqual((row["status"], row["done_at"], row["done_by"]), ("due", None, None))
        self.assertEqual(self.e.conn.execute("SELECT refunded_amount FROM orders").fetchone()[0], 3000)
        self.assertEqual((self.net("4100"), self.net("2110", "credit"), self.net("1200")), (3000, 3000, 0))
        sm = shifts.current(self.e.conn, self.c1id)
        self.assertEqual(sm["refunds"]["gateway"], 0, "a refund that is only owed is not in the shift")

    def test_recording_the_payout_closes_the_debt_and_hits_the_gateway_account(self):
        o = self.sale("pos")
        rid, _ = orders.refund_order(
            self.e.conn, o["id"], 3000, "x", "gateway", self.mg, False, cfg=self.e.cfg
        )
        orders.refund_done(self.e.conn, rid, self.mg, "gateway", cfg=self.e.cfg)
        row = self.refund_row(rid)
        self.assertEqual((row["status"], row["done_by"]), ("done", self.mgid))
        self.assertIsNotNone(row["done_at"])
        self.assertEqual(
            (self.net("2110", "credit"), self.net("1200", "credit"), self.net("4100")), (0, 3000, 3000)
        )
        tb = ledger.trial_balance(self.e.conn)
        self.assertEqual(sum(r["debit"] for r in tb), sum(r["credit"] for r in tb))

    def test_a_refund_cannot_be_recorded_twice_or_with_a_made_up_method(self):
        o = self.sale("pos")
        rid, _ = orders.refund_order(
            self.e.conn, o["id"], 3000, "x", "gateway", self.mg, False, cfg=self.e.cfg
        )
        with self.assertRaises(orders.OrderError):
            orders.refund_done(self.e.conn, rid, self.mg, "bitcoin", cfg=self.e.cfg)
        orders.refund_done(self.e.conn, rid, self.mg, "gateway", cfg=self.e.cfg)
        with self.assertRaises(orders.OrderError):
            orders.refund_done(self.e.conn, rid, self.mg, "gateway", cfg=self.e.cfg)
        self.assertEqual(self.net("1200", "credit"), 3000, "paid out once, not twice")

    def test_paying_a_due_refund_in_cash_takes_it_out_of_the_open_drawer(self):
        o = self.sale("cash")
        rid, _ = orders.refund_order(
            self.e.conn, o["id"], 3000, "x", "gateway", self.mg, False, cfg=self.e.cfg
        )
        self.assertEqual(shifts.current(self.e.conn, self.c1id)["expected_cash"], 10000)
        orders.refund_done(self.e.conn, rid, self.c1, "cash", cfg=self.e.cfg)
        self.assertEqual(shifts.current(self.e.conn, self.c1id)["expected_cash"], 7000)
        self.assertEqual((self.net("2110", "credit"), self.net("1100")), (0, 7000))

    def test_paying_a_due_refund_in_cash_needs_an_open_shift(self):
        o = self.sale("cash")
        rid, _ = orders.refund_order(
            self.e.conn, o["id"], 3000, "x", "gateway", self.mg, False, cfg=self.e.cfg
        )
        shifts.close(self.e.conn, self.e.cfg, self.c1, 10000)
        with self.assertRaises(orders.OrderError):
            orders.refund_done(self.e.conn, rid, self.c1, "cash", cfg=self.e.cfg)
        self.assertEqual(self.refund_row(rid)["status"], "due")

    def test_cashier_cannot_correct_an_own_sale_after_the_shift_closes(self):
        customer_id = self.e.customer("09120000088")
        order = self.sale("pos", account_id=customer_id)
        shifts.close(self.e.conn, self.e.cfg, self.c1, 10000)
        with self.assertRaises(orders.OrderError):
            orders.correct_sale(
                self.e.conn, self.e.cfg, order["id"], "late correction", self.c1,
                new_plan_id=self.pid
            )
        self.assertEqual(
            self.e.conn.execute("SELECT status FROM orders WHERE id=?", (order["id"],)).fetchone()["status"],
            "paid"
        )

    def test_unknown_persisted_ledger_account_does_not_break_journal_or_trial_balance(self):
        txn_id = ledger.post(
            self.e.conn, "compatibility_fixture", "test", 1,
            [("9999", 1000, 0), ("1100", 0, 1000)]
        )
        journal_entry = next(item for item in ledger.journal(self.e.conn) if item["id"] == txn_id)
        unknown_line = next(line for line in journal_entry["lines"] if line["account"] == "9999")
        self.assertEqual(unknown_line["account_name"], "Unknown account (9999)")
        trial_entry = next(item for item in ledger.trial_balance(self.e.conn) if item["account"] == "9999")
        self.assertEqual(trial_entry["name"], "Unknown account (9999)")

    def test_a_counter_refund_is_still_immediate(self):
        o = self.sale("pos")
        rid, _ = orders.refund_order(self.e.conn, o["id"], 3000, "x", "pos", self.mg, False, cfg=self.e.cfg)
        row = self.refund_row(rid)
        self.assertEqual((row["status"], row["done_by"]), ("done", self.mgid))
        self.assertEqual((self.net("4100"), self.net("1110"), self.net("2110", "credit")), (3000, 7000, 0))

    def test_the_accounting_check_counts_a_due_internet_refund(self):
        o = self.sale("pos")
        orders.refund_order(self.e.conn, o["id"], 3000, "x", "gateway", self.mg, False, cfg=self.e.cfg)
        r = self.login("mg").get("/api/v1/accounting/reconcile")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.get_json()["data"]["refunds_due_match_ledger"])

    def test_the_manager_is_told_when_a_gateway_refund_becomes_due(self):
        self.e.cfg.TELEGRAM_TOKEN = "t"
        self.e.cfg.TELEGRAM_CHAT_IDS = [123]
        o = self.sale("pos")
        before = self.e.conn.execute("SELECT COUNT(*) FROM notify_outbox").fetchone()[0]
        orders.refund_order(self.e.conn, o["id"], 3000, "x", "gateway", self.mg, False, cfg=self.e.cfg)
        text = self.e.conn.execute("SELECT text FROM notify_outbox ORDER BY id DESC").fetchone()[0]
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) FROM notify_outbox").fetchone()[0], before + 1)
        self.assertIn("3,000", text)
        o2 = self.sale("pos")
        orders.refund_order(self.e.conn, o2["id"], 1000, "x", "pos", self.mg, False, cfg=self.e.cfg)
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) FROM notify_outbox").fetchone()[0],
            before + 1,
            "a refund handed over at the counter needs no reminder"
        )


class TestApiAndPanel(Base):
    def due(self):
        o = self.sale("pos")
        rid, _ = orders.refund_order(
            self.e.conn, o["id"], 3000, "x", "gateway", self.mg, False, cfg=self.e.cfg
        )
        return o, rid

    def test_the_api_lists_due_refunds_and_records_the_payout(self):
        _, rid = self.due()
        m = self.login("mg")
        lst = m.get("/api/v1/order-refunds?status=due").get_json()["data"]
        self.assertEqual([(x["id"], x["status"], x["amount"]) for x in lst], [(rid, "due", 3000)])
        r = m.jpost(f"/api/v1/order-refunds/{rid}/done", {"method": "gateway"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(m.get("/api/v1/order-refunds?status=due").get_json()["data"], [])
        self.assertEqual(m.jpost(f"/api/v1/order-refunds/{rid}/done", {"method": "gateway"}).status_code, 409)

    def test_the_api_refuses_an_unknown_method_and_a_cashier(self):
        _, rid = self.due()
        self.assertEqual(
            self.login("mg").jpost(f"/api/v1/order-refunds/{rid}/done", {"method": "x"}).status_code, 422
        )
        self.assertEqual(
            self.login("c1").jpost(f"/api/v1/order-refunds/{rid}/done", {"method": "gateway"}).status_code,
            403
        )

    def test_the_orders_page_shows_what_is_still_owed_and_lets_the_manager_record_it(self):
        _, rid = self.due()
        m = self.login("mg")
        page = m.get("/admin/orders").get_data(as_text=True)
        self.assertIn("بازپرداخت‌های در انتظار", page)
        self.assertIn(f"/admin/order-refunds/{rid}/done", page)
        r = m.post(f"/admin/order-refunds/{rid}/done", data={"method": "gateway"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.refund_row(rid)["status"], "done")
        self.assertNotIn("بازپرداخت‌های در انتظار", m.get("/admin/orders").get_data(as_text=True))


class TestInPersonRefund(ReservationPaymentBase):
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
