# Developer role implementation — execution log

## First Developer account bootstrap correction — 2026-12-29

- Production state is now owner-confirmed: Developer role deployed at main SHA `f852d7e535f66a6b20b47b50b4f04050fd4d3719`; schema 40. Owner-reported backups: `/var/lib/wifiyar/backups/wifiyar-20261229T050508Z-manual.db` and `/var/backups/wifiyar/source-before-developer-20261229T050508Z.tar.gz`.
- Post-deployment review found the first-account bootstrap deadlock: the default `REQUIRE_2FA_ROLES=owner,manager` policy redirects an Owner without TOTP away from `/admin/staff`; Manager lacks `staff.manage`. Developer is TOTP-optional by default, but the first Developer cannot be created through the normal UI under that state.
- Created isolated branch `fix/developer-cli-bootstrap-2026-12-29` from exact deployed main SHA `f852d7e535f66a6b20b47b50b4f04050fd4d3719`.
- After PR #50 merged, synchronized this branch with current `main` SHA `70863ce6fd63d33d90464a05be22d89c0efe6784` in two-parent merge commit `bf7617420273a796dd72d061d5cef26cff6ff999`; no force-push was used.
- **Committed:** `wifiyar/cli.py` adds `create-developer`. It requires an existing active Owner, prompts twice for the password without command-line exposure, creates a global Developer with forced first-login password change, and writes the standard `staff.created` audit event inside the transaction. It rechecks the active Owner under the write lock. Existing web 2FA enforcement and production configuration are untouched.
- **Committed:** `tests/test_cli_developer.py` adds two focused regressions: successful creation/global scope/no forced Developer TOTP plus login behavior, and refusal when no active Owner exists.
- **Committed:** `docs/SERVER_INSTALL_FA.md` documents the local VPS command; `CHANGELOG.md` and `STATUS.md` record the correction and actual deployment state.
- **First focused CI attempt — failed on exact head `773bd3f6b24c7e04e68b2cfac28784ee4647b31a`:** 51 selected tests ran; `tests.test_windows_scripts.TestScriptStructure.test_no_duplicated_blocks` detected the same ADMIN_ACCESS_MODE validation block twice in the installer. No full-suite or Chromium run occurred.
- **Correction:** centralized validation in one `validate_admin_access_mode()` helper used by both the persisted-mode loader and the Nginx renderer. This keeps invalid modes rejected while avoiding duplicated source lines.
- **PASS — corrected exact head `4f041bd2fb30dd8bde1ff4c5947baa4e8ef4fb6c`:** [Actions run 52467286217](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52467286217), all four required jobs succeeded. The focused selector ran 51 tests across nine modules in 24.554 seconds; all four installer admin-mode regressions passed. Chromium and full-suite fallback were skipped.
- **Production status at this historical checkpoint:** the CLI correction had not yet been merged or deployed at the time of this log entry. It was subsequently merged through consolidated PR [#55](https://github.com/alwaysseezar-dot/WiFiYar/pull/55) at `36291f2becc90baa7504d019e5e1efc54aababc9` after all four required checks passed, including 1,199 Python/Chromium tests (2 skipped, 0 failed). The merge did not deploy the code; the documented VPS command must wait until the updated code is deliberately deployed. The Developer staff account remains pending confirmation.
- Current branch head at this checkpoint: `ffc572654a03b785018ee0b918d8f0585a2cb3b3`. The following commits belong to this correction: `9721809af13d299c7ba53fe235e69310e495f4d8` (CLI), `268d4c70928c59dced6a5d89de02df0daa000bfc` (focused tests), `87c9ba033958283274b74b5a7c6174bffcca9ada` (test assertion cleanup), `5814d8764a4093d410f088aabd29ae7ac972dc95` (VPS guide), `a40bb62e566b40c9dde6faa57acccb118c7c4948` (changelog), `c1e7e44ea14cef55ac803f17f07f31b5a5196329` (status), and `ffc572654a03b785018ee0b918d8f0585a2cb3b3` (test assertion decoupled from historical audit row count).

## Latest exact-head review and acceptance — 2026-12-29

- Reconfirmed the owner's prior security decision from the project conversation: retain optional Developer TOTP; the installed default remains `REQUIRE_2FA_ROLES=owner,manager`. No 2FA policy change was made.
- Reviewed the full Developer PR diff (15 files), server-side HTML/API authorization, independent role matrices, migration 0040, staff/TOTP preservation, special Owner-level sale-correction and tab-limit paths, installer defaults, and the associated regression tests. No additional code defect requiring a patch was identified in this pass.
- **PASS — exact feature head `8d861760501e1905e40ac079c171513a1e5804b9`:** main PR full gate [52444908150](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444908150), all four jobs successful. Python/Chromium: 1,177 tests, 2 skipped, 0 failures. Formatting/style, Python compile, website JavaScript syntax, locked dependency audit and Bandit scan passed.
- **PASS — supporting workflows on the same SHA:** Alpha 7.2 branch guard [52444908105](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444908105), Alpha 7.x recovery [52444908120](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444908120), Alpha 8 operational [52444908103](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444908103), Alpha 9 reservation identity [52444908171](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444908171), and simulated hardware [52444908209](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444908209). All five completed successfully.
- Alpha 8 70-client shared-NAT benchmark: aggregate p95 1.98s against the <2.00s target; 5xx/network errors 0 and 429 responses 0. Simulated hardware checks are not physical MikroTik, live payment, printer, or production acceptance.
- No production migration, VPS deployment, secret/configuration change, staff account creation, merge, or release was performed. The role is still unavailable on the live VPS pending merge and an explicitly authorized deployment.
- Documentation checkpoint updates `STATUS.md`, `CHANGELOG.md`, this execution log, and the role-permission review so the exact-head CI results and prior owner decisions are no longer described as pending. The docs-only checkpoint will trigger the repository's PR workflows automatically; its results must be read against its own new SHA.

Date: 2026-12-29  
Repository: `alwaysseezar-dot/WiFiYar`  
Feature branch: `feat/developer-full-control-role-2026-12-29`  
Base branch: `main`  
Initial main SHA when the workstream began: `36feeeed9554fd267fd97c357f790cfddb25e92d`  
Current synchronized main SHA: `ccbe31e31bf84dc5a50fcf176f753d0148271ca9`  
Feature branch starting SHA: `aa31202244946d0584bfcb7fa9820264c92be6b3` (open documentation PR #45 head)  
PR: [#46](https://github.com/alwaysseezar-dot/WiFiYar/pull/46), draft, base `main`


## Latest branch dependency resolution — 2026-12-29

- PR #45 (documentation-only synchronization) was squash-merged into `main`: merge commit `ccbe31e31bf84dc5a50fcf176f753d0148271ca9`. Its exact PR head `aa31202244946d0584bfcb7fa9820264c92be6b3` had all four main full-gate jobs passed; the post-merge full gate on the former main SHA `36feeeed9554fd267fd97c357f790cfddb25e92d` also passed all four jobs.
- The Developer feature branch was synchronized with the new main using merge commit `21814e7c133ec37159e9459e06f473eb4629988e`, whose first parent is the previous feature head `7ac8bf25f2165be6a3a1c20ca573ae388c4ef62f` and second parent is the new main SHA. The branch ref was advanced with a non-forced fast-forward update; no history was overwritten.
- PR #46 now has current `main` (`ccbe31e31bf84dc5a50fcf176f753d0148271ca9`) as its merge base and exactly 15 Developer-related changed files. The documentation-only PR #45 README, roadmap and issue-register changes are no longer duplicated in the Developer PR diff.
- Fresh CI was triggered on synchronized head `21814e7c133ec37159e9459e06f473eb4629988e`: full gate [run 52444746279](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444746279), Alpha 8 [run 52444746237](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444746237), simulated hardware [run 52444746235](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444746235), Alpha 9 isolation [run 52444746231](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444746231), Alpha 7.x recovery [run 52444746260](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444746260), and branch guard [run 52444746337](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444746337). At checkpoint time, only the Alpha 7.2 branch guard had completed (PASS); other runs were queued, pending or in progress and are not counted as passes.
- PR #46 remains open/Draft. No Developer-feature merge, release, live database migration, VPS deployment, secret/config change, or Developer account provisioning has occurred.

## Earlier validation checkpoint — implementation head `73d8e1ae`

- Corrective commit: `73d8e1ae1ff8b16bab7a4cc872cb537fb5c96bca` (`test(migrations): isolate migration 0039 acceptance fixture`). The 0039 test now uses a temporary migration directory containing only the 0039 SQL file; it restores the canonical migration directory before the remaining assertions. This preserves migration 0039's intended scope and leaves migration 0040 covered by its dedicated acceptance test.
- **PASS — main PR full gate on this exact SHA:** [run 52404169636](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52404169636). All four jobs passed: dependency audit (job `162099903776`), Python/style/compile/website JavaScript (job `162099904166`), complete Python/Chromium suite (job `162099903839`), and static security scan (job `162099903516`). The suite ran 1,177 tests in 1,170.630 seconds; 2 skipped; 0 failures.
- **PASS — supporting workflows on the same SHA:** Alpha 7.2 branch guard [run 52404169513](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52404169513), Alpha 7.x focused recovery [run 52404169519](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52404169519), Alpha 8 operational checks [run 52404169565](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52404169565), Alpha 9 reservation identity isolation [run 52404169618](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52404169618), and simulated hardware [run 52404169604](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52404169604).
- Alpha 8 70-device shared-NAT benchmark passed: aggregate p95 1.45s; 5xx/network errors 0; 429 responses 0.
- Dedicated Developer regressions passed in the full suite: `test_0040_adds_developer_role_without_losing_staff_or_foreign_keys`, `test_developer_is_not_forced_to_use_2fa_by_default`, and `test_developer_can_override_tab_limit_through_api`; the independent role permission matrices and existing write-role test also passed.
- At the time of this earlier checkpoint, PR #45 was still open/Draft. It was subsequently merged and the feature branch was synchronized with current main as recorded in the later branch-dependency checkpoint above.
- No merge, release, production DB migration, VPS deployment, secret/config change, or staff account creation has occurred. Migration 0040 has only been exercised against disposable CI databases.

## Intended behavior

Add a distinct `developer` staff role with exactly the full current `owner` permission set, including Owner-level special cases, and do not require TOTP by default. Keep the existing default `REQUIRE_2FA_ROLES=owner,manager`. This is application-level authority only, not VPS/root, operating-system, GitHub or cloud-provider access.

## Findings and commits

- `a3f214ee087c94b8e8f4e632884c4e8a0c88fd1b`: added the RBAC role, role label, initial independent RBAC tests and documentation.
- Initial CI on that SHA exposed the SQLite `staff.role` CHECK constraint, which still accepted only owner/manager/cashier/support. Full-suite logs: jobs `162080158358` and `162080157884`, both failed in `RBAC.setUpClass` during developer fixture creation.
- `6308bfe89f5714c78badbefaad62b065c09706be`: included the two additional Owner-level paths found by source review: unrestricted sale correction (`orders._may_correct`) and tab-limit override (`api_customers.tab_charge`), with regression tests.
- `9c71ba3580346dbde5c51d1a6088bfcda343bbae`: added migration 0040 to extend the role CHECK, preserving staff fields/TOTP and linked rows, plus a foreign-key-checking migration-runner path and disposable SQLite acceptance test. The complete format/compile/static step initially required a `db.py` reflow correction.
- `15884e09342da6299f1c337cb8ee09e3d72ee097`: formatting correction committed; the main PR style/compile/website-JavaScript job, static security scan, dependency audit and Alpha 7.2 branch guard passed. A focused reservation-identity job found that an existing legacy migration test intentionally carries three old orphaned references from a v9 fixture. The guard was therefore refined to compare pre/post foreign-key findings and reject only newly introduced violations; the existing fixture must remain intact.
- At the time of the original implementation commits, main remained at `36feeeed9554fd267fd97c357f790cfddb25e92d`; subsequent main advancement and feature-branch synchronization are recorded in the latest branch-dependency checkpoint above. No production migration has been performed.

## Changed areas

- `wifiyar/rbac.py`: full Developer grants and localized label.
- `wifiyar/services/orders.py`, `wifiyar/web/api_customers.py`: Owner-level special-case behavior.
- `wifiyar/migrations/0040_developer_staff_role.sql`: schema accepts the new role.
- `wifiyar/db.py`: narrowly opted-in foreign-key-safe migration execution and validation.
- `tests/test_security_rbac.py`, `tests/test_cafe_tab.py`, `tests/test_r12_migration_acceptance.py`: role, no-forced-TOTP, special actions, and migration-preservation coverage.
- Role review, `STATUS.md`, `CHANGELOG.md` and installer environment comments document scope and 2FA default.

## Validation ledger

- On `bdcf522`, Alpha 8 focused regressions found test isolation: the new Developer no-forced-TOTP test changed shared `REQUIRE_2FA_ROLES` state and did not restore it, so a later manager permission test redirected to 2FA before reaching the permission guard. The test now restores the original setting in `finally`; no production auth behavior was changed.

| Commit | Check | Result |
|---|---|---|
| `a3f214e` | Alpha 7.2 branch guard | Passed |
| `a3f214e` | static/security/dependency jobs | Passed |
| `a3f214e` | full and focused jobs | Failed: schema CHECK rejected Developer role; superseded by migration 0040 |
| `9c71ba3` | Alpha 7.2 branch guard | Failed: `tools/reflow.py --check` reported formatting in `wifiyar/db.py` |
| `9c71ba3` | Python/Chromium, recovery, Alpha 8 and simulator jobs | In progress when inspected; not counted as passed |

## Previous checkpoint actions (superseded by the latest validation checkpoint above)

1. Commit the formatting-only correction and recovery-log checkpoint.
2. Inspect all workflows/jobs on the resulting SHA, particularly full Python/Chromium and migration acceptance.
3. Fix any actual regression and update the log with exact final SHA/job evidence.
4. Keep PR #46 draft until the complete relevant gate is green and reviewed.
5. Do not merge, run migration 0040 on the live VPS, create staff, or deploy unless separately authorized.

## Production boundary

The new role and migration are not present on the live VPS. No production database, account, environment, secret, service, router, DNS or firewall was changed during this source work.

## Temporary public admin access for testing — 2026-12-29

- Added installer mode `ADMIN_ACCESS_MODE=public-test` for a test-only source-IP opening of `/admin` and `/api/v1/auth/`.
- `restricted` remains the default; `public-test` does not remove HTTPS, password authentication, session controls, login throttling, or TOTP policy.
- Re-running the installer with `ADMIN_ACCESS_MODE=restricted` restores localhost/WireGuard/`ADMIN_ALLOW` source restrictions.
- Added focused installer-render tests for public mode, restricted default, and invalid mode rejection.
- This is repository code only. No VPS configuration was changed or deployed as part of this PR.
- No Developer account has been created by this change; deployment and provisioning still await explicit owner action.

## PR #49 merge checkpoint — 2026-12-29

- **Merged:** PR [#49](https://github.com/alwaysseezar-dot/WiFiYar/pull/49) from `fix/developer-cli-bootstrap-2026-12-29` was merged into protected `main` at `b4fe2fdf0f16d3cbaacd134b67cf78391af50626`. Exact PR head: `db8375aac9c3c6a1eadec0e4a43760ba5c317520`; base before merge: `70863ce6fd63d33d90464a05be22d89c0efe6784`.
- **CI evidence:** all four required jobs passed on the exact PR head in [run 52467584506](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52467584506). Focused selector: 51 tests across nine modules in 28.964 seconds. Full-suite fallback and Chromium were skipped. No workflow run was returned for the merge commit's `push` event.
- **Not deployed:** the last owner-confirmed VPS code SHA remains `f852d7e535f66a6b20b47b50b4f04050fd4d3719`; no post-merge VPS deployment has been verified. This merge did not alter `/etc/wifiyar/wifiyar.env`, Nginx access mode, services, production database, router, DNS, firewall, or staff accounts.
- **Still pending:** deploy the reviewed `main` commit through a controlled VPS procedure, verify backup and installed SHA/service health, then activate `ADMIN_ACCESS_MODE=public-test` only for the test window. Run `python -m wifiyar.cli create-developer` only after that deployment and after confirming an active Owner exists. Restore `ADMIN_ACCESS_MODE=restricted` when testing is finished.
