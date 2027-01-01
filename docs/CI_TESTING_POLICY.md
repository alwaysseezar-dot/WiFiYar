# WiFiYar CI and regression-testing policy

## Absolute test-run ceiling

**No test execution may contain more than 100 individual test cases, directly or indirectly.** This is an absolute owner limit with no full-suite, milestone, matrix, or parallel-chunk exception. Resolve the exact case count before execution. If a run uses unrestricted discovery, exceeds 100 cases, or its exact count cannot be established first, block it before any test starts. Do not split one oversized selection into concurrent chunks.

All Python test workflows use `tools/run_bounded_tests.py` or the capped `tools/run_tests.py`. Direct `python -m unittest discover` is prohibited. The old manual full-regression workflow is now an explicit bounded selector. Android unit tests are not run in CI until their exact selection can be preflighted within the same ceiling.

## Named feature groups

The concrete test modules are exposed through non-overlapping domain entrypoints in tests/groups/. Examples include tests.groups.identity, tests.groups.customer_api, tests.groups.customer_public_api, tests.groups.access_control, tests.groups.request_hardening, tests.groups.reservation_lifecycle, tests.groups.reservation_journeys, tests.groups.floor_seating, tests.groups.reservation_connectivity, tests.groups.guest_access, tests.groups.reservation_payments, tests.groups.refunds_wallet, tests.groups.ledger_commerce, tests.groups.cafe_operations, tests.groups.portal_routes, tests.groups.cafe_public_site, tests.groups.site_content, tests.groups.router_protocol, tests.groups.router_operations and tests.groups.tooling.

Run a group only through the bounded runner, and always plan before execution:

```bash
python tools/run_bounded_tests.py --plan tests.groups.reservation_lifecycle
python tools/run_bounded_tests.py --run tests.groups.reservation_lifecycle

python tools/run_bounded_tests.py --plan tests.groups.floor_seating
python tools/run_bounded_tests.py --run tests.groups.floor_seating
```

Each concrete tests.test_*.py module has exactly one owning group. The group registry test verifies full ownership coverage, non-overlap, importability and that every group contains at most 100 cases. Existing concrete module paths remain stable for shared fixture imports and historical manual workflows. Changed-path CI reports selected group names and the concrete modules expanded from them; it counts the expanded selection before installing Chromium or starting tests. The browser requirement is enabled only when the browser group is selected. Shared fixture, global database, dependency and unmapped changes remain blocked until an explicit named-case scope is defined.

## Main pull requests

The automatic workflow is `.github/workflows/main-pr-full-gate.yml`. It runs formatting/style checks, Python compilation, website JavaScript syntax, bounded changed-path regressions, the locked dependency audit and Bandit.

The selector is `tools/ci_select_tests.py`, with regressions in `tests/test_ci_test_selection.py`. The workflow first resolves exact test specifications, then executes `tools/run_bounded_tests.py --plan` to count the actual cases. This plan step runs no tests and must pass before browser installation or execution. The execution step independently repeats the count and rejects any selection over 100.

Mapped modules are used only if the bounded preflight proves the complete selection is within the limit. Broad/global/dependency/shared-fixture changes are blocked until an explicit focused named-case selection is supplied; they never fall back to full discovery. PR #91's owner-audit bundle uses the explicit `OWNER_AUDIT_TESTS` selection, covering database connections, backup verification, reservation RouterOS lock boundaries, phone throttling, Telegram TOTP, cashier correction, normalized phone lookup, adapter invalidation, pricing, tab/receivables, health and Windows loopback defaults.

### Documentation-only fast path

- The workflow remains triggered for every pull request to `main`; do not add workflow-level `paths` filters because skipped workflows can leave required checks pending.
- A separate scope job reads the complete GitHub changed-file list and checks its count against the PR event. Only Markdown files at the repository root and known documentation file types under `docs/` qualify. Any source, test, workflow, configuration, Android, unknown, duplicate, malformed, or incomplete path list selects the normal gate.
- Before skipping checks, the scope job confirms that both the PR head and base SHAs still match the workflow event. A stale run selects the normal gate rather than classifying a newer PR file list against an older checkout.
- For a verified documentation-only PR, the scope job runs `git diff --check`. The four existing required jobs are skipped by job-level conditions and therefore report success; the required check names and branch-protection configuration do not change.
- If scope discovery or the lightweight diff check fails, the required jobs fail closed instead of being skipped. If GitHub's changed-file API truncates a PR at its 300-file limit, the count mismatch selects the normal checks.
- The changed-path test selector remains authoritative for product tests. Documentation-only PRs run zero product tests; workflow/tooling changes still run their mapped tooling regressions. Human review remains responsible for Markdown structure, link targets, and content accuracy.

### Documentation-only fast path

- The workflow remains triggered for every pull request to `main`; do not add workflow-level `paths` filters because skipped workflows can leave required checks pending.
- A separate scope job reads the complete GitHub changed-file list and checks its count against the PR event. Only Markdown files at the repository root and known documentation file types under `docs/` qualify. Any source, test, workflow, configuration, Android, unknown, duplicate, malformed, or incomplete path list selects the normal gate.
- For a verified documentation-only PR, the scope job runs `git diff --check`. The four existing required jobs are skipped by job-level conditions and therefore report success; the required check names and branch-protection configuration do not change.
- If scope discovery or the lightweight diff check fails, the required jobs fail closed instead of being skipped. If GitHub's changed-file API truncates a PR at its 300-file limit, the count mismatch selects the normal checks.
- The changed-path test selector remains authoritative for product tests. Documentation-only PRs run zero product tests; workflow/tooling changes still run their mapped tooling regressions. Human review remains responsible for Markdown structure, link targets, and content accuracy.

## Required main PR checks

The four required main PR checks are static/style/compile/JavaScript, Bandit, locked dependency audit and bounded changed-path Python regressions. The result must match the latest PR head and current `main` base. Any changed head or base invalidates earlier checks.

A routine merge does not trigger a second test run solely because the merge has a new SHA. Compare the resulting `main` tree with the reviewed candidate tree. Any necessary follow-up still obeys the 100-case ceiling.

## All other test entry points

- Legacy Python workflows call `tools/run_bounded_tests.py`; the legacy per-file runner preflights its aggregate selection before starting workers.
- The manual workflow accepts explicit test names and refuses more than 100 cases.
- Android Alpha runs automatically only when `android/**` changes on its configured push branches or on a pull request. Editing `.github/workflows/android-alpha.yml` or other non-Android files alone does not launch lint, APK assembly or artifact upload. `workflow_dispatch` remains available for an intentional manual build.
- Android CI lints/builds and archives the debug APK without running an unbounded Gradle unit-test task; restore unit-test execution only with a reliable preflight count.
- Static analysis, compile checks, dependency audit, Bandit and lint are not test-case executions, but must not invoke an unbounded test task indirectly.

## Extending the selector

1. Add a focused changed-path mapping in `tools/ci_select_tests.py`.
2. Add selector regressions in `tests/test_ci_test_selection.py`.
3. Run `python tools/run_bounded_tests.py --plan <explicit names>` to establish the real case count before execution.
4. Narrow the selection if it exceeds 100; never split it or raise the ceiling.
5. Keep the same rule in workflow, helper, contributor and recovery documentation.
