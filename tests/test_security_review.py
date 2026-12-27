"""Security / stability review of the newer paths: a bearer secret (reservation code, paper token, guest code) opens the internet it belongs to and NEVER the wallet; the sign-in
method survives the hotspot redirect; two simultaneous spends cannot overdraw the credit."""
import threading, unittest
from tests.test_wallet import Base as WalletBase
from tests.test_reservation_payment import Base as ResvBase
from tests.support.web import WebEnv
from wifiyar import db, util
from wifiyar.services import wallet, tab

PHONE = "09121234567"

class TestBearerSecretsCannotSpendCredit(ResvBase):
    def setUp(self):
        super().setUp()
        # a REAL account with a password
        self.w = self.e.client()
        self.w.portal_entry()
        self.w.post(
            "/portal/register",
            {
                "username": "security-review-customer", "name": "سارا",
                "phone": PHONE, "password": "customer-pass-1"
            }
        )
        self.aid = self.e.conn.execute("SELECT id FROM accounts WHERE phone=?", (PHONE,)).fetchone()["id"]
        cash = self.e.conn.execute("SELECT * FROM staff WHERE username='cash'").fetchone()
        wallet.topup_counter(
            self.e.conn, self.e.cfg, account_id=self.aid, amount=200000, method="cash", staff=cash
        )
        self.pid = self.e.plan(sell_online=1, price=20000, name="یک ساعته", devices=1)
        tab.create_charge(
            self.e.conn, self.e.cfg, account_id=self.aid, amount=50000, description="لاته", staff=None
        )
        # the SAME phone books a room: the booking belongs to the same account
        d = self.book().get_json()["data"]
        self.pay_at_gateway()
        self.code = d["public_id"]
        self.e.worker.tick(force=True)
        self.assertEqual(
            self.e.conn.execute("SELECT account_id FROM reservations").fetchone()["account_id"], self.aid
        )
    def bal(self):
        return wallet.balance(self.e.conn, self.aid)
    def by_code(self):
        c = self.e.client()
        c.portal_entry()
        c.post("/portal/reservation-login", {"phone": PHONE, "code": self.code}, page="/portal/")
        return c
    def test_reservation_code_session_is_limited_to_its_booking(self):
        c = self.by_code()
        page = c.get("/portal/account")
        self.assertEqual(page.status_code, 200)
        t = page.get_data(as_text=True)
        self.assertIn("دسترسی محدود رزرو", t)
        self.assertNotIn("اعتبار من", t)
        self.assertNotIn("اعتبار شما", t)
        self.assertNotIn("دستگاه‌ها", t)
        self.assertNotIn("سفارش‌های اخیر", t)
        self.assertNotIn(PHONE, t)
        self.assertNotIn("security-review-customer", t)

        # A booking code is not a customer-account credential: block all account APIs.
        for path in (
            "/api/v1/me",
            "/api/v1/customer/credit",
            "/api/v1/customer/tab",
            "/api/v1/customer/reservations",
            "/api/v1/customer/wallet",
        ):
            with self.subTest(path=path):
                self.assertEqual(c.get(path).status_code, 403)

        # It also cannot use full-account portal operations, even when called directly.
        for path, data in (
            ("/portal/connect", {}),
            ("/portal/password", {"old": "customer-pass-1", "new": "another-password-1"}),
            ("/portal/username", {"username": "attacker-name", "password": "customer-pass-1"}),
            ("/portal/redeem", {"code": "TEST-TOKEN"}),
            ("/portal/wallet/pay-tab", {}),
            ("/portal/wallet/topup", {"amount": "100000"}),
            (f"/portal/buy-wallet/{self.pid}", {"idem": "x"}),
            ("/portal/wallet/withdraw", {"amount": "10000"}),
            ("/portal/device/1/kick", {}),
        ):
            with self.subTest(path=path):
                self.assertEqual(c.post(path, data, page="/portal/account").status_code, 403)

        self.assertEqual((self.bal(), tab.balance(self.e.conn, self.aid)), (200000, 50000))
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) c FROM orders").fetchone()["c"], 0)
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) c FROM wallet_topups").fetchone()["c"], 0)
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) c FROM wallet_withdrawals").fetchone()["c"], 0)

        # Unrelated public café orders still cannot spend the customer's wallet.
        o = c.get("/order").get_data(as_text=True)
        self.assertNotIn("پرداخت از اعتبار", o)
        mid = self.e.conn.execute(
            "INSERT INTO menu_items(name,category,price,created_at,updated_at) VALUES('لاته','x',90000,'t','t')"
        ).lastrowid
        r = c.c.post(
            "/order",
            data={"csrf_token": c.csrf("/order"), "name": "x", "idem": "z", f"qty_{mid}": 1, "pay": "wallet"}
        )
        self.assertTrue(
            r.headers["Location"].startswith("https://pay.example"),
            "falls back to the bank, never to the credit"
        )
        self.assertEqual(self.bal(), 200000)

    def test_pre_scope_reservation_session_is_forced_to_reauthenticate(self):
        c = self.by_code()
        self.e.conn.execute(
            "UPDATE web_sessions SET data=json_remove(data, '$.reservation_id', '$.reservation_public_id') "
            "WHERE kind='customer' AND subject_id=?",
            (self.aid,)
        )
        self.assertEqual(c.get("/portal/account").status_code, 403)
        home = c.get("/portal/")
        self.assertEqual(home.status_code, 200)
        page = home.get_data(as_text=True)
        self.assertIn('action="/portal/login"', page)
        self.assertIn('action="/portal/reservation-login"', page)
        self.assertNotIn("دسترسی محدود رزرو", page)
        row = self.e.conn.execute(
            "SELECT data,subject_id FROM web_sessions WHERE kind='customer' ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
        import json
        self.assertIsNone(row["subject_id"])
        self.assertNotIn("reservation", json.loads(row["data"]).get("via", ""))

    def test_reservation_scope_survives_hotspot_redirect(self):
        c = self.by_code()
        reservation = self.e.conn.execute(
            "SELECT id,public_id FROM reservations WHERE public_id=?", (self.code,)
        ).fetchone()
        c.portal_entry(mac="aa:bb:cc:00:00:99", ip="10.5.0.99")
        row = self.e.conn.execute(
            "SELECT data FROM web_sessions WHERE kind='customer' AND subject_id=? ORDER BY rowid DESC LIMIT 1",
            (self.aid,)
        ).fetchone()
        import json
        scope = json.loads(row["data"])
        self.assertEqual(scope.get("via"), "reservation")
        self.assertEqual(scope.get("reservation_id"), reservation["id"])
        self.assertEqual(scope.get("reservation_public_id"), reservation["public_id"])
        self.assertEqual(c.get("/portal/account").status_code, 200)
        self.assertEqual(c.get("/api/v1/customer/credit").status_code, 403)
    def test_the_password_session_can_and_keeps_that_right_through_the_hotspot_redirect(self):
        self.w.portal_entry()
        t = self.w.get("/portal/account").get_data(as_text=True)
        self.assertIn("پرداخت بدهی از اعتبار", t)
        self.assertIn("/portal/buy-wallet/", t)
        self.w.post("/portal/wallet/pay-tab", {}, page="/portal/account")
        self.assertEqual((self.bal(), tab.balance(self.e.conn, self.aid)), (150000, 0))
        self.w.portal_entry(mac="aa:bb:cc:00:00:99", ip="10.5.0.99")
        self.w.post(f"/portal/buy-wallet/{self.pid}", {"idem": "y"}, page="/portal/account")
        self.assertEqual(
            self.bal(),
            130000,
            "still the same password sign-in after the router redirected the browser again"
        )
    def test_a_login_from_before_this_version_must_sign_in_again_to_spend(self):
        self.e.conn.execute(
            "UPDATE web_sessions SET data=json_remove(data, '$.via') WHERE kind='customer' AND subject_id=?",
            (self.aid,)
        )
        response = self.w.post("/portal/wallet/pay-tab", {}, page="/portal/account")
        self.assertEqual(response.status_code, 403, "unclassified legacy sessions must re-authenticate")
        self.assertEqual(self.bal(), 200000, "refused until the customer signs in with the password again")
        home = self.w.get("/portal/")
        self.assertEqual(home.status_code, 200)
        self.assertIn(
            'action="/portal/login"', home.get_data(as_text=True), "legacy session is rotated to a safe sign-in page"
        )
    def test_reservation_code_callback_does_not_expose_an_unrelated_account_order(self):
        started = self.w.post(
            f"/portal/buy/{self.pid}", {"idem": "payment-before-reservation-login"}, page="/portal/account"
        )
        self.assertEqual(started.status_code, 303)
        order = self.e.conn.execute(
            "SELECT public_id FROM orders WHERE account_id=? ORDER BY id DESC LIMIT 1", (self.aid,)
        ).fetchone()
        authority = self.e.gw.last_authority()
        self.e.gw.pay(authority)

        c = self.by_code()
        response = c.get(
            "/payment/callback/zarinpal", query_string={"Authority": authority, "Status": "OK"}
        )
        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        self.assertNotIn(order["public_id"], page)
        self.assertNotIn("شماره سفارش", page)
        self.assertIn("نتیجهٔ پرداخت ثبت شد", page)
        self.assertNotIn("اعتبار شما فعال شد", page)

    def test_reservation_code_cannot_top_up_a_customer_wallet(self):
        c = self.by_code()
        r = c.post("/portal/wallet/topup", {"amount": "100000"}, page="/portal/account")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) c FROM wallet_topups").fetchone()["c"], 0)

class TestVoucherAccountsHaveNoWallet(WalletBase):
    def test_paper_token_and_guest_accounts_cannot_use_the_wallet(self):
        pid = self.e.plan(sell_online=0, price=20000, name="کاغذی", devices=1)
        from wifiyar.services import orders
        o, d, _ = orders.sell_at_cashier(
            self.e.conn,
            self.e.cfg,
            self.e.conn.execute("SELECT * FROM staff WHERE username='cash'").fetchone(),
            plan_id=pid,
            payment_method="cash",
            kind="token"
        )
        code = d["tokens"][0]["code"]
        v = self.e.client()
        v.portal_entry(mac="aa:bb:cc:00:00:77", ip="10.5.0.77")
        v.post("/portal/token-login", {"code": code}, page="/portal/")
        self.assertNotIn("اعتبار من", v.get("/portal/account").get_data(as_text=True))
        r = v.post("/portal/wallet/topup", {"amount": "100000"}, page="/portal/account")
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) c FROM wallet_topups").fetchone()["c"], 0)

class TestNoOverdrawUnderConcurrency(unittest.TestCase):
    def test_two_simultaneous_spends_of_the_same_credit_cannot_both_succeed(self):
        e = WebEnv(gateway=False)
        try:
            c = e.conn
            now = util.iso()
            aid = c.execute(
                "INSERT INTO accounts(kind,name,phone,status,created_at) VALUES('registered','x','09120000001','active',?)",
                (now,)
            ).lastrowid
            wallet.credit_refund(c, aid, 100000, "test", 1, "seed")
            results = []
            barrier = threading.Barrier(2)
            def spend(n):
                conn = db.connect(e.cfg.DB_PATH)
                try:
                    barrier.wait()
                    try:
                        wallet.spend(conn, aid, 70000, "spend_tab", "test", n, "race")
                        results.append("ok")
                    except wallet.WalletError:
                        results.append("refused")
                finally:
                    conn.close()
            ts = [threading.Thread(target=spend, args=(i,)) for i in (1, 2)]
            [t.start() for t in ts]
            [t.join(20) for t in ts]
            self.assertEqual(sorted(results), ["ok", "refused"])
            self.assertEqual(wallet.balance(c, aid), 30000)
        finally:
            e.close()

if __name__ == "__main__":
    unittest.main()
