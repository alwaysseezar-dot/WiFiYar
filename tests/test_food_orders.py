"""Online café orders for a food court: public page -> full payment -> numbered queue -> label -> pickup; refunds in person; ledger and shift effects."""
import re, unittest
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo
from tests.support.web import WebEnv
from tests.support.fake_telegram import FakeTelegram
from wifiyar import util, settings
from wifiyar.services import food, ledger, shifts

class Base(unittest.TestCase):
    def setUp(self):
        self.tg = FakeTelegram()
        self.e = WebEnv(
            gateway=True, TELEGRAM_TOKEN="TKN", TELEGRAM_CHAT_IDS="-1001", TELEGRAM_API_BASE=self.tg.url
        )
        self.e.add_staff("own", "owner")
        self.e.add_staff("mgr", "manager")
        self.e.add_staff("cash", "cashier")
        self.e.add_staff("sup", "support")
        shifts.open_shift(
            self.e.conn,
            self.e.cfg,
            self.e.conn.execute("SELECT * FROM staff WHERE username='cash'").fetchone(),
            0
        )
        self.e.worker.gateway = self.e.gateway
        c = self.e.conn
        now = util.iso()
        self.latte = c.execute(
            "INSERT INTO menu_items(name,category,price,created_at,updated_at) VALUES('لاته','نوشیدنی',90000,?,?)",
            (now, now)
        ).lastrowid
        self.cake = c.execute(
            "INSERT INTO menu_items(name,category,price,created_at,updated_at) VALUES('کیک','دسر',60000,?,?)",
            (now, now)
        ).lastrowid
        self.cust = self.e.client()
    def tearDown(self):
        self.e.close()
        self.tg.close()
    def order(self, client=None, name="علی", qty=None, **kw):
        c = client or self.cust
        tok = c.csrf("/order")
        d = {"csrf_token": tok, "name": name, "idem": util.public_id("i_")}
        d.update({f"qty_{k}": v for k, v in (qty or {self.latte: 2, self.cake: 1}).items()})
        d.update(kw)
        return c.c.post("/order", data=d)
    def pay(self, ok=True):
        a = self.e.gw.last_authority()
        if ok:
            self.e.gw.pay(a)
        return self.cust.get(
            "/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK" if ok else "NOK"}
        )
    def staffc(self, user):
        c = self.e.client()
        c.staff_login(user)
        return c
    def fo(self, i=0):
        return self.e.conn.execute("SELECT * FROM food_orders ORDER BY id").fetchall()[i]
    def net(self, code, side="debit"):
        b = {r["account"]: r for r in ledger.trial_balance(self.e.conn)}.get(code, {"debit": 0, "credit": 0})
        return b["debit"] - b["credit"] if side == "debit" else b["credit"] - b["debit"]

class TestPublicFlow(Base):
    def test_page_lists_menu_without_login_and_allows_gateway_redirect(self):
        r = self.cust.get("/order")
        h = r.get_data(as_text=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn("لاته", h)
        self.assertIn("پرداخت و ثبت سفارش", h)
        self.assertIn(
            "https://pay.example",
            r.headers["Content-Security-Policy"],
            "form-action must allow the redirect to the bank"
        )
    def test_order_pays_gets_number_and_enters_queue_only_after_payment(self):
        r = self.order()
        self.assertEqual(r.status_code, 303)
        self.assertTrue(r.headers["Location"].startswith("https://pay.example/pg/StartPay/A"))
        fo = self.fo()
        self.assertEqual((fo["status"], fo["amount"], fo["number"]), ("awaiting_payment", 240000, None))
        self.assertEqual(self.e.gw.txs[self.e.gw.last_authority()]["amount"], 2400000, "Toman -> Rial")
        self.assertEqual(len(food.queue(self.e.conn)), 0, "unpaid orders are NOT in the queue")
        cb = self.pay()
        self.assertEqual(cb.status_code, 303)
        self.assertIn(f"/order/{fo['public_id']}", cb.headers["Location"])
        fo = self.fo()
        self.assertEqual((fo["status"], fo["number"]), ("paid", 1))
        self.assertEqual(len(food.queue(self.e.conn)), 1)
        self.assertEqual((self.net("1200"), self.net("4010", "credit")), (240000, 240000))
        page = self.cust.get(cb.headers["Location"]).get_data(as_text=True)
        self.assertIn("علی", page)
        self.assertIn("ثبت شد", page)
        self.e.worker.fast_tick()
        self.assertTrue(any("سفارش جدید شمارهٔ 1" in m["text"] for m in self.tg.sent()))
    def test_replayed_callback_and_double_submit_do_not_duplicate(self):
        self.order()
        a = self.e.gw.last_authority()
        self.pay()
        self.cust.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK"})
        self.assertEqual((self.fo()["number"], self.net("4010", "credit")), (1, 240000))
        tok = self.cust.csrf("/order")
        d = {"csrf_token": tok, "name": "سارا", "idem": "same-key", f"qty_{self.latte}": 1}
        self.cust.c.post("/order", data=d)
        self.cust.c.post("/order", data=d)
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) c FROM food_orders WHERE idem_key='same-key'"
            ).fetchone()["c"],
            1
        )
    def test_numbers_restart_each_day_and_are_unique(self):
        for n in ("الف", "ب"):
            self.order(name=n)
            self.pay()
        self.assertEqual([self.fo(0)["number"], self.fo(1)["number"]], [1, 2])
        self.e.clock.advance(86400)
        self.order(name="پ")
        self.pay()
        self.assertEqual(self.fo(2)["number"], 1)
    def test_failed_payment_never_enters_queue(self):
        self.order()
        self.pay(ok=False)
        self.assertEqual(self.fo()["status"], "awaiting_payment")
        self.assertEqual(len(food.queue(self.e.conn)), 0)
        self.assertEqual(self.net("1200"), 0)
    def test_prices_come_from_the_server_and_validation(self):
        self.assertEqual(self.order(**{f"qty_{self.latte}": 1}, qty={self.latte: 1}).status_code, 303)
        self.assertEqual(self.fo()["amount"], 90000)
        self.assertIn("حداکثر", self.order(qty={self.latte: 11}).get_data(as_text=True))
        self.assertIn("نام را وارد کنید", self.order(name="  ").get_data(as_text=True))
        self.assertIn("هیچ قلمی", self.order(qty={self.latte: 0}).get_data(as_text=True))
        self.e.conn.execute("UPDATE menu_items SET sold_out=1 WHERE id=?", (self.cake,))
        self.assertIn("تمام شده", self.order().get_data(as_text=True))
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) c FROM food_orders").fetchone()["c"],
            1,
            "rejected orders create nothing"
        )
    def test_online_order_window_follows_cafe_hours_with_30_minute_offsets(self):
        settings.set_many(self.e.conn, {"open_time": "10:00", "close_time": "22:30"}, "test")
        policy = settings.get_all(self.e.conn)
        self.assertEqual((policy["food_open_time"], policy["food_close_time"]), ("09:30", "22:00"))

        with self.assertRaises(settings.SettingsError):
            settings.set_many(self.e.conn, {"food_open_time": "09:00"}, "test")
        with self.assertRaises(settings.SettingsError):
            settings.set_many(self.e.conn, {"food_close_time": "21:30"}, "test")

        tz = ZoneInfo(self.e.cfg.TIMEZONE)
        today = util.now().astimezone(tz).date()

        def available_at(hour, minute):
            local = datetime.combine(today, time(hour, minute), tzinfo=tz)
            self.e.clock.t = local.astimezone(timezone.utc)
            return food.availability(self.e.conn, self.e.cfg, self.e.gateway)[0]

        self.assertFalse(available_at(9, 29), "online orders must not open before the offset")
        self.assertTrue(available_at(9, 30), "online orders open 30 minutes before the café")
        self.assertTrue(available_at(21, 59), "online orders remain open until the configured offset")
        self.assertFalse(available_at(22, 0), "online orders close 30 minutes before the café")

        # A café configured for 24-hour operation remains continuously available.
        settings.set_many(self.e.conn, {"open_time": "00:00", "close_time": "24:00"}, "test")
        all_day = settings.get_all(self.e.conn)
        self.assertEqual((all_day["food_open_time"], all_day["food_close_time"]), ("00:00", "24:00"))
        self.assertTrue(available_at(3, 0))

    def test_availability_switches(self):
        o = self.staffc("own")
        self.assertEqual(
            o.jpost("/api/v1/settings", {"food_orders_enabled": False}, method="put").status_code, 200
        )
        r = self.order()
        self.assertEqual(r.status_code, 409)
        self.assertIn("فعال نیست", r.get_data(as_text=True))
        o.jpost("/api/v1/settings", {"food_orders_enabled": True, "food_max_open": 1}, method="put")
        self.order()
        self.pay()
        self.assertEqual(self.order(name="دوم").status_code, 409, "queue is full")
    def test_a_flood_of_unpaid_orders_pauses_the_page_but_not_the_counter(self):
        now = util.iso()
        rows = [(f"fo_flood{i}", "x", "[]", 10000, now) for i in range(food.MAX_UNPAID_RECENT)]
        self.e.conn.executemany(
            "INSERT INTO food_orders(public_id,name,items,amount,status,created_at) VALUES(?,?,?,?,'awaiting_payment',?)",
            rows
        )
        r = self.order()
        self.assertEqual(r.status_code, 409)
        self.assertIn("موقتاً شلوغ", r.get_data(as_text=True))
        self.e.conn.execute("UPDATE food_orders SET created_at='2020-01-01T00:00:00Z'")
        self.assertEqual(self.order().status_code, 303, "old unpaid rows do not count")
    def test_state_endpoint_and_unknown_order(self):
        self.order()
        self.pay()
        s = self.cust.get(f"/order/{self.fo()['public_id']}/state").get_json()
        self.assertEqual((s["status"], s["number"], s["final"]), ("paid", 1, False))
        self.assertEqual(self.cust.get("/order/nope/state").status_code, 404)
    def test_no_gateway_means_no_online_orders(self):
        e = WebEnv(gateway=False)
        c = e.client()
        try:
            r = c.c.post("/order", data={"csrf_token": c.csrf("/order"), "name": "x", f"qty_1": 1})
            self.assertEqual(r.status_code, 409)
        finally:
            e.close()

class TestQueueAndRefunds(Base):
    def paid(self, name="علی"):
        self.order(name=name)
        self.pay()
        return self.e.conn.execute("SELECT * FROM food_orders ORDER BY id DESC").fetchone()
    def test_cashier_runs_the_queue_label_and_sold_out(self):
        fo = self.paid()
        c = self.staffc("cash")
        h = c.get("/admin/queue").get_data(as_text=True)
        self.assertIn("علی", h)
        for to in ("preparing", "ready", "delivered"):
            self.assertEqual(
                c.post(f"/admin/queue/{fo['id']}/status", {"to": to}, page="/admin/queue").status_code, 302
            )
        self.assertEqual(self.fo()["status"], "delivered")
        self.assertEqual(len(food.queue(self.e.conn)), 0)
        fo2 = self.paid("سارا")
        lab = c.get(f"/admin/queue/{fo2['id']}/label").get_data(as_text=True)
        self.assertIn("سارا", lab)
        self.assertIn("لاته", lab)
        c.post(f"/admin/queue/soldout/{self.cake}", {"sold_out": "1"}, page="/admin/queue")
        self.assertEqual(
            self.e.conn.execute(
                "SELECT sold_out FROM menu_items WHERE id=?", (self.cake,)
            ).fetchone()["sold_out"],
            1
        )
        self.assertEqual(c.get("/admin/queue/fragment").status_code, 200)
    def test_only_the_label_may_be_framed_and_only_by_our_own_pages(self):
        fo = self.paid()
        c = self.staffc("cash")
        lab = c.get(f"/admin/queue/{fo['id']}/label")
        self.assertIn("frame-ancestors 'self'", lab.headers["Content-Security-Policy"])
        self.assertEqual(lab.headers["X-Frame-Options"], "SAMEORIGIN")
        for path in ("/admin/queue", "/order", "/portal/"):
            r = c.get(path)
            self.assertIn("frame-ancestors 'none'", r.headers["Content-Security-Policy"], path)
            self.assertEqual(r.headers["X-Frame-Options"], "DENY", path)
    def test_illegal_transition_is_refused(self):
        fo = self.paid()
        c = self.staffc("cash")
        c.post(f"/admin/queue/{fo['id']}/status", {"to": "delivered"}, page="/admin/queue")
        c.post(f"/admin/queue/{fo['id']}/status", {"to": "preparing"}, page="/admin/queue")
        self.assertEqual(self.fo()["status"], "delivered")
    def test_permissions(self):
        fo = self.paid()
        self.assertEqual(self.e.client().get("/admin/queue").status_code, 302, "anonymous -> login")
        sup = self.staffc("sup")
        self.assertEqual(sup.get("/admin/queue").status_code, 403)
        c = self.staffc("cash")
        self.assertEqual(
            c.post(f"/admin/queue/{fo['id']}/cancel", {"reason": "x"}, page="/admin/queue").status_code,
            403,
            "only a manager cancels"
        )
        self.assertEqual(self.fo()["status"], "paid")
        self.assertEqual(self.cust.get("/admin/queue").status_code, 302)
    def test_manager_cancel_then_in_person_cash_refund_hits_ledger_and_cash_shift(self):
        fo = self.paid()
        cash = self.staffc("cash")
        m = self.staffc("mgr")
        m.post(f"/admin/queue/{fo['id']}/cancel", {"reason": "تمام شد"}, page="/admin/queue")
        self.assertEqual(self.fo()["status"], "cancelled")
        self.assertEqual((self.net("4010", "credit"), self.net("2110", "credit")), (0, 240000))
        self.assertEqual(len(food.queue(self.e.conn)), 0)
        self.assertEqual(
            m.post(f"/admin/queue/{fo['id']}/cancel", {"reason": "دوباره"}, page="/admin/queue").status_code,
            302
        )
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) c FROM food_refunds").fetchone()["c"], 1)
        rid = self.e.conn.execute("SELECT id FROM food_refunds").fetchone()["id"]
        self.assertEqual(
            cash.post(
                f"/admin/queue/refunds/{rid}/done", {"method": "cash"}, page="/admin/queue"
            ).status_code,
            403
        )
        m.post(f"/admin/queue/refunds/{rid}/done", {"method": "cash"}, page="/admin/queue")
        self.assertEqual(
            (self.net("2110", "credit"), self.net("1100", "debit")), (0, -240000), "cash left the drawer"
        )
        cur = shifts.current(
            self.e.conn, self.e.conn.execute("SELECT id FROM staff WHERE username='mgr'").fetchone()["id"]
        )
        self.assertEqual((cur["refunds"]["cash"], cur["expected_cash"]), (240000, -240000))
        m.post(f"/admin/queue/refunds/{rid}/done", {"method": "cash"}, page="/admin/queue")
        self.assertEqual(self.net("1100", "debit"), -240000, "no double payout")
        self.assertEqual(
            sum(l["debit"] - l["credit"] for l in ledger.trial_balance(self.e.conn)),
            0,
            "journal stays balanced"
        )
    def test_closing_the_shift_consumes_the_refund_once(self):
        fo = self.paid()
        m = self.staffc("mgr")
        m.post(f"/admin/queue/{fo['id']}/cancel", {"reason": "x"}, page="/admin/queue")
        rid = self.e.conn.execute("SELECT id FROM food_refunds").fetchone()["id"]
        m.post(f"/admin/queue/refunds/{rid}/done", {"method": "transfer"}, page="/admin/queue")
        st = self.e.conn.execute("SELECT * FROM staff WHERE username='mgr'").fetchone()
        sh = shifts.close(self.e.conn, self.e.cfg, st, 0)
        self.assertEqual((sh["refunds_total"], sh["expected_transfer"]), (240000, -240000))
        self.assertEqual(shifts.current(self.e.conn, st["id"])["refunds_total"], 0)
    def test_late_payment_after_expiry_still_creates_the_order(self):
        self.order()
        fo = self.fo()
        self.e.conn.execute("UPDATE food_orders SET status='expired' WHERE id=?", (fo["id"],))
        self.pay()
        self.assertEqual((self.fo()["status"], self.fo()["number"]), ("paid", 1))

class TestCounterOrders(Base):
    def post_counter(self, who="cash", **kw):
        c = self.staffc(who)
        d = {"name": "رضا", "method": "cash", "idem": util.public_id("c_"), f"qty_{self.latte}": 2}
        d.update(kw)
        return c, c.post("/admin/queue/counter", d, page="/admin/queue")
    def test_counter_order_is_numbered_queued_paid_and_posted_at_once(self):
        c, r = self.post_counter()
        self.assertEqual(r.status_code, 302)
        fo = self.fo()
        self.assertEqual(
            (fo["status"], fo["number"], fo["channel"], fo["paid_with"], fo["amount"], fo["sold_by"]),
            (
                "paid",
                1,
                "counter",
                "cash",
                180000,
                self.e.conn.execute("SELECT id FROM staff WHERE username='cash'").fetchone()["id"]
            )
        )
        self.assertEqual(
            (self.net("1100"), self.net("4010", "credit"), self.net("1200")), (180000, 180000, 0)
        )
        self.assertEqual(len(food.queue(self.e.conn)), 1)
        page = c.get("/admin/queue").get_data(as_text=True)
        self.assertIn("رضا", page)
        self.assertIn("پیشخان", page)
        self.assertIn("سفارش جدید در پیشخان", page)
        self.assertIn("رضا", c.get(f"/admin/queue/{fo['id']}/label").get_data(as_text=True))
        self.assertEqual(self.tg.sent(), [], "nobody needs a message for an order they typed themselves")
    def test_shares_the_daily_numbering_with_online_orders(self):
        self.order(name="آنلاین")
        self.pay()
        self.post_counter()
        self.post_counter(name="")
        self.assertEqual([self.fo(i)["number"] for i in range(3)], [1, 2, 3])
        self.assertEqual(self.fo(2)["name"], "مشتری", "a blank name becomes a neutral one")
    def test_card_reader_and_transfer_use_their_accounts_and_double_tap_is_one_sale(self):
        self.post_counter(method="pos")
        self.post_counter(method="transfer", **{f"qty_{self.latte}": 1})
        self.assertEqual((self.net("1110"), self.net("1120"), self.net("1100")), (180000, 90000, 0))
        c = self.staffc("cash")
        d = {"name": "x", "method": "cash", "idem": "same", f"qty_{self.latte}": 1}
        c.post("/admin/queue/counter", d, page="/admin/queue")
        c.post("/admin/queue/counter", d, page="/admin/queue")
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) c FROM food_orders WHERE idem_key='same'").fetchone()["c"], 1
        )
        self.assertEqual(self.net("1100"), 90000)
    def test_refusals(self):
        n = lambda: self.e.conn.execute("SELECT COUNT(*) c FROM food_orders").fetchone()["c"]
        self.post_counter(method="bitcoin")
        self.post_counter(**{f"qty_{self.latte}": 0})
        self.assertEqual(n(), 0)
        self.e.conn.execute("UPDATE menu_items SET sold_out=1 WHERE id=?", (self.latte,))
        self.post_counter()
        self.assertEqual(n(), 0, "a sold-out item cannot be sold")
        self.e.conn.execute("UPDATE menu_items SET sold_out=0")
        self.assertEqual(
            self.staffc("sup").post(
                "/admin/queue/counter", {"method": "cash", f"qty_{self.latte}": 1}, page="/admin/queue"
            ).status_code,
            403
        )
        self.assertEqual(
            self.e.client().c.post("/admin/queue/counter", data={}).status_code in (302, 401, 403), True
        )
        self.assertEqual(n(), 0)
    def test_counter_orders_ignore_the_online_switches(self):
        self.staffc("own").jpost(
            "/api/v1/settings", {"food_orders_enabled": False, "food_max_open": 1}, method="put"
        )
        self.post_counter()
        self.post_counter()
        self.assertEqual(len(food.queue(self.e.conn)), 2)
    def test_counter_sales_belong_to_the_open_shift_of_the_drawer_whoever_took_them(self):
        self.post_counter()
        self.post_counter(method="pos")
        cs = self.e.conn.execute("SELECT id FROM staff WHERE username='cash'").fetchone()["id"]
        ms = self.e.conn.execute("SELECT id FROM staff WHERE username='mgr'").fetchone()["id"]
        cur = shifts.current(self.e.conn, cs)
        self.assertEqual((cur["expected_cash"], cur["sales"]["pos"], cur["orders"]), (180000, 180000, 2))
        self.assertEqual(
            shifts.current(self.e.conn, ms)["orders"], 2, "the manager sees the same drawer shift"
        )
        st = self.e.conn.execute("SELECT * FROM staff WHERE username='cash'").fetchone()
        sh = shifts.close(self.e.conn, self.e.cfg, st, 180000)
        self.assertEqual((sh["expected_cash"], sh["difference"]), (180000, 0))
        self.assertEqual(shifts.current(self.e.conn, cs)["orders"], 0, "consumed once")
    def test_manager_cancels_a_counter_sale_and_pays_cash_back_from_the_same_drawer_shift(self):
        self.post_counter()
        fo = self.fo()
        m = self.staffc("mgr")
        m.post(f"/admin/queue/{fo['id']}/cancel", {"reason": "اشتباه"}, page="/admin/queue")
        rid = self.e.conn.execute("SELECT id FROM food_refunds").fetchone()["id"]
        page = m.get("/admin/queue").get_data(as_text=True)
        self.assertNotIn("به اعتبار حساب", page, "a walk-in has no account to credit")
        m.post(f"/admin/queue/refunds/{rid}/done", {"method": "wallet"}, page="/admin/queue")
        self.assertEqual(self.e.conn.execute("SELECT status FROM food_refunds").fetchone()["status"], "due")
        m.post(f"/admin/queue/refunds/{rid}/done", {"method": "cash"}, page="/admin/queue")
        self.assertEqual(self.net("1100"), 0, "sale in, refund out")
        ms = self.e.conn.execute("SELECT id FROM staff WHERE username='mgr'").fetchone()["id"]
        self.assertEqual(
            shifts.current(self.e.conn, ms)["expected_cash"],
            0,
            "180,000 sold and 180,000 paid back from the same drawer"
        )

class TestPortalHome(Base):
    def test_home_offers_ordering_first(self):
        h = self.cust.get("/portal/").get_data(as_text=True)
        self.assertIn('href="/order"', h)
        self.assertLess(h.index("/order"), h.index("token-login"))

if __name__ == "__main__":
    unittest.main()
