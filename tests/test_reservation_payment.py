"""Online prepayment of reservations through the real gateway adapter (Zarinpal test fixture): hold -> pay -> confirm -> visit -> settle / refund, with exact ledger checks."""
import threading, unittest
from datetime import timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urlparse, parse_qs
from tests.support.web import WebEnv
from tests.support.fake_telegram import FakeTelegram
from wifiyar import util
from wifiyar.services import reservations as resv, tab, prepay

ORIGIN = "https://cafepi.example"
BACK = ORIGIN + "/index.html"
class Base(unittest.TestCase):
    def setUp(self):
        self.tg = FakeTelegram()
        self.e = WebEnv(
            gateway=True,
            SITE_ORIGINS=ORIGIN,
            TELEGRAM_TOKEN="TKN",
            TELEGRAM_CHAT_IDS="-1001",
            TELEGRAM_API_BASE=self.tg.url
        )
        self.e.add_staff("own", "owner")
        mgr_id = self.e.add_staff("mgr", "manager")
        self.e.cfg.TELEGRAM_STAFF_MAP = f"7001:{mgr_id}"
        self.e.add_staff("cash", "cashier")
        from wifiyar.services import shifts
        shifts.open_shift(
            self.e.conn,
            self.e.cfg,
            self.e.conn.execute("SELECT * FROM staff WHERE username='cash'").fetchone(),
            0
        )
        self.o = self.e.client()
        self.o.staff_login("own")
        self.site = self.e.client()
        self.room = self.e.conn.execute(
            "INSERT INTO resources(code,name,capacity,price_per_hour,whole_only,created_at,updated_at) VALUES('r1','اتاق ۱',2,100000,1,'t','t')"
        ).lastrowid
        self.event = self.e.conn.execute(
            "INSERT INTO resources(code,name,capacity,price_per_hour,whole_only,needs_approval,created_at,updated_at) VALUES('event','ایونت',11,500000,1,1,'t','t')"
        ).lastrowid
        self.e.worker.gateway = self.e.gateway
    def tearDown(self):
        self.e.close()
        self.tg.close()
    def at(self, h, days=1):
        d = util.now().astimezone(ZoneInfo(self.e.cfg.TIMEZONE)).date() + timedelta(days=days)
        return f"{d.isoformat()}T{h:02d}:00"
    def settings(self, **kw):
        self.assertEqual(self.o.jpost("/api/v1/settings", kw, method="put").status_code, 200)
    def book(self, res="r1", hour=18, hours=2, phone="09121234567", ret=BACK, **kw):
        b = {"name": "سارا", "phone": phone, "resource": res, "start": self.at(hour), "hours": hours}
        if ret:
            b["return_url"] = ret
        b.update(kw)
        return self.site.jpost("/api/v1/public/reservations", b, csrf=False)
    def row(self, i=0):
        return self.e.conn.execute("SELECT * FROM reservations ORDER BY id").fetchall()[i]
    def pay_at_gateway(self, status="OK"):
        a = self.e.gw.last_authority()
        if status == "OK":
            self.e.gw.pay(a)
        return self.site.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": status})
    def bal(self, code):
        from wifiyar.services import ledger
        return {
            r["account"]: r for r in ledger.trial_balance(self.e.conn)
        }.get(code, {"debit": 0, "credit": 0})
    def net(self, code, side="credit"):
        b = self.bal(code)
        return b["credit"] - b["debit"] if side == "credit" else b["debit"] - b["credit"]
    def texts(self):
        self.e.worker.fast_tick()
        return [m["text"] for m in self.tg.sent()]

class TestFullPaymentFlow(Base):
    def test_hold_pay_confirm_and_redirect_back_to_the_site(self):
        r = self.book()
        self.assertEqual(r.status_code, 201, r.get_json())
        d = r.get_json()["data"]
        p = d["payment"]
        self.assertEqual(
            (d["awaiting_payment"], p["required"], p["amount"], d["amount"]), (True, True, 200000, 200000)
        )
        self.assertTrue(p["url"].startswith("https://pay.example/pg/StartPay/A"))
        self.assertEqual(
            self.e.gw.txs[self.e.gw.last_authority()]["amount"], 2000000, "Toman -> Rial at the gateway"
        )
        self.assertEqual(self.texts(), [], "staff are NOT bothered before the money arrives")
        self.assertEqual(self.book(hour=19).status_code, 422, "the slot is held while the customer pays")
        cb = self.pay_at_gateway()
        self.assertEqual(cb.status_code, 303)
        u = urlparse(cb.headers["Location"])
        q = parse_qs(u.query)
        self.assertEqual(
            (u.scheme + "://" + u.netloc + u.path, q["rsv"][0], q["result"][0]),
            (BACK, d["public_id"], "success")
        )
        r = self.row()
        self.assertEqual(
            (r["status"], r["awaiting_payment"], r["paid_amount"], r["decided_via"]),
            ("confirmed", 0, 200000, "payment")
        )
        self.assertEqual((self.net("2100"), self.bal("1200")["debit"]), (200000, 200000))
        t = self.texts()
        self.assertEqual(len(t), 1)
        self.assertIn("رزرو قطعی شد", t[0])
        self.assertIn("پرداخت‌شده آنلاین", t[0])
        st = self.site.get(
            f"/api/v1/public/reservations/{d['public_id']}?phone=09121234567"
        ).get_json()["data"]
        self.assertEqual(
            (st["status"], st["paid_amount"], st["can_pay"], st["awaiting_payment"]),
            ("confirmed", 200000, False, False)
        )

    def test_callback_replay_and_concurrency_credit_exactly_once(self):
        self.book()
        a = self.e.gw.last_authority()
        self.e.gw.pay(a)
        res = []
        def go():
            res.append(
                self.e.client().get(
                    "/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK"}
                ).status_code
            )
        ts = [threading.Thread(target=go) for _ in range(6)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        for _ in range(3):
            self.site.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK"})
        self.assertEqual(
            (
                self.row()["paid_amount"],
                self.net("2100"),
                self.e.conn.execute(
                    "SELECT COUNT(*) n FROM ledger_transactions WHERE kind='deposit'"
                ).fetchone()["n"]
            ),
            (200000, 200000, 1)
        )
        self.assertTrue(all(c in (200, 303) for c in res))

    def test_paid_event_table_is_confirmed_without_the_manager(self):
        self.book(res="event", hour=18, hours=2)
        self.pay_at_gateway()
        r = self.row()
        self.assertEqual((r["status"], r["awaiting_payment"], r["paid_amount"]), ("confirmed", 0, 1000000))
        t = self.texts()
        self.assertTrue(any("پرداخت آنلاین انجام شد" in x and "رزرو قطعی شد" in x for x in t))

    def test_awaiting_reservation_cannot_be_confirmed_by_hand(self):
        self.book()
        rid = self.row()["id"]
        self.assertEqual(self.o.jpost(f"/api/v1/reservations/{rid}/confirm", {}).status_code, 422)
        self.assertEqual(self.row()["status"], "pending")
        c = self.e.client()
        c.staff_login("cash")
        self.assertNotIn(
            self.row()["public_id"], c.get("/admin/reservations?view=pending").get_data(as_text=True)
        )
        self.assertIn("منتظر پرداخت", c.get("/admin/reservations?view=unpaid").get_data(as_text=True))
        self.assertNotIn('/confirm"', c.get("/admin/reservations?view=unpaid").get_data(as_text=True))

class TestFailuresAndExpiry(Base):
    def test_cancelled_payment_keeps_the_hold_then_can_be_retried_or_expires(self):
        d = self.book().get_json()["data"]
        cb = self.pay_at_gateway("NOK")
        self.assertIn("result=failed", cb.headers["Location"])
        self.assertEqual(
            (self.row()["status"], self.row()["awaiting_payment"], self.row()["paid_amount"]),
            ("pending", 1, 0)
        )
        retry = self.site.jpost(
            f"/api/v1/public/reservations/{d['public_id']}/pay",
            {"phone": "09121234567", "return_url": BACK},
            csrf=False
        )
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(retry.get_json()["data"]["payment"]["amount"], 200000)
        self.assertEqual(
            self.site.jpost(
                f"/api/v1/public/reservations/{d['public_id']}/pay", {"phone": "09120000000"}, csrf=False
            ).status_code,
            404,
            "needs the right phone"
        )
        self.e.clock.advance(16 * 60)
        resv.sweep(self.e.conn, self.e.cfg)
        self.assertEqual(
            (self.row()["status"], self.row()["decision_note"]), ("cancelled", "expired_payment")
        )
        self.assertEqual(self.texts(), [], "an unpaid hold expiring is silent")
        self.assertEqual(self.book(phone="09125550000").status_code, 201, "the slot is free again")

    def test_late_payment_after_expiry_reinstates_if_the_slot_is_still_free(self):
        self.book()
        a = self.e.gw.last_authority()
        self.e.clock.advance(16 * 60)
        resv.sweep(self.e.conn, self.e.cfg)
        self.assertEqual(self.row()["status"], "cancelled")
        self.e.gw.pay(a)
        self.site.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK"})
        r = self.row()
        self.assertEqual((r["status"], r["paid_amount"]), ("confirmed", 200000))
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM reservation_refunds").fetchone()["n"], 0)

    def test_late_payment_after_someone_else_took_the_slot_becomes_a_refund(self):
        self.book()
        a = self.e.gw.last_authority()
        self.e.clock.advance(16 * 60)
        resv.sweep(self.e.conn, self.e.cfg)
        # the slot is taken by another customer (pay-at-café mode)
        self.settings(prepay_mode=0)
        self.assertEqual(self.book(phone="09125550000").status_code, 201)
        self.e.gw.pay(a)
        self.site.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK"})
        r = self.row(0)
        self.assertEqual((r["status"], r["paid_amount"], r["refunded_amount"]), ("cancelled", 0, 200000))
        rf = self.e.conn.execute("SELECT * FROM reservation_refunds").fetchone()
        self.assertEqual((rf["amount"], rf["status"]), (200000, "due"))
        self.assertEqual(
            (self.net("2100"), self.net("2110")), (0, 200000), "the money is accounted for as owed back"
        )

    def test_gateway_outage_at_booking_creates_no_dangling_hold(self):
        self.e.gw.request_http_failures = 1
        r = self.book()
        self.assertEqual(r.status_code, 422)
        self.assertIn("درگاه", r.get_json()["error"]["message"])
        self.assertEqual((self.row()["status"], self.row()["decision_note"]), ("cancelled", "gateway_error"))
        self.assertEqual(self.texts(), [])
        self.assertEqual(self.book().status_code, 201)

    def test_missed_callback_is_recovered_by_the_worker(self):
        self.book()
        self.e.gw.pay(self.e.gw.last_authority())
        self.e.clock.advance(400)
        self.e.worker.tick(force=True)
        r = self.row()
        self.assertEqual((r["status"], r["paid_amount"]), ("confirmed", 200000))

    def test_foreign_return_url_is_ignored(self):
        self.book(ret="https://evil.example/steal")
        self.assertIsNone(self.e.conn.execute("SELECT return_url FROM payments").fetchone()["return_url"])
        cb = self.pay_at_gateway()
        self.assertEqual(cb.status_code, 200)
        self.assertIn("پیش‌پرداخت", cb.get_data(as_text=True))

class TestPartialAndOptional(Base):
    def test_optional_mode_deposit_percent_and_pay_remaining(self):
        self.settings(prepay_mode=1, deposit_percent=50)
        d = self.book().get_json()["data"]
        self.assertEqual(
            (d["status"], d["awaiting_payment"], d["payment"]["required"], d["payment"]["amount"]),
            ("pending", False, False, 100000)
        )
        self.assertTrue(
            any("رزرو جدید" in t for t in self.texts()), "optional payment: staff hear immediately"
        )
        link = self.site.jpost(
            f"/api/v1/public/reservations/{d['public_id']}/pay",
            {"phone": "09121234567", "return_url": BACK},
            csrf=False
        ).get_json()["data"]["payment"]
        self.assertEqual(link["amount"], 100000)
        self.pay_at_gateway()
        self.assertEqual((self.row()["paid_amount"], self.row()["status"]), (100000, "pending"))
        st = self.site.get(
            f"/api/v1/public/reservations/{d['public_id']}?phone=09121234567"
        ).get_json()["data"]
        self.assertEqual((st["can_pay"], st["unpaid_amount"]), (False, 100000))
    def test_mode_off_or_tiny_amount_means_pay_at_the_café(self):
        self.settings(prepay_mode=0)
        self.assertFalse(self.book().get_json()["data"]["awaiting_payment"])
        self.settings(prepay_mode=2)
        self.e.conn.execute("UPDATE resources SET price_per_hour=300 WHERE code='r1'")
        d = self.book(hour=12, hours=1).get_json()["data"]
        self.assertEqual((d["awaiting_payment"], d["payment"]), (False, None), "below the gateway minimum")
    def test_without_a_gateway_nothing_is_ever_required(self):
        e2 = WebEnv(gateway=False)
        try:
            e2.conn.execute(
                "INSERT INTO resources(code,name,capacity,price_per_hour,whole_only,created_at,updated_at) VALUES('r1','a',2,100000,1,'t','t')"
            )
            w = e2.client()
            d = w.jpost(
                "/api/v1/public/reservations",
                {"name": "ع", "phone": "09121234567", "resource": "r1", "start": self.at(18), "hours": 2},
                csrf=False
            ).get_json()["data"]
            self.assertEqual((d["awaiting_payment"], d["payment"]), (False, None))
        finally:
            e2.close()

class TestVisitAndMoney(Base):
    def paid_confirmed(self, **kw):
        self.book(**kw)
        self.pay_at_gateway()
        return self.row()
    def test_checkin_applies_the_deposit_to_the_visit(self):
        self.settings(checkin_early_minutes=100000)      # the visit is simulated right after booking
        r = self.paid_confirmed()
        self.o.jpost(f"/api/v1/reservations/{r['id']}/check-in", {})
        r = self.row()
        ch = self.e.conn.execute("SELECT * FROM charges").fetchone()
        self.assertEqual(
            (
                r["applied_amount"],
                ch["amount"],
                ch["paid_amount"],
                ch["status"],
                tab.balance(self.e.conn, r["account_id"])
            ),
            (200000, 200000, 200000, "paid", 0)
        )
        self.assertEqual(
            (self.net("2100"), self.net("1300", "debit"), self.net("4020")),
            (0, 0, 200000),
            "deposit consumed, no receivable, revenue recognised at the visit"
        )
    def test_partial_deposit_leaves_only_the_rest_on_the_tab(self):
        self.settings(checkin_early_minutes=100000)      # the visit is simulated right after booking
        self.settings(deposit_percent=50)
        r = self.paid_confirmed()
        self.assertEqual(r["paid_amount"], 100000)
        self.o.jpost(f"/api/v1/reservations/{r['id']}/check-in", {})
        self.assertEqual(tab.balance(self.e.conn, r["account_id"]), 100000)
        st = self.e.conn.execute("SELECT * FROM staff WHERE username='cash'").fetchone()
        tab.collect(
            self.e.conn, self.e.cfg, account_id=r["account_id"], amount=100000, method="cash", staff=st
        )
        self.assertEqual(
            (self.net("1300", "debit"), self.net("2100"), self.bal("4020")["credit"]), (0, 0, 200000)
        )
    def test_free_cancel_refunds_everything_and_the_manager_records_it(self):
        d = self.book().get_json()["data"]
        self.pay_at_gateway()
        self.assertEqual(
            self.site.jpost(
                f"/api/v1/public/reservations/{d['public_id']}/cancel", {"phone": "09121234567"}, csrf=False
            ).status_code,
            200
        )
        r = self.row()
        rf = self.e.conn.execute("SELECT * FROM reservation_refunds").fetchone()
        self.assertEqual(
            (r["status"], r["refunded_amount"], rf["amount"], rf["status"]),
            ("cancelled", 200000, 200000, "due")
        )
        self.assertEqual((self.net("2100"), self.net("2110")), (0, 200000))
        self.assertTrue(any("برگشت وجه لازم" in t for t in self.texts()))
        c = self.e.client()
        c.staff_login("cash")
        self.assertEqual(c.jpost(f"/api/v1/reservation-refunds/{rf['id']}/done", {}).status_code, 403)
        m = self.e.client()
        m.staff_login("mgr")
        self.assertIn("برگشت وجه‌های منتظر", m.get("/admin/reservations").get_data(as_text=True))
        self.assertEqual(
            m.post(f"/admin/reservation-refunds/{rf['id']}/done", {}, page="/admin/reservations").status_code,
            302
        )
        self.assertEqual(
            (self.net("2110"), self.net("1200", "debit")),
            (0, 0),
            "paid out: liability cleared, gateway clearing back to zero"
        )
        self.assertEqual(m.jpost(f"/api/v1/reservation-refunds/{rf['id']}/done", {}).status_code, 409)
    def test_late_cancel_keeps_the_fee_and_refunds_the_rest(self):
        self.settings(cancel_late_fee_percent=25)
        d = self.book().get_json()["data"]
        self.pay_at_gateway()
        self.e.clock.t = util.parse(self.row()["starts_at"]) - timedelta(minutes=30)
        self.e.conn.execute(
            "UPDATE reservations SET created_at=? WHERE id=?",
            (util.iso(util.now() - timedelta(days=8)), self.row()["id"])
        )
        self.site.jpost(
            f"/api/v1/public/reservations/{d['public_id']}/cancel", {"phone": "09121234567"}, csrf=False
        )
        r = self.row()
        self.assertEqual((r["fee_amount"], r["refunded_amount"]), (50000, 150000))
        self.assertEqual((self.net("4020"), self.net("2110"), self.net("2100")), (50000, 150000, 0))
        self.assertEqual(tab.balance(self.e.conn, r["account_id"]), 0)
    def test_fee_bigger_than_the_deposit_spills_onto_the_tab(self):
        self.settings(deposit_percent=25, noshow_fee_percent=100, noshow_grace_minutes=10)
        self.book()
        self.pay_at_gateway()
        self.assertEqual(self.row()["paid_amount"], 50000)
        self.e.clock.t = util.parse(self.row()["starts_at"]) + timedelta(minutes=1)      # the guest did not come
        self.o.staff_login("own")          # hours have passed: the earlier staff session has expired
        self.o.jpost(f"/api/v1/reservations/{self.row()['id']}/no-show", {})
        r = self.row()
        self.assertEqual(
            (r["status"], r["fee_amount"], r["refunded_amount"], tab.balance(self.e.conn, r["account_id"])),
            ("no_show", 50000, 0, 150000)
        )
    def test_staff_reject_of_a_paid_booking_refunds(self):
        self.book(res="event")
        self.pay_at_gateway()
        rid = self.row()["id"]
        self.assertEqual(self.o.jpost(f"/api/v1/reservations/{rid}/cancel", {}).status_code, 200)
        self.assertEqual((self.row()["refunded_amount"], self.net("2110")), (1000000, 1000000))

    def test_books_stay_consistent_end_to_end(self):
        self.settings(checkin_early_minutes=100000)      # the visit is simulated right after booking
        self.book()
        self.pay_at_gateway()
        self.book(res="event", hour=19, phone="09125550000")
        self.pay_at_gateway()
        self.o.jpost(f"/api/v1/reservations/{self.row(0)['id']}/check-in", {})
        self.o.jpost(f"/api/v1/reservations/{self.row(1)['id']}/cancel", {})
        key = self.o.jpost(
            "/api/v1/api-keys", {"name": "acc", "scopes": ["accounting:read"]}
        ).get_json()["data"]["api_key"]
        r = self.e.client().get(
            "/api/v1/accounting/reconcile?system=x", headers={"Authorization": f"Bearer {key}"}
        ).get_json()["data"]
        self.assertEqual(
            (
                r["balanced"],
                r["deposits_match_ledger"],
                r["refunds_due_match_ledger"],
                r["receivables_match_ledger"]
            ),
            (True, True, True, True)
        )
        from wifiyar.services import reports
        l = reports.liability(self.e.conn, self.e.cfg)
        self.assertEqual((l["deposits_held"], l["refunds_due"]), (0, 1000000))

if __name__ == "__main__":
    unittest.main()
