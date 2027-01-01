"""Unit tests for conservative changed-path CI selection."""
import unittest

from tools.ci_select_tests import requires_browser, select_tests


class TestCiTestSelection(unittest.TestCase):
    def setUp(self):
        self.available = {
            "tests.test_ci_test_selection",
            "tests.test_cli_developer",
            "tests.test_documented_commands",
            "tests.test_run_tests_tool",
            "tests.test_version",
            "tests.test_units",
            "tests.test_reservations",
            "tests.test_reservation_internet",
            "tests.test_portal_browser",
            "tests.test_site_browser",
            "tests.test_site_content",
            "tests.test_site_consistency",
            "tests.test_accessibility_audit",
            "tests.test_site_public_api",
            "tests.test_api_branch_access",
            "tests.test_web_helpers",
            "tests.test_routeros_limits",
            "tests.test_backup_restore",
            "tests.test_blueprint_registry",
            "tests.test_r12_migration_acceptance",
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
                "tests.test_accessibility_audit",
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
                "tests.test_blueprint_registry",
                "tests.test_r12_migration_acceptance",
                "tests.test_site_public_api",
            ],
            modules,
        )
        self.assertFalse(requires_browser(modules, full))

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

    def test_android_is_handled_by_separate_workflow(self):
        modules, full = select_tests(
            ["android/app/src/main/SomeFile.kt"], self.available
        )
        self.assertFalse(full)
        self.assertEqual([], modules)


if __name__ == "__main__":
    unittest.main()
