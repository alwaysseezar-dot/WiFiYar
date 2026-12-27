"""Customer credit (wallet): counter + online top-ups, paying a tab / a café order from it, reservation refunds given back as credit - always balanced against ledger account 2120."""
import os, shutil, tempfile, unittest
from tests.support.web import WebEnv
from tests.test_reservation_payment import Base as ResvBase
from wifiyar import db, util
from wifiyar.services import ledger, shifts, tab, wallet

PHONE = "09121112233"

class Base(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=True)
        self.e.worker.gateway = self.e.gateway
        for u, r in (("own", "owner"), ("mgr", "manager"), ("cash", "cashier")):
            self.e.add_staff(u, r)
        shifts.open_shift(
            self.e.conn,
            self.e.cfg,
            self.e.conn.execute("SELECT * FROM staff WHERE username='cash'").fetchone(),
            0
        )
        self.w = self.e.client()
        self.w.portal_entry()
        self.w.post(
            "/portal/register",
            {
                "username": "wallet-test-customer", "name": "سارا",
                "phone": PHONE, "password": "customer-pass-1"
            }
        )
        self.aid = self.e.conn.execute("SELECT id FROM accounts WHERE phone=?", (PHONE,)).fetchone()["id"]
        now = util.iso()
        self.latte = self.e.conn.execute(
            "INSERT INTO menu_items(name,category,price,created_at,updated_at) VALUES('لاته','نوشیدنی',90000,?,?)",
            (now, now)
        ).lastrowid
    def tearDown(self):
        self.e.close()
    def staffc(self, u):
        c = self.e.client()
        c.staff_login(u)
        return c
    def bal(self):
        return wallet.balance(self.e.conn, self.aid)
    def net(self, code, side="debit"):
        b = {r["account"]: r for r in ledger.trial_balance(self.e.conn)}.get(code, {"debit": 0, "credit": 0})
        return b["debit"] - b["credit"] if side == "debit" else b["credit"] - b["debit"]
    def sid(self, u):
        return self.e.conn.execute("SELECT id FROM staff WHERE username=?", (u,)).fetchone()["id"]
    def topup(self, amount=200000, method="cash", who="cash"):
        return self.staffc(who).post(
            f"/admin/tab/{self.aid}/wallet-topup",
            {"amount": amount, "method": method},
            page=f"/admin/tab/{self.aid}"
        )
    def charge(self, amount=90000):
        return tab.create_charge(
            self.e.conn, self.e.cfg, account_id=self.aid, amount=amount, description="لاته", staff=None
        )[0]
    def ok(self):
        self.assertTrue(wallet.ledger_matches(self.e.conn), "sum of wallet entries == ledger 2120")
        self.assertEqual(
            sum(r["debit"] - r["credit"] for r in ledger.trial_balance(self.e.conn)), 0, "journal balanced"
        )

class TestCounterTopup(Base):
    def test_cashier_takes_cash_and_the_drawer_and_ledger_agree(self):
        self.assertEqual(self.topup().status_code, 302)
        self.assertEqual(self.bal(), 200000)
        self.assertEqual((self.net("1100"), self.net("2120", "credit")), (200000, 200000))
        cur = shifts.current(self.e.conn, self.sid("cash"))
        self.assertEqual(cur["expected_cash"], 200000)
        sh = shifts.close(
            self.e.conn,
            self.e.cfg,
            self.e.conn.execute("SELECT * FROM staff WHERE username='cash'").fetchone(),
            200000
        )
        self.assertEqual((sh["expected_cash"], sh["difference"]), (200000, 0))
        self.assertEqual(shifts.current(self.e.conn, self.sid("cash"))["orders"], 0, "consumed once")
        self.ok()
    def test_card_reader_and_transfer_use_their_accounts(self):
        self.topup(100000, "pos")
        self.topup(50000, "transfer")
        self.assertEqual(
            (self.net("1110"), self.net("1120"), self.net("1100"), self.bal()), (100000, 50000, 0, 150000)
        )
        self.ok()
    def test_limits_and_switch(self):
        self.topup(5000)
        self.assertEqual(self.bal(), 0, "below the minimum")
        self.topup(6000000)
        self.assertEqual(self.bal(), 0, "above the maximum per top-up")
        self.topup(5000000)
        self.topup(5000000)
        self.topup(1000000)
        self.assertEqual(self.bal(), 10000000, "balance cap")
        self.topup(100000, "bitcoin")
        self.assertEqual(self.bal(), 10000000)
        self.staffc("own").jpost("/api/v1/settings", {"wallet_enabled": False}, method="put")
        self.e.conn.execute("DELETE FROM wallet_entries")
        self.topup(100000)
        self.assertEqual(self.bal(), 0, "switched off")
        self.assertNotIn("اعتبار من", self.w.get("/portal/account").get_data(as_text=True))

class TestOnlineTopup(Base):
    def test_customer_tops_up_through_the_gateway_exactly_once(self):
        page = self.w.get("/portal/account").get_data(as_text=True)
        self.assertIn("اعتبار من", page)
        self.assertIn("https://pay.example", self.w.get("/portal/account").headers["Content-Security-Policy"])
        r = self.w.post("/portal/wallet/topup", {"amount": "200000"}, page="/portal/account")
        self.assertEqual(r.status_code, 303)
        self.assertTrue(r.headers["Location"].startswith("https://pay.example/pg/StartPay/A"))
        self.assertEqual(self.bal(), 0, "nothing before the money arrives")
        a = self.e.gw.last_authority()
        self.assertEqual(self.e.gw.txs[a]["amount"], 2000000, "Toman -> Rial")
        self.e.gw.pay(a)
        cb = self.w.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK"})
        self.assertEqual(cb.status_code, 303)
        self.assertIn("/portal/account", cb.headers["Location"])
        self.w.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK"})
        self.assertEqual(self.bal(), 200000)
        self.assertEqual((self.net("1200"), self.net("2120", "credit")), (200000, 200000))
        self.ok()
        self.assertIn("شارژ آنلاین", self.w.get("/portal/account").get_data(as_text=True))
    def test_failed_or_invalid_payment_adds_nothing(self):
        self.w.post("/portal/wallet/topup", {"amount": "100000"}, page="/portal/account")
        a = self.e.gw.last_authority()
        self.w.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "NOK"})
        self.assertEqual(self.bal(), 0)
        self.assertEqual(
            self.e.conn.execute("SELECT status FROM wallet_topups").fetchone()["status"],
            "awaiting_payment",
            "NOK alone never fails a top-up"
        )
        for bad in ("abc", "-5", "1", "99999999"):
            self.w.post("/portal/wallet/topup", {"amount": bad}, page="/portal/account")
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) c FROM wallet_topups").fetchone()["c"],
            1,
            "invalid amounts create nothing"
        )
        self.ok()
    def test_must_be_signed_in(self):
        g = self.e.client()
        r = g.post("/portal/wallet/topup", {"amount": "100000"}, page="/portal/")
        self.assertEqual(r.status_code, 302, "not signed in -> back to the portal")
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) c FROM wallet_topups").fetchone()["c"], 0)
        self.assertEqual(
            self.e.client().c.post("/portal/wallet/topup", data={"amount": "100000"}).status_code,
            403,
            "and no CSRF token is refused outright"
        )

class TestSpending(Base):
    def test_customer_pays_the_tab_from_credit_fully_and_partially(self):
        self.topup(200000)
        ch = self.charge(90000)
        self.assertEqual(tab.balance(self.e.conn, self.aid), 90000)
        self.w.post("/portal/wallet/pay-tab", {}, page="/portal/account")
        self.assertEqual((tab.balance(self.e.conn, self.aid), self.bal()), (0, 110000))
        self.assertEqual(
            (self.net("2120", "credit"), self.net("1300"), self.net("4010", "credit")), (110000, 0, 90000)
        )
        self.ok()
        self.charge(150000)
        self.w.post("/portal/wallet/pay-tab", {}, page="/portal/account")
        self.assertEqual(
            (tab.balance(self.e.conn, self.aid), self.bal()), (40000, 0), "pays what the credit covers"
        )
        self.ok()
    def test_cashier_settles_from_credit_but_never_overdraws_and_it_is_not_drawer_cash(self):
        self.topup(100000)
        self.charge(90000)
        c = self.staffc("cash")
        c.post(
            f"/admin/tab/{self.aid}/collect",
            {"amount": "90000", "method": "wallet"},
            page=f"/admin/tab/{self.aid}"
        )
        self.assertEqual((tab.balance(self.e.conn, self.aid), self.bal()), (0, 10000))
        self.assertEqual(
            shifts.current(self.e.conn, self.sid("cash"))["expected_cash"],
            100000,
            "only the top-up is cash; the wallet payment is not"
        )
        self.charge(90000)
        c.post(
            f"/admin/tab/{self.aid}/collect",
            {"amount": "90000", "method": "wallet"},
            page=f"/admin/tab/{self.aid}"
        )
        self.assertEqual(
            (tab.balance(self.e.conn, self.aid), self.bal()),
            (90000, 10000),
            "refused: not enough credit, nothing half-done"
        )
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) c FROM charge_payments WHERE method='wallet'"
            ).fetchone()["c"],
            1
        )
        self.ok()
    def test_signed_in_customer_orders_a_coffee_from_credit_and_guest_cannot(self):
        self.topup(300000)
        page = self.w.get("/order").get_data(as_text=True)
        self.assertIn("پرداخت از اعتبار", page)
        self.assertIn("300", page)
        tok = self.w.csrf("/order")
        d = {"csrf_token": tok, "name": "سارا", "idem": "k1", f"qty_{self.latte}": 2, "pay": "wallet"}
        r = self.w.c.post("/order", data=d)
        self.assertEqual(r.status_code, 303)
        self.assertTrue(r.headers["Location"].startswith("/order/fo_"))
        fo = self.e.conn.execute("SELECT * FROM food_orders").fetchone()
        self.assertEqual(
            (fo["status"], fo["number"], fo["paid_with"], fo["account_id"]), ("paid", 1, "wallet", self.aid)
        )
        self.assertEqual(
            (self.bal(), self.net("2120", "credit"), self.net("4010", "credit"), self.net("1200")),
            (120000, 120000, 180000, 0)
        )
        self.ok()
        g = self.e.client()
        gd = {
            "csrf_token": g.csrf("/order"),
            "name": "مهمان",
            "idem": "k2",
            f"qty_{self.latte}": 1,
            "pay": "wallet"
        }
        r2 = g.c.post("/order", data=gd)
        self.assertTrue(
            r2.headers["Location"].startswith("https://pay.example"),
            "a guest cannot pay from credit: goes to the gateway"
        )
    def test_cancelled_order_paid_from_credit_goes_back_to_the_credit(self):
        self.topup(300000)
        d = {
            "csrf_token": self.w.csrf("/order"),
            "name": "سارا",
            "idem": "k9",
            f"qty_{self.latte}": 2,
            "pay": "wallet"
        }
        self.w.c.post("/order", data=d)
        self.assertEqual(self.bal(), 120000)
        fo = self.e.conn.execute("SELECT * FROM food_orders").fetchone()
        m = self.staffc("mgr")
        m.post(f"/admin/queue/{fo['id']}/cancel", {"reason": "تمام شد"}, page="/admin/queue")
        rid = self.e.conn.execute("SELECT id FROM food_refunds").fetchone()["id"]
        self.assertIn("به اعتبار حساب", m.get("/admin/queue").get_data(as_text=True))
        m.post(f"/admin/queue/refunds/{rid}/done", {"method": "wallet"}, page="/admin/queue")
        self.assertEqual(self.bal(), 300000)
        self.assertEqual(self.net("1100"), 300000, "no cash left the drawer")
        self.ok()
        ms = self.e.conn.execute("SELECT id FROM staff WHERE username='mgr'").fetchone()["id"]
        self.assertEqual(shifts.current(self.e.conn, ms)["refunds_total"], 0)

    def test_not_enough_credit_for_an_order(self):
        self.topup(50000)
        d = {
            "csrf_token": self.w.csrf("/order"),
            "name": "س",
            "idem": "k3",
            f"qty_{self.latte}": 2,
            "pay": "wallet"
        }
        r = self.w.c.post("/order", data=d)
        self.assertIn("اعتبار کافی نیست", r.get_data(as_text=True))
        self.assertEqual(self.bal(), 50000)
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) c FROM food_orders WHERE status='paid'").fetchone()["c"], 0
        )
        self.ok()

class TestPlanFromCredit(Base):
    def setUp(self):
        super().setUp()
        self.pid = self.e.plan(sell_online=1, price=20000, name="یک ساعته", devices=1)
    def buy(self, idem="w1"):
        return self.w.post(f"/portal/buy-wallet/{self.pid}", {"idem": idem}, page="/portal/account")
    def orders(self):
        return self.e.conn.execute("SELECT * FROM orders ORDER BY id").fetchall()
    def test_customer_buys_a_plan_from_credit_and_everything_balances(self):
        self.topup(50000)
        self.assertIn("از اعتبار", self.w.get("/portal/account").get_data(as_text=True))
        self.buy()
        o = self.orders()
        self.assertEqual(len(o), 1)
        o = o[0]
        self.assertEqual(
            (o["channel"], o["status"], o["payment_method"], o["paid_from"], o["amount"], o["account_id"]),
            ("online", "paid", "gateway", "wallet", 20000, self.aid)
        )
        self.assertEqual(self.bal(), 30000)
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) c FROM credit_grants WHERE order_id=? AND status='active'", (o["id"],)
            ).fetchone()["c"],
            1,
            "the internet was granted"
        )
        self.assertEqual(
            (self.net("2120", "credit"), self.net("4000", "credit"), self.net("1200")),
            (30000, 20000, 0),
            "credit used up, internet sales booked, gateway clearing untouched"
        )
        self.ok()
        kinds = [e["kind"] for e in wallet.history(self.e.conn, self.aid)]
        self.assertIn("spend_plan", kinds)
    def test_double_tap_charges_once(self):
        self.topup(50000)
        self.buy("same")
        self.buy("same")
        self.assertEqual((len(self.orders()), self.bal()), (1, 30000))
        self.ok()
    def test_not_enough_credit_creates_nothing(self):
        self.topup(10000)
        self.assertNotIn(
            "/portal/buy-wallet/",
            self.w.get("/portal/account").get_data(as_text=True),
            "no button when it cannot be afforded"
        )
        self.buy()
        self.assertEqual((len(self.orders()), self.bal()), (0, 10000))
        self.ok()
    def test_switched_off(self):
        self.topup(50000)
        self.staffc("own").jpost("/api/v1/settings", {"wallet_enabled": False}, method="put")
        self.buy()
        self.assertEqual((len(self.orders()), self.bal()), (0, 50000))
    def test_refund_of_a_credit_paid_plan_goes_back_to_the_credit_not_to_the_drawer(self):
        from wifiyar.services import orders as osvc
        self.topup(50000)
        self.buy()
        o = self.orders()[0]
        mgr = self.e.conn.execute("SELECT * FROM staff WHERE username='mgr'").fetchone()
        osvc.refund_order(self.e.conn, o["id"], None, "اشتباه", "cash", mgr)                       # the manager even asks for cash: it is forced back to the credit
        self.assertEqual(self.bal(), 50000)
        self.assertEqual(self.e.conn.execute("SELECT method FROM refunds").fetchone()["method"], "wallet")
        self.assertEqual(
            (self.net("1100"), self.net("2120", "credit"), self.net("4000", "credit") - self.net("4100")),
            (50000, 50000, 0),
            "only the original cash top-up is in the drawer"
        )
        self.ok()
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) c FROM credit_grants WHERE status='active' AND order_id=?", (o["id"],)
            ).fetchone()["c"],
            0,
            "the internet was taken back"
        )
    def test_orders_list_shows_where_the_money_came_from(self):
        self.topup(50000)
        self.buy()
        self.assertIn("wallet", self.staffc("mgr").get("/admin/orders").get_data(as_text=True))

class TestManagerAdjustment(Base):
    def adj(self, who="mgr", amount=50000, dir="add", reason="جبران خسارت"):
        return self.staffc(who).post(
            f"/admin/tab/{self.aid}/wallet-adjust",
            {"amount": amount, "dir": dir, "reason": reason},
            page=f"/admin/tab/{self.aid}"
        )
    def test_manager_gives_and_takes_back_credit_with_a_reason(self):
        self.assertEqual(self.adj().status_code, 302)
        self.assertEqual(self.bal(), 50000)
        self.assertEqual(
            (self.net("4090"), self.net("2120", "credit"), self.net("1100")),
            (50000, 50000, 0),
            "goodwill is a discount, no cash moves"
        )
        e = wallet.history(self.e.conn, self.aid)[0]
        self.assertEqual((e["kind"], e["note"], e["amount"]), ("adjust", "جبران خسارت", 50000))
        self.ok()
        self.adj(dir="sub", amount=20000, reason="اشتباه ثبت شد")
        self.assertEqual((self.bal(), self.net("4090")), (30000, 30000))
        self.ok()
        self.assertGreaterEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) c FROM audit_log WHERE action='wallet.adjust'"
            ).fetchone()["c"],
            2
        )
        self.assertIn("اصلاح توسط مدیر", self.w.get("/portal/account").get_data(as_text=True))
    def test_refusals(self):
        self.adj()
        self.adj(dir="sub", amount=60000)
        self.assertEqual(self.bal(), 50000, "never below zero")
        self.adj(reason="")
        self.adj(reason="ab")
        self.adj(amount=0)
        self.adj(amount=6000000)
        self.assertEqual(self.bal(), 50000)
        self.assertEqual(self.adj("cash").status_code, 403)
        self.assertEqual(self.bal(), 50000, "a cashier cannot adjust")
        self.assertEqual(self.adj("own", amount=1000, reason="تست").status_code, 302)
        self.assertEqual(self.bal(), 51000)
    def test_the_form_is_for_managers_only(self):
        self.assertIn(
            "اصلاح دستی اعتبار", self.staffc("mgr").get(f"/admin/tab/{self.aid}").get_data(as_text=True)
        )
        self.assertNotIn(
            "اصلاح دستی اعتبار", self.staffc("cash").get(f"/admin/tab/{self.aid}").get_data(as_text=True)
        )

class TestRefundAsCredit(ResvBase):
    def test_reservation_refund_given_back_as_credit(self):
        d = self.book().get_json()["data"]
        self.pay_at_gateway()
        self.site.jpost(
            f"/api/v1/public/reservations/{d['public_id']}/cancel", {"phone": "09121234567"}, csrf=False
        )
        rf = self.e.conn.execute("SELECT * FROM reservation_refunds").fetchone()
        aid = self.e.conn.execute("SELECT account_id FROM reservations").fetchone()["account_id"]
        m = self.e.client()
        m.staff_login("mgr")
        self.assertIn("به اعتبار حساب", m.get("/admin/reservations").get_data(as_text=True))
        m.post(
            f"/admin/reservation-refunds/{rf['id']}/done", {"method": "wallet"}, page="/admin/reservations"
        )
        self.assertEqual(wallet.balance(self.e.conn, aid), 200000)
        self.assertEqual(
            self.e.conn.execute("SELECT method FROM reservation_refunds").fetchone()["method"], "wallet"
        )
        self.assertEqual(
            (
                self.bal("2110")["credit"] - self.bal("2110")["debit"],
                self.bal("2120")["credit"] - self.bal("2120")["debit"]
            ),
            (0, 200000)
        )
        self.assertTrue(wallet.ledger_matches(self.e.conn))
        from wifiyar.services import shifts as sh
        self.assertEqual(
            sh.current(
                self.e.conn, self.e.conn.execute("SELECT id FROM staff WHERE username='mgr'").fetchone()["id"]
            )["refunds_total"],
            0,
            "credit never leaves the drawer"
        )

class TestMigration(unittest.TestCase):
    def test_upgrade_from_v9_keeps_existing_rows(self):
        d = tempfile.mkdtemp()
        real = db.MIGRATIONS_DIR
        tmp = os.path.join(d, "m")
        os.makedirs(tmp)
        for f in os.listdir(real):
            if f.endswith(".sql") and int(f[:4]) < 10:
                shutil.copy(os.path.join(real, f), tmp)
        try:
            db.MIGRATIONS_DIR = tmp
            c = db.connect(os.path.join(d, "x.db"))
            db.migrate(c)
            self.assertEqual(db.schema_version(c), 9)
            c.execute("PRAGMA foreign_keys=OFF")
            now = util.iso()
            c.execute(
                "INSERT INTO payments(order_id,gateway,authority,amount,gateway_amount,status,created_at,updated_at) VALUES(5,'zarinpal','AAA',1000,10000,'verified',?,?)",
                (now, now)
            )
            c.execute(
                "INSERT INTO charge_payments(charge_id,amount,method,staff_id,receipt_id,created_at) VALUES(1,500,'deposit',NULL,'dep_x',?)",
                (now,)
            )
            c.execute(
                "INSERT INTO reservation_refunds(reservation_id,amount,reason,status,created_at,method) VALUES(1,700,'x','done',?,'cash')",
                (now,)
            )
            # every migration since v9 applies on top of existing data
            db.MIGRATIONS_DIR = real
            later = sorted(f for f in os.listdir(real) if f.endswith(".sql") and int(f[:4]) >= 10)
            self.assertEqual(db.migrate(c), later)
            self.assertEqual(db.schema_version(c), int(later[-1][:4]))
            self.assertEqual(
                [tuple(r) for r in c.execute("SELECT authority,order_id,wallet_topup_id FROM payments")],
                [("AAA", 5, None)]
            )
            self.assertEqual(
                [tuple(r) for r in c.execute("SELECT method,amount FROM charge_payments")], [("deposit", 500)]
            )
            self.assertEqual(
                [tuple(r) for r in c.execute("SELECT method,status FROM reservation_refunds")],
                [("cash", "done")]
            )
            # the new method is accepted
            c.execute(
                "INSERT INTO charge_payments(charge_id,amount,method,created_at) VALUES(1,5,'wallet',?)",
                (now,)
            )
        finally:
            db.MIGRATIONS_DIR = real
            shutil.rmtree(d)

if __name__ == "__main__":
    unittest.main()
