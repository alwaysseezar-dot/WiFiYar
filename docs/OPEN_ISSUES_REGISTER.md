# WiFiYar Open Issues Register

**Purpose:** Durable working register for unresolved defects, test gaps, owner decisions, and review limitations. Update this file when an item is fixed, rejected, deferred, or superseded. Do not mark an item resolved merely because a branch or PR exists; verify the relevant change and its focused regression evidence first.

**Last reviewed:** 2027-01-01  
**Previous review source:** `REVIEW_2026-12-27_alpha-7.2.0_Claude(1).md` (owner-provided attachment)  
**Previous review baseline:** main at f40dc4191c7dcb0350deb3a8f1112583f0cc23fc (historical review baseline; Alpha 9 merged to main at 36feeeed9554fd267fd97c357f790cfddb25e92d)  
**Baseline verification:** this was the latest main SHA when the owner review was performed. It is now a historical review baseline; current main includes the Alpha 9 squash merge.

## Latest owner-audit disposition — 2027-01-01

- PR [#91](https://github.com/alwaysseezar-dot/WiFiYar/pull/91) merged into protected `main` at `3ae46febc9296653eea3f0c1276966bc4165cb2c`.
- Final exact-head [run #53148312170](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53148312170) passed all four required checks on PR head `88aa2be8cd440352cc32f8bf48646783712e19ad` / base `bce32205d43ae016a8aa12fd7fcd83e6dba6e644`. The explicit regression set preflighted at **71 cases** and ran **71 tests, 0 failures**. Full discovery and Chromium were disabled.
- The merged code covers staff Telegram password-change/TOTP gates, cashier correction boundaries, Windows loopback defaults, obsolete Alpha5 workflow removal, reservation RouterOS transaction leases, indexed normalized-phone lookups, adapter invalidation, API-key actor/collection restrictions, discount validation, safe health/ledger reporting, exact receivables totals and atomic backup manifests.
- Passwordless external-customer account claiming remains **deferred / unresolved** until an owner-approved proof-of-phone-possession flow and abuse/rate-limit design exist. Do not allow name/phone-only takeover.
- Browser-localStorage booking-history visibility remains **Low / conditional** on a shared browser profile; no code change was included.
- No production migration, VPS deployment, live payment/router/printer operation, customer-data change or release was performed as part of PR #91.
- PR #93 is merged to protected `main` at `e7cb8aa614e50547f69f644533ca4fe1afae0025`. Its final exact-head run #53179154779 passed all four required checks and executed 78 cases / 0 failures; the merged tree matches the tested candidate. PR #92 is also merged at `51ee6f480a6aa346b5998c19ace8b222825ddc0d`; final run #53179711685 passed all four checks with 0 product tests selected, and the merged tree matched its tested candidate.

## Historical pre-merge owner-audit checkpoint — superseded by PR #91 merge

- Static owner audit baseline: protected `main` at `bce32205d43ae016a8aa12fd7fcd83e6dba6e644`; candidate branch `fix/owner-audit-remediation-2027-01-01`; draft PR [#91](https://github.com/alwaysseezar-dot/WiFiYar/pull/91).
- Initial exact-head gate [#53138548830](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53138548830) **failed**. Dependency audit and Bandit passed. Formatting/static checks failed on a truncated reservation test file plus pending reflow; the full Python/Chromium run executed 1,239 tests and reported 4 failures, 13 errors and 2 skipped.
- The main failure groups were: missing `wifiyar_norm_phone` registration on backup verification connections; a truncated `tests/test_reservation_internet.py`; incorrect cashier close-count, phone-rate-limit and RouterOS adapter-pool fixtures. The failures and repairs are detailed in `docs/OWNER_AUDIT_REMEDIATION_EXECUTION_LOG_2027-01-01.md`.
- Repairs are committed in the candidate: shared SQLite UDF registration reused by backup verification; expression-index backup regression; complete reservation Internet test restoration with RouterOS transaction-boundary coverage; corrected isolated fixtures; and deterministic reflow for the ledger and Telegram files.
- Second gate attempt [#53142665108](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53142665108) passed dependency audit and Bandit but failed the remaining Telegram reflow check; its regression job was cancelled on branch advancement. The last four audit-log lines were reformatted in code checkpoint `b01e61436fb0c3aed4bbbc82afee27e119c82cca`. Final validation is pending on the documentation-synced head.
- **No finding below is marked resolved yet.** The final documentation-synced PR head still needs all four required checks to pass. The failed first run is diagnostic history only.
- The Telegram review includes staff who enabled TOTP voluntarily, not only roles listed in `REQUIRE_2FA_ROLES`; the bypass is covered in the candidate.
- Passwordless external-account claim remains open/deferred until an approved proof-of-phone-possession flow exists. Do not assign a password to an existing external account based only on public name and phone submission.
- LocalStorage booking-history exposure is Low and conditional on a shared browser profile; no code change is included.
- The removed Alpha5 workflow attempted direct pushes to the selected ref. Its presence does not establish that branch protection was bypassed; no successful bypass was verified.
- Candidate changes are not merged or deployed. Protected `main`, the VPS and live services remain unchanged.

### Pre-merge finding assessment (historical; superseded by the final PR #91 gate)

| Finding | Candidate disposition | Evidence still required |
|---|---|---|
| Telegram bot bypassed staff password-change / TOTP controls | Implemented, including enabled-TOTP consistency and migration 0044 | Final PR gate and TOTP regression within it |
| Cashier correction outside the current shift | Implemented: same cashier, current open shift and sale time after shift open | Corrected refund/correction regression and final PR gate |
| Passwordless external customer account cannot be safely claimed | **Deferred / unresolved** pending phone-possession verification | Owner-approved OTP/recovery flow and abuse/rate-limit design |
| Windows autostart exposed Flask development server on LAN by default | Default bind is loopback; explicit `-Lan` opt-in retained for trusted test LAN only | Windows script regression and operator acceptance; never expose Flask dev server publicly |
| Obsolete Alpha5 archive workflow had direct-push capability | Workflow deleted from candidate; protection bypass not proven | Final PR gate only; retain historical evidence without claiming successful bypass |
| Reservation connection held a DB write lock over RouterOS calls | Short DB lease and separate validation/write transactions; RouterOS calls outside write transaction | Restored reservation integration simulation and final PR gate |
| Public reservation throttles scanned large datasets | Indexed normalized-phone SQL count queries; migration 0042 | Auth/public API and reservation regressions, migration in final PR gate |
| Router connection changes left stale adapters cached | Adapter fingerprint now covers credentials/TLS/host/port/hotspot settings | Corrected router-pool fixture, router update regression and final PR gate |
| API-key tab audit actor and drawer collections | API key actor recorded by request audit context; cash/POS/transfer collections require human staff | Tab API regression and final PR gate |
| Invalid discount plan could cause a database error/500 | Validate positive existing plan before insert; API catches integrity error defensively | Pricing regression and final PR gate |
| Corrupt health detail / unknown ledger code broke reporting | Malformed health detail degrades; unknown account code gets safe fallback label | Health/token-brake and refund/ledger regressions and final PR gate |
| Receivables list limit also capped the aggregate total | One CTE query returns bounded rows plus exact aggregate total | Tab/receivables regression and final PR gate |
| Backup manifest was non-atomic / permission-unrestricted | Temp file, fsync, atomic replace, POSIX restrictive modes | Backup/restore regression, including phone-expression-index verification, and final PR gate |
| Phone lookup canonicalized every account in Python | Deterministic SQLite normalization function plus expression index; migration 0042 | Customer auth/public API regressions, backup verification and final PR gate |

**Selector / scope:** the shared `wifiyar/db.py` change forces the conservative full Python/Chromium suite (85 discoverable modules). Explicit migration mappings 0042–0044 and service/API owning mappings are covered by selector regressions; see `docs/CI_TESTING_POLICY.md`.

**Next validation:** inspect the final complete base-to-head path selection and require all four PR checks to pass on the latest PR head/base pair. No merge, production migration, VPS or router operation is authorized by this record.

---

## Current checkpoint — 2026-12-30

- PR #60 was merged to protected main at `f299e49275ddbdbdda658b06405947dc0498d005`; its exact-head required CI passed before merge. The older issue/PR narratives below are retained as audit history and may describe earlier snapshots.
- PR [#64](https://github.com/alwaysseezar-dot/WiFiYar/pull/64) merged the source fix into protected `main` at `3dd7a49e8861e5557cc59427af9a3277b19689ff`. Final exact-head CI passed in run `52612335221`: four required jobs, 12 modules / 69 tests / 0 failures.
- Issue [#63](https://github.com/alwaysseezar-dot/WiFiYar/issues/63) remains open for its operational portion only: no actual same-host staging service, synthetic DB, isolated credentials, worker, watchdog, or loopback health check has been provisioned/verified on the VPS. The merged implementation preserves production `127.0.0.1:8000` and lets staging use an independent loopback port. See `docs/STAGING_SAME_HOST_FA.md`.
- No VPS or live system was changed. Creating a staging instance and proving its isolation remain separate operational acceptance steps.

## Status at a glance

## Owner-supplied six findings — 2026-12-29

The owner supplied six additional findings and explicitly withdrew the whole-table booking path and the heartbeat-gated watchdog concern. The six findings were checked against main SHA `1a912e3a5f0dfe565c85a3e18002466b3556ee46`; all six claims were confirmed. Remediation is on branch `fix/cafe-pi-owner-findings-2026-12-29`; candidate SHA `2a8d8e968c20e18c2166371879ecf2dd42a22090` passed the four required PR checks in [run 52560958226](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52560958226), including 25 focused modules / 324 tests / 0 failures. The fixes are **not merged**; PR #59 remains open pending owner approval.

| Finding | Severity | Candidate correction | Validation state |
|---|---|---|---|
| 1. Table 7 chair mode/default and availability | Medium | First Cafe Pi seed enables chair sales only when no saved setting exists; explicit owner-off is preserved. Cashier form, whole-table mode, map/day availability, preview note and regressions are aligned. | Code/tests committed; CI PASS on `2a8d8e968c20e18c2166371879ecf2dd42a22090` (52560958226), awaiting owner merge approval. |
| 2. Telegram reservation-button onboarding | Medium | Manual now documents `/myid`, `TELEGRAM_STAFF_MAP`, active staff identity and `reservations.manage`; group membership alone is insufficient. | Documentation committed; PR gate PASS on `2a8d8e968c20e18c2166371879ecf2dd42a22090` (52560958226), awaiting owner merge approval. |
| 3. Private webhook destination instructions | Minor | Legacy `WEBHOOK_ALLOW_PRIVATE=1` instruction marked superseded; explicit `WEBHOOK_PRIVATE_ALLOWLIST` reference added. | Documentation committed; PR gate PASS on `2a8d8e968c20e18c2166371879ecf2dd42a22090` (52560958226), awaiting owner merge approval. |
| 4. Accounting API key scope list | Minor | `accounting:write` added to documented API-key scope inventory. | Documentation committed; PR gate PASS on `2a8d8e968c20e18c2166371879ecf2dd42a22090` (52560958226), awaiting owner merge approval. |
| 5. Reservation-code auth statement | Minor | Stale claim that the guard is absent from main removed; current `403 reservation_scope` behavior and regression files documented. | Documentation committed; PR gate PASS on `2a8d8e968c20e18c2166371879ecf2dd42a22090` (52560958226), awaiting owner merge approval. |
| 6. `link_put` exception handling | Low | Only SQLite uniqueness conflicts return fixed 409; unexpected failures reach the generic request-ID 500 handler. | Code/tests committed; CI PASS on `2a8d8e968c20e18c2166371879ecf2dd42a22090` (52560958226), awaiting owner merge approval. |

No schema migration is required by these changes. The existing whole-table booking implementation and watchdog behavior are out of scope and remain unchanged.


## Alpha 9 merged-to-main checkpoint — 2026-12-28

- PR [#41](https://github.com/alwaysseezar-dot/WiFiYar/pull/41) was squash-merged into protected main; merge/current main SHA: 36feeeed9554fd267fd97c357f790cfddb25e92d.
- On pre-merge code head 6ecd284da4b7ca11c6ede59ea423ecd31f4f4a64, PR and push full gates both passed all four jobs, including 1,174 Python/Chromium tests (2 skipped): [PR run 52352409916](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52352409916), [push run 52352403730](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52352403730).
- Browser synchronization finding R-04 is resolved in merged code and has focused plus full-suite evidence.
- The supplemental 70-client benchmark on the pre-merge candidate missed aggregate p95 <2.00s twice (2.81s and 2.01s, both with zero 5xx/network errors and zero 429s). The post-merge run on actual main passed at 1.75s with zero 5xx/network errors and zero 429s (run 52356395713).
- Post-merge full/operational/simulation/recovery workflows on main SHA 36feeeed are tracked in STATUS.md; their in-progress states must not be presented as passes.



| ID | Report severity | Current register status | Summary |
|---|---|---|---|
| R-01 | High | **Resolved and merged to main in PR #41** | Customer/reservation throttle keys now canonicalize equivalent username and phone spellings before counting failures. |
| R-02 | High | **Merged to main; focused acceptance PASS; pre-rollout data audit pending** | Reservation contact phone is stored independently and used for follow-up, payment retry, reservation-code login, customer history and staff views; migration 0039 adds/backfills the field. |
| R-03 | High | **Merged to main; focused acceptance PASS** | Staff mid-seat walk-ins require numbered chairs, one per person; the whole-table resource remains separate and public `s7` is excluded from generic walk-in choices. |
| R-04 | Medium | **Resolved and merged to main; final PR full gate PASS** | The wallet/account-switch browser test reselects its intended booking day after reload and waits for the matching `s4` 14:00 slot. Focused public-site checks and the exact-head PR full gate passed; wallet, account-isolation and no-double-debit assertions remain unchanged. |
| R-05 | Medium | **Merged to main; focused acceptance PASS; legacy-data audit pending** | New customer usernames and new/reset passwords use ASCII Latin input; existing non-Latin usernames and Unicode password hashes remain usable for login. A count-only audit command is available. |
| R-06 | Medium | **Resolved and merged to main in PR #41** | Empty optional contact settings preserve the static address, opening hours and visit fallback. |
| R-07 | Medium | **Resolved and merged to main in PR #41** | Invalid minimum-notice and single-chair quotes return the documented `valid=false` response rather than an unhandled 500. |
| R-08 | Medium | **Merged to main; focused acceptance PASS; canonical-phone data audit pending** | Iranian domestic and international-prefix formats normalize to one mobile form. Customer creation checks are serialized; legacy collisions fail closed and can be counted without exposing phone values. |
| R-09 | Medium | **Merged to main; focused acceptance PASS** | Public `s7` is the canonical editable whole-table tariff for online bookings and cashier `mid-table` sessions; independent legacy mid-table pricing rules are retained but no longer applied. |
| R-10 | Low | **Merged to main; focused acceptance PASS** | Online food ordering is derived from café opening/closing times: opens 30 minutes earlier and closes 30 minutes earlier; derived values are read-only. |
| R-11 | Low | **Resolved and merged to main in PR #41** | Floor orders and menu-item validation now use the validated seat-session branch. |
| R-12 | Low | **Merged to main; disposable migration and secure virtual RouterOS acceptance passed; production rollout pending** | Guest access remains reservation-scoped. Migrations 0038/0039 passed on disposable SQLite, and reservation principals passed against disposable RouterOS CHR 7.25.3 using API-SSL with a SHA-256 certificate pin. No production database or physical router was changed. |
| R-13 | Low | **Current-facing documentation correction merged to main; post-merge docs synchronized by follow-up PR** | README and STATUS now distinguish the current `main` baseline from dated historical snapshots and the unmerged integration branch. |

## Browser regression follow-up — 2026-12-28

The previous PR full-gate failure on `ff9b8248e5fa59ea3a6dfdf7332d5a2031600e09` was in `test_late_wallet_payment_response_after_account_switch_is_not_shown`. The test selected tomorrow before a reload, while the page reload reset the calendar's selected day. It now reselects tomorrow and waits for the matching `s4` 14:00 slot before continuing. All security and financial assertions are retained. The change remains **pending focused and final CI acceptance** until evidence on the new exact head is recorded.

## Latest integrated stack checkpoint — 2026-12-28

The current owner-finding, R-12 and CHR TLS work is integrated in [PR #41](https://github.com/alwaysseezar-dot/WiFiYar/pull/41), on branch integration/alpha9-consolidation-2026-12-28 at exact code head ff9b8248e5fa59ea3a6dfdf7332d5a2031600e09, based on unchanged main SHA f40dc4191c7dcb0350deb3a8f1112583f0cc23fc.

- PR #43 owner fixes merged into PR #42 at 7b6551ee87231ee633737b2b51cbe5eaa9cd5ff7.
- PR #44 secure CHR API-SSL hardening merged into PR #42 at bace9e80873bd22d1bf33e8ae98eac1600a38571.
- PR #42 (R-12, migrations 0038/0039 and secure CHR acceptance) merged into PR #41 at 1198bf4c524f723307bc1981207147ecb969b78b.
- PR #41 remains open and Draft. No merge to main, live migration, release or deployment has occurred.

### Latest exact-head CI qualification

On ff9b8248e5fa59ea3a6dfdf7332d5a2031600e09, push run [52342895806](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52342895806) passed all four full-gate jobs, including 1,174 Python/Chromium tests with 2 skipped. The PR-triggered run [52342904506](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52342904506) tested the same SHA: style/compile/JavaScript, dependency audit and Bandit passed, but complete Python/Chromium failed with one error and 2 skipped. The failing test is tests.test_site_browser.TestSiteInBrowser.test_late_wallet_payment_response_after_account_switch_is_not_shown; after reload, the expected s4 14:00 slot was queried before the calendar grid was ready. The same browser suite passed in the push event on the identical SHA, so a test synchronization race is suspected but not yet proven. This follow-up remains open.

The same-head focused public-site, reservation identity, Alpha 8 operational, branch-guard, self-test/recovery and simulated-hardware workflows passed in runs 52342904474, 52342904490, 52342904460, 52342904467, 52342904475 and 52342904578. Secure CHR/API-SSL and disposable migrations passed on PR #42 head in [run 52340775852](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52340775852).

Do not merge PR #41 while the PR full-gate failure remains unresolved. Production migration, live data audit and physical/deployment acceptance are separate rollout tasks.

## Historical source-candidate implementation record — 2026-12-28

The six findings R-02, R-03, R-05, R-08, R-09 and R-10 were originally implemented on the separate candidate branch alpha_9_owner_findings_fixes_2026_12_28, based on PR #42 head 051a0913b1f040eeef2c35ab6c14b3e9c8df0d2e. That source branch was consumed by PR #43 and merged into PR #42; the resulting work is now included in the PR #41 integration stack. The original source branch remains preserved. The current state is recorded above.

- **R-02:** migration `0039_reservation_contact_phone.sql` stores a booking's contact phone independently and backfills existing bookings from the account phone. Public follow-up, signed-in booking, payment retry, reservation-code login, customer history and staff reservation/refund views use the booking contact value.
- **R-03:** the staff walk-in form and service require one distinct chair per person for `mid-seat`; `mid-table` reserves all 13 chairs. Public `s7` is no longer offered as a duplicate generic walk-in resource.
- **R-05:** new usernames and new/reset passwords use ASCII Latin input. Legacy non-Latin usernames and existing Unicode password hashes remain login-compatible. `python -m wifiyar.cli audit-customer-credentials` reports counts without displaying personal values.
- **R-08:** Iranian mobile formats are canonicalized. Registration, cashier creation and external upsert perform duplicate lookup and insertion inside serialized SQLite write transactions; existing duplicate groups fail closed and are not auto-merged. Run the audit command against the target database before rollout.
- **R-09:** public resource `s7` is the single editable whole-table tariff source. Cashier `mid-table` billing uses the same base price and hourly rules; legacy `mid-table`-specific rules remain stored and are shown as unused rather than deleted.
- **R-10:** food ordering uses a date-aware window from café opening minus 30 minutes to café closing minus 30 minutes. The old independent food-hour values are derived/read-only, including explicit 24-hour operation handling.

Focused regression coverage has been added for these behaviors, including migration 0039, legacy credential compatibility, phone collisions, reservation-specific phone flow, staff chair allocation, shared cashier/online pricing and food-order boundaries. The dedicated Actions workflow is configured to run on a PR targeting the PR #42 acceptance branch. The exact PR #43 focused acceptance later passed in [run 52331481211](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52331481211): 48 tests in 54.667 seconds on synthetic PR merge commit `d78809db6da3035d3a9ec26160b0ad1947296d45` (source head `8871ba24fe85e4196ec6e8568e780157737b2fe6`, base PR #42 head `051a0913b1f040eeef2c35ab6c14b3e9c8df0d2e`). The focused workflow also passed compilation, deterministic formatting, reflow/style, JavaScript syntax and mobile/desktop browser evidence upload. These findings are included in the PR #41 integration stack but are not merged into `main`. Production migration 0039, the live customer credential/phone audit and device deployment remain pending.

The finding narratives below preserve original review evidence and cause descriptions. The Status at a glance table and Latest integrated stack checkpoint above are authoritative for current state; older disposition details below are historical snapshots. The original owner decisions for R-02, R-03, R-05, R-08, R-09, R-10 and R-12 remain the policy baseline. All current integration work is on PR #41, based on main at f40dc4191c7dcb0350deb3a8f1112583f0cc23fc; none has been merged to main or deployed.

---

## Verified disposition and evidence — 2026-12-28

Historical implementation review below: it was performed against integration head 6a0bdb5282fcba14220d544c312a059c9774e62c, before the PR #42/#43 stack was integrated. It is retained for audit history and is superseded by the latest integrated stack checkpoint above.

| Finding | Verified implementation status | Focused evidence |
|---|---|---|
| R-01 | Customer and reservation login throttle identifiers now use NFKC/casefold username normalization and the existing phone normalization before constructing the pair-scoped throttle key. The NAT-safe policy is retained; no global hard lock was added. | [Run 52174839697](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52174839697) passed the 12 login-throttling tests on `6bd97af65cebd926e542114e4361997f2926e8e8`; the same exact integration head also passed the full PR gate (see CI note below). |
| R-04 | Both reported stale browser expectations and the wrong-type registration response assertion were corrected. The main PR full gate now runs complete unittest discovery, including Chromium, rather than only compiling the browser file. | [Run 52174839697](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52174839697) passed the corrected focused browser/API tests. The complete Python/Chromium job passed in [PR run 52182685049](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182685049) on exact head `6a0bdb5282fcba14220d544c312a059c9774e62c`. |
| R-06 | Blank optional contact values no longer erase the static contact fallback; configured optional links update only their own elements. | [Run 52174209868](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52174209868) passed the contact browser regression and mobile/desktop screenshots on `fd251ef1f86cf4b98ee525653b7ceee8deacdbc1`. |
| R-07 | Minimum-notice and single-chair quote refusals are caught by the quote service and returned as `valid=false` with a reason. | The public-quote regressions are in `tests/test_input_hardening.py`; [run 52174839697](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52174839697) passed the 17 input-hardening tests. |
| R-11 | The floor order branch is taken from the validated seat session, and menu-item selection is checked against that same branch. | [Run 52174464470](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52174464470) passed 21 floor tests on `fa9028706ff01fe1d96304e8deeb7e7cf83f765d`. |
| R-12 | Reservation-code access stays tied to one booking; the added data-plane creates a random hotspot principal per reservation, separates reservation grants from account-wallet grants, and scopes counter/usage/reconciliation/device-limit handling to that reservation. | [Run 52175378348](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52175378348) passed the reservation-session scope regression. On the current integration head, [run 52182685047](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182685047) passed the reservation identity/grant isolation workflow. Migration 0038 remains unapplied to live infrastructure. |

### CI qualification

On exact code head `6a0bdb5282fcba14220d544c312a059c9774e62c`, the PR-triggered [full-gate run 52182685049](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182685049) passed all four jobs: complete Python/Chromium, style/compile/website JavaScript, dependency audit and Bandit. The Alpha 8 focused workflow including the strict historical ZIP scan passed in [run 52182685024](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182685024); reservation isolation passed in run 52182685047; public terms/Chromium passed in run 52182685133.

A separate push-triggered full-gate run, [52182677524](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182677524), tested the **same SHA** and failed only its complete Python/Chromium job after 1,161 tests. The error was `tests.test_site_browser.TestSiteInBrowser.test_late_wallet_payment_response_after_account_switch_is_not_shown`: the browser helper could not find the expected `s4` 14:00 slot. The push run's style/compile, dependency audit and Bandit jobs passed. This is a separate full-suite/browser reliability follow-up; it does not reinstate the original R-04 stale selectors/assertions, which were corrected. Do not describe the overall CI result as uniformly green until this discrepancy is resolved.

R-03 is resolved in the PR #43 candidate: the staff walk-in/floor path now submits distinct numbered chair selections to `seats.start(..., chairs=...)`, which validates one chair per person and retains the whole-table occupancy rule. Focused regression `test_staff_walkin_midseat_claims_only_selected_numbered_chairs` passed in run 52331481211. The customer-facing table/spot popup remains the intended public reservation UX and is preserved.

R-02, R-05, R-08, R-09 and R-10 now have candidate implementations with focused acceptance evidence in run 52331481211, as summarized above. R-05 and R-08 still require a count-only audit against the actual target database before rollout; no account merge or automatic rename is permitted.

## Findings

### R-01 — High: Customer login throttling can be bypassed

**Evidence in review:** Dynamic reproduction. Thirty failed attempts using one phone number triggered the lock. Sixty attempts using different spacing variants of that same number did not; the correct password was then accepted with HTTP 200. Forty full-width variants of a username also avoided the lock. Each attempt used a fresh device cookie; the report notes that a delay of up to 0.2 seconds still applied.

**Cause described:** The throttle key uses the raw identifier after only `strip()` and `lower()`, while account lookup applies stronger normalization (NFKC for usernames and phone normalization for phone aliases). Equivalent login identifiers can therefore produce separate counters.

**Likely repair:** Generate throttle keys from the same canonical identifier used by account lookup. Preserve the intended pair-scoped hard limit and do not introduce a global hard lock that could let one person block customers sharing a NAT.

**Relevant code:** `wifiyar/security.py`, `wifiyar/web/api_common.py`, `wifiyar/web/portal.py`, `wifiyar/services/accounts.py`.

### R-02 — High: Signed-in reservation phone is discarded

**Evidence in review:** Dynamic reproduction. A customer account without a phone submitted a reservation with `09125550000`. The stored reservation phone was `None`; follow-up with the submitted number returned 404; after confirmation, reservation-code Wi-Fi login using that number failed.

**Cause described:** The authenticated customer reservation route passes the phone from `g.customer["phone"]` into reservation/payment creation instead of preserving the phone submitted in the reservation form. The account phone is optional, and the reservation does not separately persist the form phone.

**Owner decision (2026-12-28):** Do not require phone confirmation or ownership verification. Save the phone entered in the reservation form on that reservation itself, even when the signed-in customer account has no phone. Keep account phone optional; do not force an account-phone update or OTP/SMS step. This implies reservation-level persistence and a migration for the new field; existing reservations can remain empty.

**Implementation requirement:** preserve the submitted contact phone through reservation creation, follow-up/lookup and any reservation-code flow without treating it as proof of account ownership.

**Relevant code:** `wifiyar/web/api_reservations.py`, reservation schema/migrations, reservation follow-up and reservation-code login paths.

### R-03 — High: A single mid-seat walk-in can block the whole middle table

**Evidence in review:** Dynamic reproduction. One walk-in was entered using the generic “present guests” page for “middle-table seats (per person)”. A later attempt to reserve chair 5 was rejected as occupied.

**Cause described:** The generic `/admin/seats` flow has no numbered-chair selector. A `mid-seat` walk-in without chair numbers is interpreted by the reservation logic as all 13 chairs. The same generic resource list also exposes the online `s7` reservation resource as a walk-in choice, creating multiple choices for the same table.

**Owner clarification (2026-12-28):** The site already displays the table layout; when a table is selected, a popup lets the customer choose the desired spot. Keep and reuse this existing table/spot-selection experience; do not redesign it or replace it with an unnumbered middle-table choice.

**Implementation requirement:** verify that the exact walk-in / present-guests path implicated by the report reaches this spot picker and stores only the selected chair(s). A single-person walk-in must not occupy all 13 chairs. A full-table booking may still reserve all 13. If the reported admin path does not currently use the existing selector, connect that path to it or route staff through the existing floor-map selector.

**Relevant code:** `wifiyar/web/seats.py`, `wifiyar/services/seats.py`, `wifiyar/services/reservations.py`, `wifiyar/web/floor.py`, `admin/seats.html`.

### R-04 — Medium: Three stale tests and incomplete browser CI coverage

**Failures reported:**

| Test | Reported mismatch |
|---|---|
| `tests/test_portal_browser.py` | Still fills `input[name=phone]`, while the current login form uses `username`. |
| `tests/test_site_browser.py` | Rejects the substring “نمایشی”; the current “نام نمایشی” label triggers this broad assertion. |
| `tests/test_v5_9_28.py` | Expects `invalid_input`, while the registration path returns `invalid_customer` for the tested invalid-customer case. |

The report says the two browser tests passed in a separate copy after the stale expectations were adjusted, identifying those two failures as test issues rather than proof of a product defect. The test contract for the registration response still needs to be checked against the intended API contract before changing the assertion.

**CI gap reported:** The main branch guard runs only `test_version`; `test_site_browser.py` is compiled, not executed, in `alpha7-selftest.yml`; only selected portal browser tests run in Alpha 8; the full matrix is configured on older branches.

**Required repair:** Correct selectors/assertions without weakening meaningful coverage, then make the relevant browser suites run in a focused CI workflow on the active integration branch. Report actual tests and exact SHA; a compile step is not a browser test.

**Relevant files:** `tests/test_portal_browser.py`, `tests/test_site_browser.py`, `tests/test_v5_9_28.py`, `.github/workflows/`.

### R-05 — Medium: Equivalent Persian/Arabic usernames are treated as different

**Evidence in review:** Dynamic reproduction:
- Both `کیان` (Persian letters) and `كيان` (Arabic kaf/yeh) registered successfully as separate usernames.
- `ali۱` and `ali1` were accepted as separate usernames.
- `علی‌رضا` with a zero-width non-joiner/half-space was rejected.

**Cause described:** Username normalization uses NFKC/casefold but does not unify Arabic/Persian kaf and yeh or Persian/ASCII digit forms, and does not support the tested half-space form.

**Owner decision (2026-12-28):** Usernames and passwords must use English/Latin characters, not Persian or Arabic letters. Do not transliterate Persian/Arabic credential input or silently map it to another username.

**Implementation safeguards:** restrict new credential input to the agreed English/Latin character set (ASCII letters, digits and permitted password symbols). Before enforcing this on existing accounts, audit usernames already stored with non-Latin characters and define a compatibility/migration path so existing customers are not unexpectedly locked out. No automatic account merging or renaming.

**Relevant code:** `wifiyar/services/accounts.py`, username validation and migration tests.

### R-06 — Medium: Contact details disappear from the website

**Evidence in review:** Browser reproduction at 390 px width. With default/empty settings, `#contact` becomes empty after page load; the address and opening hours present in the static `index.html` are removed.

**Cause described:** `renderContact()` builds replacement HTML only from configured settings and assigns it to `#contact`, replacing the static fallback even when no configured values exist.

**Likely repair:** Preserve the static fallback when settings are blank; replace only fields for which a configured value exists. Add a regression test for empty settings and configured settings.

**Relevant code:** `site/pi-cafe-reservation/app.js`, `site/pi-cafe-reservation/index.html`.

### R-07 — Medium: Invalid `/public/quote` requests can return HTTP 500

**Evidence in review:** Dynamic reproduction of two cases:
1. A single-chair quote while single-chair sales are disabled.
2. A requested start time earlier than the configured 60-minute notice window.

Both returned HTTP 500 in the report.

**Cause described:** The chair-mode and notice-window checks in `services/reservations.py` are outside the relevant `try` block, allowing a domain `ResError` to escape through the public quote API wrapper.

**Required repair:** Handle these domain validation failures at the service/API boundary and add regression tests for both cases. Preserve the repository's established quote response contract: invalid quotes may intentionally use HTTP 200 with a stable `data.valid=false` and a user-facing reason. Do not switch to HTTP 422 or invent a new response shape without confirming the contract.

**Relevant code:** `wifiyar/services/reservations.py`, `wifiyar/web/api_reservations.py`.

### R-08 — Medium: Equivalent Iranian phone formats can create duplicate accounts

**Evidence in review:** Dynamic reproduction. After registering `09121234567`, registration using `+989121234567` was also accepted.

**Cause described:** `util.norm_phone` removes selected punctuation/spacing and normalizes digits, but does not canonicalize Iran's domestic and international prefix forms into one identity.

**Owner decision (2026-12-28):** WiFiYar serves customers in Iran; support for foreign phone numbers/customers is not required.

**Implementation recommendation:** normalize equivalent representations of the same Iranian mobile number (for example, 0912… and +98912…) to one canonical domestic value so they cannot create duplicate accounts. This is a formatting equivalence for an Iranian number, not international-customer support. Reject non-Iranian country codes. Audit existing accounts for duplicates before enforcing uniqueness or running a migration. Never use a matching phone number alone as proof that a guest owns a registered account.

**Relevant code:** `wifiyar/util.py`, customer account registration, phone uniqueness checks and migrations.

### R-09 — Medium: Sample middle-table prices differ between website and cashier

**Evidence in review:** Using the sample `seed_pi_cafe` data, a one-hour online reservation for all 13 chairs totals 1,500,000, while the cashier's “middle table (complete)” sample tariff is 250,000 per hour.

**Important limitation:** The source code labels these as sample prices. The review did not establish the owner's approved real-world tariff.

**Owner decision (2026-12-28):** Pricing must remain flexible/configurable, and corresponding online and cashier prices must match. No fixed amount or tariff value was approved in this decision.

**Implementation requirement:** use one authoritative configurable tariff for the same service/resource, duration and quantity in both online booking and cashier flows. Do not hard-code the sample seed amounts as the real café tariff; keep the amount editable through the existing authorized pricing configuration.

**Relevant code:** `wifiyar/cli.py` seed data, online resource pricing, walk-in/cashier pricing.

### R-10 — Low: Café, food-order, and website opening hours differ

**Evidence from code/configuration review:** Café hours are configured as 10:00–22:30, while online food orders are configured for 08:00–23:00. The report notes that the food-order availability check uses its own window, so orders/payment may be accepted outside café opening hours. Website hours in `index.html` and `about.html` are hard-coded even though operating hours can be changed through settings.

**Owner decision (2026-12-28):** Online ordering opens 30 minutes before the café's configured opening time and closes 30 minutes before its configured closing time.

**Implementation requirement:** calculate the window from the authoritative café-hours settings, rather than hard-coding a separate food-order schedule. Keep the public website hours consistent with those settings. For example, with café hours of 10:00–22:30, online ordering would be 09:30–22:00; if café hours change, the order window must move with them.

**Relevant code:** `wifiyar/settings.py`, `wifiyar/services/food.py`, `site/pi-cafe-reservation/index.html`, `site/pi-cafe-reservation/about.html`.

### R-11 — Low: Floor order may use the manager's branch instead of the session branch

**Evidence:** Code-path finding in the report; not described as a dynamic reproduction.

**Cause described:** `floor_order` checks the floor session, but food line lookup/insertion uses `g.staff["branch_id"]`. For a global manager whose staff branch is `NULL`, an order for a branch-specific session may be recorded without the session's branch and may not appear in that branch's kitchen queue.

**Likely repair:** Derive the order branch from the validated floor session, while retaining session/branch authorization checks and validating that the menu item belongs to the same branch. Add tests for a global manager ordering on a branch-specific session and for a same-branch staff user.

**Relevant code:** `wifiyar/web/floor.py`, `wifiyar/services/food.py`, floor session and kitchen queue tests.

### R-12 — Low: Guest reservation phone can be attached to an existing account without ownership verification

**Evidence:** Code-path finding in the report; not described as a dynamic reproduction.

**Cause described:** Guest reservation processing calls `upsert_external` with the supplied phone. If the phone matches an existing account, that account ID is returned without OTP or other proof of phone ownership. The report says this can attach a guest reservation to another user's account and can prevent the guest from later registering with the same phone.

**Owner decision (2026-12-28):** Do not require OTP, phone ownership confirmation or another proof-of-phone step for guest reservations. Customers should be able to say they have made a reservation and the café clerk checks it in person. Avoid a flow that makes ordinary guests feel distrusted or creates unnecessary friction.

**Security boundary:** a guest reservation may remain associated with a matching phone for operational lookup, but that match must not grant access to the registered customer's broader account. Keep reservation-code access limited to the specific reservation; block unrelated reservations, wallet actions and customer-account APIs. The clerk's in-person reservation check is the intended confirmation step.

**Relevant code:** `wifiyar/services/accounts.py` (`upsert_external`), `wifiyar/web/portal.py` reservation login, guest reservation API.

### R-13 — Low: `STATUS.md` has stale/conflicting current-state statements

**Evidence:** The review found two different historical commit SHAs described as current `main` and identified the reviewed `main` SHA as `f40dc4191c7dcb0350deb3a8f1112583f0cc23fc`. On 2026-12-28, the live `STATUS.md` still contains older statements describing `b0f36d8...` and `f5d3bc9...` as the current/main SHA, without an unambiguous current-head statement for `f40dc...`.

The document also contains historical CI evidence that must remain attached to its exact historical commit; older green jobs must not be presented as validation of a newer SHA.

**Version identifier:** The application identifier `alpha-7.2.0` is intentionally retained according to the project status notes. Do not change it as part of this documentation repair without owner approval.

**Likely repair:** Add one clearly dated “current repository state” block with the verified `main` SHA and clearly label previous hashes and CI results as historical snapshots. Preserve the history rather than deleting it.

**Relevant file:** `STATUS.md`.

---

## Review evidence and limits

The supplied review reported the following environment and results:

- Linux, Python 3.12.3, one CPU, Flask 3.1.3, Playwright 1.63.0, Chromium. The reviewer noted CI uses Playwright 1.66.1.
- Non-browser tests: 95 files, 94 passed and 1 failed.
- Browser tests: 2 files, both failed in the review environment (see R-04).
- `pip-audit` against `requirements-lock.txt`: no known dependency vulnerabilities reported.
- `bandit -ll`: no high-severity findings reported.

These results belong to the review's checked-out baseline and environment. They are not a current CI run for a later commit and do not establish that the full suite is green now.

**Areas not deeply audited by the supplied review:** payment and reconciliation (only a brief look), accounting ledger, wallet, Worker, RouterOS synchronization, backups, Telegram, installation scripts, Windows behavior, and Android internals (only README, manifest, and panel routes were reviewed).

**External tests blocked/not performed in that review:** physical router, live payment gateway, VPS, printer, and APK build. Do not describe those systems as tested or accepted based on this report.

This register is a tracking record of the supplied review, not a complete security audit or proof that no additional defects exist.

## Suggested remediation order

1. Address R-01, R-02, and R-03 (high-severity authentication, reservation-contact, and seat-availability behavior). Resolve the owner choices for R-02 and R-03 before schema/UI implementation.
2. Repair R-04 and R-07 with focused regression tests and correct response-contract assertions.
3. Define identity normalization/migration safeguards for R-05 and R-08; review R-12 as part of the same identity-boundary work.
4. Fix R-06 and R-11 with targeted UI/branch-isolation tests.
5. Obtain owner decisions for R-09 and R-10 before changing prices or operating windows.
6. Reconcile R-13 without rewriting historical CI or silently changing the intentional application version identifier.

## Owner decisions recorded (2026-12-28)

The owner decisions for **R-02, R-03, R-05, R-08, R-09, R-10 and R-12** were recorded on 2026-12-28. Their implementation status is now separated: R-12 is implemented in integration code; disposable SQLite migration and real RouterOS CHR control-plane acceptance passed in GitHub Actions, while production migration and physical-router rollout remain pending; R-03 is only partially implemented; R-02, R-05, R-08, R-09 and R-10 remain open. R-01, R-04, R-06, R-07 and R-11 are resolved against the original review findings. R-13 is resolved in current-facing documentation; historical status snapshots remain dated and preserved.

## Resolution log

Add a dated entry below for every finding changed. Include the branch/PR, exact commit SHA, focused tests actually run, and the evidence reviewed. Keep unresolved items open until that evidence is verified.

| Date | Finding | Decision/change | Branch / PR / commit | Focused validation | State |
|---|---|---|---|---|---|
| 2026-12-28 | R-01–R-13 | Original review register created; this row remains the historical record of its initial state. | `docs/open_issues_register_2026_12_28` / PR #39 | Documentation review only; product tests not run. | Historical creation record; superseded by the entries below. |
| 2026-12-28 | R-02, R-03, R-05, R-08, R-09, R-10, R-12 | Owner policies recorded: no phone verification; reuse the current spot picker; English/Latin credentials; Iran-only numbers; flexible but equal pricing; online orders offset by 30 minutes; clerk checks guest reservations while access remains reservation-scoped. | PR #39 / commit `5e8b1ce395c87dd42b4224ad426ce97cd3ce4319` | Documentation-only review; no product tests run and no product behavior changed. | Policy decision record; implementation state is updated below. |
| 2026-12-28 | R-01 | Canonical customer/reservation throttle identifiers implemented; pair-scoped hard limit and NAT-safe delay preserved. | PR #40 source branch; incorporated into the PR #41 integration branch by integration merge commit `b8700cc2b60ebf64b73e98365818973629eecd19` | 12 login-throttling tests passed in [52174839697](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52174839697); full PR-gate suite also passed at integration head `6a0bdb5...`. | Resolved in integration code; not merged to `main`. |
| 2026-12-28 | R-04 | Correct the two stale browser expectations and require the exact `422 invalid_input` contract; add full Python/Chromium PR gate. | PR #40 / integration branch / PR #41 | Corrected focused browser/API tests passed in [52174839697](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52174839697); full PR-triggered gate passed in [52182685049](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182685049). A separate push-triggered run on the same SHA exposed one different browser error; see CI qualification above. | Original R-04 findings resolved; separate full-suite browser follow-up remains. |
| 2026-12-28 | R-06 | Preserve the static address/hours/visit fallback when optional contact settings are blank. | PR #40 / integration branch | Contact browser regression and mobile/desktop evidence passed in [52174209868](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52174209868). | Resolved in integration code; not deployed. |
| 2026-12-28 | R-07 | Catch minimum-notice and single-chair domain validation errors in the quote service and return `valid=false`. | PR #40 / integration branch | 17 input-hardening tests passed in [52174839697](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52174839697). | Resolved in integration code; not deployed. |
| 2026-12-28 | R-11 | Route floor orders and validate menu items using the validated seat-session branch. | PR #40 / integration branch | 21 floor tests passed in [52174464470](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52174464470). | Resolved in integration code; not deployed. |
| 2026-12-28 | R-12 | Add reservation-scoped hotspot principal, reservation-only grants, session/usage attribution and reconciliation/device-limit isolation. | PR #37 / integration merge commit `e3c8d51865107180d4d95d9617075a770d57cbd3`; GitHub acceptance branch `alpha_9_r12_github_acceptance_2026_12_28` | Existing reservation isolation passed in [52182685047](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182685047). Disposable SQLite migration 0038 and RouterOS CHR 7.25.3 API/R-12 principal integration both passed on exact commit `b9efecf4858586b7eddaa8adec2063baf7f50203` in [52243768304](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52243768304); the CHR test checked separate identities/limits and independent revocation, then stopped and removed the VM. | Level 1 disposable DB + Level 2 virtual RouterOS accepted; production DB migration and physical hAP ax³ rollout remain pending. |
| 2026-12-28 | R-13 | Clarify the current `main` baseline, identify PR #41 as an unmerged integration branch, and label earlier `main` SHAs as dated historical snapshots. | PR #41 documentation follow-up, starting from `6a0bdb5282fcba14220d544c312a059c9774e62c` | Markdown/link review only; no product tests run. | Resolved in current-facing documentation. |

## PR #43 focused acceptance update — 2026-12-28

| Finding | Candidate disposition | Evidence / remaining boundary |
|---|---|---|
| R-02 | Implemented and focused acceptance passed. | Reservation contact phone is stored independently and used in public follow-up, customer history, reservation-code login, payment retry and staff views. Migration 0039 passed disposable-database backfill tests. No phone OTP/confirmation was introduced. Live migration remains pending. |
| R-03 | Resolved in candidate code; focused acceptance passed. | Staff mid-seat walk-ins require one distinct numbered chair per person; the staff floor route is wired to `seats.start`. Whole-table walk-ins occupy all 13 chairs. |
| R-05 | Implemented and focused acceptance passed. | New usernames/passwords use printable ASCII/Latin input; legacy non-Latin usernames and existing Unicode password hashes remain login-compatible. Run `python -m wifiyar.cli audit-customer-credentials` against the real target database before rollout. |
| R-08 | Implemented and focused acceptance passed. | Domestic and +98 Iranian phone formats normalize consistently; duplicate lookup/insert is serialized and legacy collisions fail closed. Run the count-only credential/phone audit before rollout. |
| R-09 | Resolved in candidate code; focused acceptance passed. | Public `s7` is the canonical whole-table tariff for both website and cashier; legacy `mid-table` pricing rules remain stored but are not independently applied. |
| R-10 | Resolved in candidate code; focused acceptance passed. | Food-order availability derives from café opening/closing with 30-minute offsets; old independent food-hour settings are read-only derived display values. |

Focused evidence: [workflow 52331481211](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52331481211), 48 tests in 54.667 seconds on PR merge commit `d78809db6da3035d3a9ec26160b0ad1947296d45`. This is candidate code acceptance, not `main`, live-database or production acceptance.
