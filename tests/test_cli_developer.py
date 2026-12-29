"""The VPS-local Developer bootstrap must work without changing the web 2FA policy."""
import contextlib
import io
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.support.web import WebEnv
from wifiyar import audit, cli, rbac, security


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
        self.assertTrue(security.verify_password(password, row["password_hash"])[0])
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
        self.assertTrue(audit.verify_chain(self.e.conn)[0])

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


class TestCliModuleExecution(unittest.TestCase):
    def test_seed_pi_cafe_runs_via_module_entrypoint_with_isolated_database(self):
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with tempfile.TemporaryDirectory() as temp_dir:
            database = os.path.join(temp_dir, "wifiyar.db")
            env = os.environ.copy()
            env.update(
                {
                    "APP_ENV": "test",
                    "DB_PATH": database,
                    "BACKUP_DIR": os.path.join(temp_dir, "backups"),
                    "SECRET_KEY": "cli-module-test-secret-key-2026-unique",
                    "INTERNET_PROBES": "",
                }
            )
            for key in ("MASTER_KEY", "PAYMENT_GATEWAY", "ZARINPAL_MERCHANT_ID"):
                env.pop(key, None)

            command = [sys.executable, "-m", "wifiyar.cli", "seed-pi-cafe"]
            first = subprocess.run(
                command,
                cwd=project_root,
                env=env,
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertEqual(
                first.returncode, 0, f"stdout={first.stdout}\\nstderr={first.stderr}"
            )
            self.assertIn("9 spaces created", first.stdout)

            expected_public = {f"s{i}" for i in range(1, 8)}
            expected_walkin = {"mid-seat", "mid-table"}
            seeded_codes = (
                "'s1','s2','s3','s4','s5','s6','s7','mid-seat','mid-table'"
            )
            with sqlite3.connect(database) as conn:
                rows = conn.execute(
                    "SELECT code, walkin_only FROM resources "
                    f"WHERE code IN ({seeded_codes})"
                ).fetchall()
                self.assertEqual(len(rows), 9)
                self.assertEqual(
                    {code for code, walkin in rows if not walkin}, expected_public
                )
                self.assertEqual(
                    {code for code, walkin in rows if walkin}, expected_walkin
                )

            second = subprocess.run(
                command,
                cwd=project_root,
                env=env,
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertEqual(
                second.returncode, 0, f"stdout={second.stdout}\\nstderr={second.stderr}"
            )
            self.assertIn("0 spaces created", second.stdout)
            with sqlite3.connect(database) as conn:
                total = conn.execute(
                    "SELECT COUNT(*) FROM resources "
                    f"WHERE code IN ({seeded_codes})"
                ).fetchone()[0]
                self.assertEqual(total, 9)


if __name__ == "__main__":
    unittest.main()
