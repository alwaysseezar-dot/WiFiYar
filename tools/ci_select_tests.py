"""Select focused domain-group suites for changed-path PR validation.

Every selected domain group is expanded by unittest's load_tests protocol,
then preflighted by tools/run_bounded_tests.py before any test executes.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.groups import (
    BROWSER_GROUPS,
    GROUP_MODULES,
    MODULE_TO_GROUP,
    modules_for_group,
)

def _group(name: str) -> str:
    return GROUP_MODULES[name]

CLI_TESTS = (_group("cli"),)
AUTH_TESTS = (_group("identity"),)
WEB_COMMON_TESTS = ()
PORTAL_TESTS = (_group("portal_routes"),)
TEMPLATE_TESTS = (_group("portal_routes"),)
ROUTEROS_TESTS = (_group("router_protocol"),)
PAYMENT_TESTS = (_group("reservation_payments"),)
NETWORK_TESTS = (_group("reservation_connectivity"),)
INFRA_TESTS = (_group("backup_configuration"), _group("service_runtime"))
SITE_TESTS = (_group("cafe_public_site"),)
MIGRATION_TESTS = {
    "0041_cafe_service_calls.sql": (_group("reservation_lifecycle"),),
    "0042_owner_audit_indexes.sql": (_group("identity"), _group("customer_public_api")),
    "0043_reservation_connect_leases.sql": (_group("reservation_connectivity"),),
    "0044_telegram_totp_sessions.sql": (_group("telegram"),),
}
DEPLOY_TESTS = (_group("deployment"),)
SERVICE_TESTS = {
    "accounts": (_group("customer_api"),),
    "orders": (_group("ledger_commerce"),),
    "plans": (_group("cafe_operations"),),
    "tab": (_group("customer_api"),),
    "ledger": (_group("ledger_commerce"),),
    "reservations": (_group("reservation_lifecycle"),),
    "seats": (_group("floor_seating"),),
    "food": (_group("ledger_commerce"),),
    "pricing": (_group("cafe_operations"),),
    "credits": (_group("ledger_commerce"),),
    "network": (_group("reservation_connectivity"),),
    "rsv_internet": (_group("reservation_connectivity"),),
}
OWNER_AUDIT_REQUIRED_PATHS = frozenset({
    "wifiyar/db.py",
    "wifiyar/migrations/0042_owner_audit_indexes.sql",
    "wifiyar/migrations/0043_reservation_connect_leases.sql",
    "wifiyar/migrations/0044_telegram_totp_sessions.sql",
})

POST_AUDIT_REQUIRED_PATHS = frozenset({
    "wifiyar/config.py",
    "wifiyar/services/accounts.py",
    "wifiyar/services/guest.py",
    "wifiyar/services/ledger.py",
    "wifiyar/services/orders.py",
    "wifiyar/telegram.py",
    "wifiyar/audit.py",
    "wifiyar/payments/common.py",
    "wifiyar/payments/verification.py",
    "wifiyar/web/__init__.py",
    "wifiyar/web/portal.py",
    "wifiyar/selftest.py",
    "tools/make_release.py",
    "tools/ci_select_tests.py",
    "deploy/install-server.sh",
    "deploy/nginx.conf",
    "windows/Load-Env.ps1",
    "tests/test_ci_test_selection.py",
    "tests/test_env_file.py",
    "tests/test_login_lock.py",
    "tests/test_guest_internet.py",
    "tests/test_v5_9_31.py",
    "tests/test_token_codes.py",
    "tests/test_tokens.py",
    "tests/test_payment_hardening.py",
    "tests/test_telegram_staff_bot.py",
    "tests/test_audit_backup_anchor.py",
    "tests/test_money_rules.py",
    "tests/test_make_release.py",
    "tests/test_coverage_gaps.py",
})
POST_AUDIT_ALLOWED_PATHS = POST_AUDIT_REQUIRED_PATHS | frozenset({
    "docs/PORTAL_FA.md",
    "docs/TELEGRAM_BOT_FA.md",
    "docs/SERVER_INSTALL_FA.md",
    "docs/CI_TESTING_POLICY.md",
    "docs/POST_AUDIT_HARDENING_2027-01-02.md",
    "CHANGELOG.md",
    "STATUS.md",
})

POST_AUDIT_TESTS = (
    "tests.test_ci_test_selection",
    "tests.test_env_file.TestEnvFile.test_a_master_key_with_lost_padding_is_accepted",
    "tests.test_env_file.TestEnvFile.test_a_secret_containing_space_hash_is_not_truncated",
    "tests.test_env_file.TestEnvFile.test_fixed_format_identifiers_keep_comment_stripping",
    "tests.test_env_file.TestEnvFile.test_load_env_script_strips_trailing_comments",
    "tests.test_login_lock.LoginLock.test_a_totp_code_cannot_be_replayed",
    "tests.test_login_lock.LoginLock.test_totp_step_claim_is_atomic_across_sqlite_connections",
    "tests.test_login_lock.LoginLock.test_missing_encrypted_totp_secret_fails_closed_without_a_500",
    "tests.test_login_lock.LoginLock.test_totp_disable_retains_the_claimed_step",
    "tests.test_audit_backup_anchor.AuditBackupAnchor.test_phone_like_keys_are_redacted_from_audit_details",
    "tests.test_audit_backup_anchor.AuditBackupAnchor.test_customer_actor_name_is_never_the_raw_phone",
    "tests.test_audit_backup_anchor.AuditBackupAnchor.test_customer_login_audit_name_is_never_the_raw_phone",
    (
        "tests.test_payment_hardening."
        "TestStatusIsOnlyAHint.test_repeated_callback_hits_ask_the_gateway_at_most_thrice_a_minute"
    ),
    (
        "tests.test_payment_hardening."
        "TestStatusIsOnlyAHint.test_throttled_callback_still_reschedules_an_expired_review_payment"
    ),
    (
        "tests.test_payment_hardening."
        "TestStatusIsOnlyAHint.test_duplicate_gateway_transaction_is_flagged_not_a_500"
    ),
    (
        "tests.test_payment_hardening."
        "TestStatusIsOnlyAHint.test_unrelated_payment_error_is_not_misclassified_as_duplicate_transaction"
    ),
    "tests.test_v5_9_31.TestClaimKey.test_the_buying_browser_gets_a_key_and_the_order_records_it",
    "tests.test_v5_9_31.TestClaimKey.test_the_buying_browser_still_claims_without_a_phone",
    "tests.test_v5_9_31.TestClaimKey.test_another_browser_with_the_same_mac_gets_nothing",
    "tests.test_v5_9_31.TestClaimKey.test_a_wrong_or_forged_key_gives_nothing",
    "tests.test_v5_9_31.TestClaimKey.test_the_same_key_on_another_mac_is_not_enough",
    "tests.test_v5_9_31.TestClaimKey.test_legacy_plaintext_claim_keys_remain_usable",
    (
        "tests.test_v5_9_31."
        "TestPhoneStillWorks.test_with_a_phone_on_record_the_phone_is_the_proof_even_from_another_browser"
    ),
    "tests.test_guest_internet.TestFlow.test_idempotent_checkout_retry_restores_the_original_claim_cookie",
    (
        "tests.test_token_codes."
        "TestRegressions.test_signed_in_portal_entry_does_not_fill_empty_session_fields_from_url"
    ),
    (
        "tests.test_token_codes."
        "TestRegressions.test_signed_in_portal_entry_keeps_the_sessions_own_mac_and_origin"
    ),
    "tests.test_token_codes.TestRegressions.test_expired_token_flip_is_committed_not_rolled_back",
    "tests.test_token_codes.TestRegressions.test_registration_duplicates_share_one_generic_message",
    "tests.test_token_codes.TestRegressions.test_register_surfaces_unrelated_integrity_errors_loudly",
    "tests.test_money_rules.Money.test_branch_reports_include_shared_null_branch_entries",
    "tests.test_tokens.TestTokenDeadline.test_token_unusable_after_deadline_and_marked_expired",
    (
        "tests.test_telegram_staff_bot."
        "TestSalesEnabled.test_sale_rolls_back_if_encrypted_code_stash_cannot_be_written"
    ),
    "tests.test_telegram_staff_bot.TestSalesEnabled.test_codes_survive_a_crash_between_sale_and_send",
    (
        "tests.test_telegram_staff_bot."
        "TestSalesEnabled.test_one_transient_send_failure_cannot_consume_a_committed_sale"
    ),
    "tests.test_make_release.TestVerify.test_secret_bearing_names_are_forbidden_and_the_template_is_not",
    "tests.test_make_release.TestVerify.test_symlinked_source_files_are_not_followed_into_a_release",
    "tests.test_make_release.TestVerify.test_verifier_rejects_a_symlink_entry_even_with_a_harmless_name",
    (
        "tests.test_make_release."
        "TestVerify.test_verifier_rejects_traversal_absolute_special_and_case_collision_entries"
    ),
    "tests.test_make_release.TestVerify.test_sensitive_environment_directories_are_not_packaged_or_accepted",
    "tests.test_coverage_gaps.TestStaffPasswordReset.test_a_reset_sets_a_forced_change_and_ends_old_sessions",
)
OWNER_AUDIT_TESTS = (
    "tests.test_ci_test_selection",
    "tests.test_bounded_test_runner",
    "tests.test_run_tests_tool",
    "tests.test_db_connection.DatabaseConnectionTests.test_file_database_uses_wal_and_full_synchronous",
    "tests.test_db_connection.DatabaseConnectionTests.test_busy_timeout_is_configured_by_sqlite_connect",
    "tests.test_backup_restore.BackupRestoreRehearsalTests.test_backup_verification_registers_functions_used_by_expression_indexes",
    "tests.test_backup_restore.BackupRestoreRehearsalTests.test_manifest_replace_failure_leaves_no_partial_sidecar_or_temp_file",
    "tests.test_reservation_internet.TestUsageInsideTheWindow.test_routeros_calls_never_run_inside_the_sqlite_writer_transaction",
    "tests.test_reservation_internet.TestWindowGrant.test_confirmed_booking_gets_exactly_one_window_grant",
    "tests.test_site_public_api.TestGuestPhoneRateLimit.test_recent_booking_limit_uses_indexed_normalized_contact_phone",
    "tests.test_site_public_api.TestGuestRequests.test_abuse_limits",
    "tests.test_site_public_api.TestGuestRequests.test_idempotent_guest_replay_is_allowed_at_the_open_request_cap",
    "tests.test_telegram_staff_bot.TestAccessAndOnboarding.test_password_change_and_required_totp_gate_private_bot_commands_and_buttons",
    "tests.test_telegram_staff_bot.TestAccessAndOnboarding.test_enabled_totp_is_enforced_even_when_role_is_not_required",
    "tests.test_telegram_staff_bot.TestReservationsViaBotAndGroup.test_group_buttons_need_a_mapped_staff_member_with_the_role",
    "tests.test_refunds.TestDueRefund.test_cashier_cannot_correct_an_own_sale_after_the_shift_closes",
    "tests.test_customer_username_auth.CustomerUsernameAuth.test_iranian_phone_formats_are_canonical_and_legacy_duplicates_fail_closed",
    "tests.test_pricing_rules.TestWhoCanEdit.test_global_discount_with_nonexistent_plan_returns_validation_error_not_500",
    "tests.test_cafe_tab.TestTabPanelAndApi.test_api_key_and_customer_views",
    "tests.test_cafe_tab.TestTabPanelAndApi.test_receivables_total_is_exact_even_when_the_debtor_list_is_limited",
    "tests.test_router_update.TestRouterUpdate.test_adapter_pool_rebuilds_cached_transport_after_db_connection_update",
    "tests.test_v5_9_20.TestRouterSocketIsSerialized.test_pool_builds_one_adapter_per_router_even_when_threads_race",
    "tests.test_token_brake_health.TokenBrakeHealth.test_corrupt_persisted_health_detail_degrades_instead_of_crashing",
    "tests.test_windows_scripts.TestScriptStructure.test_autostart_defaults_to_loopback_and_requires_explicit_lan_opt_in",
)
TOOL_TESTS = {
    "ci_select_tests.py": (_group("tooling"),),
    "ci_classify_docs_only.py": (_group("tooling"),),
    "check_code.py": (_group("tooling"),),
    "reflow.py": (_group("tooling"),),
    "audit_historical_archives.py": (_group("request_hardening"),),
    "benchmark_portal.py": (_group("tooling"),),
    "run_tests.py": (_group("tooling"),),
    "run_bounded_tests.py": (_group("tooling"),),
}

def available_test_modules(root: Path = ROOT) -> set[str]:
    """Return concrete unittest modules in this checkout."""
    return {
        ".".join(path.relative_to(root).with_suffix("").parts)
        for path in (root / "tests").rglob("test_*.py")
    }

def available_test_groups() -> set[str]:
    """Return the registered group entrypoints."""
    return set(GROUP_MODULES.values())

def _add_existing(
    selected: set[str], available: set[str], candidates: Iterable[str]
) -> bool:
    matches = set(candidates).intersection(available)
    selected.update(matches)
    return bool(matches)

def _same_name_group(path: str, available: set[str]) -> set[str]:
    if path.startswith("tests/") and path.endswith(".py"):
        module = "tests." + path[len("tests/"):-3].replace("/", ".")
    else:
        module = "tests.test_" + PurePosixPath(path).stem
    owner = MODULE_TO_GROUP.get(module)
    if owner is None:
        return set()
    candidate = GROUP_MODULES[owner]
    return {candidate} if candidate in available else set()

def select_test_specs(changed_paths):
    """Return explicit bounded group/case specs, or block unclassified changes."""
    changed = {path.replace("\\", "/").removeprefix("./") for path in changed_paths if path}
    if (
        POST_AUDIT_REQUIRED_PATHS.issubset(changed)
        and changed.issubset(POST_AUDIT_ALLOWED_PATHS)
    ):
        return list(POST_AUDIT_TESTS), False, "post-audit named regression cases; hard limit 100"
    if OWNER_AUDIT_REQUIRED_PATHS.issubset(changed):
        return list(OWNER_AUDIT_TESTS), False, "owner-audit named cases; hard limit 100"
    groups, broad = select_tests(changed)
    if broad:
        return [], True, "BLOCKED: unmapped/broad changes; full-suite discovery is disabled"
    return groups, False, (
        "focused domain groups; exact case-count preflight required"
        if groups else "no Python product tests selected"
    )

def specs_require_browser(specs):
    return any(spec in {GROUP_MODULES[name] for name in BROWSER_GROUPS} for spec in specs)

def select_tests(
    changed_paths: Iterable[str],
    available_modules: set[str] | None = None,
) -> tuple[list[str], bool]:
    """Return (focused domain-group entrypoints, broad/unmapped change flag)."""
    available = available_modules if available_modules is not None else available_test_groups()
    selected: set[str] = set()
    full_suite = False

    for raw_path in changed_paths:
        path = raw_path.replace("\\", "/").removeprefix("./")
        if not path:
            continue

        if path.startswith("wifiyar/migrations/"):
            migration_groups = MIGRATION_TESTS.get(PurePosixPath(path).name)
            if migration_groups is None or not _add_existing(selected, available, migration_groups):
                full_suite = True
            continue

        if path in {
            "requirements-lock.txt", "requirements.txt", "pyproject.toml",
            "setup.py", "setup.cfg", "wifiyar/db.py", "wifiyar/config.py",
            "wifiyar/settings.py", "wifiyar/util.py", "wifiyar/__init__.py",
        }:
            full_suite = True
            continue

        if path.startswith("tests/groups/") and path.endswith(".md"):
            continue

        if path.startswith("tests/groups/"):
            # Group membership/loader changes are metadata changes: the tooling
            # suite verifies every group can be imported, has one owner per
            # concrete module and stays within the 100-case ceiling. It does not
            # execute every domain suite just because its wrapper changed.
            if not _add_existing(selected, available, (_group("tooling"),)):
                full_suite = True
            continue

        if path.startswith("tests/"):
            if (
                path == "tests/__init__.py"
                or path.startswith("tests/support/")
                or path.startswith("tests/fixtures/")
            ):
                full_suite = True
            elif path.endswith(".py") and PurePosixPath(path).name.startswith("test_"):
                matches = _same_name_group(path, available)
                if matches:
                    selected.update(matches)
                else:
                    full_suite = True
            elif path.endswith(".py"):
                full_suite = True
            continue

        if path.startswith((".github/", "docs/")) or path.endswith(".md"):
            continue
        if path.startswith("android/"):
            continue

        if path == "wifiyar/cli.py":
            if not _add_existing(selected, available, CLI_TESTS):
                full_suite = True
            continue

        if path.startswith("wifiyar/routeros/") or path in {"wifiyar/routers.py", "wifiyar/network.py"}:
            if not _add_existing(selected, available, ROUTEROS_TESTS):
                full_suite = True
            continue

        if path.startswith("wifiyar/payments/"):
            if not _add_existing(selected, available, PAYMENT_TESTS):
                full_suite = True
            continue

        if path.startswith("wifiyar/sync/"):
            if not _add_existing(selected, available, NETWORK_TESTS):
                full_suite = True
            continue

        if path == "wifiyar/web/static/pisun-sky.js":
            if not _add_existing(selected, available, (_group("cafe_public_site"),)):
                full_suite = True
            continue

        if path.startswith("wifiyar/web/"):
            if path.startswith("wifiyar/web/templates/"):
                candidates = TEMPLATE_TESTS
            elif path == "wifiyar/web/api_customers.py":
                candidates = (_group("customer_api"),)
            elif path == "wifiyar/web/api_catalog.py":
                candidates = (_group("cafe_operations"),)
            elif path == "wifiyar/web/api_commerce.py":
                candidates = (_group("ledger_commerce"),)
            elif path == "wifiyar/web/api_reservations.py":
                candidates = (_group("customer_public_api"), _group("reservation_lifecycle"))
            elif path == "wifiyar/web/portal.py":
                candidates = PORTAL_TESTS
            elif path == "wifiyar/web/seats.py":
                candidates = (_group("floor_seating"),)
            elif path.endswith("/auth.py") or path.endswith("/api_auth.py"):
                candidates = AUTH_TESTS
            else:
                candidates = _same_name_group(path, available)
            if not candidates or not _add_existing(selected, available, candidates):
                full_suite = True
            continue

        if path.startswith("wifiyar/services/"):
            candidates = set(SERVICE_TESTS.get(PurePosixPath(path).stem, ()))
            candidates.update(_same_name_group(path, available))
            if not _add_existing(selected, available, candidates):
                full_suite = True
            continue

        if path.startswith("wifiyar/"):
            if path in {
                "wifiyar/health.py", "wifiyar/watchdog.py", "wifiyar/worker.py", "wifiyar/systemd_notify.py"
            }:
                if not _add_existing(selected, available, (_group("service_runtime"),)):
                    full_suite = True
            elif path == "wifiyar/backup.py":
                if not _add_existing(selected, available, (_group("backup_configuration"),)):
                    full_suite = True
            elif path == "wifiyar/telegram.py":
                if not _add_existing(selected, available, (_group("telegram"),)):
                    full_suite = True
            elif path == "wifiyar/selftest_alpha7.py":
                if not _add_existing(selected, available, (_group("router_operations"),)):
                    full_suite = True
            elif not _add_existing(selected, available, _same_name_group(path, available)):
                full_suite = True
            continue

        if path.startswith("site/"):
            if not _add_existing(selected, available, SITE_TESTS):
                full_suite = True
            continue

        if path.startswith(("deploy/", "windows/")):
            if not _add_existing(selected, available, DEPLOY_TESTS):
                full_suite = True
            continue

        if path.startswith("tools/"):
            candidates = TOOL_TESTS.get(PurePosixPath(path).name)
            if candidates is None:
                if path.endswith(".py"):
                    full_suite = True
            elif not _add_existing(selected, available, candidates):
                full_suite = True
            continue

        if path.endswith((".py", ".js", ".sql", ".toml", ".ini", ".cfg")):
            full_suite = True

    return sorted(selected), full_suite

def requires_browser(groups: Iterable[str], full_suite: bool) -> bool:
    # Broad selections are blocked before execution; do not install Chromium
    # for a test run that the workflow will refuse to start.
    browser_specs = {GROUP_MODULES[name] for name in BROWSER_GROUPS}
    return bool(set(groups).intersection(browser_specs))

def _changed_paths(base_sha: str) -> list[str]:
    if not re.fullmatch(r"[0-9a-fA-F]{40}", base_sha):
        raise ValueError("The pull-request base SHA must be a full 40-character commit SHA.")
    completed = subprocess.run(
        ["git", "diff", "--name-only", f"{base_sha}...HEAD"],
        cwd=ROOT, check=True, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    return [line for line in completed.stdout.splitlines() if line]

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-sha", required=True, help="Full base SHA for the pull request")
    parser.add_argument("--github-output", help="Append selection outputs to this GitHub Actions output file")
    args = parser.parse_args()

    try:
        changed = _changed_paths(args.base_sha)
    except (ValueError, subprocess.CalledProcessError) as exc:
        print(f"Unable to calculate changed paths safely: {exc}", file=sys.stderr)
        return 2

    specs, blocked, reason = select_test_specs(changed)
    browser = specs_require_browser(specs)
    selected_groups = [spec.rsplit(".", 1)[-1] for spec in specs if spec.startswith("tests.groups.")]
    concrete_modules: list[str] = []
    seen: set[str] = set()
    for group_name in selected_groups:
        for module_name in modules_for_group(group_name):
            if module_name not in seen:
                concrete_modules.append(module_name)
                seen.add(module_name)

    print(f"Changed paths ({len(changed)}):")
    for path in changed:
        print(f"  {path}")
    print(f"Selection: {reason}")
    print(f"Selected domain groups ({len(selected_groups)}): {', '.join(selected_groups) or 'none'}")
    print(f"Expanded concrete modules ({len(concrete_modules)}): {', '.join(concrete_modules) or 'none'}")
    print(f"Selected specifications: {len(specs)}")
    print(f"Chromium required: {str(browser).lower()}")

    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as output:
            output.write(f"test_specs={' '.join(specs)}\n")
            output.write(f"test_groups={' '.join(selected_groups)}\n")
            output.write(f"test_modules={' '.join(concrete_modules)}\n")
            output.write(f"full_suite={str(blocked).lower()}\n")
            output.write(f"needs_browser={str(browser).lower()}\n")
            output.write(f"reason={reason}\n")
    return 2 if blocked else 0

if __name__ == "__main__":
    raise SystemExit(main())
