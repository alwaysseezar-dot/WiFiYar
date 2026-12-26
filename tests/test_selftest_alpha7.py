"""Automatic Alpha 7 self-test coverage for site, public APIs and operations."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.support.env import Env
from wifiyar import selftest, selftest_alpha7


class TestAlpha7AutomaticSelfTest(unittest.TestCase):
    """Exercise the unattended Alpha 7 checks with an isolated database and fake router."""

    def setUp(self):
        """Create a disposable database and output folder."""
        self.env = Env(PUBLIC_BASE_URL="http://127.0.0.1:5000")
        self.output = os.path.join(self.env.dir, "selftest")

    def tearDown(self):
        """Close the fake router and remove the temporary database."""
        self.env.close()

    def run_section(self, http_status=200, json_body='{"ok":true,"data":{}}', router_code="not-needed"):
        """Run the router-independent section 5 and return its report entries."""
        hooks = {
            "http_get": lambda url, timeout=8: (http_status, url, json_body),
            "say": lambda message: None,
        }
        code, base = selftest.run(
            self.env.cfg,
            self.env.conn,
            router_code=router_code,
            outdir=self.output,
            sections="5",
            interactive=False,
            **hooks,
        )
        with open(base + ".json", encoding="utf-8") as stream:
            report = json.load(stream)
        return code, {step["id"]: step for step in report["steps"]}

    def test_section_five_runs_without_a_registered_router(self):
        """Section 5 must remain useful before router hardware is configured."""
        code, steps = self.run_section()
        self.assertIn("a7_public_config", steps)
        self.assertEqual(steps["a7_public_config"]["status"], "ok")

    def test_automatic_checks_cover_website_apis_database_and_audit(self):
        """The normal report contains all automatic application diagnostics."""
        code, steps = self.run_section()
        self.assertEqual(steps["a7_public_config"]["status"], "ok")
        self.assertEqual(steps["a7_public_day"]["status"], "ok")
        self.assertEqual(steps["a7_db_integrity"]["status"], "ok")
        self.assertEqual(steps["a7_audit_chain"]["status"], "ok")
        self.assertIn("a7_site_files", steps)
        self.assertNotEqual(steps["a7_site_api_base"]["status"], "fail")
        self.assertIn("a7_site_assets", steps)
        self.assertIn("a7_payment_config", steps)
        self.assertNotEqual(steps["cleanup"]["status"], "fail")

    def test_public_reservation_api_failure_is_reported(self):
        """A non-200 or non-JSON public endpoint fails the self-test."""
        code, steps = self.run_section(http_status=503, json_body="upstream unavailable")
        self.assertEqual(steps["a7_public_config"]["status"], "fail")
        self.assertEqual(steps["a7_public_day"]["status"], "fail")
        self.assertEqual(code, 2)

    def test_missing_site_asset_is_reported_without_touching_live_site(self):
        """A disposable site tree proves that broken local links are detected."""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "site"
            root.mkdir()
            (root / "index.html").write_text(
                '<img src="missing.webp"><script src="app.js"></script>',
                encoding="utf-8",
            )
            (root / "config.js").write_text(
                'window.CAFE_CONFIG = { API_BASE: "http://127.0.0.1:5000/api/v1" };',
                encoding="utf-8",
            )
            with mock.patch.object(selftest_alpha7, "SITE_DIR", root):
                code, steps = self.run_section()
        self.assertEqual(steps["a7_site_files"]["status"], "fail")
        self.assertEqual(steps["a7_site_assets"]["status"], "fail")

    def test_production_transport_and_payment_misconfiguration_are_detected(self):
        """Production checks flag insecure cookies and invalid online payment settings."""
        with mock.patch.object(self.env.cfg, "PRODUCTION", True):
            with mock.patch.object(self.env.cfg, "COOKIE_SECURE", False):
                with mock.patch.object(self.env.cfg, "PAYMENT_GATEWAY", "zarinpal"):
                    code, steps = self.run_section()
        self.assertEqual(steps["a7_prod_transport"]["status"], "fail")
        self.assertEqual(steps["a7_payment_config"]["status"], "fail")

    def test_selftest_does_not_create_sales_or_reservations(self):
        """The automatic diagnostics do not create business transactions."""
        tables = ("payments", "reservations", "food_orders", "tokens")
        before = {
            table: self.env.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in tables
        }
        self.run_section()
        after = {
            table: self.env.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in before
        }
        self.assertEqual(after, before)


if __name__ == "__main__":
    unittest.main()
