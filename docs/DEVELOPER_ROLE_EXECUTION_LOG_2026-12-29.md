# Developer role implementation — execution log

Date: 2026-12-29  
Repository: `alwaysseezar-dot/WiFiYar`  
Feature branch: `feat/developer-full-control-role-2026-12-29`  
Base branch: `main`  
Base main SHA: `36feeeed9554fd267fd97c357f790cfddb25e92d`  
Feature branch starting SHA: `aa31202244946d0584bfcb7fa9820264c92be6b3` (open documentation PR #45 head)  
PR: [#46](https://github.com/alwaysseezar-dot/WiFiYar/pull/46), draft, base `main`

## Intended behavior

Add a distinct `developer` staff role with exactly the full current `owner` permission set, including Owner-level special cases, and do not require TOTP by default. Keep the existing default `REQUIRE_2FA_ROLES=owner,manager`. This is application-level authority only, not VPS/root, operating-system, GitHub or cloud-provider access.

## Findings and commits

- `a3f214ee087c94b8e8f4e632884c4e8a0c88fd1b`: added the RBAC role, role label, initial independent RBAC tests and documentation.
- Initial CI on that SHA exposed the SQLite `staff.role` CHECK constraint, which still accepted only owner/manager/cashier/support. Full-suite logs: jobs `162080158358` and `162080157884`, both failed in `RBAC.setUpClass` during developer fixture creation.
- `6308bfe89f5714c78badbefaad62b065c09706be`: included the two additional Owner-level paths found by source review: unrestricted sale correction (`orders._may_correct`) and tab-limit override (`api_customers.tab_charge`), with regression tests.
- `9c71ba3580346dbde5c51d1a6088bfcda343bbae`: added migration 0040 to extend the role CHECK, preserving staff fields/TOTP and linked rows, plus a foreign-key-checking migration-runner path and disposable SQLite acceptance test. The complete format/compile/static step initially required a `db.py` reflow correction.
- `15884e09342da6299f1c337cb8ee09e3d72ee097`: formatting correction committed; the main PR style/compile/website-JavaScript job, static security scan, dependency audit and Alpha 7.2 branch guard passed. A focused reservation-identity job found that an existing legacy migration test intentionally carries three old orphaned references from a v9 fixture. The guard was therefore refined to compare pre/post foreign-key findings and reject only newly introduced violations; the existing fixture must remain intact.
- Main remained at `36feeeed9554fd267fd97c357f790cfddb25e92d`; no merge or production migration has been performed.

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

## Next actions

1. Commit the formatting-only correction and this recovery-log checkpoint.
2. Inspect all workflows/jobs on that exact new SHA, particularly full Python/Chromium and migration acceptance.
3. Fix any actual regression, update this log and project status with exact final SHA/job evidence.
4. Keep PR #46 draft until the complete relevant gate is green and reviewed.
5. Do not merge, run migration 0040 on the live VPS, create staff, or deploy unless separately authorized.

## Production boundary

The new role and migration are not present on the live VPS. No production database, account, environment, secret, service, router, DNS or firewall was changed during this source work.
