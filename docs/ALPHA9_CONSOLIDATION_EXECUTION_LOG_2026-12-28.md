# Alpha 9 Consolidation Execution Log

**Current checkpoint:** PR #41 was squash-merged into protected main on 2026-12-28. Merge commit/current main SHA: 36feeeed9554fd267fd97c357f790cfddb25e92d. Pre-merge candidate code head: 6ecd284da4b7ca11c6ede59ea423ecd31f4f4a64. Both exact-head PR and push full gates passed before merge. Post-merge workflows are tracked in STATUS.md; no release, production migration or deployment has occurred.
**Last updated:** 2026-12-28

## Merge and final acceptance checkpoint — 2026-12-28

- PR [#41](https://github.com/alwaysseezar-dot/WiFiYar/pull/41) merged successfully by squash; GitHub merge commit 36feeeed9554fd267fd97c357f790cfddb25e92d. main is confirmed at that SHA and remains protected.
- Candidate code head before merge: 6ecd284da4b7ca11c6ede59ea423ecd31f4f4a64; base SHA: f40dc4191c7dcb0350deb3a8f1112583f0cc23fc.
- PR full gate [52352409916](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52352409916) and push full gate [52352403730](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52352403730) passed all four jobs; complete Python/Chromium discovery ran 1,174 tests with 2 skipped.
- Focused public-site, reservation identity isolation, self-test/recovery, branch guard and simulated-hardware workflows passed on the same candidate SHA.
- R-04 browser test synchronization fix is accepted: the test explicitly restores its intended booking day after reload and waits for the expected slot; wallet/account-switch/no-double-debit assertions remain unchanged.
- Supplemental 70-client shared-NAT benchmark on the pre-merge candidate had two misses (p95 2.81s, then 2.01s; both with zero 5xx/network errors and zero 429s). The post-merge run on actual main passed at aggregate p95 1.75s with zero 5xx/network errors and zero 429s ([run 52356395713](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52356395713)).
- Post-merge validation on main SHA 36feeeed9554fd267fd97c357f790cfddb25e92d: branch guard [52356395663](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52356395663), Alpha 8 operational/benchmark [52356395713](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52356395713), simulated hardware [52356395665](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52356395665) and self-test/recovery [52356395648](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52356395648) passed. The main full gate [52356395684](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52356395684) remained in progress at this snapshot.
- No tag, GitHub Release, production migration, VPS deployment or go-live was created. Beta physical and production gates remain separate.


## Browser regression remediation — 2026-12-28 (validated and merged)

- Failing test: `tests.test_site_browser.TestSiteInBrowser.test_late_wallet_payment_response_after_account_switch_is_not_shown`.
- Observed failure: Playwright could not find `.slot[data-code="s4"][title^="14:00 ·"]` immediately after reload.
- Cause identified in test flow: `open(self.tomorrow())` selected tomorrow before login, but `page.reload()` reinitializes the public calendar to its default date. The test waited for account restoration, not for the intended date/slot.
- Change: after reload, explicitly wait for and select `self.tomorrow()`, then wait for the `s4` 14:00 slot within that date's grid before continuing.
- Wallet debit, account-switch, held-response, no-cross-account-display and no-double-debit assertions remain unchanged.
- Validation: **PASS** on code head 6ecd284da4b7ca11c6ede59ea423ecd31f4f4a64; focused site workflow and final PR/push full gates passed. The PR #41 squash merge is recorded in the latest checkpoint above.

## Latest integrated stack and final-gate checkpoint — 2026-12-28

### Current branch and PR

- Integration branch: integration/alpha9-consolidation-2026-12-28.
- Tested integration code head: ff9b8248e5fa59ea3a6dfdf7332d5a2031600e09.
- PR [#41](https://github.com/alwaysseezar-dot/WiFiYar/pull/41) targets main at f40dc4191c7dcb0350deb3a8f1112583f0cc23fc; PR #41 is open, Draft, and not merged. The current review list has no submitted approvals.
- The original source branches remain preserved.

### Completed stack merges

| PR | Integration destination | Merge commit | Included work |
|---|---|---|---|
| #43 | PR #42 source branch | 7b6551ee87231ee633737b2b51cbe5eaa9cd5ff7 | Owner findings R-02/R-03/R-05/R-08/R-09/R-10 |
| #44 | PR #42 source branch | bace9e80873bd22d1bf33e8ae98eac1600a38571 | RouterOS CHR API-SSL with SHA-256 certificate pinning |
| #42 | PR #41 integration branch | 1198bf4c524f723307bc1981207147ecb969b78b | R-12 reservation isolation, migrations 0038/0039 and secure CHR acceptance |

### Exact-head CI results

- Push full gate [52342895806](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52342895806), exact head ff9b8248e5fa59ea3a6dfdf7332d5a2031600e09: PASS, all four jobs. Complete Python/Chromium suite: 1,174 tests, 2 skipped. Static/style/compile/website JavaScript, dependency audit and Bandit also passed.
- PR full gate [52342904506](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52342904506), same exact head: FAIL in complete Python/Chromium, with one error and 2 skipped. The other three jobs (static security, style/compile/JavaScript and dependency audit) passed.
- The sole error is tests.test_site_browser.TestSiteInBrowser.test_late_wallet_payment_response_after_account_switch_is_not_shown. After a page reload and account restoration, the test immediately tries to locate .slot[data-code="s4"][title^="14:00 ·"] before the asynchronous calendar grid has necessarily rendered. The identical test passed in the push run on the same SHA; this points to a likely browser-test synchronization race but does not yet prove that diagnosis. Keep this failure open until the test is stabilized and the PR gate is green.
- Same-head focused PR workflows all passed: Alpha 8 operational [52342904460](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52342904460), branch guard [52342904467](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52342904467), public-site regressions [52342904474](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52342904474), reservation identity isolation [52342904490](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52342904490), self-test/recovery [52342904475](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52342904475), and simulated-hardware acceptance [52342904578](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52342904578).
- Secure CHR/API-SSL and SQLite migration acceptance passed after PR #44 was integrated: [run 52340775852](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52340775852) on PR #42 head bace9e80873bd22d1bf33e8ae98eac1600a38571. The earlier hardening-branch run [52340286070](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52340286070) also passed. The older plain-API CHR run is historical and is not secure acceptance evidence.

### Current disposition

Do not merge PR #41 while the PR-triggered full gate remains failed. The remaining software action is to stabilize the browser test without weakening its assertions, then rerun the focused browser regression and final exact-head gate. Migration on a live customer database, live credential/phone audit, VPS deployment, physical hAP ax³, live payment and physical printer acceptance are not part of this source merge.

---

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
- **PR-triggered run passed:** run [52182685049](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182685049), exact SHA `6a0bdb5282fcba14220d544c312a059c9774e62c`. All four independent jobs passed: complete Python/Chromium discovery (1,161 tests; 1 skipped), dependency audit, static/style/compile/website JavaScript, and Bandit against the protected-`main` baseline.
- **Push-triggered run had one distinct browser error:** run [52182677524](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182677524), same exact SHA. The full suite ran 1,161 tests and failed with one error/one skip in `tests.test_site_browser.TestSiteInBrowser.test_late_wallet_payment_response_after_account_switch_is_not_shown`; Playwright could not find `.slot[data-code="s4"][title^="14:00 ·"]`. The push event's dependency audit, Bandit and static/style/compile jobs passed. This is not the former unittest discovery import error and must remain a separate unresolved browser-suite reliability issue.
- Other exact-head PR checks also passed: Alpha 8 operational plus strict historical archive scan [52182685024](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182685024); reservation identity/grant isolation [52182685047](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182685047); public terms/Chromium [52182685133](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182685133); branch guard [52182685036](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182685036); self-test/recovery [52182685048](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182685048); and simulated acceptance [52182685060](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182685060).
- Do not interpret the PR-event success as making the separate push-event error disappear. The full gate is now active and correctly exposes full browser coverage, but the current combined CI state is not uniformly green.

## Owner requirements to carry into implementation review

- R-02: no phone confirmation/verification; persist the phone supplied for each reservation independently of optional customer-account phone data.
- R-03: keep the current table layout and spot-selection popup; ensure the staff walk-in path uses numbered chair selection and a single spot does not occupy all 13 chairs.
- R-05: usernames and passwords use English/Latin characters; audit existing non-Latin usernames before enforcing migration/compatibility behavior.
- R-08: Iran-only customer numbers; normalize equivalent domestic and +98 representations of Iranian numbers; audit existing duplicates before uniqueness migration.
- R-09: prices remain configurable; corresponding online and cashier tariffs must match.
- R-10: online ordering opens 30 minutes before configured café opening and closes 30 minutes before configured closing.
- R-12: no guest phone ownership verification; clerk checks the reservation in person; reservation-code access remains restricted to that reservation and cannot access unrelated account/wallet features.

## Verified implementation disposition — 2026-12-28

The issue register is now synchronized to the code review of integration head `6a0bdb5282fcba14220d544c312a059c9774e62c`:

- **Resolved in integration code:** R-01 canonical login throttle keys; R-04's original stale browser expectations, strict registration assertion and missing full-suite CI coverage; R-06 contact fallback; R-07 invalid quote handling; R-11 floor order branch routing.
- **Implemented in software; rollout pending:** R-12 reservation-scoped session access and PR #37's separate reservation hotspot principal/grant/usage/reconciliation/device-limit scope. Migration 0038 has not been applied to a live database or production RouterOS device.
- **Partially implemented:** R-03. Public users have the existing table/spot popup, but the staff present-guests form still does not wire chair numbers to the seat-start service.
- **Still open:** R-02 reservation-level contact-phone persistence; R-05 English/Latin-only credential enforcement and legacy-account audit; R-08 Iranian phone canonicalization and duplicate audit; R-09 online/cashier tariff parity; R-10 café-hours-derived food ordering window.
- **Documentation corrected:** R-13. README/STATUS distinguish current `main` base `f40dc419...` from the dated PR #33/#34 history. Detailed evidence is in `docs/OPEN_ISSUES_REGISTER.md`.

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
| 2026-12-28 | PR #37 integrated | Conflict-resolving two-parent merge `e3c8d51865107180d4d95d9617075a770d57cbd3`; parents `c8a8fcef6f5beb1db0ddd376fee8095ceb06003d` and source head `cbaa68dda9caa8786ddec7f896f38761f69ed0e9`; source branch preserved | Retained #36/#38 site/status/changelog and workflow changes; imported reservation code, migration 0038, tests and docs. Exact integration-head reservation isolation workflow passed in run `52182685047` | Integrated; software validation passed; live migration/rollout pending |
| 2026-12-28 | PR #40 integrated | Conflict-resolving two-parent merge `b8700cc2b60ebf64b73e98365818973629eecd19`; parents `71cecc7e1e11565854af3012fd20f310e30f9943` and source head `4f3f4d39c7f16984fa8564ad58da4eda15c6b040`; fixed-ZIP source branch preserved | Merged contact fallback, login canonicalization, floor routing, input hardening, portal URL validation and test cleanup with existing Alpha 9 work. Integrated site/terms browser workflow run `52181262362` passed on this exact merge commit | Integrated; site checks passed |
| 2026-12-28 | PR #39 integrated | Merge commit `deedfd5526720aae4963aec560fc125b803349e8`; source head `a1a0e20a5ad297291d07771cfb5d370c69e23037`; doc-only issue register | Owner decisions and R-01–R-13 register reviewed; product tests not run for this documentation-only PR | Integrated; documentation-only |
| 2026-12-28 | Existing full gate diagnosis | PR #40 source run `52176272145` at `4f3f4d39c7f16984fa8564ad58da4eda15c6b040` | 1,136 tests started; one import error in `test_watchdog` because discovery omitted `-t .`; security jobs skipped; not a full pass | Failed; correction pending |
| 2026-12-28 | Cafe Pi terms browser check | Runs `52180249585`, `52180819750`, `52181262362` | First run found 376px horizontal scroll at 360px; terms header/global box sizing was corrected; subsequent focused runs on CSS-fix commit and PR #40 integration commit passed | Passed after fix; earlier failure preserved |
| 2026-12-28 | Corrected full CI gate | Integration branch, next commit | Correct discovery command `python -m unittest discover -v -s tests -t . -p "test_*.py"`; static/style, full Python/Chromium, pip-audit and Bandit are independent jobs. Push to integration triggers exact-head milestone validation | Workflow correction committed in this integration update; run result pending |
| 2026-12-28 | Consolidated PR to main | Draft PR #41, base `main`, head `integration/alpha9-consolidation-2026-12-28`; source workstreams #36–#40 preserved | Open draft; no merge to `main` | Draft open; merge not authorized |
| 2026-12-28 | Alpha 8 historical archive audit | Initial PR #41 run `52182057264` at `4b7706492c7d513fd93ca1518036fecb36aec09c`; corrected current-head run `52182685024` at `6a0bdb5282fcba14220d544c312a059c9774e62c` | Initial scan found a credential-shaped URL in a reserved-host negative-test fixture; output was redacted. The scanner fix and reserved/non-reserved host regressions passed in the exact-head Alpha 8 operational workflow, including the strict historical ZIP scan. | Passed after fixture-handling correction; development-key filename and redacted legacy candidates remain reported for operator review |
| 2026-12-28 | PR #41 exact-head CI assessment | Code head `6a0bdb5282fcba14220d544c312a059c9774e62c` | PR event: full Python/Chromium, style/compile/Node, pip-audit and Bandit passed in `52182685049`; reservation, site, Alpha 8/archive, branch guard, self-test and simulation workflows passed. Push event `52182677524` failed one separate browser test after 1,161 tests; evidence and selector failure are recorded above. | PR-gate pass; separate push-triggered browser follow-up remains open |
| 2026-12-28 | Findings/documentation reconciliation | PR #41 integration branch; started from code head `6a0bdb5282fcba14220d544c312a059c9774e62c` | Updated `docs/OPEN_ISSUES_REGISTER.md`, `README.md`, `STATUS.md`, `CHANGELOG.md` and this execution log to classify R-01–R-13 using code and exact-head test evidence. Markdown/internal-reference validation only; product tests intentionally not rerun because no executable files changed. | Documentation-only update; `main` unchanged; PR #41 remains draft |
