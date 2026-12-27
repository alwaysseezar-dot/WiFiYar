# Fixed ZIP Import and Remediation Execution Log

**Status:** In progress — working branch created; extraction workflow and source import are pending. No application fixes or test runs have been made on this branch yet.
**Date opened:** 2026-12-28
**Repository:** `alwaysseezar-dot/WiFiYar`
**Working branch:** `fix/fixed-zip-remediation-2026-12-28`
**Branch starting SHA:** `86323ffe3661952386bd58ec3c66d9482e4fb626`
**Source branch:** `WiFiYar-main-fixed-(1)`
**Source branch SHA:** `86323ffe3661952386bd58ec3c66d9482e4fb626`
**Source branch parent / main baseline:** `f40dc4191c7dcb0350deb3a8f1112583f0cc23fc`
**Source archive:** `WiFiYar-main-fixed (1).zip`
**Archive Git blob SHA-1:** `d983f02fafb9d4ad66b63cc323a6ea0257abce2a`
**Archive SHA-256:** Pending calculation by the extraction workflow.
**Source archive structure inspected:** 604 ZIP entries (552 files and 52 directory entries); all files are under the single `WiFiYar-main/` wrapper. It contains 84 root-level Markdown files and the new `tests/test_input_hardening.py`.

## Why this branch exists

The source branch contains the supplied ZIP as one added Git file; it does not yet contain the ZIP's source changes as individually updated repository files. Its one commit is based directly on the current `main` baseline, and the branch is not behind that baseline. This task therefore uses the supplied branch as the exact source of truth for the archive, then imports the archive contents into a separate task branch. The original source branch and ZIP remain preserved.

The ZIP has a newer internal `CHANGELOG.md` than the source branch's root `CHANGELOG.md`. The archive changelog describes input-hardening changes dated 2026-12-27, including route validation, logout invalidation, API-key validation, settings parsing, staff-form handling, and two browser-test expectation updates. These are candidate changes, not yet independently validated.

## Findings and review context

The work is based on the owner's review and the accompanying Claude findings:

1. Input validation is inconsistent across route and form boundaries; prevent malformed values from crashing handlers or causing partial side effects.
2. Current `main` CI is divided into targeted/path-filtered workflows; establish a stable full PR gate for `main`, without workflow-level path filters.
3. Retain focused tests during development, while running complete backend and browser regression coverage plus static/security checks before merging a PR to `main`.
4. Reduce root documentation clutter while preserving historical changelogs, review records, and execution evidence.
5. Keep performance benchmarking separate from functional correctness; noisy shared-runner latency should be advisory, while 5xx, network failures, unexpected 429s, and functional failures remain blocking.
6. Maintain explicit Level 1 software, Level 2 virtual-hardware, and Level 3 physical/production acceptance records. Automated or CHR simulations must not be reported as physical acceptance.

Related tracking: PR [#39](https://github.com/alwaysseezar-dot/WiFiYar/pull/39) adds `docs/OPEN_ISSUES_REGISTER.md` for findings R-01–R-13. It is open and unmerged. This branch will not modify PR #39 or mark any registered finding resolved without checking the current code and its regression evidence. Other open PRs #36, #37 and #38 are also outside this branch's write scope.

## Execution plan

### Phase 1 — Preserve and import the supplied ZIP

- [x] Re-read the live `AGENTS.md` and `AI_WORKFLOW_PROTOCOL.md` on the source branch. Their blob SHAs are `9a7cad47f04de2446605094fe5ea2eb0cd6bdd41` and `10823d0cf47cd3236cf87b4df9fe30218de60e5e`.
- [x] Confirm source branch head, its parent, archive path and Git blob SHA.
- [x] Create this isolated working branch from the exact source branch head; leave `main` and the source branch unchanged.
- [ ] Add a one-time GitHub Actions extraction workflow scoped only to this working branch and the exact archive path.
- [ ] In Actions, verify the archive's Git blob SHA, compute and record SHA-256, validate ZIP CRCs and the one expected wrapper directory, and reject absolute/traversal paths, backslashes, symlinks/special files, duplicate or case-colliding paths, encrypted entries, and unreasonable file counts or expanded sizes.
- [ ] Scan the extracted file set for local databases, credentials, private keys, development secrets, caches and generated artifacts; stop rather than import anything unexpected.
- [ ] Compare archive file contents against the checked-out branch. Import only changed/new files, do not delete unrelated tracked files, and verify that no existing repository file is missing from the archive.
- [ ] Use GitHub's Git Data API from the workflow to create changed blobs, one tree and one commit, then advance this branch without force. Confirm the branch head before writing so a concurrent branch update causes a safe failure.
- [ ] Verify the resulting tree and commit; remove the ZIP from this working branch only after successful import. Keep the original ZIP and source branch untouched.

### Phase 2 — Review and validate the imported source

- [ ] Compare every imported file against the branch baseline; inspect the full code/test/documentation diff, not only file sizes or the changelog.
- [ ] Verify that existing security controls, branch isolation, financial/accounting atomicity, response contracts, and protected files are preserved.
- [ ] Run the new input-hardening tests and only the directly affected regression/browser tests first. Record exact commands, counts and commit SHA.
- [ ] Investigate failures as product defects, test expectation errors, or environment/setup failures; do not weaken valid tests to obtain a pass.

### Phase 3 — Remediate the highest-priority findings

- [ ] Trace common validation rules and route boundaries; add reusable validation where it genuinely removes inconsistent parsing while preserving endpoint-specific response contracts.
- [ ] Add regression cases for demonstrated malformed-input paths and assert no partial database, session, ledger, or accounting side effects.
- [ ] Create a stable required PR workflow for `main` with no branch/path-level skip filters. It should run the full supported backend test suite, the full Chromium/browser suite, static/style/compile checks, dependency audit and code-security scanning on the exact PR head.
- [ ] Keep targeted tests as the development default. Reserve the complete matrix for PR-to-main acceptance rather than repeating it after every small patch.
- [ ] Review the portal latency benchmark and make noisy shared-runner latency advisory without suppressing functional failures or misleadingly reporting a pass.
- [ ] Keep Android-specific validation in its own job and keep optional CHR/virtual-hardware validation separate from the mandatory hosted-runner gate.

### Phase 4 — Documentation and acceptance records

- [ ] Consolidate the root documentation only after mapping links and release-index references. Preserve historical changelogs and review records under a clearly named archive folder; keep current README, CHANGELOG, STATUS and contributor instructions easy to find.
- [ ] Update the relevant status/changelog/technical guides and this execution log with only verified changes and test evidence.
- [ ] Keep outstanding VPS, physical hAP ax³/Wi-Fi, real-phone captive portal, live-payment, physical-printer and independent offsite-restore checks explicitly marked pending until exercised.

### Phase 5 — Review hand-off

- [ ] Re-read the final diff and compare the final branch against its exact base.
- [ ] Open a draft PR for the coherent remediation work when it is reviewable; select the intended base explicitly.
- [ ] Report exact branch/base/final SHAs, changed files, focused tests and CI evidence, failures/blockers, and Level 1/2/3 acceptance status.
- [ ] Do not merge, release, deploy, change branch protection, or alter production settings without separate owner approval.

## Current checkpoint

- **Branch creation:** Complete. The branch was created from source branch SHA `86323ffe3661952386bd58ec3c66d9482e4fb626`; compare against the source branch reports identical at creation.
- **Plan file:** Being committed as the first working-branch change.
- **Extraction workflow:** Not yet created or run.
- **Source extraction/import:** Not yet performed.
- **Application fixes:** Not yet started.
- **Tests/CI:** Not run on this branch.
- **Main, source ZIP branch and open PRs #36–#39:** Not modified.

## Remediation progress — 2026-12-28

### ZIP import completed
- GitHub Actions run [52173168587](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52173168587) completed successfully on workflow commit `4caa01c67c8b821112633589beec18708872e1b4`.
- Import commit: `e8f2a132be89d8b5e31c6d4205ce54764d073df3`.
- Archive Git blob SHA-1: `d983f02fafb9d4ad66b63cc323a6ea0257abce2a`; SHA-256: `e18ff51be7a9471b263d0900f1e05f5f0d70a8ee197bd0c2d1d0abdd9cffb3f4`.
- ZIP integrity/path checks passed. 604 entries / 552 files; 22 changed/new files imported; 530 unchanged files matched byte-for-byte. The ZIP was removed from this working branch only. The original source branch still preserves it.
- First workflow attempt failed only at the Git ref update endpoint after archive validation; corrected to `PATCH /git/refs/heads/{branch}`. No files were committed by the failed attempt.

### First code remediation — login throttle canonicalization
- Finding: login throttle keys were built from raw lowercased identifiers, while customer account lookup applies NFKC/casefold to usernames and phone normalization to legacy phone aliases. Equivalent spellings could therefore evade the per-IP/identifier pair budget.
- Changed `wifiyar/security.py` to canonicalize customer and reservation identifiers consistently before both counting and checking failed-login budgets. Staff identifier behavior remains unchanged; no global or shared-IP hard lock was added.
- Added regression coverage for full-width username variants and alternate Iranian phone spellings for customer and reservation login.
- **Validation passed:** workflow run [52173693380](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52173693380), exact checked-out commit `b5a3c2d0fb242c5535d2b572f64f5489008a4e68`: `py_compile` passed; `python -m unittest -v tests.test_login_lock` passed (12 tests); `python -m unittest -v tests.test_input_hardening` passed (17 tests). This was focused backend validation, not full CI or browser acceptance.

### Focused backend validation and test correction history
- Added `.github/workflows/fixed-zip-focused-regressions.yml` to compile changed security/test modules and run the login-throttling and imported input-hardening tests on this task branch.
- Initial run [52173446713](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52173446713), commit `e36a5d92fc40fda0ef45c7d78ec829709deac219`, failed: two newly added phone tests incorrectly assumed domestic `09…` and international `+98…` formats already resolve to one account identity. They do not; that broader canonical-phone policy remains tracked separately. The workflow summary also initially used shell command substitution for the SHA; corrected.
- Corrected the fixtures to use ASCII and Persian digit spellings that the existing `util.norm_phone` actually normalizes identically.
- Workflow run [52173693380](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52173693380), exact tested commit `b5a3c2d0fb242c5535d2b572f64f5489008a4e68`, passed: compilation; `tests.test_login_lock` (12 tests); `tests.test_input_hardening` (17 tests). This is focused backend validation only.
- Browser-test corrections: `tests/test_portal_browser.py` keeps the updated `username` selector. `tests/test_site_browser.py` now asserts the single exact legitimate label `<label for="aName">نام نمایشی</label>`, removes only that exact label from the scan, and then checks that no other occurrence of the demo marker remains. This replaces the earlier broad global string deletion that could hide additional occurrences.
- Expanded the focused Actions workflow to install pinned Playwright 1.66.1/Chromium and execute only the two corrected browser tests.
- Workflow run [52173910772](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52173910772) passed on exact commit `9a888e03a3f4ac386b9002e1e736235e49335300`: compile step; `tests.test_login_lock` (12); `tests.test_input_hardening` (17); corrected Chromium browser tests (2). The job ended successfully. The log shows a non-fatal `ResourceWarning` for an unclosed socket after the tests; it is recorded for later triage, not suppressed. This run is focused coverage only, not a full-suite/browser-suite run.

### R-06 — contact footer fallback fix committed; validation pending
- Finding: `renderContact()` replaced the whole static `#contact` footer with only configured values. When contact settings were blank this removed the address, hours and visit link.
- Changed `site/pi-cafe-reservation/app.js` to update only the fields with configured values, preserve the static address/hours/visit fallback, restore the default address if a setting is cleared, and remove only optional phone/social/map links when cleared. Dynamic links are created with DOM text nodes/properties rather than concatenating user settings into HTML.
- Marked static fallback elements in `site/pi-cafe-reservation/index.html`.
- Added `test_contact_defaults_survive_blank_and_configured_settings` covering blank settings, configured address/contact links, and clearing settings again.
- Extended the focused Actions job to run that browser regression, the previous two corrected browser tests and the mobile/desktop visual-acceptance screenshot test; screenshots are uploaded as a short-retention artifact.
- Source/workflow commits: app `b6974f6ad2f1872e4cabef8546ce32d92c85b395`; HTML `0a1a07dcca39792f1d8299cd32f7b45c57828c62`; browser regression `70cb0b049884a35862bc7320d880f4aac451e50d`; focused workflow `fd251ef1f86cf4b98ee525653b7ceee8deacdbc1`.
- **Validation passed:** run [52174209868](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52174209868) on exact commit `fd251ef1f86cf4b98ee525653b7ceee8deacdbc1`: 12 login tests, 17 input-hardening tests, and 4 Chromium browser tests passed. The browser set included the contact regression, both corrected ZIP browser tests, and mobile/desktop visual-acceptance screenshots; artifact [18000789506](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52174209868/artifacts/18000789506) uploaded successfully. This was focused validation, not full CI.

### R-11 — floor-order branch routing fix and focused validation
- Finding: `floor_order` used `g.staff["branch_id"]` to validate menu items and assign the order. A global manager has a NULL staff branch, even when ordering for a branch-specific seat session.
- Fix: `wifiyar/web/floor.py` now loads the session through `_mine(sid)`, uses its `branch_id` for `food._lines` and `food._insert`, and retains the manager identity in `sold_by`.
- Regression: `test_global_manager_floor_order_uses_session_branch_and_rejects_other_branch_items` verifies that the branch-2 session order is written to branch 2, is linked to the seat session, and rejects a branch-1 menu item.
- **Validation passed:** run [52174464470](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52174464470), exact tested commit `fa9028706ff01fe1d96304e8deeb7e7cf83f765d`: 12 login tests, 17 input-hardening tests, 21 floor tests (including the new regression), 7 style/structural tests and 4 Chromium browser tests passed; the mobile/desktop screenshot artifact was uploaded. This is focused validation, not the full project suite.

### R-04 follow-up — strict third contract assertion and browser test resource cleanup
- The third stale test, `tests/test_v5_9_28.py::test_a_wrong_type_answer_is_422_with_a_code`, previously only checked the error code when status happened to be 422. It now requires both HTTP 422 and `invalid_input` for the deliberately wrong-typed registration payload.
- Fixed unclosed source-file reads in the site browser test using context managers; site and portal test server teardown now calls `server_close()` after `shutdown()` to release listening sockets.
- Added `tests.test_v5_9_28` to the focused branch workflow and its compile step.
- **Validation passed:** run [52174839697](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52174839697), exact tested commit `6bd97af65cebd926e542114e4361997f2926e8e8`: compilation; `tests.test_login_lock` (12); `tests.test_input_hardening` (17); `tests.test_v5_9_28` (17, including the strict 422 assertion); `tests.test_floor` (21); `tests.test_code_style` (7); and 4 Chromium browser tests all passed. Browser source file and server socket warnings no longer appeared. Screenshot artifact [18002775195](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52174839697/artifacts/18002775195) uploaded. This remains focused validation, not a full-suite result.

### R-12 investigation — residual guest-to-account association, scope guard verified
- `accounts.upsert_external()` returns an existing account when a guest-supplied phone matches an account phone, without proving phone ownership. The guest reservation is consequently stored against that existing account. This association behavior remains present and is not marked fixed.
- The privilege impact is more limited than an ordinary account takeover: a reservation-code login creates a customer session with `via="reservation"` and binds it to one reservation id/public id; `/portal/account` renders only `reservation_access.html`, which shows that one booking and its associated internet state.
- The API decorator `@api(customer=True)` explicitly allows full customer access only for a customer bearer token or a portal session whose `via` is `password` or `register`. A reservation-code session is refused with HTTP 403 `reservation_scope`; it cannot use customer wallet/reservation APIs through that session. `spend_ok()` also limits credit spending to strong logins.
- **Conclusion:** the supplied concern is valid as an identity-linking/data-integrity issue, but the inspected code does not support describing it as unrestricted account takeover. Keep the phone-ownership/account-linking policy unresolved; add a regression locking the reservation-scope protections. Do not introduce duplicate account records or a schema migration without a deliberate owner-approved design.

### Permanent main PR gate added — execution awaits a main-targeting PR
- Added `.github/workflows/main-pr-full-gate.yml`. It triggers on all `pull_request` events targeting `main` and pushes to `main`; there are deliberately no branch- or path-level skip filters on this workflow.
- It runs the complete Python unittest discovery (including Chromium browser tests), Python compileall, Node syntax checks for the public site JavaScript, dependency audit (`pip-audit -r requirements-lock.txt`) and Bandit (`bandit -ll -r wifiyar`).
- Existing Android and optional RouterOS CHR/simulated-hardware validation remain separate. CHR is not made a mandatory hosted-runner job.
- **Validation state:** workflow added at commit `e7dab9e9f100c5fc9c3adb8836021e9a6bbc9c89`; it has not yet run because no PR from this branch to `main` has been opened. Repository branch-protection settings are not changed, and I could not verify which status checks administrators have marked required.

### R-12 — reservation identity-boundary review
- Inspection confirms `accounts.upsert_external()` associates a guest reservation with an existing account solely by phone; it does not verify control of that phone. That residual account-linking policy remains unresolved.
- The downstream exposure is intentionally narrowed: reservation-code login carries `via="reservation"` and binds the portal session to one reservation id/public id. `/portal/account` renders only `reservation_access.html`, not the registered-account page. In `wifiyar/web/auth.py`, every `@api(customer=True)` route rejects a reservation-scoped session with HTTP 403 `reservation_scope`; `spend_ok()` does not permit wallet spending for a reservation-code login.
- Added regression `tests/test_reservation_internet.py::test_guest_phone_matching_an_account_stays_reservation_scoped` (test commit `f9ff2b00b6a2dbd6d18861dc8f462471f1049652`) to lock the observed limitation. It demonstrates the reservation is attached to the existing account but the portal/API session remains limited. The test is included in the focused workflow path and test command. Run [52175378348](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52175378348) passed on exact commit `9d98c435745b07afe7a883925571053d575cdeda`; the full reservation-internet suite passed 12 tests, including the new case.

### Parallel PR overlap — integration coordination required
- Open PR #36 overlaps this branch in public-site JavaScript/HTML and browser tests.
- Open PR #37 overlaps reservation portal code and reservation-internet tests.
- Open stacked PR #38 (based on PR #36) overlaps the public-site index and browser tests.
- These PRs have not been modified. This remediation branch remains based on the supplied ZIP branch, which in turn was based on the existing main baseline. Before merging, reconcile those overlapping changes against the intended integration order; do not reset or silently rebase another workstream. PR #39 is the independent issue-register documentation PR and remains untouched.

### Current focused validation gate — final result on 2026-12-28
- Latest run [52174839697](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52174839697), exact test commit `6bd97af65cebd926e542114e4361997f2926e8e8`, completed successfully.
- Results: compile step passed; login 12/12; imported input hardening 17/17; legacy input-contract suite 17/17; floor suite 21/21; project style/structural checks 7/7; selected Chromium browser tests 4/4. The full log contains no ResourceWarning after the file/server cleanup.
- Screenshot artifact [18002775195](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52174839697/artifacts/18002775195), SHA-256 `98f6afa623a2b130bd1b1a73c499e5b1ae8fe152532c20352e92a824d708eb79`, uploaded successfully.
- This is a focused milestone run, not the complete project test suite; the unfiltered main PR gate has been added separately and will execute against a future PR to `main`.


### Latest focused validation — R-12 guard also passed
- Run [52175378348](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52175378348), tested SHA `9d98c435745b07afe7a883925571053d575cdeda`, completed successfully.
- Results: login throttling 12/12; input hardening 17/17; legacy input contract 17/17; floor 21/21; reservation internet 12/12 (including the new R-12 isolation case); style 7/7; selected Chromium browser tests 4/4. Python compilation also passed. No ResourceWarnings appeared.
- Screenshot artifact [18001882316](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52175378348/artifacts/18001882316) uploaded successfully; SHA-256 `e17f1767a269b802b0909a48e26f10a9d827d57eb856174adc8bf500b49e67a6`.
- **Total: 90 focused tests passed**, plus compilation. This is a focused milestone, not complete repository-wide CI.

