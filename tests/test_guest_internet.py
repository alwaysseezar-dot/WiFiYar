"""Internet bought online WITHOUT an account: pick a plan, give a mobile number, pay; the paying device is connected, and the code can bring the customer back later."""
import re, unittest
from tests.support.web import WebEnv
from wifiyar import util
from wifiyar.services import guest as guest_svc

MAC, IP, PHONE = "aa:bb:cc:00:00:31", "10.5.0.31", "09121234567"
MAC2, IP2 = "aa:bb:cc:00:00:32", "10.5.0.32"

class Base(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=True)
        self.e.worker.gateway = self.e.gateway
        self.e.add_staff("own", "owner")
        self.pid = self.e.plan(sell_online=1, price=20000, name="یک ساعته", devices=1)
        self.e.router.add_host(MAC, IP)
        self.e.router.add_host(MAC2, IP2)
        self.w = self.e.client()
        self.w.portal_entry(mac=MAC, ip=IP)
    def tearDown(self):
        self.e.close()
    def buy(self, w=None, phone=PHONE, idem="k1", plan=None):
        return (w or self.w).post(
            f"/portal/internet/buy/{plan or self.pid}",
            {"phone": phone, "idem": idem},
            page="/portal/internet"
        )
    def pay(self, ok=True, w=None):
        a = self.e.gw.last_authority()
        if ok:
            self.e.gw.pay(a)
        return (w or self.w).get(
            "/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK" if ok else "NOK"}
        )
    def one(self, sql):
        return self.e.conn.execute(sql).fetchone()
    def count(self, table, where="1"):
        return self.one(f"SELECT COUNT(*) c FROM {table} WHERE {where}")["c"]
    def voucher(self):
        return self.one("SELECT * FROM accounts WHERE kind='voucher'")

class TestFlow(Base):
    def test_door_and_plan_page(self):
        h = self.w.get("/portal/").get_data(as_text=True)
        self.assertIn('href="/portal/internet"', h)
        self.assertIn("فقط با شمارهٔ موبایل", h)
        p = self.w.get("/portal/internet")
        t = p.get_data(as_text=True)
        self.assertIn("یک ساعته", t)
        self.assertIn("شمارهٔ موبایل", t)
        self.assertIn("https://pay.example", p.headers["Content-Security-Policy"])
        nc = self.e.client().get("/portal/internet").get_data(as_text=True)
        self.assertIn("باید به وای‌فای کافه وصل باشید", nc)
        self.assertNotIn("/portal/internet/buy/", nc)
    def test_buy_without_a_device_context_or_with_a_bad_phone_creates_nothing(self):
        c = self.e.client()
        c.csrf("/portal/")
        self.buy(w=c)
        self.assertEqual(self.count("orders"), 0)
        for bad in ("", "123", "0912abc4567"):
            self.buy(phone=bad, idem="b" + bad)
            self.assertEqual(self.count("orders"), 0)
    def test_pay_connects_the_device_with_no_account_at_all(self):
        r = self.buy()
        self.assertEqual(r.status_code, 303)
        self.assertTrue(r.headers["Location"].startswith("https://pay.example/pg/StartPay/A"))
        o = self.one("SELECT * FROM orders")
        self.assertEqual(
            (o["kind"], o["channel"], o["status"], o["account_id"]),
            ("token", "online", "awaiting_payment", None)
        )
        g = self.one("SELECT * FROM guest_orders")
        self.assertEqual(
            (g["mac"], g["phone"], g["code_enc"], g["claimed_at"]), (MAC.upper(), PHONE, None, None)
        )
        self.assertEqual(self.count("accounts"), 0, "no account yet - and none is ever asked for")
        self.pay()
        a = self.voucher()
        self.assertIsNotNone(a)
        self.assertEqual(self.count("accounts", "kind='registered'"), 0)
        self.assertEqual(len(self.e.router.active_for(f"wy{a['id']}")), 1, "this device is online")
        g = self.one("SELECT * FROM guest_orders")
        self.assertIsNotNone(g["claimed_at"])
        self.assertTrue(g["code_enc"])
        self.assertNotRegex(g["code_enc"], r"^[A-Z0-9]{4}-[A-Z0-9]{4}-")
        self.assertEqual(self.one("SELECT status FROM orders")["status"], "paid")
        self.assertEqual(self.count("tokens"), 1)
    def test_idempotent_checkout_retry_restores_the_original_claim_cookie(self):
        first = self.buy()
        self.assertEqual(first.status_code, 303)
        original_key = guest_svc.claim_key_for_cookie(
            self.e.cfg, self.one("SELECT * FROM guest_orders")
        )
        self.assertTrue(original_key)
        # Simulate losing the first response (including its Set-Cookie) but retaining the
        # original form's idempotency key in the browser's retry.
        self.w.c.delete_cookie("wy_gk", path="/portal")
        second = self.buy()
        self.assertEqual(second.status_code, 303)
        cookie = self.w.c.get_cookie("wy_gk")
        self.assertIsNotNone(cookie)
        self.assertEqual(cookie.value, original_key, "retry restores, never rotates, the original capability")
        self.assertEqual(self.count("orders"), 1)
        self.assertEqual(self.count("payments"), 1)

    def test_replayed_callback_and_double_submit_make_one_purchase(self):
        self.buy()
        self.buy()
        self.assertEqual(self.count("orders"), 1, "same idempotency key")
        a = self.e.gw.last_authority()
        self.pay()
        self.pay()
        self.pay()
        self.assertEqual(
            (
                self.count("tokens"),
                self.count("accounts", "kind='voucher'"),
                self.count("guest_orders", "claimed_at IS NOT NULL")
            ),
            (1, 1, 1)
        )
    def test_failed_payment_gives_nothing(self):
        self.buy()
        r = self.pay(ok=False)
        self.assertEqual(r.status_code, 303)
        self.assertEqual((self.count("tokens"), self.count("accounts")), (0, 0))
        self.assertEqual(self.one("SELECT status FROM orders")["status"], "awaiting_payment")
        self.assertIn("پرداخت انجام نشد", self.w.get("/portal/internet").get_data(as_text=True))
        self.assertEqual(len(self.e.router.active), 0)

class TestAfterwards(Base):
    def test_the_code_is_shown_once_signed_in_and_works_on_another_device(self):
        self.buy()
        self.pay()
        page = self.w.get("/portal/account").get_data(as_text=True)
        self.assertIn("کد ورود شما", page)
        code = re.search(r"[A-Z0-9]{4}-[A-Z0-9]{4}(?:-[A-Z0-9]{4})?", page).group(0)
        w2 = self.e.client()
        w2.portal_entry(mac=MAC2, ip=IP2)
        w2.post("/portal/token-login", {"code": code}, page="/portal/")
        self.assertEqual(
            w2.get("/portal/account").status_code, 200, "signed in with the code on a second device"
        )
        self.assertNotIn("کد ورود شما", self.e.client().get("/portal/").get_data(as_text=True))
    def test_payment_verified_by_the_worker_while_the_browser_never_came_back(self):
        self.buy()
        a = self.e.gw.last_authority()
        self.e.gw.pay(a)
        self.assertEqual(self.count("tokens"), 0)
        self.e.clock.advance(240)
        self.e.worker.tick(force=True)
        self.assertEqual(self.one("SELECT status FROM orders")["status"], "paid")
        self.assertEqual(self.count("tokens"), 1)
        h = self.w.get("/portal/").get_data(as_text=True)
        self.assertIn("خرید شما انجام شده است", h)
        self.assertIn("/portal/internet/claim", h)
        other = self.e.client()
        other.portal_entry(mac=MAC2, ip=IP2)
        self.assertNotIn(
            "خرید شما انجام شده است",
            other.get("/portal/").get_data(as_text=True),
            "only the paying device is offered the purchase"
        )
        for bad in ({}, {"phone": ""}, {"phone": "09129999999"}):             # the MAC address alone proves nothing: the phone given at purchase is needed
            self.w.post("/portal/internet/claim", bad, page="/portal/")
            self.assertIsNone(self.voucher(), f"refused: {bad}")
        self.assertEqual(self.count("audit_log", "action='guest.claim_refused'"), 3)
        self.assertIn("شمارهٔ موبایل هنگام خرید", self.w.get("/portal/").get_data(as_text=True))
        r = self.w.post("/portal/internet/claim", {"phone": PHONE}, page="/portal/")
        a = self.voucher()
        self.assertEqual(len(self.e.router.active_for(f"wy{a['id']}")), 1)
        self.assertNotIn("خرید شما انجام شده است", self.e.client().get("/portal/").get_data(as_text=True))
        r2 = self.w.post("/portal/internet/claim", {}, page="/portal/")
        self.assertEqual(r2.status_code, 302, "nothing left to claim")
    def test_another_browser_cannot_claim_with_mac_and_phone_alone(self):
        # Regression: a paid-but-unclaimed purchase is claimed by the BUYING browser's key (the
        # wy_gk cookie), never by MAC + phone — both are observable on open Wi-Fi. A fresh browser
        # presenting the victim device's MAC and the exact phone number must get nothing, while
        # the paying browser (which holds the cookie) still claims with the phone as second factor.
        self.buy()
        self.e.gw.pay(self.e.gw.last_authority())
        self.e.clock.advance(240)
        self.e.worker.tick(force=True)
        self.assertEqual(self.count("tokens"), 1)
        thief = self.e.client()
        thief.portal_entry(mac=MAC, ip=IP)
        self.assertNotIn(
            "خرید شما انجام شده است", thief.get("/portal/").get_data(as_text=True),
            "a browser without the claim key is not even offered the purchase"
        )
        thief.post("/portal/internet/claim", {"phone": PHONE}, page="/portal/")
        self.assertIsNone(self.voucher(), "MAC + phone alone must not redeem the purchase")
        self.assertEqual(self.count("tokens", "account_id IS NULL"), 1)
        self.w.post("/portal/internet/claim", {"phone": PHONE}, page="/portal/")
        self.assertIsNotNone(self.voucher(), "the paying browser claims as before")

    def test_unclaimed_purchase_expires_after_a_day_and_the_code_is_purged_after_a_month(self):
        self.buy()
        a = self.e.gw.last_authority()
        self.e.gw.pay(a)
        self.e.clock.advance(240)
        self.e.worker.tick(force=True)
        self.e.clock.advance(25 * 3600)
        self.assertNotIn("خرید شما انجام شده است", self.w.get("/portal/").get_data(as_text=True))
        self.e.clock.advance(31 * 86400)
        self.e.worker.tick(force=True)
        self.assertIsNone(
            self.one("SELECT code_enc FROM guest_orders")["code_enc"],
            "the encrypted code does not live forever"
        )
    def test_switch_off(self):
        self.e.client().c  # noqa
        o = self.e.client()
        o.staff_login("own")
        o.jpost("/api/v1/settings", {"guest_internet_enabled": False}, method="put")
        self.assertNotIn("/portal/internet\"", self.w.get("/portal/").get_data(as_text=True))
        self.assertIn("فعلاً فعال نیست", self.w.get("/portal/internet").get_data(as_text=True))
        self.buy()
        self.assertEqual(self.count("orders"), 0)
    def test_phone_can_be_optional(self):
        o = self.e.client()
        o.staff_login("own")
        o.jpost("/api/v1/settings", {"guest_phone_required": False}, method="put")
        r = self.buy(phone="")
        self.assertEqual(r.status_code, 303)
        self.assertIsNone(self.one("SELECT phone FROM guest_orders")["phone"])
        a = self.e.gw.last_authority()
        self.e.gw.pay(a)
        self.e.clock.advance(240)
        self.e.worker.tick(force=True)
        self.assertNotIn(
            "شمارهٔ موبایل هنگام خرید",
            self.w.get("/portal/").get_data(as_text=True),
            "no phone on record: the device alone can claim (the setting says so)"
        )
        self.w.post("/portal/internet/claim", {}, page="/portal/")
        self.assertIsNotNone(self.voucher())

if __name__ == "__main__":
    unittest.main()
