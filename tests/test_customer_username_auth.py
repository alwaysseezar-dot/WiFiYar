"""Customer username-first registration, legacy migration and password policy regressions."""
import io, unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest import mock

from tests.support.web import WebEnv
from wifiyar import cli, security
from wifiyar.services import accounts


class CustomerUsernameAuth(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)

    def tearDown(self):
        self.e.close()

    def test_credential_audit_cli_does_not_apply_pending_migrations(self):
        connection = mock.Mock()
        output = io.StringIO()
        with (
            mock.patch.object(cli, "Config", return_value=SimpleNamespace(DB_PATH="audit-test.sqlite3")),
            mock.patch.object(cli.db, "connect", return_value=connection) as connect,
            mock.patch.object(cli.db, "migrate") as migrate,
            mock.patch.object(cli.accounts, "audit_customer_credentials", return_value={"canonical_phone_collision_groups": 2}) as audit,
            redirect_stdout(output),
        ):
            cli.main(["audit-customer-credentials"])
        connect.assert_called_once_with("audit-test.sqlite3")
        migrate.assert_not_called()
        audit.assert_called_once_with(connection)
        connection.close.assert_called_once_with()
        self.assertIn('"canonical_phone_collision_groups": 2', output.getvalue())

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

    def test_new_usernames_are_latin_but_existing_non_latin_username_login_is_preserved(self):
        for invalid in ("کافه_پای-2", "كيان", "۱۲۳۴۵۶", "ab", "!!invalid", "user name", "user/name"):
            with self.subTest(username=invalid), self.assertRaises(accounts.AccountError):
                accounts.normalize_customer_username(invalid)
        self.assertEqual(accounts.normalize_customer_username("Cafe_Pi-2"), "cafe_pi-2")

        phone = "09123456789"
        account_id = self.e.customer(phone)
        self.e.conn.execute("UPDATE accounts SET username=? WHERE id=?", ("کافه_پای-2", account_id))
        # Existing Unicode usernames remain usable; the new restriction applies only
        # to new/changed credentials.
        self.assertEqual(
            accounts.customer_login(self.e.conn, self.e.cfg, "کافه_پای-2", "customer-pass-1")[0],
            "ok"
        )
        with self.assertRaises(accounts.AccountError):
            accounts.set_customer_username(self.e.conn, account_id, "کافه_پای-3", "customer-pass-1")
        accounts.set_customer_username(self.e.conn, account_id, "cafe-pi-2", "customer-pass-1")
        self.assertEqual(
            accounts.customer_login(self.e.conn, self.e.cfg, "cafe-pi-2", "customer-pass-1")[0],
            "ok"
        )

    def test_iranian_phone_formats_are_canonical_and_legacy_duplicates_fail_closed(self):
        from wifiyar import util
        for entered in (
            "09121234567", "+989121234567", "00989121234567", "989121234567", "9121234567", "۰۹۱۲۱۲۳۴۵۶۷"
        ):
            self.assertEqual(util.norm_phone(entered), "09121234567")
            self.assertTrue(util.valid_phone(util.norm_phone(entered)))
        for invalid in ("+14155550123", "1234567", "0912123456", "091212345678"):
            self.assertFalse(util.valid_phone(util.norm_phone(invalid)))

        first = self.e.customer("09121234567")
        self.e.conn.execute("UPDATE accounts SET phone=? WHERE id=?", ("+989121234567", first))
        self.assertEqual(accounts.customer_login(
            self.e.conn, self.e.cfg, "09121234567", "customer-pass-1"
        )[0], "ok")
        with self.assertRaises(accounts.AccountError):
            accounts.register_customer(
                self.e.conn, self.e.cfg, "Duplicate", "09121234567",
                "customer-pass-1", username="duplicate-phone"
            )

        second = self.e.customer("09129999999")
        self.e.conn.execute(
            "UPDATE accounts SET phone=?,username=? WHERE id=?",
            ("09121234567", "other-existing-user", second)
        )
        with self.assertRaises(accounts.AccountError):
            accounts.find_by_phone(self.e.conn, "09121234567", registered_only=True)
        self.assertEqual(
            accounts.customer_login(self.e.conn, self.e.cfg, "09121234567", "customer-pass-1")[0],
            "bad"
        )
        audit = accounts.audit_customer_credentials(self.e.conn)
        self.assertEqual(audit["canonical_phone_collision_groups"], 1)
        self.assertEqual(audit["accounts_in_canonical_phone_collisions"], 2)
        query_plan = self.e.conn.execute(
            "EXPLAIN QUERY PLAN SELECT id FROM accounts "
            "WHERE phone IS NOT NULL AND phone<>'' AND wifiyar_norm_phone(phone)=?",
            ("09121234567",)
        ).fetchall()
        self.assertTrue(
            any("ix_accounts_phone_norm" in row["detail"] for row in query_plan),
            [row["detail"] for row in query_plan]
        )

    def test_new_customer_passwords_must_be_ascii_but_existing_unicode_passwords_still_login(self):
        cfg = self.e.cfg
        account_id = self.e.customer("09123334444")
        legacy_password = "رمز قدیمی قابل قبول"
        self.e.conn.execute(
            "UPDATE accounts SET password_hash=? WHERE id=?",
            (security.hash_password(legacy_password), account_id)
        )
        self.assertEqual(
            accounts.customer_login(self.e.conn, cfg, "09123334444", legacy_password)[0],
            "ok"
        )
        self.assertIsNotNone(accounts.customer_password_problem("رمز جدید انگلیسی نیست", cfg))
        with self.assertRaises(accounts.AccountError):
            accounts.change_customer_password(
                self.e.conn, cfg, account_id, legacy_password, "رمز جدید انگلیسی نیست"
            )
        self.assertIsNone(accounts.customer_password_problem("correct horse battery", cfg))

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
