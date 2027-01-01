"""Regression tests for conservative changed-path domain-group selection."""
import unittest

from tests.groups import GROUP_MODULES
from tools.ci_classify_docs_only import (
    classify_changed_paths,
    extract_changed_paths,
    is_documentation_path,
)
from tools.ci_select_tests import (
    OWNER_AUDIT_REQUIRED_PATHS,
    OWNER_AUDIT_TESTS,
    POST_AUDIT_REQUIRED_PATHS,
    POST_AUDIT_ALLOWED_PATHS,
    POST_AUDIT_TESTS,
    requires_browser,
    select_test_specs,
    select_tests,
    specs_require_browser,
)


class TestCiTestSelection(unittest.TestCase):
    def setUp(self):
        self.available = set(GROUP_MODULES.values())

    def test_cli_change_selects_only_the_cli_group(self):
        groups, blocked = select_tests(["wifiyar/cli.py"], self.available)
        self.assertFalse(blocked)
        self.assertEqual(["tests.groups.cli"], groups)

    def test_selector_tool_change_selects_test_tooling_group(self):
        groups, blocked = select_tests(["tools/ci_select_tests.py"], self.available)
        self.assertFalse(blocked)
        self.assertEqual(["tests.groups.tooling"], groups)

    def test_portal_benchmark_change_selects_only_tooling_group(self):
        groups, blocked = select_tests(
            ["tools/benchmark_portal.py"], self.available
        )
        self.assertFalse(blocked)
        self.assertEqual(["tests.groups.tooling"], groups)

    def test_changed_test_file_selects_its_domain_owner(self):
        groups, blocked = select_tests(["tests/test_reservations.py"], self.available)
        self.assertFalse(blocked)
        self.assertEqual(["tests.groups.reservation_lifecycle"], groups)

    def test_nested_beta_simulation_test_file_selects_its_domain_owner(self):
        groups, blocked = select_tests(
            ["tests/beta_simulation/test_infrastructure_simulations.py"],
            self.available,
        )
        self.assertFalse(blocked)
        self.assertEqual(["tests.groups.beta_simulation"], groups)

    def test_nested_chr_test_file_selects_its_domain_owner(self):
        groups, blocked = select_tests(
            ["tests/chr_integration/test_chr_adapter.py"], self.available
        )
        self.assertFalse(blocked)
        self.assertEqual(["tests.groups.chr_integration"], groups)

    def test_group_module_change_selects_registry_validation_only(self):
        groups, blocked = select_tests(["tests/groups/reservation_payments.py"], self.available)
        self.assertFalse(blocked)
        self.assertEqual(["tests.groups.tooling"], groups)

    def test_group_loader_change_selects_tooling_registry_checks(self):
        groups, blocked = select_tests(["tests/groups/_suite.py"], self.available)
        self.assertFalse(blocked)
        self.assertEqual(["tests.groups.tooling"], groups)

    def test_web_template_selects_only_browser_and_content_groups(self):
        groups, blocked = select_tests(
            ["wifiyar/web/templates/portal/home.html"], self.available
        )
        self.assertFalse(blocked)
        self.assertEqual(
            ["tests.groups.portal_routes"], groups
        )
        self.assertTrue(requires_browser(groups, blocked))

    def test_portal_sky_static_asset_selects_only_browser_group(self):
        groups, blocked = select_tests(
            ["wifiyar/web/static/pisun-sky.js"], self.available
        )
        self.assertFalse(blocked)
        self.assertEqual(["tests.groups.cafe_public_site"], groups)
        self.assertNotIn("tests.groups.customer_public_api", groups)
        self.assertTrue(specs_require_browser(groups))

    def test_public_site_content_change_selects_dedicated_cafe_site_group(self):
        groups, blocked = select_tests(
            ["site/pi-cafe-reservation/index.html"], self.available
        )
        self.assertFalse(blocked)
        self.assertEqual(
            ["tests.groups.cafe_public_site"], groups
        )
        self.assertNotIn("tests.groups.customer_public_api", groups)
        self.assertNotIn("tests.groups.reservation_lifecycle", groups)

    def test_reservation_api_change_selects_api_and_lifecycle_groups(self):
        groups, blocked = select_tests(
            ["wifiyar/web/api_reservations.py"], self.available
        )
        self.assertFalse(blocked)
        self.assertEqual(
            ["tests.groups.customer_public_api", "tests.groups.reservation_lifecycle"], groups
        )
        self.assertFalse(specs_require_browser(groups))

    def test_customer_api_change_selects_its_dedicated_group(self):
        groups, blocked = select_tests(
            ["wifiyar/web/api_customers.py"], self.available
        )
        self.assertFalse(blocked)
        self.assertEqual(["tests.groups.customer_api"], groups)

    def test_catalog_api_change_selects_cafe_operations_only(self):
        groups, blocked = select_tests(
            ["wifiyar/web/api_catalog.py"], self.available
        )
        self.assertFalse(blocked)
        self.assertEqual(["tests.groups.cafe_operations"], groups)

    def test_commerce_api_change_selects_its_dedicated_group(self):
        groups, blocked = select_tests(
            ["wifiyar/web/api_commerce.py"], self.available
        )
        self.assertFalse(blocked)
        self.assertEqual(["tests.groups.ledger_commerce"], groups)

    def test_auth_api_change_selects_identity_group_only(self):
        groups, blocked = select_tests(["wifiyar/web/api_auth.py"], self.available)
        self.assertFalse(blocked)
        self.assertEqual(["tests.groups.identity"], groups)

    def test_docs_and_workflow_changes_skip_product_tests(self):
        groups, blocked = select_tests(
            ["docs/BETA_MILESTONES_FA.md", ".github/workflows/main-pr-full-gate.yml"],
            self.available,
        )
        self.assertFalse(blocked)
        self.assertEqual([], groups)
        self.assertFalse(requires_browser(groups, blocked))

    def test_unmapped_database_migration_is_blocked_before_discovery(self):
        groups, blocked = select_tests(
            ["wifiyar/migrations/0040_developer_staff_role.sql"], self.available
        )
        self.assertTrue(blocked)
        self.assertEqual([], groups)
        self.assertFalse(requires_browser(groups, blocked))

    def test_isolated_migration_selects_only_its_owning_groups(self):
        groups, blocked = select_tests(
            ["wifiyar/migrations/0041_cafe_service_calls.sql"], self.available
        )
        self.assertFalse(blocked)
        self.assertEqual(
            ["tests.groups.reservation_lifecycle"], groups
        )

    def test_owner_phone_index_migration_selects_identity_and_api_groups(self):
        groups, blocked = select_tests(
            ["wifiyar/migrations/0042_owner_audit_indexes.sql"], self.available
        )
        self.assertFalse(blocked)
        self.assertEqual(
            ["tests.groups.customer_public_api", "tests.groups.identity"], groups
        )

    def test_telegram_totp_migration_selects_telegram_group(self):
        groups, blocked = select_tests(
            ["wifiyar/migrations/0044_telegram_totp_sessions.sql"], self.available
        )
        self.assertFalse(blocked)
        self.assertEqual(["tests.groups.telegram"], groups)

    def test_reservation_connect_lease_migration_selects_network_group(self):
        groups, blocked = select_tests(
            ["wifiyar/migrations/0043_reservation_connect_leases.sql"], self.available
        )
        self.assertFalse(blocked)
        self.assertEqual(["tests.groups.reservation_connectivity"], groups)

    def test_global_database_runtime_change_is_blocked_not_expanded(self):
        groups, blocked = select_tests(["wifiyar/db.py"], self.available)
        self.assertTrue(blocked)
        self.assertEqual([], groups)

    def test_order_service_selects_payment_lifecycle_group(self):
        groups, blocked = select_tests(["wifiyar/services/orders.py"], self.available)
        self.assertFalse(blocked)
        self.assertEqual(
            ["tests.groups.ledger_commerce"],
            groups,
        )

    def test_plans_service_selects_cafe_operations_group(self):
        groups, blocked = select_tests(["wifiyar/services/plans.py"], self.available)
        self.assertFalse(blocked)
        self.assertEqual(["tests.groups.cafe_operations"], groups)

    def test_tab_service_selects_customer_api_group(self):
        groups, blocked = select_tests(["wifiyar/services/tab.py"], self.available)
        self.assertFalse(blocked)
        self.assertEqual(["tests.groups.customer_api"], groups)

    def test_ledger_service_selects_sales_and_payments_groups(self):
        groups, blocked = select_tests(["wifiyar/services/ledger.py"], self.available)
        self.assertFalse(blocked)
        self.assertEqual(
            ["tests.groups.ledger_commerce"],
            groups,
        )

    def test_reservations_service_avoids_unrelated_network_and_browser_groups(self):
        groups, blocked = select_tests(
            ["wifiyar/services/reservations.py"], self.available
        )
        self.assertFalse(blocked)
        self.assertEqual(
            ["tests.groups.reservation_lifecycle"], groups
        )
        self.assertFalse(specs_require_browser(groups))

    def test_health_change_selects_service_runtime_group(self):
        groups, blocked = select_tests(["wifiyar/health.py"], self.available)
        self.assertFalse(blocked)
        self.assertEqual(["tests.groups.service_runtime"], groups)

    def test_customer_auth_source_selects_only_identity_and_authorization(self):
        groups, blocked = select_tests(
            ["wifiyar/services/accounts.py"], self.available
        )
        self.assertFalse(blocked)
        self.assertEqual(
            ["tests.groups.customer_api"],
            groups,
        )

    def test_payment_source_selects_payment_group(self):
        groups, blocked = select_tests(
            ["wifiyar/payments/service.py"], self.available
        )
        self.assertFalse(blocked)
        self.assertEqual(
            ["tests.groups.reservation_payments"],
            groups,
        )

    def test_routeros_source_selects_routeros_group(self):
        groups, blocked = select_tests(
            ["wifiyar/routeros/adapter.py"], self.available
        )
        self.assertFalse(blocked)
        self.assertEqual(
            ["tests.groups.router_protocol"], groups
        )

    def test_telegram_source_selects_telegram_group(self):
        groups, blocked = select_tests(["wifiyar/telegram.py"], self.available)
        self.assertFalse(blocked)
        self.assertEqual(["tests.groups.telegram"], groups)

    def test_deployment_files_select_deployment_group(self):
        groups, blocked = select_tests(["deploy/install-server.sh"], self.available)
        self.assertFalse(blocked)
        self.assertEqual(["tests.groups.deployment"], groups)

    def test_dependency_changes_are_blocked_for_explicit_narrowing(self):
        groups, blocked = select_tests(["requirements-lock.txt"], self.available)
        self.assertTrue(blocked)
        self.assertEqual([], groups)

    def test_shared_test_support_is_blocked_not_expanded(self):
        groups, blocked = select_tests(["tests/support/web.py"], self.available)
        self.assertTrue(blocked)
        self.assertEqual([], groups)

    def test_unclassified_product_source_fails_safe(self):
        groups, blocked = select_tests(["wifiyar/new_unmapped_module.py"], self.available)
        self.assertTrue(blocked)
        self.assertEqual([], groups)

    def test_unknown_tool_fails_safe(self):
        groups, blocked = select_tests(["tools/new_ci_tool.py"], self.available)
        self.assertTrue(blocked)
        self.assertEqual([], groups)

    def test_android_is_handled_by_separate_workflow(self):
        groups, blocked = select_tests(["android/app/src/main/SomeFile.kt"], self.available)
        self.assertFalse(blocked)
        self.assertEqual([], groups)

    def test_post_audit_bundle_selects_named_regressions_within_the_hard_limit(self):
        specs, blocked, reason = select_test_specs(POST_AUDIT_REQUIRED_PATHS | {
            "docs/PORTAL_FA.md", "docs/TELEGRAM_BOT_FA.md", "docs/SERVER_INSTALL_FA.md",
            "docs/CI_TESTING_POLICY.md", "docs/POST_AUDIT_HARDENING_2027-01-02.md",
            "CHANGELOG.md", "STATUS.md",
        })
        self.assertFalse(blocked)
        self.assertEqual(list(POST_AUDIT_TESTS), specs)
        self.assertIn("hard limit 100", reason)
        self.assertLessEqual(len(specs), 100)
        expected_fragments = (
            "test_totp_step_claim_is_atomic_across_sqlite_connections",
            "test_missing_encrypted_totp_secret_fails_closed_without_a_500",
            "test_signed_in_portal_entry_does_not_fill_empty_session_fields_from_url",
            "test_codes_survive_a_crash_between_sale_and_send",
            "test_the_buying_browser_gets_a_key_and_the_order_records_it",
            "test_the_buying_browser_still_claims_without_a_phone",
            "test_another_browser_with_the_same_mac_gets_nothing",
            "test_a_wrong_or_forged_key_gives_nothing",
            "test_the_same_key_on_another_mac_is_not_enough",
            "test_with_a_phone_on_record_the_phone_is_the_proof_even_from_another_browser",
            "test_verifier_rejects_traversal_absolute_special_and_case_collision_entries",
            "test_sensitive_environment_directories_are_not_packaged_or_accepted",
        )
        selected_text = "\n".join(specs)
        for fragment in expected_fragments:
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, selected_text)
        self.assertNotIn("test_another_browser_cannot_claim_with_mac_and_phone_alone", selected_text)

    def test_partial_or_unknown_post_audit_bundle_stays_blocked(self):
        for changed in (
            {"wifiyar/config.py", "wifiyar/services/accounts.py"},
            POST_AUDIT_REQUIRED_PATHS | {"wifiyar/unreviewed_new_module.py"},
        ):
            with self.subTest(changed_count=len(changed)):
                specs, blocked, reason = select_test_specs(changed)
                self.assertTrue(blocked)
                self.assertEqual([], specs)
                self.assertIn("BLOCKED", reason)

    def test_owner_audit_uses_exact_named_cases_and_never_full_discovery(self):
        specs, blocked, reason = select_test_specs(OWNER_AUDIT_REQUIRED_PATHS)
        self.assertFalse(blocked)
        self.assertEqual(list(OWNER_AUDIT_TESTS), specs)
        self.assertIn("hard limit 100", reason)
        self.assertTrue(
            any("test_routeros_calls_never_run_inside_the_sqlite_writer_transaction" in x for x in specs)
        )

    def test_browser_install_is_not_requested_for_a_blocked_full_suite(self):
        self.assertFalse(requires_browser([], True))


class TestDocsOnlyFastPath(unittest.TestCase):
    def setUp(self):
        self.available = set(GROUP_MODULES.values())

    def test_classifier_tool_change_selects_tooling_group(self):
        groups, blocked = select_tests(
            ["tools/ci_classify_docs_only.py"], self.available
        )
        self.assertFalse(blocked)
        self.assertEqual(["tests.groups.tooling"], groups)

    def test_paginated_github_file_response_is_flattened(self):
        payload = [
            [{"filename": "docs/guide.md"}],
            [{"filename": "README.md"}],
        ]
        self.assertEqual(
            ["docs/guide.md", "README.md"],
            extract_changed_paths(payload),
        )

    def test_single_page_github_file_response_is_supported(self):
        payload = [{"filename": "docs/guide.md"}]
        self.assertEqual(["docs/guide.md"], extract_changed_paths(payload))

    def test_markdown_under_docs_and_root_is_documentation_only(self):
        paths = ["docs/CI_TESTING_POLICY.md", "README.md"]
        self.assertEqual(
            (True, "all changed paths are documentation files"),
            classify_changed_paths(paths, expected_count=2),
        )

    def test_documentation_assets_under_docs_are_allowed(self):
        self.assertTrue(is_documentation_path("docs/images/architecture.svg"))
        self.assertTrue(is_documentation_path("docs/reference.pdf"))

    def test_code_or_workflow_mixed_with_docs_uses_normal_checks(self):
        docs_only, reason = classify_changed_paths(
            ["docs/guide.md", ".github/workflows/main-pr-full-gate.yml"],
            expected_count=2,
        )
        self.assertFalse(docs_only)
        self.assertIn("non-documentation", reason)

    def test_nested_markdown_outside_docs_is_not_assumed_to_be_documentation(self):
        self.assertFalse(is_documentation_path("tests/groups/notes.md"))
        self.assertFalse(is_documentation_path("tools/notes.md"))

    def test_unknown_file_types_under_docs_use_normal_checks(self):
        self.assertFalse(is_documentation_path("docs/build_docs.py"))
        self.assertFalse(is_documentation_path("docs/settings.yml"))

    def test_incomplete_changed_file_list_fails_closed(self):
        docs_only, reason = classify_changed_paths(
            ["README.md"], expected_count=2
        )
        self.assertFalse(docs_only)
        self.assertIn("incomplete", reason)

    def test_empty_changed_file_list_fails_closed(self):
        docs_only, reason = classify_changed_paths([], expected_count=0)
        self.assertFalse(docs_only)
        self.assertIn("incomplete", reason)

    def test_duplicate_paths_fall_back_to_normal_checks(self):
        docs_only, reason = classify_changed_paths(
            ["README.md", "README.md"], expected_count=2
        )
        self.assertFalse(docs_only)
        self.assertIn("duplicate", reason)

    def test_traversal_paths_are_never_documentation_only(self):
        self.assertFalse(is_documentation_path("docs/../tools/check.py"))

    def test_malformed_github_file_records_are_rejected(self):
        with self.assertRaises(ValueError):
            extract_changed_paths([[{"status": "modified"}]])

    def test_unhashable_malformed_paths_fail_closed(self):
        docs_only, reason = classify_changed_paths(
            [["README.md"]], expected_count=1
        )
        self.assertFalse(docs_only)
        self.assertIn("malformed", reason)


if __name__ == "__main__":
    unittest.main()
