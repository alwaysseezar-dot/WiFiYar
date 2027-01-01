# WiFiYar CI and regression-testing policy

## Routine pull requests to `main`

The automatic main PR gate is `.github/workflows/main-pr-full-gate.yml`. Its filename is retained for workflow identity; its behavior is the fast PR gate. It runs project formatting/style checks, Python compilation, website JavaScript syntax, changed-path Python regressions, the locked dependency audit, and Bandit against the protected `main` baseline.

The selector is `tools/ci_select_tests.py`; its own tests are in `tests/test_ci_test_selection.py`. Directly changed test modules are run. Known application areas select their related tests. Chromium is installed only when a selected module requires browser coverage.

The selector deliberately chooses the full Python/Chromium suite for dependency-lock changes, schema/database changes, unmapped migrations, shared test-support changes, global runtime modules, and unclassified product-source changes. Explicit additive migration mappings are: `0041_cafe_service_calls.sql` → migration acceptance and public API; `0042_owner_audit_indexes.sql` → customer username/auth and public API; `0043_reservation_connect_leases.sql` → reservation internet; and `0044_telegram_totp_sessions.sql` → Telegram staff bot. All other migrations remain a full-suite fallback. The `wifiyar/db.py` connection layer remains a full-suite fallback even when a migration has its own focused mapping. Service/API ownership mappings include order correction, plans/discounts, tab/receivables, ledger, health/token-brake, and customer/catalog/commerce API regressions. An uncertain change must not receive a green check merely because no test was selected.

Static Cafe Pi presentation changes under `site/pi-cafe-reservation/` select browser, content (including the consolidated accessibility audit) and consistency tests. The isolated portal background asset `wifiyar/web/static/pisun-sky.js` selects only `tests.test_portal_browser`; it does not select unrelated web/API tests. Other `wifiyar/web/` changes retain the broader mapping below. Static site and portal presentation changes do not select `tests.test_site_public_api` unless reservation/API implementation or API tests changed. This keeps front-end-only changes from spending time on an unrelated API module while retaining site and accessibility coverage. JavaScript syntax checks include both root-level files and one-level design-slot files.

Documentation-only and workflow-only changes do not run the Python product suite. Android-only changes remain covered by the dedicated Gradle workflow.

## Merging into `main`

The PR validation workflow is triggered by `pull_request` only. It has no `push` trigger for `main` or integration branches. Its regression job checks out GitHub's PR merge candidate, fetches the base history, and records the tested candidate SHA and base SHA in the workflow summary.

The four current main PR gate jobs are the required status checks: static/style/compile/JavaScript, Bandit, locked dependency audit, and changed-path Python regression selection. The final gate must be successful for the **current PR head SHA and current `main` base SHA** (or the current merge-queue candidate, if one is used). If either side advances after the checks complete, the old result is historical; wait for the refreshed candidate's required checks before merging.

The selector in that final run evaluates the complete diff from the current base to the PR candidate. Do not add together test scopes from earlier commits or separate runs and treat them as one final pass. Earlier runs remain useful diagnostic history, but only the final candidate's complete selected scope is the merge evidence.

A routine merge does **not** require a second full Python/Chromium run. After merging, compare the resulting `main` tree with the tree of the tested PR merge candidate. A different commit SHA alone (for example, from squash merging) does not require retesting when the trees are identical. If the resulting tree differs, run the applicable required checks against the merged tree; run the full suite only when the selector/risk policy calls for it, for a meaningful integration milestone or release candidate, or on explicit owner request.

A merge is not a release or deployment. VPS, router, payment, printer, pilot and go-live validation remain separate acceptance gates.
## Milestones and release candidates

Run `.github/workflows/main-full-regression.yml` manually from the Actions tab with the intended milestone branch/ref selected. It runs:

```bash
python -m unittest discover -v -s tests -t . -p "test_*.py"
```

Record the exact tested commit SHA. Use this gate for meaningful integration milestones, release candidates, or an explicit owner request—not for every small fix or commit.

For real operational testing, use `docs/BETA_MILESTONES_FA.md` and the detailed physical acceptance matrix `docs/HARDWARE_ACCEPTANCE_FA.md`. Simulations do not constitute live VPS, physical RouterOS, payment settlement, printer, or production acceptance.

## Extending the selector

1. Add a conservative mapping in `tools/ci_select_tests.py`.
2. Add focused selector regression tests in `tests/test_ci_test_selection.py`.
3. If the mapping cannot confidently identify affected tests, retain the full-suite fallback.
4. Update this document and contributor instructions when the CI contract changes.


## Consolidated test module ownership — 2027-01-01

The suite is organized by current subsystem ownership rather than historical patch/review names. The consolidation keeps existing assertions and test fixtures, but places them with their related behavior:

- `tests.test_selftest`: guided, Alpha 7 automatic and VPS self-test coverage. The consolidated suite also owns the `wifiyar/selftest_alpha7.py` source checks through an explicit selector mapping; it must not fall through to the full-suite fallback.
- `tests.test_worker_systemd_progress`: durable worker progress and systemd notification socket transport.
- `tests.test_web_supervisor`: supervisor readiness/bind behavior, HTTP liveness and portal benchmark command configuration.
- `tests.test_watchdog`: worker alerts, web outage alerts and cashier dashboard down/recovery visibility.
- `tests.test_site_content`: public site content and static accessibility checks.
- `tests.test_site_public_api`: public Cafe Pi API plus route-registry uniqueness.
- `tests.test_branch_isolation`: cross-branch authorization and missing-row guard cases.
- `tests.test_input_hardening`: generic malformed-input handling plus resource/menu API numeric and text validation.
- `tests.test_payment_hardening`: payment concurrency/review races and verification error classifications.
- `tests.test_reservations`: reservation flows plus sweep-line occupancy calculations.
- `tests.test_refunds`: order and reservation refund/payout lifecycle.
- `tests.test_telegram_staff_bot`: staff-bot behavior and alert-bot configuration.
- `tests.test_token_codes`: token format and digit-only code behavior.
- `tests.test_units`: utility/formatting and configured timezone helpers.
- `tests.test_documented_commands`: documented CLI entry points and project version metadata.

One redundant Section 5 smoke test was removed because the adjacent automatic-check regression asserts the same successful Section 5 path plus its complete output contract. Split lifecycle assertions were combined only where one test still asserts both states in sequence. No distinct security, payment, refund, RouterOS or browser assertion was intentionally dropped.

The current candidate tree contains **85 discoverable test modules** (from 106 before consolidation). This count is read from the complete Git tree. The PR CI selector maps changed paths to the new owning modules; record the exact selected-module list and executed test count from the Actions result rather than inferring them from inventory size.
