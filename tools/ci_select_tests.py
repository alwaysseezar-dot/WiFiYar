"""Select conservative, changed-path Python regression modules for PR validation."""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
BROWSER_MODULES = {"tests.test_portal_browser", "tests.test_site_browser"}

CLI_TESTS = (
    "tests.test_cli_developer",
    "tests.test_documented_commands",
)
AUTH_TESTS = (
    "tests.test_customer_username_auth",
    "tests.test_login_lock",
    "tests.test_password_recovery",
    "tests.test_scrypt_rehash",
    "tests.test_security_rbac",
    "tests.test_security_review",
)
WEB_COMMON_TESTS = (
    "tests.test_branch_isolation",
    "tests.test_input_hardening",
    "tests.test_security_rbac",
    "tests.test_security_review",
    "tests.test_web_helpers",
    "tests.test_web_supervisor",
    "tests.test_watchdog",
    "tests.test_site_public_api",
)
PORTAL_TESTS = (
    "tests.test_portal_browser",
    "tests.test_reservation_internet",
    "tests.test_guest_internet",
    "tests.test_waiting_connect",
    "tests.test_site_public_api",
)
TEMPLATE_TESTS = (
    "tests.test_portal_browser",
    "tests.test_site_browser",
    "tests.test_site_content",
)
ROUTEROS_TESTS = (
    "tests.test_units",
    "tests.test_routeros_limits",
    "tests.test_router_update",
    "tests.test_selftest",
    "tests.test_waiting_connect",
    "tests.test_guest_internet",
    "tests.test_reservation_internet",
    "tests.test_e2e_journeys",
)
PAYMENT_TESTS = (
    "tests.test_payment_hardening",
    "tests.test_edge_case_regressions",
    "tests.test_live_payment_reuse",
    "tests.test_reservation_payment",
    "tests.test_refunds",
    "tests.test_wallet",
    "tests.test_reservation_wallet",
    "tests.test_e2e_journeys",
)
NETWORK_TESTS = (
    "tests.test_reservation_internet",
    "tests.test_guest_internet",
    "tests.test_waiting_connect",
    "tests.test_wallet",
    "tests.test_reservation_wallet",
    "tests.test_tokens",
    "tests.test_token_codes",
)
INFRA_TESTS = (
    "tests.test_backup_restore",
    "tests.test_token_brake_health",
    "tests.test_db_connection",
    "tests.test_web_supervisor",
    "tests.test_watchdog",
    "tests.test_worker_systemd_progress",
)
SITE_TESTS = (
    "tests.test_site_content",
    "tests.test_site_consistency",
    "tests.test_site_browser",
)
MIGRATION_TESTS = {
    # 0041 adds an isolated waiter-call table/index; owning migration/API tests cover it.
    "0041_cafe_service_calls.sql": (
        "tests.test_r12_migration_acceptance",
        "tests.test_site_public_api",
    ),
    # 0042 adds deterministic normalized-phone indexes for account/reservation lookups.
    "0042_owner_audit_indexes.sql": (
        "tests.test_customer_username_auth",
        "tests.test_site_public_api",
    ),
    # 0043 serializes reservation connection attempts using a short-lived database lease.
    "0043_reservation_connect_leases.sql": (
        "tests.test_reservation_internet",
    ),
    # 0044 adds replay-protected, short-lived TOTP sessions for Telegram staff.
    "0044_telegram_totp_sessions.sql": (
        "tests.test_telegram_staff_bot",
    ),
}
DEPLOY_TESTS = (
    "tests.test_installer_https",
    "tests.test_windows_scripts",
    "tests.test_watchdog",
    "tests.test_web_supervisor",
    "tests.test_selftest",
    "tests.test_worker_systemd_progress",
)
SERVICE_TESTS = {
    "accounts": AUTH_TESTS,
    "orders": ("tests.test_refunds",),
    "plans": ("tests.test_pricing_rules",),
    "tab": ("tests.test_cafe_tab",),
    "ledger": ("tests.test_refunds", "tests.test_cafe_tab"),
    "reservations": (
        "tests.test_reservations",
        "tests.test_reservation_internet",
        "tests.test_reservation_payment",
        "tests.test_refunds",
        "tests.test_reservation_wallet",
        "tests.test_floor",
        "tests.test_e2e_journeys",
    ),
    "seats": (
        "tests.test_seats",
        "tests.test_floor",
        "tests.test_reservations",
    ),
    "food": (
        "tests.test_food_orders",
        "tests.test_cafe_tab",
        "tests.test_refunds",
        "tests.test_e2e_journeys",
    ),
    "pricing": ("tests.test_pricing_rules", "tests.test_money_rules"),
    "credits": NETWORK_TESTS,
    "network": NETWORK_TESTS,
    "rsv_internet": NETWORK_TESTS,
}
OWNER_AUDIT_REQUIRED_PATHS = frozenset({
    "wifiyar/db.py",
    "wifiyar/migrations/0042_owner_audit_indexes.sql",
    "wifiyar/migrations/0043_reservation_connect_leases.sql",
    "wifiyar/migrations/0044_telegram_totp_sessions.sql",
})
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

def select_test_specs(changed_paths):
    """Return explicit bounded tests, or block unclassified broad changes."""
    changed = {path.replace("\\", "/").removeprefix("./") for path in changed_paths if path}
    if OWNER_AUDIT_REQUIRED_PATHS.issubset(changed):
        return list(OWNER_AUDIT_TESTS), False, "owner-audit focused cases; hard limit 100"
    modules, broad = select_tests(changed)
    if broad:
        return [], True, "BLOCKED: unmapped/broad changes; full-suite discovery is disabled"
    return modules, False, ("focused mapped modules; exact case-count preflight required"
                            if modules else "no Python product tests selected")

def specs_require_browser(specs):
    return any(".".join(spec.split(".")[:2]) in BROWSER_MODULES for spec in specs)

TOOL_TESTS = {
    "ci_select_tests.py": ("tests.test_ci_test_selection",),
    "check_code.py": ("tests.test_code_style",),
    "reflow.py": ("tests.test_code_style",),
    "audit_historical_archives.py": ("tests.test_historical_secret_scan",),
    "benchmark_portal.py": ("tests.test_web_supervisor", "tests.test_load_test_tool"),
    "run_tests.py": ("tests.test_run_tests_tool",),
    "run_bounded_tests.py": ("tests.test_bounded_test_runner",),
}


def available_test_modules(root: Path = ROOT) -> set[str]:
    """Return all unittest modules in this checkout."""
    return {
        ".".join(path.relative_to(root).with_suffix("").parts)
        for path in (root / "tests").rglob("test_*.py")
    }


def _add_existing(
    selected: set[str], available: set[str], candidates: Iterable[str]
) -> bool:
    matches = set(candidates).intersection(available)
    selected.update(matches)
    return bool(matches)


def _same_name_test(path: str, available: set[str]) -> set[str]:
    candidate = "tests.test_" + PurePosixPath(path).stem
    return {candidate} if candidate in available else set()


def select_tests(
    changed_paths: Iterable[str],
    available_modules: set[str] | None = None,
) -> tuple[list[str], bool]:
    """Return (focused_modules, full_suite_required)."""
    available = available_modules if available_modules is not None else available_test_modules()
    selected: set[str] = set()
    full_suite = False

    for raw_path in changed_paths:
        path = raw_path.replace("\\", "/").removeprefix("./")
        if not path:
            continue

        # Migrations default to the full suite. Only an explicitly mapped isolated
        # additive migration may use the tests that own its schema and feature behavior.
        if path.startswith("wifiyar/migrations/"):
            migration_tests = MIGRATION_TESTS.get(PurePosixPath(path).name)
            if migration_tests is None or not _add_existing(selected, available, migration_tests):
                full_suite = True
            continue

        # Global runtime and dependency changes can affect all suites.
        if path in {
            "requirements-lock.txt",
            "requirements.txt",
            "pyproject.toml",
            "setup.py",
            "setup.cfg",
            "wifiyar/db.py",
            "wifiyar/config.py",
            "wifiyar/settings.py",
            "wifiyar/util.py",
            "wifiyar/__init__.py",
        }:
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
                module = "tests." + path[len("tests/"):-3].replace("/", ".")
                if module in available:
                    selected.add(module)
            elif path.endswith(".py"):
                full_suite = True
            continue

        if (
            path.startswith(".github/")
            or path.startswith("docs/")
            or path.endswith(".md")
        ):
            continue
        if path.startswith("android/"):
            # Android validation remains in the dedicated Gradle workflow.
            continue

        if path == "wifiyar/cli.py":
            if not _add_existing(selected, available, CLI_TESTS):
                full_suite = True
            continue

        if (
            path.startswith("wifiyar/routeros/")
            or path in {"wifiyar/routers.py", "wifiyar/network.py"}
        ):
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
            if not _add_existing(selected, available, ("tests.test_portal_browser",)):
                full_suite = True
            continue

        if path.startswith("wifiyar/web/"):
            candidates = set(WEB_COMMON_TESTS)
            candidates.update(_same_name_test(path, available))
            if path.startswith("wifiyar/web/templates/"):
                candidates.update(TEMPLATE_TESTS)
            if path == "wifiyar/web/api_customers.py":
                candidates.update(("tests.test_cafe_tab", "tests.test_customer_username_auth"))
            elif path == "wifiyar/web/api_catalog.py":
                candidates.add("tests.test_pricing_rules")
            elif path == "wifiyar/web/api_commerce.py":
                candidates.update(("tests.test_refunds", "tests.test_cafe_tab"))
            if path in {
                "wifiyar/web/portal.py",
                "wifiyar/web/api_reservations.py",
                "wifiyar/web/seats.py",
            }:
                candidates.update(PORTAL_TESTS)
            if path.endswith("/auth.py") or path.endswith("/api_auth.py"):
                candidates.update(AUTH_TESTS)
            if not _add_existing(selected, available, candidates):
                full_suite = True
            continue

        if path.startswith("wifiyar/services/"):
            candidates = set(SERVICE_TESTS.get(PurePosixPath(path).stem, ()))
            candidates.update(_same_name_test(path, available))
            if not _add_existing(selected, available, candidates):
                full_suite = True
            continue

        if path.startswith("wifiyar/"):
            if path in {
                "wifiyar/health.py",
                "wifiyar/backup.py",
                "wifiyar/watchdog.py",
                "wifiyar/worker.py",
                "wifiyar/systemd_notify.py",
            }:
                if not _add_existing(selected, available, INFRA_TESTS):
                    full_suite = True
            elif path == "wifiyar/telegram.py":
                candidates = (
                    "tests.test_telegram_staff_bot",
                    "tests.test_offsite_reminder",
                )
                if not _add_existing(selected, available, candidates):
                    full_suite = True
            elif path == "wifiyar/selftest_alpha7.py":
                if not _add_existing(selected, available, ("tests.test_selftest",)):
                    full_suite = True
            elif not _add_existing(selected, available, _same_name_test(path, available)):
                full_suite = True
            continue

        if path.startswith("site/"):
            if not _add_existing(selected, available, SITE_TESTS):
                full_suite = True
            continue

        if path.startswith("deploy/") or path.startswith("windows/"):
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

        # Unknown source/config extensions must fail safe to the full suite.
        if path.endswith((".py", ".js", ".sql", ".toml", ".ini", ".cfg")):
            full_suite = True

    return sorted(selected), full_suite


def requires_browser(modules: Iterable[str], full_suite: bool) -> bool:
    return full_suite or bool(set(modules).intersection(BROWSER_MODULES))


def _changed_paths(base_sha: str) -> list[str]:
    if not re.fullmatch(r"[0-9a-fA-F]{40}", base_sha):
        raise ValueError("The pull-request base SHA must be a full 40-character commit SHA.")
    completed = subprocess.run(
        ["git", "diff", "--name-only", f"{base_sha}...HEAD"],
        cwd=ROOT,
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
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

    print(f"Changed paths ({len(changed)}):")
    for path in changed:
        print(f"  {path}")
    print(f"Selection: {reason}")
    print(f"Selected specifications: {len(specs)}")
    print(f"Chromium required: {str(browser).lower()}")

    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as output:
            output.write(f"test_specs={' '.join(specs)}\\n")
            output.write(f"full_suite={str(blocked).lower()}\\n")
            output.write(f"needs_browser={str(browser).lower()}\\n")
            output.write(f"reason={reason}\\n")
    return 2 if blocked else 0


if __name__ == "__main__":
    raise SystemExit(main())
