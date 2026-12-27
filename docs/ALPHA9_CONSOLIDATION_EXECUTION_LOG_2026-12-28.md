# Alpha 9 Consolidation Execution Log

**Status:** All five source PRs (#36, #38, #37, #40, #39) integrated into the work branch; final full-gate validation pending.
**Last updated:** 2026-12-28

## Approved integration boundary

- Repository: `alwaysseezar-dot/WiFiYar`
- Canonical target after review: `main`
- Protected main baseline: `f40dc4191c7dcb0350deb3a8f1112583f0cc23fc`
- Integration branch: `integration/alpha9-consolidation-2026-12-28`
- Integration branch starting commit: `f40dc4191c7dcb0350deb3a8f1112583f0cc23fc`
- No direct commits to `main`; no release, deployment, database migration or production changes.
- All source branches are to be preserved. Only the integration branch is used to combine their changes.

## Source pull requests and verified heads

| PR | Workstream | Source branch | Head SHA | Original base |
|---|---|---|---|---|
| #36 | Alpha 9 accessibility, RBAC and security | `alpha_9_accessibility_rbac_edgecases_2026_12_27` | `e4f61099571a81cb7b3837a423df8ae69a742044` | `main` |
| #38 | Cafe Pi purchase terms and payment links | `docs/enamad_payment_site_readiness_2026_12_27` | `ff6f1162e09471365df75d20b5bb9615a1c87fba` | PR #36 source branch |
| #37 | Reservation-scoped hotspot identity and credit isolation | `alpha_9_reservation_identity_2026_12_27` | `cbaa68dda9caa8786ddec7f896f38761f69ed0e9` | `main` |
| #40 | Fixed ZIP import and verified remediation fixes | `fix/fixed-zip-remediation-2026-12-28` | `4f3f4d39c7f16984fa8564ad58da4eda15c6b040` | `main` |
| #39 | Owner findings / open-issues register | `docs/open_issues_register_2026_12_28` | `a1a0e20a5ad297291d07771cfb5d370c69e23037` | `main` |

These are point-in-time heads verified before integration. Before each retarget/merge, re-fetch the PR head and require an exact match; stop if a source branch has moved.

## Integration order

1. PR #36 — first shared foundation.
2. PR #38 — preserve its dependency on #36 and retarget it only after #36 is integrated.
3. PR #37 — reservation-principal and credit isolation; resolve overlaps against the already integrated site/portal state.
4. PR #40 — fixed ZIP and focused security/portal/floor/contact remediation; reconcile overlapping files rather than taking either side wholesale.
5. PR #39 — independent documentation register; integrate after implementation findings are reconciled.

Source branches and existing commits are not to be reset, rebased, force-pushed, deleted or repurposed. Merges in this process target this integration branch only, never `main`.

## CI correction required

Previous full-gate run:
- Run: https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52176272145
- Tested commit: `4f3f4d39c7f16984fa8564ad58da4eda15c6b040`
- Result: failed in full unittest discovery after 1,136 tests with one import error and one skipped test.
- Failure: `tests/test_watchdog.py` imports `tests.support.env` using a relative import, but the workflow used `python -m unittest discover -v -s tests -p "test_*.py"`, causing it to load `test_watchdog` as a top-level module.
- Compile and website JavaScript syntax steps passed. Dependency audit and Bandit were skipped because the test step failed. Browser screenshot artifact was uploaded.
- Correct discovery command: `python -m unittest discover -v -s tests -t . -p "test_*.py"`.
- The corrected full gate should run once against the completed integration head, with independent jobs so a test failure does not suppress dependency and static security scans.

## Owner requirements to carry into implementation review

- R-02: no phone confirmation; preserve the reservation contact phone independently of the optional account phone.
- R-02: no phone verification; persist the phone supplied for the reservation independently from optional customer-account phone data.\n- R-03: keep the current table layout and spot-selection popup; ensure walk-in staff paths use it and a single spot does not occupy all 13 chairs.
- R-05: usernames and passwords use English/Latin characters; audit existing non-Latin usernames before enforcing migration/compatibility behavior.
- R-08: Iran-only customer numbers; normalize equivalent domestic and +98 representations of Iranian numbers; audit existing duplicates before uniqueness migration.
- R-09: prices remain configurable; corresponding online and cashier tariffs must match.
- R-10: online ordering opens 30 minutes before configured café opening and closes 30 minutes before configured closing.
- R-12: no guest phone ownership verification; clerk checks the reservation in person; reservation-code access remains restricted to that reservation and cannot access unrelated account/wallet features.

## Validation policy

- During reconciliation, run only tests relevant to the specific changed files/behavior and directly affected dependencies.
- UI changes require relevant browser checks and project-standard mobile/desktop screenshots.
- Run the full suite and the independent security jobs at the completed integration milestone, not after every merge.
- Keep software acceptance separate from virtual CHR and physical hAP ax3 / phone / printer / live-payment / VPS acceptance.
- A CI result counts only for the exact commit SHA tested.

## Change and validation ledger

| Date | Step | Commit / PR | Validation | Status |
|---|---|---|---|---|
| 2026-12-28 | Created integration branch from verified protected main baseline | `integration/alpha9-consolidation-2026-12-28` at `f40dc4191c7dcb0350deb3a8f1112583f0cc23fc` | Branch ref verified | Passed |
| 2026-12-28 | PR #36 integrated | Merge commit `5bfcb6f8e116bf93a84f8c6c20c0dd98736d0916` on the integration branch; PR #36 retargeted to integration and merged; original head `e4f61099571a81cb7b3837a423df8ae69a742044` preserved on source branch | Existing exact-head workflows for PR #36: Alpha 8 operational checks, simulated-hardware acceptance, Alpha 7.2 branch guard, and Alpha 7.x focused recovery checks all passed | Passed |
| 2026-12-28 | PR #38 integrated | Merge commit `c8a8fcef6f5beb1db0ddd376fee8095ceb06003d`; stacked PR #38 retargeted to integration after #36; source head `ff6f1162e09471365df75d20b5bb9615a1c87fba` preserved | Initial Chromium test found 376px horizontal scroll at 360px; CSS fix `60bf7bede0d63eaab3e6b571e24ddd402fa507d1` passed run `52180819750`; combined terms/contact/site checks passed again on PR #40 merge commit `b8700cc2b60ebf64b73e98365818973629eecd19` in run `52181262362` | Passed |
| 2026-12-28 | PR #37 integrated | Conflict-resolving two-parent merge `e3c8d51865107180d4d95d9617075a770d57cbd3`; parents `c8a8fcef6f5beb1db0ddd376fee8095ceb06003d` and source head `cbaa68dda9caa8786ddec7f896f38761f69ed0e9`; source branch preserved | Retained #36/#38 site/status/changelog and workflow changes; imported reservation code, migration 0038, tests and docs. Five existing focused workflows had passed on exact source head; combined integration tests pending | Integrated; validation pending |
| 2026-12-28 | PR #40 integrated | Conflict-resolving two-parent merge `b8700cc2b60ebf64b73e98365818973629eecd19`; parents `71cecc7e1e11565854af3012fd20f310e30f9943` and source head `4f3f4d39c7f16984fa8564ad58da4eda15c6b040`; fixed-ZIP source branch preserved | Merged contact fallback, login canonicalization, floor routing, input hardening, portal URL validation and test cleanup with existing Alpha 9 work. Integrated site/terms browser workflow run `52181262362` passed on this exact merge commit | Integrated; site checks passed |
| 2026-12-28 | PR #39 integrated | Merge commit `deedfd5526720aae4963aec560fc125b803349e8`; source head `a1a0e20a5ad297291d07771cfb5d370c69e23037`; doc-only issue register | Owner decisions and R-01–R-13 register reviewed; product tests not run for this documentation-only PR | Integrated; documentation-only |
| 2026-12-28 | Existing full gate diagnosis | PR #40 source run `52176272145` at `4f3f4d39c7f16984fa8564ad58da4eda15c6b040` | 1,136 tests started; one import error in `test_watchdog` because discovery omitted `-t .`; security jobs skipped; not a full pass | Failed; correction pending |
| 2026-12-28 | Cafe Pi terms browser check | Runs `52180249585`, `52180819750`, `52181262362` | First run found 376px horizontal scroll at 360px; terms header/global box sizing was corrected; subsequent focused runs on CSS-fix commit and PR #40 integration commit passed | Passed after fix; earlier failure preserved |
| 2026-12-28 | Corrected full CI gate | Integration branch, next commit | Correct discovery command `python -m unittest discover -v -s tests -t . -p "test_*.py"`; static/style, full Python/Chromium, pip-audit and Bandit are independent jobs. Push to integration triggers exact-head milestone validation | Workflow correction committed in this integration update; run result pending |
| 2026-12-28 | Consolidated PR to main | Draft PR #41, base `main`, head `integration/alpha9-consolidation-2026-12-28`; source workstreams #36–#40 preserved | Open draft; no merge to `main` | Draft open; merge not authorized |
| 2026-12-28 | Alpha 8 historical archive audit | PR #41 run `52182057264` on `4b7706492c7d513fd93ca1518036fecb36aec09c` | 130 focused tests passed. Strict historical ZIP scan found a credential-shaped URL in `tests/test_web_helpers.py` on reserved `.example` host (synthetic negative-test fixture), one known development-key filename and 129 credential-assignment review candidates; output redacted. Added reserved-host suppression and positive/negative regression tests; rerun pending | Failed on test-fixture false positive; fix committed for recheck |
