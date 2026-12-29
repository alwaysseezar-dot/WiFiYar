"""The VPS-local Developer bootstrap must work without changing the web 2FA policy."""
import contextlib
import io
import unittest
from unittest.mock import patch

from tests.support.web import WebEnv
from wifiyar import audit, cli, rbac


class TestCreateDeveloperCLI(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False, REQUIRE_2FA_ROLES="owner,manager")
        self.owner_id = self.e.add_staff("bootstrap_owner", "owner")

    def tearDown(self):
        self.e.close()

    def test_creates_global_developer_without_enrolling_owner_in_2fa(self):
        password = "Dev-Bootstrap-Unique-2026!"
        output = io.StringIO()
        with (
            patch.object(cli, "Config", return_value=self.e.cfg),
            patch.object(cli.getpass, "getpass", side_effect=[password, password]) as prompt,
            contextlib.redirect_stdout(output),
        ):
            cli.main(["create-developer", "first_developer", "--name", "First Developer"])

        prompt.assert_any_call("Temporary Developer password: ")
        self.assertEqual(prompt.call_count, 2)
        row = self.e.conn.execute(
            "SELECT * FROM staff WHERE username='first_developer'"
        ).fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["role"], "developer")
        self.assertIsNone(row["branch_id"])  # global, not limited to one branch
        self.assertEqual(row["must_change_password"], 1)
        self.assertEqual(row["totp_enabled"], 0)
        self.assertTrue(__import__("wifiyar.security", fromlist=["verify_password"]).verify_password(
            password, row["password_hash"]
        )[0])
        owner = self.e.conn.execute(
            "SELECT totp_enabled FROM staff WHERE id=?", (self.owner_id,)
        ).fetchone()
        self.assertEqual(owner["totp_enabled"], 0)
        self.assertEqual(self.e.cfg.REQUIRE_2FA_ROLES, ["owner", "manager"])
        self.assertNotIn("developer", self.e.cfg.REQUIRE_2FA_ROLES)
        self.assertEqual(rbac.ROLES["developer"], rbac.PERMS)
        self.assertIn("developer created", output.getvalue())

        event = self.e.conn.execute(
            "SELECT action,target_type,target_id,detail FROM audit_log "
            "WHERE action='staff.created' AND target_type='staff' AND target_id=?",
            (str(row["id"]),),
        ).fetchone()
        self.assertIsNotNone(event)
        self.assertIn('"role": "developer"', event["detail"])
        self.assertIn('"via": "cli"', event["detail"])
        self.assertEqual(audit.verify_chain(self.e.conn), (True, 1))

        # With owner,manager still requiring TOTP, the new account authenticates
        # without a TOTP code; only the mandatory first-login password change blocks /me.
        client = self.e.client()
        login = client.jpost(
            "/api/v1/auth/login",
            {"username": "first_developer", "password": password},
        )
        self.assertEqual(login.status_code, 200, login.get_data(as_text=True))
        self.assertEqual(login.get_json()["data"]["role"], "developer")
        self.assertTrue(login.get_json()["data"]["must_change_password"])
        protected = client.get("/api/v1/me")
        self.assertEqual(protected.status_code, 403)
        self.assertIn("password_change_required", protected.get_data(as_text=True))
        self.assertNotIn("two_factor_required", protected.get_data(as_text=True))

    def test_refuses_to_bootstrap_developer_without_an_active_owner(self):
        self.e.conn.execute("DELETE FROM staff WHERE id=?", (self.owner_id,))
        output = io.StringIO()
        with (
            patch.object(cli, "Config", return_value=self.e.cfg),
            patch.object(cli.getpass, "getpass") as prompt,
            contextlib.redirect_stdout(output),
            self.assertRaises(SystemExit) as raised,
        ):
            cli.main(["create-developer", "must_not_exist"])

        self.assertIn("active Owner", str(raised.exception))
        prompt.assert_not_called()
        self.assertIsNone(
            self.e.conn.execute(
                "SELECT id FROM staff WHERE username='must_not_exist'"
            ).fetchone()
        )


if __name__ == "__main__":
    unittest.main()
