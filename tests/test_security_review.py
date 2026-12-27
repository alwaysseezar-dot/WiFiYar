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
    def test_a_session_opened_with_the_reservation_code_cannot_spend(self):
        c = self.by_code()
        page = c.get("/portal/account")
        self.assertEqual(page.status_code, 200)
        t = page.get_data(as_text=True)
        self.assertIn("اعتبار من", t)
        self.assertIn("با شماره و رمز عبور وارد شوید", t)
        self.assertNotIn("پرداخت بدهی از اعتبار", t)
        self.assertNotIn("/portal/buy-wallet/", t)
        c.post("/portal/wallet/pay-tab", {}, page="/portal/account")
        c.post(f"/portal/buy-wallet/{self.pid}", {"idem": "x"}, page="/portal/account")
        self.assertEqual((self.bal(), tab.balance(self.e.conn, self.aid)), (200000, 50000))
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) c FROM orders").fetchone()["c"], 0)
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
        self.w.post("/portal/wallet/pay-tab", {}, page="/portal/account")
        self.assertEqual(self.bal(), 200000, "refused until the customer signs in with the password again")
    def test_topping_up_is_still_allowed_for_everyone_signed_in(self):
        c = self.by_code()
        r = c.post("/portal/wallet/topup", {"amount": "100000"}, page="/portal/account")
        self.assertEqual(r.status_code, 303, "paying money IN is harmless")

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
