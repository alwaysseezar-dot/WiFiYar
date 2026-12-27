import unittest
from tests.support.web import WebEnv
from wifiyar.services import accounts

class TestRecovery(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.aid = self.e.customer("09123456789")
    def tearDown(self):
        self.e.close()
    def test_support_resets_then_customer_changes_it(self):
        w = self.e.client()
        w.portal_entry()
        w.post("/portal/login", {"phone": "09123456789", "password": "customer-pass-1"})
        self.assertEqual(w.get("/portal/account").status_code, 200)
        self.e.add_staff("sup1", "support")
        s = self.e.client()
        s.staff_login("sup1")
        self.assertEqual(
            s.jpost(f"/api/v1/customers/{self.aid}/password", {"password": "short"}).status_code, 422
        )
        self.assertEqual(
            s.jpost(
                f"/api/v1/customers/{self.aid}/password",
                {"password": "temporary-passphrase-9"}
            ).status_code,
            200
        )
        self.assertEqual(w.get("/portal/account").status_code, 302, "old customer sessions are revoked")
        self.assertEqual(
            accounts.customer_login(self.e.conn, self.e.cfg, "09123456789", "customer-pass-1")[0], "bad"
        )
        w2 = self.e.client()
        w2.portal_entry()
        w2.post("/portal/login", {"phone": "09123456789", "password": "temporary-passphrase-9"})
        self.assertEqual(w2.get("/portal/account").status_code, 200)
        w2.post("/portal/password", {"old": "wrong", "new": "brand-new-pass-1"}, page="/portal/account")
        self.assertEqual(
            accounts.customer_login(self.e.conn, self.e.cfg, "09123456789", "brand-new-pass-1")[0], "bad"
        )
        w2.post(
            "/portal/password",
            {"old": "temporary-passphrase-9", "new": "brand-new-pass-1"},
            page="/portal/account"
        )
        self.assertEqual(
            accounts.customer_login(self.e.conn, self.e.cfg, "09123456789", "brand-new-pass-1")[0], "ok"
        )
        acts = {r["action"] for r in self.e.conn.execute("SELECT action FROM audit_log")}
        self.assertTrue({"customer.password_reset", "customer.password_changed"} <= acts)

    def test_request_layer_handles_throttling_and_reset_keeps_password_recovery_working(self):
        for _ in range(5):
            self.assertEqual(accounts.customer_login(self.e.conn, self.e.cfg, "09123456789", "bad")[0], "bad")
        # The account service no longer makes global lockout decisions. HTTP login routes apply
        # the IP/identifier pair limit, so another source IP can still authenticate this account.
        self.assertEqual(
            accounts.customer_login(self.e.conn, self.e.cfg, "09123456789", "customer-pass-1")[0], "ok"
        )
        self.e.add_staff("mg1", "manager")
        self.e.add_staff("ca1", "cashier")
        m = self.e.client()
        m.staff_login("mg1")
        c = self.e.client()
        c.staff_login("ca1")
        self.assertEqual(
            c.jpost(
                f"/api/v1/customers/{self.aid}/password",
                {"password": "temporary-passphrase-9"}
            ).status_code,
            403,
            "cashiers cannot reset passwords"
        )
        self.assertEqual(
            m.jpost(
                f"/api/v1/customers/{self.aid}/password",
                {"password": "temporary-passphrase-9"}
            ).status_code,
            200
        )
        self.assertEqual(
            accounts.customer_login(self.e.conn, self.e.cfg, "09123456789", "temporary-passphrase-9")[0], "ok"
        )
        self.assertEqual(
            self.e.client().jpost(
                f"/api/v1/customers/{self.aid}/password", {"password": "temporary-passphrase-9"}
            ).status_code,
            401
        )

    def test_voucher_accounts_have_no_password_to_reset(self):
        self.e.conn.execute(
            "INSERT INTO accounts(kind,name,login_code_hash,created_at) VALUES('voucher','v','h1','2026-01-01T00:00:00Z')"
        )
        self.e.add_staff("mg2", "manager")
        m = self.e.client()
        m.staff_login("mg2")
        self.assertEqual(
            m.jpost("/api/v1/customers/2/password", {"password": "temporary-passphrase-9"}).status_code, 422
        )

if __name__ == "__main__":
    unittest.main()
