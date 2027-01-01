"""Unit tests for conservative changed-path CI selection."""
import unittest

from tools.ci_select_tests import (
    OWNER_AUDIT_REQUIRED_PATHS,
    OWNER_AUDIT_TESTS,
    requires_browser,
    select_test_specs,
    select_tests,
)


class TestCiTestSelection(unittest.TestCase):
    def setUp(self):
        self.available = {
            "tests.test_ci_test_selection",
            "tests.test_customer_username_auth",
            "tests.test_reservation_internet",
            "tests.test_cli_developer",
            "tests.test_documented_commands",
            "tests.test_run_tests_tool",
            "tests.test_units",
            "tests.test_selftest",
            "tests.test_reservations",
            "tests.test_reservation_internet",
            "tests.test_reservation_payment",
            "tests.test_refunds",
            "tests.test_portal_browser",
            "tests.test_site_browser",
            "tests.test_site_content",
            "tests.test_site_consistency",
            "tests.test_site_public_api",
            "tests.test_branch_isolation",
            "tests.test_input_hardening",
            "tests.test_security_rbac",
            "tests.test_security_review",
            "tests.test_web_helpers",
            "tests.test_web_supervisor",
            "tests.test_watchdog",
            "tests.test_routeros_limits",
            "tests.test_backup_restore",
            "tests.test_r12_migration_acceptance",
            "tests.test_guest_internet",
            "tests.test_waiting_connect",
            "tests.test_payment_hardening",
            "tests.test_wallet",
            "tests.test_reservation_wallet",
            "tests.test_cafe_tab",
            "tests.test_pricing_rules",
            "tests.test_token_brake_health",
            "tests.test_e2e_journeys",
            "tests.test_edge_case_regressions",
            "tests.test_live_payment_reuse",
            "tests.test_floor",
            "tests.test_seats",
            "tests.test_token_codes",
            "tests.test_telegram_staff_bot",
            "tests.test_installer_https",
            "tests.test_windows_scripts",
            "tests.test_worker_systemd_progress",
        }

    def test_cli_change_selects_cli_regressions(self):
        modules, full = select_tests(
            ["wifiyar/cli.py", "tests/test_cli_developer.py"], self.available
        )
        self.assertFalse(full)
        self.assertEqual(
            [
                "tests.test_cli_developer",
                "tests.test_documented_commands",
            ],
            modules,
        )

    def test_selector_tool_change_runs_its_own_regressions(self):
        modules, full = select_tests(["tools/ci_select_tests.py"], self.available)
        self.assertFalse(full)
        self.assertEqual(["tests.test_ci_test_selection"], modules)

    def test_changed_test_file_runs_directly(self):
        modules, full = select_tests(["tests/test_reservations.py"], self.available)
        self.assertFalse(full)
        self.assertEqual(["tests.test_reservations"], modules)

    def test_web_template_selects_browser_coverage(self):
        modules, full = select_tests(
            ["wifiyar/web/templates/portal/home.html"], self.available
        )
        self.assertFalse(full)
        self.assertIn("tests.test_portal_browser", modules)
        self.assertIn("tests.test_site_browser", modules)
        self.assertTrue(requires_browser(modules, full))

    def test_portal_sky_static_asset_selects_only_portal_browser_coverage(self):
        modules, full = select_tests(
            ["wifiyar/web/static/pisun-sky.js"], self.available
        )
        self.assertFalse(full)
        self.assertEqual(["tests.test_portal_browser"], modules)
        self.assertNotIn("tests.test_site_public_api", modules)
        self.assertTrue(requires_browser(modules, full))

    def test_public_site_selects_browser_coverage(self):
        modules, full = select_tests(
            ["site/pi-cafe-reservation/index.html"], self.available
        )
        self.assertFalse(full)
        self.assertEqual(
            [
                "tests.test_site_browser",
                "tests.test_site_consistency",
                "tests.test_site_content",
            ],
            modules,
        )
        self.assertNotIn("tests.test_site_public_api", modules)
        self.assertTrue(requires_browser(modules, full))

    def test_reservation_api_change_still_selects_public_api_regressions(self):
        modules, full = select_tests(
            ["wifiyar/web/api_reservations.py"], self.available
        )
        self.assertFalse(full)
        self.assertIn("tests.test_site_public_api", modules)

    def test_docs_and_workflow_changes_skip_product_tests(self):
        modules, full = select_tests(
            ["docs/BETA_MILESTONES_FA.md", ".github/workflows/main-pr-full-gate.yml"],
            self.available,
        )
        self.assertFalse(full)
        self.assertEqual([], modules)
        self.assertFalse(requires_browser(modules, full))

    def test_database_migrations_force_full_suite(self):
        modules, full = select_tests(
            ["wifiyar/migrations/0040_developer_staff_role.sql"], self.available
        )
        self.assertTrue(full)
        self.assertTrue(requires_browser(modules, full))

    def test_cafe_service_call_migration_selects_owning_regressions(self):
        modules, full = select_tests(
            ["wifiyar/migrations/0041_cafe_service_calls.sql"], self.available
        )
        self.assertFalse(full)
        self.assertEqual(
            [
                "tests.test_r12_migration_acceptance",
                "tests.test_site_public_api",
            ],
            modules,
        )
        self.assertFalse(requires_browser(modules, full))

    def test_owner_phone_index_migration_selects_auth_and_reservation_regressions(self):
        modules, full = select_tests(
            ["wifiyar/migrations/0042_owner_audit_indexes.sql"], self.available
        )
        self.assertFalse(full)
        self.assertEqual(
            ["tests.test_customer_username_auth", "tests.test_site_public_api"],
            modules
        )

    def test_telegram_totp_session_migration_selects_bot_regression(self):
        modules, full = select_tests(
            ["wifiyar/migrations/0044_telegram_totp_sessions.sql"], self.available
        )
        self.assertFalse(full)
        self.assertEqual(["tests.test_telegram_staff_bot"], modules)

    def test_reservation_connect_lease_migration_selects_owning_regression(self):
        modules, full = select_tests(
            ["wifiyar/migrations/0043_reservation_connect_leases.sql"], self.available
        )
        self.assertFalse(full)
        self.assertEqual(["tests.test_reservation_internet"], modules)

    def test_global_database_runtime_change_requires_full_suite(self):
        modules, full = select_tests(["wifiyar/db.py"], self.available)
        self.assertTrue(full)
        self.assertEqual(modules, [])

    def test_orders_service_selects_cashier_correction_regressions(self):
        modules, full = select_tests(["wifiyar/services/orders.py"], self.available)
        self.assertFalse(full)
        self.assertEqual(["tests.test_refunds"], modules)

    def test_plans_service_selects_discount_validation_regressions(self):
        modules, full = select_tests(["wifiyar/services/plans.py"], self.available)
        self.assertFalse(full)
        self.assertEqual(["tests.test_pricing_rules"], modules)

    def test_tab_service_selects_tab_api_and_receivables_regressions(self):
        modules, full = select_tests(["wifiyar/services/tab.py"], self.available)
        self.assertFalse(full)
        self.assertEqual(["tests.test_cafe_tab"], modules)

    def test_ledger_service_selects_journal_and_tab_regressions(self):
        modules, full = select_tests(["wifiyar/services/ledger.py"], self.available)
        self.assertFalse(full)
        self.assertEqual(["tests.test_cafe_tab", "tests.test_refunds"], modules)

    def test_health_change_selects_health_and_token_brake_regressions(self):
        modules, full = select_tests(["wifiyar/health.py"], self.available)
        self.assertFalse(full)
        self.assertIn("tests.test_token_brake_health", modules)

    def test_customer_api_selects_customer_and_tab_regressions(self):
        modules, full = select_tests(["wifiyar/web/api_customers.py"], self.available)
        self.assertFalse(full)
        self.assertIn("tests.test_cafe_tab", modules)
        self.assertIn("tests.test_customer_username_auth", modules)

    def test_catalog_api_selects_discount_regressions(self):
        modules, full = select_tests(["wifiyar/web/api_catalog.py"], self.available)
        self.assertFalse(full)
        self.assertIn("tests.test_pricing_rules", modules)

    def test_commerce_api_selects_sales_and_tab_regressions(self):
        modules, full = select_tests(["wifiyar/web/api_commerce.py"], self.available)
        self.assertFalse(full)
        self.assertIn("tests.test_refunds", modules)
        self.assertIn("tests.test_cafe_tab", modules)

    def test_dependency_changes_force_full_suite(self):
        _, full = select_tests(["requirements-lock.txt"], self.available)
        self.assertTrue(full)

    def test_shared_test_support_forces_full_suite(self):
        _, full = select_tests(["tests/support/web.py"], self.available)
        self.assertTrue(full)

    def test_unclassified_product_source_fails_safe(self):
        _, full = select_tests(["wifiyar/new_unmapped_module.py"], self.available)
        self.assertTrue(full)

    def test_unknown_tool_fails_safe(self):
        _, full = select_tests(["tools/new_ci_tool.py"], self.available)
        self.assertTrue(full)


    def test_web_module_uses_consolidated_regression_owners(self):
        modules, full = select_tests(["wifiyar/web/admin.py"], self.available)
        self.assertFalse(full)
        self.assertIn("tests.test_branch_isolation", modules)
        self.assertIn("tests.test_input_hardening", modules)
        self.assertIn("tests.test_web_supervisor", modules)
        self.assertIn("tests.test_watchdog", modules)
        self.assertNotIn("tests.test_api_branch_access", modules)
        self.assertNotIn("tests.test_api_input_checks", modules)
        self.assertNotIn("tests.test_web_liveness", modules)

    def test_routeros_module_uses_the_combined_selftest_suite(self):
        modules, full = select_tests(["wifiyar/routeros/adapter.py"], self.available)
        self.assertFalse(full)
        self.assertIn("tests.test_selftest", modules)
        self.assertNotIn("tests.test_selftest_alpha7", modules)
        self.assertNotIn("tests.test_selftest_vps", modules)

    def test_telegram_module_uses_the_combined_staff_bot_suite(self):
        modules, full = select_tests(["wifiyar/telegram.py"], self.available)
        self.assertFalse(full)
        self.assertIn("tests.test_telegram_staff_bot", modules)
        self.assertNotIn("tests.test_telegram_bot_fixes", modules)

    def test_alpha7_selftest_source_uses_the_consolidated_selftest_suite(self):
        modules, full = select_tests(["wifiyar/selftest_alpha7.py"], self.available)
        self.assertFalse(full)
        self.assertEqual(["tests.test_selftest"], modules)

    def test_android_is_handled_by_separate_workflow(self):
        modules, full = select_tests(
            ["android/app/src/main/SomeFile.kt"], self.available
        )
        self.assertFalse(full)
        self.assertEqual([], modules)

    def test_owner_audit_uses_named_cases_and_never_full_discovery(self):
        specs, blocked, reason = select_test_specs(OWNER_AUDIT_REQUIRED_PATHS)
        self.assertFalse(blocked)
        self.assertEqual(list(OWNER_AUDIT_TESTS), specs)
        self.assertIn("hard limit 100", reason)
        self.assertTrue(
            any("test_routeros_calls_never_run_inside_the_sqlite_writer_transaction" in x for x in specs)
        )
        self.assertTrue(
            any("test_recent_booking_limit_uses_indexed_normalized_contact_phone" in x for x in specs)
        )

    def test_global_database_fallback_is_blocked(self):
        specs, blocked, reason = select_test_specs(["wifiyar/db.py"])
        self.assertTrue(blocked)
        self.assertEqual([], specs)
        self.assertIn("full-suite discovery is disabled", reason)

if __name__ == "__main__":
    unittest.main()
