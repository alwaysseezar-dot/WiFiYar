"""Customer username-first registration, legacy migration and password policy regressions."""
import unittest

from tests.support.web import WebEnv
from wifiyar import security
from wifiyar.services import accounts


class CustomerUsernameAuth(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)

    def tearDown(self):
        self.e.close()

    def test_self_registration_requires_username_but_not_phone(self):
        w = self.e.client()
        w.portal_entry()
        response = w.post(
            "/portal/register",
            {"username": "Cafe.Pi_User", "name": "Guest", "phone": "", "password": "correct-horse-battery"},
        )
        self.assertEqual(response.status_code, 302)
        row = self.e.conn.execute("SELECT * FROM accounts WHERE username=?", ("cafe.pi_user",)).fetchone()
        self.assertIsNotNone(row)
        self.assertIsNone(row["phone"])
        self.assertIsNotNone(row["password_hash"])
        self.assertEqual(row["name"], "Guest")

        login = self.e.client()
        login.portal_entry()
        login_response = login.post(
            "/portal/login", {"username": "CAFE.PI_USER", "password": "correct-horse-battery"}
        )
        self.assertEqual(login_response.status_code, 302)
        self.assertEqual(login.get("/portal/account").status_code, 200)
        self.assertIn("cafe.pi_user", login.get("/portal/account").get_data(as_text=True))

    def test_phone_is_not_required_and_missing_username_is_rejected(self):
        w = self.e.client()
        w.portal_entry()
        missing = w.post(
            "/portal/register", {"name": "Guest", "phone": "09120000001", "password": "correct-horse-battery"}
        )
        self.assertEqual(missing.status_code, 302)
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0], 0)

        created = w.post(
            "/portal/register",
            {"username": "guest-customer", "name": "Guest", "phone": "", "password": "correct-horse-battery"},
        )
        self.assertEqual(created.status_code, 302)
        self.assertEqual(self.e.conn.execute("SELECT phone FROM accounts").fetchone()["phone"], None)

    def test_username_normalization_and_uniqueness_are_case_insensitive(self):
        first = accounts.register_customer(
            self.e.conn, self.e.cfg, "First", None, "correct-horse-battery", username="CafeUser"
        )
        row = self.e.conn.execute("SELECT username FROM accounts WHERE id=?", (first,)).fetchone()
        self.assertEqual(row["username"], "cafeuser")
        with self.assertRaises(accounts.AccountError):
            accounts.register_customer(
                self.e.conn, self.e.cfg, "Second", None, "correct-horse-battery", username="CAFEUSER"
            )

    def test_persian_username_and_allowed_separators_are_supported(self):
        username = accounts.normalize_customer_username("کافه_پای-2")
        self.assertEqual(username, "کافه_پای-2")
        for invalid in ("ab", "!!invalid", "user name", "user/name", "۱۲۳۴۵۶"):
            with self.subTest(username=invalid), self.assertRaises(accounts.AccountError):
                accounts.normalize_customer_username(invalid)

    def test_existing_phone_password_accounts_keep_login_until_username_is_chosen(self):
        phone = "09123456789"
        account_id = self.e.customer(phone)
        before = self.e.conn.execute(
            "SELECT phone,password_hash,username FROM accounts WHERE id=?", (account_id,)
        ).fetchone()
        self.assertIsNone(before["username"])
        self.assertEqual(before["phone"], phone)
        self.assertEqual(accounts.customer_login(self.e.conn, self.e.cfg, phone, "customer-pass-1")[0], "ok")

        accounts.set_customer_username(self.e.conn, account_id, "legacy-customer", "customer-pass-1")
        after = self.e.conn.execute(
            "SELECT username,phone FROM accounts WHERE id=?", (account_id,)
        ).fetchone()
        self.assertEqual(after["username"], "legacy-customer")
        self.assertEqual(after["phone"], phone)
        self.assertEqual(
            accounts.customer_login(self.e.conn, self.e.cfg, "LEGACY-CUSTOMER", "customer-pass-1")[0], "ok"
        )
        self.assertEqual(accounts.customer_login(self.e.conn, self.e.cfg, phone, "customer-pass-1")[0], "bad")

    def test_portal_username_claim_requires_the_current_password(self):
        phone = "09123456789"
        account_id = self.e.customer(phone)
        w = self.e.client()
        w.portal_entry()
        w.post("/portal/login", {"phone": phone, "password": "customer-pass-1"})
        denied = w.post(
            "/portal/username", {"username": "new-customer-name", "password": "wrong-password"},
            page="/portal/account"
        )
        self.assertEqual(denied.status_code, 302)
        self.assertIsNone(
            self.e.conn.execute(
                "SELECT username FROM accounts WHERE id=?", (account_id,)
            ).fetchone()["username"]
        )
        saved = w.post(
            "/portal/username", {"username": "new-customer-name", "password": "customer-pass-1"},
            page="/portal/account"
        )
        self.assertEqual(saved.status_code, 302)
        self.assertEqual(
            self.e.conn.execute(
                "SELECT username FROM accounts WHERE id=?", (account_id,)
            ).fetchone()["username"],
            "new-customer-name"
        )
        actions = {r["action"] for r in self.e.conn.execute("SELECT action FROM audit_log")}
        self.assertIn("customer.username_set", actions)

    def test_staff_customer_search_can_find_a_username(self):
        accounts.register_customer(
            self.e.conn, self.e.cfg, "Search Test", None, "correct-horse-battery",
            username="searchable-customer"
        )
        self.e.add_staff("searchowner", "owner")
        staff = self.e.client()
        staff.staff_login("searchowner")

        api_response = staff.get("/api/v1/customers?q=SEARCHABLE-CUSTOMER")
        self.assertEqual(api_response.status_code, 200)
        self.assertEqual(api_response.get_json()["data"][0]["username"], "searchable-customer")

        page = staff.get("/admin/customers?q=SEARCHABLE-CUSTOMER")
        self.assertEqual(page.status_code, 200)
        self.assertIn("searchable-customer", page.get_data(as_text=True))

    def test_password_policy_is_12_to_128_characters_without_composition_rules(self):
        cfg = self.e.cfg
        self.assertGreaterEqual(cfg.CUSTOMER_MIN_PASSWORD, 12)
        self.assertEqual(cfg.CUSTOMER_MAX_PASSWORD, 128)
        self.assertIsNotNone(
            security.password_problem("short-pass", cfg.CUSTOMER_MIN_PASSWORD, cfg.CUSTOMER_MAX_PASSWORD)
        )
        self.assertIsNone(
            security.password_problem(
                "correct horse battery", cfg.CUSTOMER_MIN_PASSWORD, cfg.CUSTOMER_MAX_PASSWORD
            )
        )
        self.assertIsNotNone(
            security.password_problem("x" * 129, cfg.CUSTOMER_MIN_PASSWORD, cfg.CUSTOMER_MAX_PASSWORD)
        )
        self.assertIsNotNone(
            security.password_problem("123456789012", cfg.CUSTOMER_MIN_PASSWORD, cfg.CUSTOMER_MAX_PASSWORD)
        )


if __name__ == "__main__":
    unittest.main()
