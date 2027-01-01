## Current project checkpoint — 2027-01-01

## Independent post-audit remediation — working branch 2027-01-02

- **Branch:** `fix/post-audit-remediation-2027-01-02`, created from the exact live `main` base `f2a6954901dd1dd7c722cd190a9859b1f00941f6`. PR #96 / `arena/8d55dcfe-wifiyar` remains untouched; no merge or deployment is authorized or performed.
- Scope: independently reworked the security and reliability changes from PR #96, including Fernet key normalization, concurrent TOTP single-use, callback amplification limits, typed duplicate-payment review handling, guest claim behavior preserving the documented phone-reclaim path and requiring the browser key for purchases without a phone, portal session context integrity, audit phone privacy, shared ledger rows, scrypt transaction duration, Telegram sale/code atomicity, expired-token persistence, secret-safe release packaging, forwarded-host trust and lockout cleanup.
- Additional corrections: guest claim keys are stored as a one-way fingerprint plus encrypted recovery copy, checkout retries restore the original cookie, and legacy raw-key/keyless rows remain compatible; TOTP disable preserves the just-consumed step; Telegram code stash commits atomically with the sale and is not dropped after a successful send merely because cleanup fails; release archive checks reject symlink entries, do not follow source symlinks, and filter sensitive directory components with innocent-looking contents.
- Product/operations limitations are explicit: a lost guest claim cookie has no self-service recovery flow; Telegram may deliver the same confirmation more than once when delivery acknowledgment is ambiguous; encrypted unsent code stashes remain until delivery or manual handling; Windows PowerShell has not been runtime-tested.
- **Validation history:** the first exact-head gate attempt, [run #53201998986](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53201998986) on `1d49ca3812f657ef24eb4cb709fc467a965acfed`, was blocked before test execution by the malformed environment-loader test import; the style check also identified three files needing deterministic reflow. **Zero test cases executed** and the 100-case ceiling was not approached. These were diagnostic preflight results, not product-test evidence. The later exact-head runs below resolved these blockers; all executions used `tools/run_bounded_tests.py --plan` and remained at or below 100 cases.
- The next exact-head gate, [run #53206024897](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53206024897) on `77be85f05387200f698dd4f9d2c3f6b4c8d283c2`, passed formatting/static rules, full-project Python compilation, website JavaScript syntax, Bandit differential scanning, and locked dependency audit. Its test selector reached bounded preflight but was blocked by two incorrect release-test class names; the workflow skipped execution, so **0 test cases ran**. Those two incorrect class identifiers were corrected in the following update.
- The corrected exact-head gate, [run #53206314457](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53206314457), successfully preflighted and executed **96 / 100** focused cases. It reported **93 passing, 2 errors and 1 failure**. Review traced the two errors to tests calling the paid-purchase lookup before settlement (`code_enc` is deliberately NULL until payment verification), and the failure to Werkzeug's default `/` cookie-path lookup for a cookie correctly scoped to `/portal`. The application paid-only lookup and cookie scope are intentionally retained; the regression tests are corrected to exercise the intended state and path. The regression fixtures were corrected in the following test-only update.
- **Final exact-head validation: PASS** on `75b33ba5601018a511a393f11522b817a8365c4b` in [run #53206578621](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53206578621): **96 / 100 tests, 0 failures**; all five jobs succeeded (scope classification, focused regression tests, locked dependency audit, formatting/Python compilation/website JavaScript, Bandit differential scan). PR #99 remains draft and unmerged; this is software-CI acceptance only, not Windows PowerShell, live gateway/Telegram, deployed Nginx/TLS, RouterOS or physical-device acceptance.

- PR [#97](https://github.com/alwaysseezar-dot/WiFiYar/pull/97) adds a fail-closed docs-only fast path to the main PR gate. Exact-head run [#53183127657](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53183127657) passed the scope job and all four existing required checks on head `9352f8bcca005c3e256629423a99a43b5778c7f1`; the tooling group preflighted and passed 92/100 cases. The docs-only job-skip branch has classifier regression coverage; this follow-on documentation-only PR is also intended to verify the workflow-level skip behavior.
- PR finalization now follows a single-pass sequence: finish review and required documentation before final CI, freeze the exact candidate while checks run, fix only genuine blockers, and merge promptly once current required checks and review conditions pass with owner authorization.
- Source/CI integration on protected `main` includes owner-audit PR [#91](https://github.com/alwaysseezar-dot/WiFiYar/pull/91), bounded test-group PR [#93](https://github.com/alwaysseezar-dot/WiFiYar/pull/93), and Android CI trigger PR [#92](https://github.com/alwaysseezar-dot/WiFiYar/pull/92), all merged. The code/CI integration baseline is `51ee6f480a6aa346b5998c19ace8b222825ddc0d`; the later documentation-only status sync [PR #94](https://github.com/alwaysseezar-dot/WiFiYar/pull/94) merged at `b0644e2ed79181109850838cb98bc66fc7e71497`. This ledger distinguishes the functional baseline from subsequent documentation-only commits.
- PR #91 final exact-head gate [run #53148312170](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53148312170): four required checks passed; **71 / 100 cases** executed, 0 failures.
- PR #93 final exact-head gate [run #53179154779](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53179154779): four required checks passed; **78 / 100 cases** executed, 0 failures. The merged tree matched the tested candidate tree.
- PR #92 final exact-head gate [run #53179711685](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53179711685): four required checks passed; **0 product tests selected** because the complete PR diff changed only workflow/documentation files. Full-suite discovery and Chromium were disabled; Android build workflow did not trigger.
- PR #92 was squash-merged at `51ee6f480a6aa346b5998c19ace8b222825ddc0d`. Its merged tree exactly matched its refreshed candidate tree; no redundant post-merge rerun was needed.
- The global limit remains **100 individual test cases per execution**. Exact preflight is mandatory before any test execution; unrestricted discovery and over-limit parallel chunks are prohibited.
- Passwordless external-customer account claiming remains deliberately deferred pending proof-of-phone-possession. Shared-browser localStorage booking-history exposure remains Low/conditional.
- Cafe Pi preview and design work remains isolated from the main application. No preview implementation, data, deployment or infrastructure was mixed into these CI changes.

## Domain test-group refactor — merged to protected main (PR #93, 2027-01-01)

- Added 28 named, non-overlapping test entrypoints under `tests/groups/`, while preserving all concrete `tests.test_*.py` import paths used by shared fixtures and historical workflows.
- The changed-path selector maps product/test changes to narrow domain groups, reports expanded modules, and installs Chromium only for portal/public-site browser groups. Broad, global database, dependency and shared-fixture changes remain fail-closed until an explicit bounded selection is defined.
- The registry verifies one owner per concrete test module, imports every group, and keeps every group at or below 100 cases. The largest group is `reservation_payments` at **94 cases**; the common changed-path matrix also stays within the hard limit.
- Final exact-head PR gate [run #53179154779](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53179154779) passed all four required checks on head `3f0e72a996f44752de83f949d8231de1679fdda7`. The selector chose only `tooling`, expanded seven concrete modules, preflighted **78 cases**, and executed **78 tests with zero failures**. Chromium and full-suite discovery were skipped.
- PR #93 was squash-merged at `e7cb8aa614e50547f69f644533ca4fe1afae0025`. The merged tree exactly matches the tested candidate tree `b7b043d7ebf6cd797bceb5a711e23d891ce3703d`; no post-merge test rerun was needed.
- No application runtime behavior, VPS, database, payment, router, customer or production state changed.

## Android Alpha CI trigger correction — merged to protected main (PR #92, 2027-01-01)

- Root cause: `.github/workflows/android-alpha.yml` was listed in both automatic trigger path filters, so editing the workflow alone caused Android lint/APK assembly to run on unrelated changes. PR #91's accidental build is recorded in [run #53148312101](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53148312101); it uploaded debug artifact `18404364224` (2.55 MB), not a release or deployment.
- The candidate removes the workflow-file path from both automatic filters. Push and pull-request builds now require `android/**`; intentional `workflow_dispatch` remains available. Android source and application behavior are untouched.
- The refreshed exact PR head `3ee24286c30ed42b698858ab14731ab0b16f627a` / base `e7cb8aa614e50547f69f644533ca4fe1afae0025` passed all four required checks in [run #53179711685](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53179711685). The selector explicitly selected 0 product tests; full discovery and Chromium were disabled. Android Alpha itself did not run for this workflow/docs-only diff.
- PR #92 was squash-merged at `51ee6f480a6aa346b5998c19ace8b222825ddc0d`. The merged tree matches the tested candidate tree `7d13e13cee0cc3425c1880bb293ace649de89763`; no post-merge run was necessary. No APK release, app-store publication, device deployment or production system changed.


---

## Historical owner-audit repair checkpoint — pre-merge diagnostics (2027-01-01)

- PR #91 base remains `bce32205d43ae016a8aa12fd7fcd83e6dba6e644`. The previous run [#53143005318](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53143005318) ran 1,256 tests under the old global-database full-suite fallback and found two test mistakes.
- Corrected the reservation connection test to expect HTTP 200 because API-mode success renders the connected page. Corrected the phone-throttle fixture to cancel each successfully asserted request before the next submission, preserving the separate three-pending-request ceiling while the hourly normalized-phone count still includes saved requests.
- Added `tools/run_bounded_tests.py`, a shared preflight-and-run helper with an immutable 100-case ceiling. Added cap regressions and applied the guard to legacy `tools/run_tests.py`.
- Automatic main PR CI blocks broad selections before execution, preflights exact case count, and uses explicit named owner-audit regression cases. Manual regression is also bounded. Legacy Python workflow commands use the guard. Android CI's unbounded Gradle unit-test invocation is disabled until it can be preflighted.
- **No test command in this repair session has executed more than 100 cases.** The next validation is the bounded exact-head PR gate; it may execute only after the no-execution preflight reports 100 or fewer.
- No merge, production migration, VPS deployment, live router/payment/printer action or release is included in this checkpoint.

## Historical owner-audit candidate checkpoint — superseded by PR #91 merge (2027-01-01)

- **PR:** [#91 — security: remediate owner audit findings](https://github.com/alwaysseezar-dot/WiFiYar/pull/91), open draft on `fix/owner-audit-remediation-2027-01-01`, targeting protected `main` at `bce32205d43ae016a8aa12fd7fcd83e6dba6e644`.
- The candidate includes the reviewed Telegram staff-bot password-change/TOTP gate, cashier correction boundary, Windows loopback default, obsolete Alpha5 workflow removal, reservation RouterOS connection lease, indexed phone queries, router-adapter invalidation, API-key actor/collection restrictions, discount validation, resilient health/ledger reporting, exact receivables totals, and atomic private backup manifests. Migrations `0042`–`0044` are additive.
- **Initial exact-head PR gate failed:** [Actions run #53138548830](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53138548830), PR head `ed5cb47d056adb48fdc4d654c806f908cc4758e6`, base `bce32205d43ae016a8aa12fd7fcd83e6dba6e644`. The dependency audit and Bandit jobs passed; formatting/static checks and the Python/Chromium regression job failed. The full suite ran **1,239 tests**: 4 failures, 13 errors and 2 skipped, in 1,262.942 seconds. Browser evidence: [artifact 18401757706](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53138548830/artifacts/18401757706).
- Failure causes were traced to: a missing `wifiyar_norm_phone` UDF on the independent read-only backup-verification connection; a truncated `tests/test_reservation_internet.py`; a POS-only cashier fixture closing with a non-zero cash count; the phone-rate-limit fixture reaching the separate active-booking cap first; an incomplete router-row fixture after adapter fingerprinting was added; and deterministic reflow needed in the ledger and Telegram files.
- **Second candidate gate:** [Actions run #53142665108](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53142665108), on the documentation-synced head `2f71a68098ba607f017be4ea8bd9e0dad16366ff`, passed dependency audit and Bandit but failed the reflow check because `wifiyar/telegram.py` still had eight formatter-produced lines to add (`805 -> 813`). Its full regression job was cancelled when the branch advanced; it is not acceptance evidence.
- **Latest code repair checkpoint:** `b01e61436fb0c3aed4bbbc82afee27e119c82cca`; the remaining Telegram audit-log reflow was applied without changing behavior. A shared SQLite schema-function registrar is now used by normal and backup-verification connections; backup verification has a regression for expression-index databases; the original reservation Internet test module was restored with its new RouterOS-outside-transaction regression; the three fixtures were corrected without relaxing product assertions; and the two formatter changes were applied.
- **Final validation is pending** on the documentation-synced PR head/base pair. The initial failed run is diagnostic history, not acceptance evidence. Do not mark the findings resolved or merge until the four required checks pass on the final candidate.
- Passwordless external-customer account claiming remains deferred pending proof of phone possession. The browser-localStorage booking-history concern remains Low/conditional. The Alpha5 workflow removal does not establish that branch protection was bypassed.
- Protected `main` and all live services remain unchanged. No merge, production migration, VPS deployment, live RouterOS/payment/printer action or release was performed.

---

## PR #88 merge and exact-tree verification — 2027-01-01

- PR [#88](https://github.com/alwaysseezar-dot/WiFiYar/pull/88) was squash-merged into protected `main` at `500d66fbfb81d2a868eb77c8b4457780c85e70d0`. Its final exact-head PR gate [#53125698191](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53125698191) passed all four required checks on branch head `046dca606a93457e5a45b90fe054ed5a6583509a` / merge candidate `305174994447bf0cac100c8ac635a3823cb7e8bf`, with base `60b809bb92d56ad67ec908eec026e1f0e546998a`.
- Focused regression: **29 selected modules, 562 tests, 0 failures**; Chromium enabled; 56 of 85 discoverable modules excluded; full-suite fallback false and the full-suite step skipped. Browser evidence: [artifact 18395499974](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53125698191/artifacts/18395499974), 27 PNGs, SHA-256 `904d1a480eaefb50264e0391d0f68f87580830cba5a9f489079c9bd4ddf89732`.
- The merged `main` tree `4df6809a5038a0ac6a5f5793674221fd55df9f3a` exactly matches the tested PR merge-candidate tree; no post-merge test rerun was needed. No VPS deployment, migration, production data operation, payment activation, router or printer action followed the merge.

## Main merge-validation policy checkpoint — 2027-01-01

- Require one final successful PR gate for the current PR head/base pair. The final changed-path selector evaluates the complete PR diff; test scopes from earlier commits are diagnostic history, not additive merge evidence.
- After merge, compare the resulting `main` tree with the tested candidate tree. Do not rerun the full Python/Chromium suite solely because a squash merge creates a new commit SHA when the trees match. Recheck a different tree; reserve full-suite runs for selector/risk fallback, integration milestones, release candidates or explicit owner requests.
- This is a documentation policy. It does not change CI workflow implementation, branch protection, production state or deployment.

## PR #88 regression remediation — 2027-01-01

- Exact failed head: `1a70235f4507e4a693d1cb0e0be23a29bb5f48c6`, Actions [run #53120579195](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53120579195). Static/style/compile/JavaScript, Bandit and locked dependency audit passed; the regression job failed.
- Root causes from the complete job log: selector fallback ran 1,211 tests because `tests/support/browser_helpers.py` changed; consolidated input tests lacked their authenticated-client/query helpers; two consumers still imported removed `test_order_refund_status`; accessibility tests used a stale helper name; the supervisor test omitted `sys`; two test lines exceeded 110 characters; and the self-test found the About page's broken local preview link.
- Remediation is scoped to the site browser test instead of the shared browser helper, repairs the consolidated test fixtures/imports, aligns the About link to `local-preview/menu-preview.html`, and updates self-test required files/JavaScript checks for the Pi Sun asset set.
- The first selector re-evaluation exposed one more broad-fallback cause: `wifiyar/selftest_alpha7.py` has been consolidated into `tests.test_selftest`, but had no source-to-test mapping. An explicit mapping and selector regression are now included.
- Pre-CI scope review of the exact base-to-head file list resolves to **29 modules / 558 declared test methods**; 56 of the 85 discoverable modules are excluded. Chromium is required, `full_suite=false`, and no shared `tests/support/` path remains changed. This is the reviewed expected selection; the next exact-head Actions result must confirm it.
- **Final validation and merge:** exact-head [Actions run #53125698191](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53125698191) passed all four required jobs. The selector ran 29 modules / **562 tests, 0 failures**, with Chromium enabled, 56/85 modules excluded and the full suite skipped. PR #88 was squash-merged at `500d66fbfb81d2a868eb77c8b4457780c85e70d0`; the merged tree matched the tested candidate tree. No deployment.


## Test suite consolidation — 2027-01-01

- Refactored historical test-module fragments into current subsystem owners. Current tree inventory: **85 discoverable test modules**, down from 106; the new `tests/test_refunds.py` combines order and reservation refund coverage.
- Consolidated self-test variants, systemd/worker progress, web supervisor/liveness/benchmark, watchdog/dashboard warning, site content/accessibility, public API/route registry, branch isolation, API input hardening, payment verification, reservation occupancy, refunds, Telegram bot configuration, token digits, timezone and version metadata.
- Retained distinct assertions; removed one Section 5 smoke test subsumed by the broader automatic-check test and combined only same-lifecycle down/recovery or transport cases.
- Updated the changed-path CI selector and its tests to use the consolidated module names.
- Fixed the two failures from exact-head run [#53113105043](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53113105043): invoked the portal probe initializer and updated the contact-hours assertion to 10:00–23:00.
- **Validation completed:** the consolidation's owning regressions were included in PR #88's final focused gate [#53125698191](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53125698191): 562 tests, 0 failures. The full suite was not run.

# وضعیت WiFiYar — Alpha 7.2.0

## Cafe Pi imported-content corrections — 2027-01-01

- Aligned the public About/footer opening hours to **10:00–23:00** while keeping the last online reservation cutoff at **22:30**. The separate local-preview files were deliberately left untouched.
- Changed the embedded map and its direction link from an unconfirmed exact coordinate to an approximate search for Food Court Borj-e Bolour / University Square, Tabriz. Removed the exact-coordinate Neshan/Balad links.
- Removed the customer-facing sentence that explained when the seven-day withdrawal period starts, preserving the seven-day right itself and the instruction to contact Cafe Pi for refunds where applicable.
- Added content regressions for the hours/cutoff distinction, area-search map without precise coordinates, and absence of the prohibited legal start-date explanation.
- Validation pending on the final post-correction PR head.

## Claude Cafe Pi website refresh — 2027-01-01

- **Applied** both files from source branch `claud-site-work` (source commit `53c1897ceb6522daac945c2ef029acd2478076cf`) onto this PR branch. Source ZIP blob: `bd833c6d8762b4e0df661ea9d3b93c10ad2597ff`; patch blob: `f6bf12871497ca11f60b2374d85e3187c966fd65`.
- The ZIP passed path/symlink/duplicate/size checks and contained 13 Cafe Pi page/test files (571,631 expanded bytes). Each archive file's Git blob matched the patch's final blob; the patch therefore confirmed the exact ZIP final state rather than introducing a conflicting second version. The one trailing-whitespace-only line in `about.html` was removed after `git diff --check` identified it.
- **Imported commit:** `1abc0fc18d8022478693261fd1aa80571224270e`; GitHub import workflow #53112368609 completed successfully. Changes cover landing page, About, Terms, navigation, additions CSS/image, Pi Sun files, portal home template, and site browser/content tests.
- A previous exact-head regression run exposed one assistant-authored portal test error: `page.wait_for_function` was blocked by the portal's CSP. That test is being corrected to read a DOM probe through locators; no issue has been attributed to the supplied page files.
- **Validation pending** on the next exact-head PR gate. PR #88 remains open/draft; no merge or deployment.

## Cafe Pi hero refinement v2 — 2027-01-01

- Applied the final two-commit state from the owner-uploaded Claude patch to the Pi Sun hero, pool, booking-grid styling, and portal cloud background.
- Hero clouds now use constrained responsive lanes and fade out as the sky darkens. The pool uses six wide/two mobile lilies (white and blush) and a plain stone edge. Booking slot colours match the legend; actions are gold and cherry remains for selected states.
- Added browser coverage for hero night mode, legend/grid colour consistency, and portal dark mode. The portal static asset has a dedicated portal-browser selector mapping.
- **Validation pending** on the exact new source/test SHA. The uploaded patch's claimed local test results are not verified. PR #88 remains open/draft; no merge or deployment.

## PR #88 hardening checkpoint — 2027-01-01

- Protected `main` remains at base SHA `60b809bb92d56ad67ec908eec026e1f0e546998a`; PR #88's product-code head is `b7797e6d136a88fd72120d73db53fdb1a48c9288`.
- **Follow-up validation: PASS** on that exact head in [run #53094301993](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53094301993): all four required jobs succeeded; 22 selected modules / 311 tests / 0 failures; 81 of 103 modules excluded; Chromium enabled; full suite skipped by design. Browser evidence: [artifact 18383995980](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53094301993/artifacts/18383995980).
- The strengthened Chromium test measured actual cloud-canvas pixels and found zero overlaps with the protected Pi-dial circle and desktop hero text/actions at 360px and 1440px. I inspected both screenshots: clouds remain visible in the clear sky while the dial and headline remain unobscured.
- The new two-branch regression passed: managers can see/complete their own requests, cannot view or complete another branch's request (foreign completion returns 404 with no row mutation), and shared-resource requests remain visible/actionable.
- PR #88 remains open and draft for owner review. No merge, deployment, VPS operation, production migration, payment, router or customer-data operation is included.

## Cafe Pi Pi Sun V4 follow-up — 2027-01-01

- **Source:** owner-uploaded branch `pisun-V4`, commit `cbd29b97095af276db9434bcfbcb024d862e91f4`, containing `WiFiYar-pisun-all-pages-v4.zip` and `wifiyar-pisun-all-pages-v4.patch`. The patch was confirmed to match the current PR branch blobs before application. The V4 branch and ZIP remain untouched; only the patch delta is applied to the PR work branch.
- **Design:** customer portal/order/error pages receive the Pi Sun shell; visitor mode defaults to the phone's light/dark preference; phone navigation uses a four-column/two-row layout; animated clouds are layered behind the sun; water reflection, moving lilies and sky tint are included; order-ticket sun rays track paid (10/32), preparing (21/32), ready (32/32 + glow), and delivered (32/32 without the ready glow).
- **Visual validation added:** Chromium checks visible cloud pixels and stacking order on the home page and customer portal, captures fresh 360px/1440px cloud evidence, and captures the live order ticket at each of the four states. The status page is polled by existing `order_status.js`; the V4 sun reacts to its live status-class changes.
- **Payment-test investigation:** the owner reports one payment test failed once and passed on two reruns. In the available PR Actions logs (#53015928188, #53019974480 and #53033852413), payment flow tests shown in the logs passed; the failures recorded in the two failed full-suite runs were unrelated route, migration, RBAC/style and room-label assertions. No V4 payment source is changed. The precise flaky test and root cause remain **unidentified** because no exact failing test name or run link was present on `pisun-V4` (that branch has no Actions runs).
- **Final V4 exact-head validation: PASS** on `1868eb756ceec6e46b18f8b4f856114c3f77f0d6`, [run #53045514202](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53045514202): all four required jobs passed. The focused Chromium regression job ran 22 selected modules / 310 tests / 0 failures; full-suite fallback was skipped. The final browser evidence is [artifact 18363795800](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53045514202/artifacts/18363795800) (27 screenshots).
- **Boundary:** PR #88 remains a draft targeting `main`; no merge, deployment, VPS/database/payment/router operation is included.

## Cafe Pi Pi Sun website candidate — 2026-12-31

- **Work branch:** `feat/cafe-pi-night-coworking-site-2026-12-31`; base `main` SHA `60b809bb92d56ad67ec908eec026e1f0e546998a`. The user-supplied `new-web-design` branch and protected `main` have not been modified.
- The owner-supplied `cafe-pi-pisun-glow.zip` was extracted with path/type/size/duplicate-name checks. Extraction passed in [run #53009597828](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53009597828); selected Pi Sun artwork/CSS/JavaScript import passed in [run #53013996818](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53013996818).
- Candidate source now applies the Pi Sun design to the current reservation site, defaults the room selector to Table 7 and hides capacity counts for whole-only spaces. Coworking copy, a real-photo gallery placeholder, and an approximate Google Maps search panel are added. The About and Terms pages use the same night-mode switch.
- Waiter requests use migration `0041_cafe_service_calls.sql`, public endpoint `POST /api/v1/public/service-calls`, the durable Telegram outbox when Telegram is configured, and staff queue `/admin/service-calls` with `queue.manage`.
- **First full CI attempt: FAIL** on candidate SHA `f5966d4685b662a767a874f29e8d8ebbbeac8f0a`, [run #53015928188](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53015928188): 103 Python modules / 1,224 individual tests, 1,216 passed, 6 failed, 2 skipped, Chromium enabled. Dependency audit, Bandit, static/style/compile and website JavaScript checks passed. The six failures and corrective work are recorded in the Pi Sun execution log; exact-head rerun is pending.
- **Second full CI attempt: FAIL** on candidate SHA `0f7539d8ebafb8ebe73688c17e9b1a74c9b7a4b5`, [run #53019974480](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53019974480): 103 Python modules / 1,224 tests, 1,222 passed, 2 failed, 2 skipped, Chromium enabled. Dependency audit, Bandit and static/style/JavaScript jobs passed; the two failures were test-maintenance issues (stale route inventory 91 vs actual 93, and an overlong allowlist line). Both were corrected in commit `a2e8e0b191e323e58841bf28f42bccf50b9ae355`.
- **Additional application defect found by tracing the request path:** the waiter form generated a new idempotency key for every click. If the server committed but the HTTP response was lost, retrying created a duplicate request/notification. The client now retains one pending key across retries/reloads and clears it only on success; a changed payload rotates only after an explicit conflict. A browser regression simulates the lost response.
- **CI scope correction:** the old selector expanded every migration to all 103 test modules. Only the isolated additive `0041_cafe_service_calls.sql` migration now has a focused mapping; unmapped migrations retain the full-suite fallback. Exact-head run [#53025494299](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53025494299) on `191c5e5cd66e2f2c689a61d40f582dd3e1e71f86` passed all four jobs and ran 22 modules / 308 tests / 0 failures; the full-suite step was correctly skipped.
- **Mobile pool hit-testing:** the previous fix passed all four required PR jobs on `fd9c8a2a5acf1b90f5fd6922432b3634aceb31cb` in run #53033852413 (309 focused tests, 0 failures). V4 updates the same interaction behavior; its new exact-head check is pending.
- **Not deployed or merged:** no writes to `main`, VPS, production database, site hosting configuration, payment settings or customer data. The gallery intentionally contains no photos until owner-approved real images are available. The map uses an approximate area search, not a confirmed precise pin.

## Collaboration workflow and project boundary checkpoint — 2026-12-31

## Collaboration workflow and project boundary checkpoint — 2026-12-31

## Latest source/CI outcome — 2026-12-31

- Product-code baseline after PR [#83](https://github.com/alwaysseezar-dot/WiFiYar/pull/83) is `a804a3b4b3a3965e8eada022618f4b37dda5e3a9`. App `main` immediately before this status-only correction is `ba6605a0a82f6fdd2cbcca704bc2485fe1dfe12d`; intervening PRs [#84](https://github.com/alwaysseezar-dot/WiFiYar/pull/84) and [#86](https://github.com/alwaysseezar-dot/WiFiYar/pull/86) changed status documentation only. PR #81 remains the merged CI behavior change; exact-head run [#52942181086](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52942181086) passed all four required jobs (13 selector tests; 105/106 test modules excluded; full-suite fallback and Chromium both false). No original design implementation files changed.
- PR [#82](https://github.com/alwaysseezar-dot/WiFiYar/pull/82) was closed without merge after the corrected exact-head run [#52943597554](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52943597554). JavaScript syntax, style/compile, Bandit and dependency-audit jobs passed. The focused run executed 63 tests: 62 passed and one newly added Table 7 assertion failed because it expected the previous string quote form. No PR #82 changes are on `main`; no deployment occurred. Preserve the branch as a failed candidate; do not report the copy changes as delivered.
- PR [#61](https://github.com/alwaysseezar-dot/WiFiYar/pull/61) (mobile first-screen/navigation/date ordering) and PR [#62](https://github.com/alwaysseezar-dot/WiFiYar/pull/62) (cancellation enforcement and Terms alignment) are merged source changes. The cancellation notice retains only the seven-day no-fee right and instruction to contact Cafe Pi by phone for a refund where applicable; it does not expose the internal starting point. Production deployment and real mobile-device acceptance remain pending because the VPS is still on the earlier checkout.
- Private ops `main` is `8b3a347e952bcf4b7a7e349c0a735129a6e58ceb` after PRs [#44](https://github.com/alwaysseezar-dot/WiFiYar-ops/pull/44), [#45](https://github.com/alwaysseezar-dot/WiFiYar-ops/pull/45), [#46](https://github.com/alwaysseezar-dot/WiFiYar-ops/pull/46), and [#48](https://github.com/alwaysseezar-dot/WiFiYar-ops/pull/48). PR #48 aligned the controller README to the prior completed checkpoint `72b6001b1ad2a9b89288ee81934f8117e4ea6792`; its docs-only validation [#52945661711](https://github.com/alwaysseezar-dot/WiFiYar-ops/actions/runs/52945661711) passed with 0 selected tests and 44 excluded plus static safety assertions. PR #46 records the byte-preserving offline design archive verification and limitations.
- Issue [#52](https://github.com/alwaysseezar-dot/WiFiYar/issues/52) has a current source-state comment correcting its stale PR #61/#62 checklist and recording pending live acceptance, owner-approved legal/contact/pricing/menu details, isolated reservation testing, payment sandbox, admin perimeter, router, printer, recovery and pilot gates.
- Testing permission and testing status remain unchanged as expressly directed by the owner.
- Offline three-design source review ZIP SHA-256 is `43fd38c0deae5bf40c34d9b31a6d9eaf76057bbd94ce58fe0693670bf6221529`: 61 entries; all 59 original manifest hashes and ZIP CRC passed; all archived JavaScript passed `node --check`. The source archive has eight unresolved menu/order links, documented without editing any supplied design file. Chromium navigation to both `file://` and localhost was blocked in the review environment, so visual acceptance remains pending. The archive is not safe to host unchanged over HTTPS because the original Blue Glaze/Pi Sun designs retain a placeholder API URL and a file-only mock adapter.


- The repeatable AI collaboration routine is documented in [`docs/AI_COLLABORATION_WORKFLOW.md`](docs/AI_COLLABORATION_WORKFLOW.md) and linked from the mandatory repository rules. New/resumed sessions must verify live GitHub state, resume from the first unfinished execution-log item, use focused tests, preserve exact-SHA evidence and report completed/pending/blocked states.
- Preview and the WiFiYar application remain strictly separate. The existing private preview/operations repository is the established preview boundary; no preview-only implementation, assets, configuration, data, infrastructure or deployment workflow is to be merged into WiFiYar `main`.
- The preview's currently documented reservation path can write to the shared current WiFiYar database; payments are disabled. It must not be described as isolated staging or have its data reset without verifying the actual data target and absence of real customer/financial activity.
- These are workflow/documentation rules only; this checkpoint does not claim a product release, deployment, public go-live or preview visual acceptance.


## Source merge and operations checkpoint — 2026-12-31

- WiFiYar PR [#79](https://github.com/alwaysseezar-dot/WiFiYar/pull/79) merged to protected `main` at `acdcace84d81a72540c19371bc52daf806e75874`. It fixes the installer ACME webroot expansion and changes the Cafe Pi customer API endpoint to `https://portal.cafe-pi.ir/api/v1`. All four required jobs passed on exact PR head `04460a05f8da386d7e31224c562cc5cf6219359b` in [run #52937821347](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52937821347): 12 focused modules, 157 tests, 0 failures, Chromium evidence uploaded. `CHANGELOG.md` records this source-only correction.
- No VPS deployment followed the merge. The last inspected VPS checkout remains `b4fe2fdf0f16d3cbaacd134b67cf78391af50626`; its three local tracked modifications and four unknown untracked files remain preserved. The 116 tracked deletions under `tests/` remain expected production-checkout exclusions. No reset, clean, file deletion, migration or service restart was performed.
- Private operations PR [#32](https://github.com/alwaysseezar-dot/WiFiYar-ops/pull/32) merged the archive-only extraction workflow at `d6fd7855ea33ab51b22d874e66dbe289f1aed188`. The extracted Cafe Pi archive had 61 entries and all 59 listed file checksums passed. This did not deploy a preview.
- The current private static-preview builder rewrites preview adapters/configuration/navigation in Blue Glaze and Pi Sun. This conflicts with the owner's explicit requirement to keep all supplied designs—including their behavior—unchanged. Do not deploy that build. Preserve the archive and prepare a byte-preserving design-serving approach with isolated mock data before any preview deployment.
- Private operations PR [#42](https://github.com/alwaysseezar-dot/WiFiYar-ops/pull/42) merged preflight report-key corrections at `eaa11866acf8713ed62166c22fbc3a40efb655da`; its focused CI run [#52941389905](https://github.com/alwaysseezar-dot/WiFiYar-ops/actions/runs/52941389905) passed 11 tests. The VPS-installed root-owned helper remains the older copy until its separate fixed-purpose update and new privileged read-only verification.
- Same-host staging is designed in source documentation but has not been provisioned. Payment sandbox, physical RouterOS, printer, real-device and pilot acceptance remain outstanding. Beta B0–B11 and go-live remain unaccepted.
- Testing permission and testing status remain unchanged as explicitly directed by the owner.
- Main PR CI selection is being narrowed for static Cafe Pi site changes: browser/content/consistency/accessibility coverage remains, while unrelated reservation public-API tests are selected only for API changes. Design source files are not included in this CI-only work.


## Current repository checkpoint — 2026-12-30

- PR [#60](https://github.com/alwaysseezar-dot/WiFiYar/pull/60), the project audit/Beta handoff documentation PR, was squash-merged to protected `main` at `f299e49275ddbdbdda658b06405947dc0498d005`. All four required jobs passed on its exact head `f3bac069256697d7b7f4998f80a93eb64e1d6535` in [run 52598247715](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52598247715).
- Issue [#63](https://github.com/alwaysseezar-dot/WiFiYar/issues/63) has its source-level listener/probe fix merged through [PR #64](https://github.com/alwaysseezar-dot/WiFiYar/pull/64) at `3dd7a49e8861e5557cc59427af9a3277b19689ff`. `WIFIYAR_WEB_BIND` is loopback-validated; Gunicorn, the supervisor liveness probe and the watchdog use the same selected listener.
- Final PR head `be72c757732e49e628d9ffafcc45b0b134a2b3bc` passed all four required checks in [run 52612335221](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52612335221): 12 selected modules / 69 tests / 0 failures.
- Issue #63 remains open for actual VPS staging provisioning and isolation/health verification. The source fix is merged; no staging instance/database or VPS configuration has been changed.
- A same-host staging design is documented in `docs/STAGING_SAME_HOST_FA.md`, including separate checkout, service account, environment, keys, synthetic database, backup path, worker lock, web/worker units and optional watchdog/timer.
- **GitHub-to-VPS operations bridge — health and all read-only preflight layers live-verified (2026-12-30):** private [`WiFiYar-ops`](https://github.com/alwaysseezar-dot/WiFiYar-ops) controls runner `wifiyar-test-vps` (`wifiyar-actions`, label `wifiyar-test`), registered only to that private repo over outbound HTTPS/443. Health [run #8](https://github.com/alwaysseezar-dot/WiFiYar-ops/actions/runs/52639373331) passed (`overall=ok`, web/worker/Nginx active, liveness HTTP 200); unprivileged preflight [run #2](https://github.com/alwaysseezar-dot/WiFiYar-ops/actions/runs/52640333136) passed; and root-owned privileged read-only preflight [run #1](https://github.com/alwaysseezar-dot/WiFiYar-ops/actions/runs/52696972468) passed after owner installation. The owner ran the trusted root-owned installer; the workflow independently verified `/usr/local/sbin/wifiyar-ops-preflight` as `root:root:0755` and the fixed no-argument sudo invocation. The runner has no general sudo, shell, Docker or mutation privilege. Reported runtime identifiers: `APP_ENV=production`, `DB_PATH=/var/lib/wifiyar/wifiyar.db`, `BACKUP_DIR=/var/lib/wifiyar/backups`; payment gateway disabled; selected payment/Telegram/router-environment-secret/webhook/external-backup presence flags absent. Secret/master-key presence flags are set; values were not emitted. The helper read DB metadata only (mode `0644`, WAL/SHM sidecars); no SQLite rows/schema/integrity, backup contents or RouterOS DB records were inspected. DB/backup access permissions need review before real customer data. Two harmless output-label defects are logged for correction. The private `vps-test` Environment permits exact `main` only [setup record](https://agent.tinyfish.ai/runs/822f70ea-d823-4eb3-8d99-15528a05b303). Reusable method is in private [`REUSABLE_CONNECTION_RUNBOOK.md`](https://github.com/alwaysseezar-dot/WiFiYar-ops/blob/main/docs/REUSABLE_CONNECTION_RUNBOOK.md). No direct SSH was used.
- Runner infrastructure plus all three read-only VPS workflows (health, unprivileged preflight and privileged preflight) are installed/live-verified. The application remains at the previously verified deployed SHA `b4fe2fdf0f16`; no application deployment, migration, DB reset, service restart, Nginx/firewall change, payment, RouterOS, printer or customer-data action occurred in this operations work. Beta B0–B11 remain unaccepted pending separate real-environment evidence. The privileged helper's two output-label defects and DB/backup permissions review are tracked in the private operations log.


آخرین به‌روزرسانی: ۲۰۲۶-۱۲-۳۰

## Final source integration checkpoint — 2026-12-29 (historical snapshot before PR #60 merge)

- Protected main is at `fc8a8020391db958a64f091045f6cb32732bc42b`. Application version remains `alpha-7.2.0`; no release tag or GitHub Release was created.
- PR #58 (live CORS evidence) merged at `18fe95766210bc7523c59bf4a1b31f652c870818`; exact source head `b5ccde4abaf3c4caf454b789d6f843567b148037`; all four required checks passed in [run 52544467763](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52544467763).
- PR #59 (six Cafe Pi/API owner findings) merged at `9b610a212c98e7f0f3f619c7a0a2745301f407d9`; refreshed exact head `64086fdef1f9b5b4fb701e0b5c7d710b4dc851e4`; all four required checks passed in [run 52590456155](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52590456155), including 25 selected modules / 324 tests / 0 failures.
- PR #61 (mobile first-screen usability) merged at `91d41b50d19d52874acf60d7836924946112928c`; refreshed exact head `fd9540360c56480b0ceeb591733b1f95ff4ff552`; all four required checks passed in [run 52591944479](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52591944479); browser evidence artifact [18173963270](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52591944479/artifacts/18173963270).
- PR #62 (seven-day customer cancellation rule and Terms-only notice) merged at `fc8a8020391db958a64f091045f6cb32732bc42b`; refreshed exact head `8cc52eedc7a1e9dc6a69c00f345f36669ee9b9b4`; all four required checks passed in [run 52593958441](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52593958441). The full Python/Chromium suite ran **1,208 tests, 2 skipped, 0 failures**; browser evidence artifact [18177930083](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52593958441/artifacts/18177930083).
- PR #60 is the final documentation-only audit/Beta-handoff PR and remains open while this snapshot is refreshed against the completed source integration. It must pass its own exact-head required checks before merge.
- Issue #52 remains open for customer-facing Cafe Pi content and real deployed/mobile acceptance. Issue #63 remains open for configurable web bind/health-probe behavior needed before same-host parallel staging.
- **Beta is not accepted and go-live is not approved.** No staging instance/database has been created or verified. No VPS reconciliation/deployment, production database operation, migration, payment, RouterOS, printer, live reservation/refund or pilot was performed by these merges.
- The last owner-confirmed VPS source SHA recorded in project logs is `f852d7e535f66a6b20b47b50b4f04050fd4d3719`; this is historic information, not a verified current VPS checkout. Re-read the deployed SHA, service units, environment paths and database target before any server-side change.
- Branch protection still requires four checks: Python/style/compile/website JavaScript; Bandit; locked dependency audit; and focused Python/Chromium regression tests.

## Historical project record

## Consolidated Cafe Pi and CI corrections — merged to protected main (2026-12-29)

- **Merged:** PR [#55](https://github.com/alwaysseezar-dot/WiFiYar/pull/55), squash commit `36291f2becc90baa7504d019e5e1efc54aababc9`. Tested source head: `692e17669fbfbf177db7d22fa44fb55f68a28d55`. The current `main` ref was verified at the merge SHA.
- Consolidated PR #51's CLI module-entry fix, isolated SQLite subprocess regression and fresh-session/acceptance documentation; PR #53's public tariff filtering and installer test-harness corrections; and PR #54's Table 7 chair/whole-table booking paths, live chair count, server quotes, price cap regression, and booking/ticket wording corrections.
- Combined the two API test additions and the two site-guide additions without dropping either behavior. Table 7's existing server-side price cap is preserved and covered by quote plus booking regression.
- Incorporated only safe Alpha 8 workflow path-filter narrowing from PR #47. Alpha 7 branch filters remain unchanged; Alpha 8 stays limited to its Alpha workstream push plus manual dispatch; Alpha 9 remains manual-dispatch-only. No new main/PR triggers were added.
- **Combined CI PASS on exact candidate head `692e17669fbfbf177db7d22fa44fb55f68a28d55`:** [run 52523821529](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52523821529). All four required jobs passed. The full Python/Chromium suite ran **1,199 tests, 2 skipped, 0 failures** (1,025.280 seconds). Static/style/compile/JavaScript, Bandit and locked dependency audit also passed.
- Superseded component PRs #47, #51, #53 and #54 are closed with comments explaining what was carried forward and which trigger changes were deliberately excluded. Their source branches are preserved.
- **Not deployed:** no VPS code/config change, live migration, production database operation, payment activation, router change, release/tag or go-live was performed. Live reservation lifecycle, approved tariffs, legal/refund policy alignment, legal seller/contact details, payment sandbox and physical acceptance remain outstanding.


## نشست، خطای CLI و پذیرش زنده Cafe Pi — ۲۰۲۶-۱۲-۲۹

- این checkpoint بر اساس ref زندهٔ GitHub در زمان بررسی است: `main` روی `b4fe2fdf0f16d3cbaacd134b67cf78391af50626` و PR #51 ابتدا روی `bb2398950b35dcd320b62f026c352e22434945d9` بود. این SHAها را پس از هر merge دوباره از GitHub بخوانید؛ به README یا حافظه تکیه نکنید.
- **یافتهٔ قطعی در main:** در `wifiyar/cli.py` بلوک `if __name__ == "__main__": main()` پیش از تعریف `seed_pi_cafe()` قرار داشت؛ بنابراین اجرای واقعی `python -m wifiyar.cli seed-pi-cafe` به `NameError` می‌رسید. PR #51 این بلوک را به انتهای فایل منتقل کرد و تست subprocess روی دیتابیس موقت اضافه کرد.
- **CI PASS — exact code head `09716b0c112cf4711b310177223a0fe395b01d19`:** [run 52487925370](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52487925370) passed all four required PR checks. The selector ran `tests.test_cli_developer` and `tests.test_documented_commands`: 4 tests passed in 1.347s, including the actual `python -m` seed command and idempotent rerun. Style/compile/JavaScript, Bandit and locked dependency audit passed. Full-suite fallback and Chromium were skipped by design. The CLI correction is now included in merged PR #55 at `36291f2becc90baa7504d019e5e1efc54aababc9`; this merge does not imply VPS deployment.
- **تفکیک محیط:** تلاش اول از checkout موقت و بدون `APP_ENV/DB_PATH` سرویس اجرا شد و فقط به دیتابیس توسعهٔ همان checkout رسید؛ قبل از اجرای تابع seed شکست خورد و دیتابیس production را تغییر نداد. اجرای بعدی با محیط `/etc/wifiyar/wifiyar.env` از `/opt/wifiyar` انجام شد.
- **وضعیت VPS گزارش‌شده:** سرویس در `/opt/wifiyar`، Python در `/opt/wifiyar/venv/bin/python` و دیتابیس در `/var/lib/wifiyar/wifiyar.db` است؛ محیط `APP_ENV=production` است. مالک بلوک main را روی فایل VPS جابه‌جا و `py_compile` را اجرا کرده است؛ SHA و dirty state فعلی checkout سرور پس از آن اصلاح هنوز جداگانه راستی‌آزمایی نشده است. این اصلاح محلی معادل merge یا deployment از GitHub نیست.
- **نتیجهٔ seed زنده:** ۹ resource گزارش شد: ۷ فضای عمومی آنلاین `s1` تا `s7`، به‌علاوهٔ دو فضای فقط حضوری `mid-seat` و `mid-table`. قیمت‌های seed نمونه‌اند و هنوز قیمت نهایی مالک نیستند.
- **Cafe Pi — PASS:** API عمومی ۷ فضای آنلاین، ۹ قانون قیمت و `chair_booking_enabled=1` نشان داد؛ صفحهٔ سایت ۷ پین/کارت و جدول بازه‌های نیم‌ساعته را نمایش داد؛ انتخاب صندلی میز ۷ هر ۱۳ صندلی را نشان داد؛ quote یک صندلی و کل میز هر دو معتبر و در دسترس بودند.
- **Cafe Pi — NOT RUN:** ثبت واقعی رزرو، اعلان کارکنان، تأیید/رد، پیگیری، لغو، انقضا و آزادشدن ظرفیت هنوز آزمایش نشده‌اند. تا تکمیل این گردش، رزرو آنلاین را آمادهٔ استفادهٔ واقعی اعلام نکنید.
- **Payments — BLOCKED:** `payments_enabled=false`. ابتدا sandbox لازم است؛ هیچ پرداخت زنده‌ای بدون تأیید جداگانهٔ مالک انجام نشود.
- چک‌لیست شروع/ادامهٔ نشست: `docs/SESSION_STARTUP_CHECKLIST_2026-12-29.md`. جزئیات اثبات و آزمون‌های باقی‌مانده: `docs/CAFE_PI_ACCEPTANCE_EXECUTION_LOG_2026-12-29.md`. آزمون یکپارچهٔ نهایی PR #55 روی SHA `692e17669fbfbf177db7d22fa44fb55f68a28d55` با run `52523821529` موفق شد؛ ادغام منبع در main به معنی deploy نیست.


## سیاست CI و برنامهٔ مرحله‌ای Beta — ۲۰۲۶-۱۲-۲۹

- شاخهٔ اصلاح CI: `fix/ci-targeted-pr-gates-2026-12-29`؛ پایهٔ `main` روی SHA `f852d7e535f66a6b20b47b50b4f04050fd4d3719`.
- gate اصلی PR به `main` به انتخاب تست بر اساس فایل‌های تغییرکرده تبدیل شده است؛ وابستگی‌ها، migration/DB، fixture مشترک، runtime سراسری و کد طبقه‌بندی‌نشده همچنان به full suite محافظه‌کارانه fallback می‌کنند.
- full suite Python/Chromium به workflow دستی milestone منتقل شده؛ push به `main` دیگر full suite تکراری اجرا نمی‌کند.
- تمام workflowهای قدیمی Alpha، از جمله `Alpha 7.2 branch guard`، از PRهای عمومی `main` جدا شده‌اند. چهار check فعلی main PR (static/style/compile/JavaScript، Bandit، dependency audit و تست‌های انتخاب‌شده) اکنون در branch protection الزامی‌اند.
- برنامهٔ اجرایی Beta: `docs/BETA_MILESTONES_FA.md`. خرید VPS و دسترسی SSH آماده است؛ baseline سیستم، استقرار تأییدشده، امنیت، هشدار، backup/restore مستقل، روتر واقعی، پرداخت sandbox، چاپگر و پایلوت هنوز با مدرک باید تأیید شوند.
- **PASS — PR #50 روی SHA دقیق `032412dc0359cf9f788d9e668ce169dc67eb7a2d`:** هر چهار job موفق شدند؛ ۱۲ تست `tests.test_ci_test_selection` در ۰٫۰۰۰ ثانیه اجرا شد. Full-suite fallback و نصب Chromium هر دو `skipped` بودند؛ static/style/compile/JavaScript، dependency audit و Bandit همگی PASS شدند. [run 52463415459](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52463415459). این نتیجه فقط head ثبت‌شده را پوشش می‌دهد.
- **اصلاح protection:** check قدیمی `Alpha 7.2 branch guard` از required checks حذف و چهار check فعلی main PR جایگزین شدند؛ admin enforcement، strict checks، linear history و conversation resolution حفظ شده‌اند.
- **PASS — head کد PR #50، SHA `0d86bf014de8db599996cf04f866ae4b18ec554a`:** هر چهار check الزامی موفق شدند و ۱۲ تست selector پاس شدند؛ full suite و Chromium عمداً skipped شدند. [run 52464798559](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52464798559).
- **PASS — head مستندات نهایی `49ff7a8b4ddd3298e1877d5280a23864b7af86b8`:** هر چهار check الزامی پس از تغییرات مستندات نیز موفق شدند؛ selector هیچ تست محصولی را انتخاب نکرد. [run 52465005215](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52465005215).

## Developer deployment and first-account bootstrap — 2026-12-29

- **Production deployment — owner-confirmed successful:** commit `f852d7e535f66a6b20b47b50b4f04050fd4d3719`; database schema **40**.
- **Production backups reported by owner:** database `/var/lib/wifiyar/backups/wifiyar-20261229T050508Z-manual.db`; source `/var/backups/wifiyar/source-before-developer-20261229T050508Z.tar.gz`.
- The `developer` role has the same application permissions as `owner`; it does not grant VPS/OS root, SSH, GitHub or VPS-provider access. Default `REQUIRE_2FA_ROLES=owner,manager` remains unchanged; Developer is not forced to enroll TOTP unless explicitly added to that list.
- **Bootstrap issue found after deployment:** the Owner/Manager 2FA gate redirects an Owner without TOTP away from `/admin/staff`. Manager does not have `staff.manage`, so creating a first Developer through the web UI is not a viable bootstrap path without first setting up privileged-account TOTP.
- **Correction merged, not deployed — PR #49:** merged into protected `main` on 2026-12-29 at `b4fe2fdf0f16d3cbaacd134b67cf78391af50626` (reviewed PR head `db8375aac9c3c6a1eadec0e4a43760ba5c317520`, base `70863ce6fd63d33d90464a05be22d89c0efe6784`). Adds the VPS-local `python -m wifiyar.cli create-developer` command and the reversible `ADMIN_ACCESS_MODE=public-test` installer mode. The four required CI jobs passed on the PR head; 51 focused tests ran, while Chromium and full-suite fallback were skipped. This merge did not deploy code or change VPS configuration. The last owner-confirmed VPS code SHA remains `f852d7e535f66a6b20b47b50b4f04050fd4d3719`; no post-merge deployment has been verified.
- **Temporary admin access:** `ADMIN_ACCESS_MODE=public-test` is an explicit test-only Nginx mode for `/admin` and `/api/v1/auth/`; it leaves HTTPS and application login/2FA intact. The default remains `restricted`; VPS configuration has not been changed.
- **Account provisioning:** pending. The Developer account itself has not yet been confirmed created.
- **PASS — latest PR head `4f041bd2fb30dd8bde1ff4c5947baa4e8ef4fb6c`:** all four required jobs passed in [run 52467286217](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52467286217). Focused selector ran 51 tests across nine selected modules in 24.554 seconds, including all four admin-mode installer regressions. Chromium installation and the full-suite fallback were skipped. The initial focused attempt exposed one duplicate validation block; that was centralized and the corrected head passed.


## نقش Developer با دسترسی کامل — ۲۰۲۶-۱۲-۲۹

- شاخهٔ کاری: `feat/developer-full-control-role-2026-12-29`؛ پایهٔ `main` روی SHA `ccbe31e31bf84dc5a50fcf176f753d0148271ca9`. شاخه با merge commit `21814e7c133ec37159e9459e06f473eb4629988e` بدون force-push با main همگام شده است.
- نقش مستقل `developer` دقیقاً تمام مجوزهای برنامه‌ای `owner` را دارد؛ از جمله مدیریت کارکنان/نقش‌ها، تنظیمات، مالی، backup، API key، webhook، روترها، اصلاح فروش و override سقف بدهی. این نقش مالکیت حساب یا دسترسی SSH/root، سیستم‌عامل، GitHub یا ارائه‌دهندهٔ VPS نمی‌دهد.
- تصمیم امنیتی مالک حفظ شده است: مقدار پیش‌فرض نصب `REQUIRE_2FA_ROLES=owner,manager` می‌ماند و برای Developer، TOTP اجباری نیست.
- migration `0040_developer_staff_role.sql` قید CHECK نقش staff را گسترش می‌دهد و داده‌ها و TOTP کارکنان موجود را نگه می‌دارد؛ runner فقط violationهای foreign-key جدید ناشی از همین migration را رد می‌کند.
- **PASS — full PR gate روی head دقیق `8d861760501e1905e40ac079c171513a1e5804b9`:** چهار job موفق؛ Python/Chromium تعداد **۱۱۷۷ تست، ۲ skip و صفر failure**؛ بررسی format/style، compile، JavaScript، dependency audit و Bandit نیز موفق. [run 52444908150](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444908150).
- **PASS — پنج workflow مکمل روی همان SHA:** [Alpha 7.2 branch guard 52444908105](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444908105)، [Alpha 7.x recovery 52444908120](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444908120)، [Alpha 8 operational 52444908103](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444908103)، [Alpha 9 identity isolation 52444908171](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444908171)، و [simulated hardware 52444908209](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444908209).
- **Benchmark فعلی — PASS:** ۷۰ کلاینت مجازی؛ p95 تجمیعی **۱٫۹۸ ثانیه** در برابر هدف کمتر از ۲ ثانیه؛ صفر 5xx/network error و صفر 429. این شبیه‌سازی است، نه پذیرش سخت‌افزار یا شبکهٔ زنده.
- **وضعیت تحویل:** PR #46 هنوز merge نشده است. migration 0040 روی VPS اجرا نشده و حساب Developer تولیدی ساخته نشده؛ نقش تا merge و deploy روی پنل زنده در دسترس نیست.

> مرجع وضعیت جاری: این بخش بالاترین اولویت را دارد. بخش‌های بعدی snapshotهای تاریخی‌اند و وضعیت‌های قدیمی stack یا CI را به‌عنوان وضعیت امروز تفسیر نکنید.

## آخرین وضعیت Alpha 9 پس از ادغام — ۲۰۲۶-۱۲-۲۸

### ادغام و شاخه
- PR [#41](https://github.com/alwaysseezar-dot/WiFiYar/pull/41) در ۲۰۲۶-۱۲-۲۸ با روش **squash** ادغام شد.
- SHA ادغام و head فعلی main: 36feeeed9554fd267fd97c357f790cfddb25e92d؛ main همچنان protected است.
- head کد آزموده‌شدهٔ شاخهٔ integration پیش از merge: 6ecd284da4b7ca11c6ede59ea423ecd31f4f4a64.
- PRهای source #36 تا #40 و stackهای #42/#43/#44 در PR #41 جمع شدند؛ شاخه‌های اصلی منبع حذف یا بازنویسی نشده‌اند.

### دامنهٔ ادغام‌شده
- accessibility/RBAC/security، شرایط عمومی Cafe Pi و پیوندهای آمادگی پرداخت، هویت مستقل hotspot برای رزرو، اصلاح ZIP ثابت، محدودسازی ورود، مسیرهای floor/contact و hardening ورودی.
- یافته‌های مالک R-02/R-03/R-05/R-08/R-09/R-10 و R-12؛ migrationهای 0038/0039.
- RouterOS CHR 7.25.3 با API-SSL و pin گواهی SHA-256 در محیط مجازی پذیرفته شد؛ این پذیرش سخت‌افزار فیزیکی hAP ax³ نیست.

### آزمون مرورگر و CI روی کد head پیش از merge
- خطای قبلی test_late_wallet_payment_response_after_account_switch_is_not_shown با انتخاب مجدد روز رزرو پس از reload و انتظار برای slot s4 ساعت 14:00 رفع شد؛ assertionهای پرداخت، تعویض حساب و جلوگیری از debit دوباره تغییر نکردند.
- **PASS — PR full gate:** [run 52352409916](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52352409916)، چهار job موفق؛ ۱۱۷۴ تست Python/Chromium با ۲ skip.
- **PASS — push full gate:** [run 52352403730](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52352403730)، چهار job موفق روی همان SHA.
- focused site، reservation isolation، self-test/recovery، branch guard و simulated hardware نیز روی همان head موفق شدند.
- **Benchmark روی candidate پیش از merge:** [run 52352409982](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52352409982) دو تلاش با p95 تجمیعی 2.81s و 2.01s داشت و به هدف <2.00s نرسید؛ در هر دو تلاش 5xx/network error و 429 صفر بود. **پذیرش نهایی post-merge روی main PASS شد:** Alpha 8 operational [run 52356395713](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52356395713)، ۷۰ کلاینت، p95 تجمیعی 1.75s، 5xx/network error=0 و 429=0.

### بررسی post-merge روی main
- **PASS:** branch guard [run 52356395663](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52356395663)، Alpha 8 operational و benchmark [run 52356395713](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52356395713)، simulated hardware [run 52356395665](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52356395665) و self-test/recovery [run 52356395648](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52356395648).
- **PENDING در زمان این snapshot:** post-merge full gate روی SHA merge [run 52356395684](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52356395684)؛ چهار job باید تا نتیجهٔ نهایی بررسی شوند.

### مرز Beta و Release
- merge به معنی انتشار یا production readiness نیست. هیچ tag، GitHub Release، deployment، migration زنده یا go-live انجام نشده است.
- ممیزی دادهٔ مشتری و migration عملیاتی، VPS، hAP ax³/Wi-Fi/captive portal واقعی، پرداخت زنده، چاپگر و restore مستقل offsite به Beta/rollout منتقل می‌شوند.
- بررسی دستی screen reader و محتوای عمومی سایت پس از دریافت عکس/تلفن/قوانین نهایی مالک نیز باقی است.

---
> یادداشت خواندن وضعیت: بخش «وضعیت نامزد اصلاح یافته‌های مالک» نتیجهٔ پذیرش متمرکز PR #43 و محدودیت‌های rollout را در بالا ثبت می‌کند. بخش بعدی snapshot تاریخی integration پیش از ادغام PRهای #42 و #43 است؛ وضعیت‌های قدیمی آن دربارهٔ یافته‌های مالک جاری نیستند. snapshotهای قدیمی PRهای #33 و #34 و SHAهای `5f6d07f...` و `f5d3bc9...` تاریخی‌اند و نباید SHA فعلی `main` تلقی شوند.

## snapshot تاریخی وضعیت نامزد اصلاح یافته‌های مالک — ۲۰۲۶-۱۲-۲۸

### نتیجهٔ پذیرش متمرکز — ۲۰۲۶-۱۲-۲۸

- **PASS — PR #43:** workflow [52331481211](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52331481211) روی commit ادغام موقت PR با SHA دقیق `d78809db6da3035d3a9ec26160b0ad1947296d45` اجرا شد؛ این commit، source head شاخهٔ `8871ba24fe85e4196ec6e8568e780157737b2fe6` را روی base دقیق PR #42 یعنی `051a0913b1f040eeef2c35ab6c14b3e9c8df0d2e` آزمایش کرد.
- **۴۸ تست متمرکز موفق** در ۵۴٫۶۶۷ ثانیه؛ شامل credential/phone، reservation-code، migrationهای 0038/0039، walk-in و chair allocation، تعرفهٔ مشترک سایت/صندوق، ساعات سفارش، portal/site browser. compile، formatter، reflow/style، بررسی JavaScript و شواهد بصری mobile/desktop نیز موفق شدند. artifact مرورگر: [18064772822](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52331481211).
- **محدوده:** این پذیرش focused است، نه full-suite. PR #43 هنوز پیش از ادغام است؛ migration 0039 روی دیتابیس زنده اجرا نشده و audit داده‌های مشتری برای شماره‌های تکراری/نامعتبر و سازگاری اعتبارنامه‌های قدیمی همچنان پیش از rollout لازم است.
- **R-02، R-03، R-05، R-08، R-09 و R-10:** پیاده‌سازی و regressionهای متمرکز قبول شده‌اند؛ R-03 در مسیر staff walk-in نیز شمارهٔ صندلی‌ها را به سرویس وصل می‌کند. موارد مربوط به دادهٔ قدیمی در مرحلهٔ rollout باقی می‌مانند.
- **PR #42 — R-12:** روی head دقیق `051a0913b1f040eeef2c35ab6c14b3e9c8df0d2e`، run [52244218378](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52244218378) هر دو job پذیرش disposable SQLite و RouterOS CHR 7.25.3 را PASS کرد؛ دو تست CHR موفق و VM آزمایشی متوقف/حذف شد.
- **PR #41 full gate تاریخی:** روی head پیشین `8f9e2a60859bb62a1f5950d2572e6bb3450972f8`، run [52239346673](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52239346673) هر چهار job، از جمله ۱۱۶۱ تست Python/Chromium، را PASS کرد. چون PRهای #42 و #43 بعد از این snapshot هستند، full gate باید روی head نهایی پس از ادغام stack دوباره اجرا شود.
- **ادغام:** PRهای #41/#42/#43 در این checkpoint هنوز Draft و open هستند؛ هیچ‌یک به main ادغام نشده‌اند. SHA فعلی main همان `f40dc4191c7dcb0350deb3a8f1112583f0cc23fc` است. این کار هیچ deployment، release، migration زنده یا تغییر روتر انجام نداده است.


- **شاخهٔ کاری فعلی برای شش اصلاح:** `alpha_9_owner_findings_fixes_2026_12_28`، بر پایهٔ SHA دقیق شاخهٔ پذیرش PR #42 یعنی `051a0913b1f040eeef2c35ab6c14b3e9c8df0d2e`.
- **موارد پیاده‌سازی‌شده روی این شاخه:** R-02 شمارهٔ تماس مستقل هر رزرو و migration 0039؛ R-03 انتخاب صندلی شماره‌دار در ورود حضوری؛ R-05 محدودیت اعتبارنامه‌های جدید به لاتین با حفظ ورود حساب‌های قدیمی؛ R-08 یکسان‌سازی شمارهٔ موبایل ایران و رد امن برخوردهای قدیمی؛ R-09 تعرفهٔ واحد s7 برای سایت و صندوق؛ R-10 ساعات سفارش مشتق‌شده از ساعات کافه با offset سی‌دقیقه‌ای.
- **آزمون‌ها:** regressionهای هدفمند برای migration 0039، حساب‌های قدیمی، شماره‌های تکراری، چرخهٔ کامل شمارهٔ رزرو، walk-in صندلی‌ها، تعرفهٔ مشترک و مرزهای ساعات سفارش اضافه شده‌اند. workflow مستقل `.github/workflows/alpha9-owner-findings-fixes.yml` برای اجرای focused acceptance روی PR به شاخهٔ پذیرش #42 تنظیم شده است.
- **وضعیت پذیرش:** اجرای دقیق workflow متمرکز PR #43 در run [52331481211](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52331481211) موفق شد: ۴۸ تست در ۵۴٫۶۶۷ ثانیه روی commit ادغام موقت PR با SHA `d78809db6da3035d3a9ec26160b0ad1947296d45`؛ شواهد بصری mobile/desktop نیز بارگذاری شد. این نتیجه پذیرش focused است، نه full-suite یا پذیرش production.
- **حفاظت شاخه‌ها:** `main`، شاخهٔ یکپارچه‌سازی PR #41 و شاخهٔ منبع PR #42 تغییر نکرده‌اند. PR جدید فقط برای بازبینی به شاخهٔ پذیرش PR #42 هدف‌گذاری می‌شود؛ هیچ merge به main، deployment، release یا migration روی دیتابیس زنده انجام نشده است.
- **محدودیت rollout:** migration 0039 هنوز روی دیتابیس عملیاتی اجرا نشده است. فرمان `python -m wifiyar.cli audit-customer-credentials` باید پیش از rollout روی دادهٔ مقصد اجرا و تعداد نام‌های کاربری غیرلاتین، شماره‌های نامعتبر و گروه‌های شمارهٔ تکراری بازبینی شود؛ هیچ حسابی به‌صورت خودکار ادغام یا تغییرنام داده نمی‌شود.

---

## وضعیت تاریخی یکپارچه‌سازی Alpha 9 پیش از ادغام PRهای #42 و #43

> این snapshot وضعیت integration پیش از ورود R-12 و شش اصلاح owner findings را نگه می‌دارد. وضعیت جاری پذیرش و stack در بخش بالای سند ثبت شده است؛ وضعیت‌های قدیمی R-02/R-03/R-05/R-08/R-09/R-10 در این snapshot دیگر وضعیت جاری نیستند.

- **main canonical و محافظت‌شده:** `f40dc4191c7dcb0350deb3a8f1112583f0cc23fc`. در این فرایند هیچ commit یا تغییر تنظیماتی روی `main` انجام نشده است.
- **شاخهٔ کاری تجمیع:** `integration/alpha9-consolidation-2026-12-28`، ساخته‌شده از SHA دقیق بالا. پنج workstream و PRهای #36، #38، #37، #40 و #39 در همین شاخه ادغام شده‌اند؛ تمام شاخه‌های اصلی منبع حفظ شده‌اند.
- **PR #36:** accessibility، RBAC و security baseline، merge commit `5bfcb6f8e116bf93a84f8c6c20c0dd98736d0916`.
- **PR #38:** صفحهٔ عمومی قوانین کافه پای و لینک‌های پرداخت، merge commit `c8a8fcef6f5beb1db0ddd376fee8095ceb06003d`. صفحه در Chromium بررسی شد؛ run `52180819750` روی commit دقیق `60bf7bede0d63eaab3e6b571e24ddd402fa507d1` و run `52181262362` روی commit ادغام #40 هر دو PASS شدند. اجرای اول `52180249585` overflow در عرض ۳۶۰ پیکسل را پیدا کرد؛ CSS اصلاح شد و آزمون بدون تضعیف assertion موفق شد.
- **PR #37:** جداسازی هویت hotspot و اعتبار هر رزرو، migration `0038`، merge دووالدی `e3c8d51865107180d4d95d9617075a770d57cbd3`. در head کد integration یعنی `6a0bdb5282fcba14220d544c312a059c9774e62c`، workflow جداسازی reservation identity/grant در run `52182685047` موفق شد. migration `0038` هنوز روی دیتابیس زنده یا روتر واقعی اجرا نشده است.
- **PR #40:** fixed-ZIP remediation و hardening، merge دووالدی `b8700cc2b60ebf64b73e98365818973629eecd19`. contact fallback، login throttling canonicalization، floor branch routing، input/API validation و cleanup آزمون مرورگر وارد شدند.
- **PR #39:** issue register و تصمیم‌های مالک، merge commit `deedfd5526720aae4963aec560fc125b803349e8`. این تغییر مستنداتی بود و product tests جداگانه اجرا نشدند.
- **Historical archive audit:** خطای false positive برای URL fixture روی میزبان رزروشدهٔ `.example` اصلاح شد. در head کد `6a0bdb5282fcba14220d544c312a059c9774e62c`، مرحلهٔ strict archive scan در run `52182685024` موفق شد؛ دو regression برای نادیده‌گرفتن hostهای رزروشده و همچنان flag شدن credential URL روی host غیررزروشده نیز اجرا شدند. گزارش همچنان redacted است و نام فایل کلید توسعه و candidateهای قدیمی برای بررسی را بدون نمایش مقدار secret جداگانه ثبت می‌کند.
- **Full CI gate روی head کد `6a0bdb5282fcba14220d544c312a059c9774e62c`:** دستور discovery اصلاح‌شده `python -m unittest discover -v -s tests -t . -p "test_*.py"` اکنون در workflow اجرا می‌شود. در رویداد PR، run `52182685049` هر چهار job را PASS کرد: Python/Chromium کامل، style/compile/JavaScript، pip-audit و Bandit. اما run مجزای push یعنی `52182677524` روی همان SHA در job کامل Python/Chromium پس از ۱۱۶۱ تست با یک error شکست خورد: `tests.test_site_browser.TestSiteInBrowser.test_late_wallet_payment_response_after_account_switch_is_not_shown` نتوانست slot `s4` ساعت `14:00` را پیدا کند؛ یک تست skip شده بود. jobهای style/compile، pip-audit و Bandit همان push موفق شدند. این discrepancy و browser failure جداگانه باز است؛ بنابراین نتیجهٔ کل CI هنوز uniformly green نیست.
- **تصمیم‌های مالک و وضعیت پیاده‌سازی:** R-02 بدون تلفن‌سنجی؛ R-03 حفظ layout/popup فعلی؛ R-05 اعتبارنامهٔ انگلیسی/لاتین؛ R-08 فقط شمارهٔ ایرانی و canonicalization؛ R-09 قیمت منعطف با برابری آنلاین/صندوق؛ R-10 بازهٔ سفارش با offset سی‌دقیقه‌ای؛ R-12 بررسی حضوری رزرو توسط متصدی بدون احراز مالکیت تلفن. وضعیت فعلی: R-01، R-04 (یافته‌های اصلی)، R-06، R-07 و R-11 در کد integration اصلاح شده‌اند؛ R-12 در کد integration پیاده شده و پذیرش disposable SQLite و RouterOS CHR در GitHub Actions روی SHA `b9efecf4858586b7eddaa8adec2063baf7f50203` موفق شده است؛ migration دیتابیس عملیاتی و rollout روتر فیزیکی هنوز انجام نشده‌اند؛ R-03 جزئی است؛ R-02، R-05، R-08، R-09 و R-10 باز هستند؛ ناسازگاری مستندات R-13 نیز در این به‌روزرسانی اصلاح می‌شود. جزئیات/test evidence در `docs/OPEN_ISSUES_REGISTER.md` آمده است.
- **Disposition خلاصهٔ R-01–R-13:** R-01 resolved؛ R-02 open؛ R-03 partial (مسیر staff هنوز chair selection را به سرویس وصل نمی‌کند)؛ R-04 resolved برای stale expectations و full-suite coverage، با یک browser failure جدا در push-run؛ R-05 open؛ R-06 resolved؛ R-07 resolved؛ R-08 open؛ R-09 open؛ R-10 open؛ R-11 resolved؛ R-12 software + GitHub disposable Level 1/Level 2 acceptance passed; production migration/physical rollout pending؛ R-13 current-docs resolved. مرجع تفصیلی و شواهد: `docs/OPEN_ISSUES_REGISTER.md`.
- **CIهای متمرکز روی head دقیق integration:** Alpha 7.2 branch guard `52182685036`، public terms/Chromium `52182685133`، reservation identity `52182685047`، self-test/recovery `52182685048`، Alpha 8 operational و archive scan `52182685024` و simulated acceptance `52182685060` همگی موفق شدند. این‌ها Level 1 software/simulator evidence هستند و جای پذیرش فیزیکی را نمی‌گیرند.
- **R-12 — پذیرش GitHub روی SHA دقیق `b9efecf4858586b7eddaa8adec2063baf7f50203`:** run [52243768304](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52243768304) موفق شد. job پایگاه‌داده migration 0038 را روی SQLite disposable از schema 37 به 38 اعمال کرد، legacy session/usage را با `reservation_id=NULL` نگه داشت و foreign-key integrity را بررسی کرد. job CHR، RouterOS 7.25.3 را با QEMU TCG روی runner میزبانی‌شده بالا آورد؛ هر دو تست RouterOS adapter و reservation principal موفق شدند، دو هویت رزرو و limitها را روی RouterOS بررسی کردند و حذف مستقل یکی بدون حذف دیگری تأیید شد. CHR پس از تست متوقف و حذف شد. این Level 1/2 است، نه پذیرش hAP ax³ یا production.
- **مرز عملیاتی:** migration 0038 روی دیتابیس زنده اجرا نشده؛ هیچ روتر/سرویس production تغییر نکرده؛ نه release، نه deployment و نه merge به `main` انجام نشده است. پذیرش واقعی VPS، hAP ax³، گوشی/captive portal، پرداخت زنده، چاپگر و restore مستقل همچنان جداست.
---
## ادغام یکپارچه‌سازی Alpha 8 و Android به `main`

- PR [#33](https://github.com/alwaysseezar-dot/WiFiYar/pull/33) در ۲۰۲۶-۱۲-۲۷ با روش **squash merge** ادغام شد؛ SHA ادغام کد این PR `5f6d07f37aea41363d29b06b33c51a6771513da8` است. head دقیق PR پیش از merge برابر `2ab488f084bf27230952a88f360d0bc568161141` بود.
- PR #33 شامل ۸۴ فایل تغییرکرده، ۳۸۱۹ خط افزوده و ۲۷۷ خط حذف‌شده بود. شاخهٔ یکپارچه‌سازی و شاخه‌های منبع تاریخی حذف، reset یا force-push نشده‌اند.
- هر ۹ check run مربوط به head دقیق PR #33 موفق شدند: Alpha 8 operational، چهار job شبیه‌سازی سخت‌افزار به‌علاوهٔ ثبت مرز پذیرش، focused self-test/recovery، Android Alpha و Alpha 7.2 branch guard. شناسه‌ها و لینک‌ها در `docs/CONSOLIDATION_EXECUTION_LOG_2026-12-27.md` ثبت شده‌اند.
- CI پس از merge روی SHA دقیق `5f6d07f...` نیز تکمیل شد: Alpha 8 focused regressions، focused self-test/recovery، branch guard، Chromium label printing، Zarinpal simulator، infrastructure/backup recovery و RouterOS API/hotspot simulator همگی PASS شدند.
- PR #33 قابلیت‌های Alpha 8 عملیاتی/صندوق (PR #19)، محدودسازی نشست کد رزرو (PR #32)، زیرساخت مجازی MikroTik CHR/QEMU (PR #17)، راهنمای کار مخزن (PR #16) و کلاینت Android Alpha 0.3 (انتقال انتخابی PR #14) را یکپارچه کرد.

## Snapshot تاریخی main و CI پس از PR #34 — ۲۰۲۶-۱۲-۲۷

- PR [#34](https://github.com/alwaysseezar-dot/WiFiYar/pull/34) در ۲۰۲۶-۱۲-۲۷ به‌صورت squash merge و صرفاً برای همگام‌سازی مستندات ادغام شد؛ commit حاصل از PR #34 و SHA پایهٔ PR #35 پیش از ادغام: `f5d3bc945c804d93503e3ec7d75714d0c68bf914`. این commit مستندات را روی commit ادغام کد PR #33 یعنی `5f6d07f37aea41363d29b06b33c51a6771513da8` به‌روز کرد و کد اجرایی را تغییر نداد.
- روی SHA دقیق فعلی `main`، branch guard run `52107080800` و focused self-test/recovery run `52107080801` موفق شدند. شبیه‌سازی سخت‌افزار run `52107080792` نیز با هر پنج job موفق کامل شد.
- **Benchmark هفتاد دستگاه — attempt 1 FAIL، attempt 2 PASS:** run `52107080784` روی SHA پایهٔ `main` پیش از ادغام PR #35 ابتدا p95 تجمیعی `2.55s` داشت (شرط <`2.00s`)؛ 5xx/network error و 429 صفر بودند. فقط همان job retry شد؛ attempt 2/job `161125354428` موفق شد و p95 تجمیعی به `1.40s` رسید. مقادیر p95 attempt 2: entry `0.68s`، home `0.91s`، register `1.66s`، account `0.73s`، connect `0.49s`، net_state `0.26s`، site_config `0.55s` و site_day `0.20s`؛ 5xx/network error و 429 همچنان صفر. هر دو نتیجه حفظ می‌شوند؛ اجرای موفق روی GitHub-hosted runner و Gunicorn محلی است، نه VPS عملیاتی.
- نتیجهٔ پیشین همه‌سبز مربوط به commit ادغام PR #33 یعنی `5f6d07f...` و runهای `52105914420` تا `52105914461` است؛ آن نتیجه را به SHA پایهٔ PR #35 (`f5d3bc9...`) تعمیم ندهید.
- آزمون CHR/QEMU در run `52100697023` موفق بود: RouterOS CHR 7.25.3 روی QEMU TCG و تست adapter اجرا شدند و VM آزمایشی پاک‌سازی شد. این Level 2 software/control-plane evidence است، نه پذیرش فیزیکی hAP ax³ یا Wi-Fi.
- نشست کد رزرو اکنون به رزرو مشخص محدود است و API/عملیات کامل حساب از آن رد می‌شود؛ بااین‌حال identity هات‌اسپات RouterOS و تجمیع grantها همچنان account-scoped هستند و برای هر رزرو identity مستقل ساخته نمی‌شود.
- Android Alpha 0.3 فقط در مسیر `android/` با workflow مستقل اضافه شده است؛ backend/auth/installer قدیمی شاخهٔ Android وارد نشده است.
- شناسهٔ برنامه عمداً `alpha-7.2.0` باقی مانده است. این ادغام Git tag، GitHub Release، deployment یا تأیید production-ready ایجاد نکرد؛ پذیرش فیزیکی hAP ax³، گوشی، VPS، پرداخت زنده، چاپگر و restore از مقصد remote همچنان به برنامهٔ Beta منتقل است.
- جزئیات تاریخچه، تست‌ها، branchهای حفظ‌شده و مرزهای پذیرش در `docs/CONSOLIDATION_EXECUTION_LOG_2026-12-27.md` آمده است.



## نسخه و شاخه
- شناسهٔ کد: `alpha-7.2.0`.
- شاخهٔ canonical و مرجع یکپارچه‌سازی: `main` (محافظت‌شده). شناسهٔ برنامه همچنان `alpha-7.2.0` است؛ محتوای `main` علاوه بر baseline Alpha 7.2.0، به‌روزرسانی حساب‌های مشتری PR #30 را نیز دارد. شاخهٔ کاری منبع `alpha_7_2_fail_safe` حفظ شده و همچنان جداگانه محافظت می‌شود؛ ادغام کد به معنی انتشار نسخه نیست.
- مبنای مشترک با Alpha 7.1: `b4722a1c77a52dec1ce25ed133ac6095375adaa9`.
- bundle اصلی Claude با commit `244a09777a59d6427ddb6b2d17b54c1d6cef0fb5` وارد شد؛ اصلاح‌های بعدی در همین شاخه ثبت شده‌اند.
- PR #20 در ۲۰۲۶-۱۲-۲۶ با روش merge commit baseline Alpha 7.2.0 را به `main` منتقل کرد؛ SHA: `e3b34b6e24958d031b81fdd592a31cf58e485b97`.
- PR #30 در ۲۰۲۶-۱۲-۲۷ با روش squash، username-first customer accounts و سیاست رمز قوی‌تر را از شاخهٔ `customer_username_auth-2026-12-27` به `main` ادغام کرد؛ SHA فعلی `main`: `b0f36d8f8b293de170318b8863014cebd9cda6bb`. PR #30 بسته و merged است.
- PR #31 در ۲۰۲۶-۱۲-۲۷ با روش squash، همگام‌سازی مستندات و دستور اجباری به‌روزرسانی مستندات را ادغام کرد؛ SHA پس از آن `3ef137e95edc1b67caf0ce42cc65affacd469ead` بود. سپس PR #33 کد یکپارچه‌سازی را با SHA `5f6d07f37aea41363d29b06b33c51a6771513da8` وارد `main` کرد؛ PR #34 نیز در همان روز فقط مستندات را به‌روزرسانی کرد و `main` را در آن مقطع به `f5d3bc945c804d93503e3ec7d75714d0c68bf914` رساند.
- شاخهٔ منبع `alpha_7_2_fail_safe` در SHA `b398ab7ad58b37a6af04e93ca292875557e7ed82` حفظ شده است. وضعیت هر PR مستقل باید از GitHub دوباره بررسی شود.
- Git tag، GitHub Release یا deployment ایجاد نشده‌اند. ادغام PR #20 baseline نرم‌افزاری را منتقل کرد و PR #30 قابلیت حساب مشتری را روی همان baseline افزود؛ هیچ‌کدام به معنی production-ready یا پذیرش سخت‌افزاری نیست.

## اصلاح‌های انجام‌شده در این شاخه

| شناسه | تغییر |
|---|---|
| F-01 | تا صدور و بارگذاری موفق HTTPS، فقط چالش ACME روی HTTP باز است؛ مسیرهای برنامه 503 می‌دهند. |
| F-02 | اتصال webhook به IPهای تأییدشده pin می‌شود؛ hostname اصلی برای Host/SNI و بررسی گواهی TLS حفظ می‌شود؛ استفاده از proxyهای محیطی برای این اتصال غیرفعال است. |
| F-03 | webhook بعد از کارهای اصلی Worker اجرا می‌شود؛ هر چرخه حداکثر یک رخداد، با timeout محدود. |
| F-04 | DNS در پردازش فرزند با timeout سخت اجرا می‌شود؛ timeout، thread دائمی اشغال‌شده باقی نمی‌گذارد. |
| F-05 | branch guard همیشگی و حفاظت GitHub روی همین شاخه فعال است؛ check لازم، منع force-push/deletion و enforce برای مدیران فعال‌اند. |
| F-08 | health و watchdog در مرز دقیق stale، Worker را down اعلام می‌کنند؛ نظارت systemd و وب/API مستقل باقی مانده است. |
| F-09 | شش اسکرین‌شات Chromium در عرض ۳۶۰ و ۱۴۴۰ پیکسل ذخیره و بازبینی شده‌اند؛ artifact نهایی run `51996736412` با شناسهٔ `17930853817` ثبت شده است. |
| F-10 | پیگیری و لغو رزرو عمومی با رقم‌های ASCII، فارسی و عربی کار می‌کند؛ مقدار ذخیره‌شده تغییر نمی‌کند. |

جزئیات فنی و محدودیت‌ها در `CHANGELOG_ALPHA_7_2_0_FA.md` و راهنمای نصب آمده است.

## CI و اعتبارسنجی

- commit نهایی کد: `2252e423089d05cc8b1172850bdb415a02523c5b`.
- اجرای متمرکز `51996351697` موفق: ۲۵۱ تست هدفمند و ۷ تست سبک کد پاس شدند.
- اجرای کامل `51996736412` روی همین commit موفق: هر ۸ job شامل Python 3.11/3.12/3.13، Windows، Chromium، static/Nginx، dependency audit/Bandit و source package سبز شدند.
- **مرز ماتریس:** این ۸ job شامل macOS نبودند؛ هیچ PASS برای macOS روی commit Alpha 7.2.0 ثبت نشده است. macOS را نباید از عبارت «۸/۸» استنباط کرد.
- branch guard `51996351755` روی همین commit موفق است؛ شاخه حفاظت‌شده و check `Alpha 7.2 branch guard` الزامی است. حذف شاخه و force-push بسته‌اند؛ حفاظت برای مدیران نیز enforce می‌شود.
- artifact تصویری `17930853817` شامل شش PNG است و تا ۲۰۲۷-۰۱-۰۹ منقضی نمی‌شود؛ فایل‌ها بازبینی شدند و در بخش ۵ چک‌لیست پذیرش ثبت شده‌اند.
- لینک اجرای کامل: https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/51996736412

## به‌روزرسانی main پس از baseline Alpha 7.2 — حساب مشتری

- سیاست username-first برای حساب‌های مشتری از طریق PR #30 در ۲۰۲۶-۱۲-۲۷ به `main` ادغام شد (squash commit: `b0f36d8f8b293de170318b8863014cebd9cda6bb`).
- ثبت‌نام جدید username یکتای ۳ تا ۳۲ نویسه می‌گیرد؛ حروف فارسی/لاتین، رقم و `.`, `_`, `-` پشتیبانی می‌شوند. شمارهٔ تلفن اختیاری و اطلاعات تماس است.
- رمزهای جدید مشتری ۱۲ تا ۱۲۸ نویسه‌اند؛ الزام ترکیب اجباری حروف/عدد/نماد ندارد؛ گذرواژه‌های رایج/ساده رد می‌شوند و scrypt حفظ شده است.
- migration `0037_customer_usernames.sql` ستون nullable و ایندکس یکتای username را اضافه می‌کند؛ حساب‌های موجود و مانده‌ها/رزروها/تاریخچه حفظ می‌شوند. حساب قدیمی تا زمان انتخاب username با شماره + رمز فعلی وارد می‌شود؛ claim کردن نام کاربری نیازمند رمز فعلی است.
- ثبت‌نام حساب اجباری نیست؛ مسیرهای guest، خرید و رزرو بدون حساب حفظ شده‌اند. SMS یا احراز هویت هویتی اضافه نشده است.
- **CI پس از merge روی SHA دقیق main:** اجرای focused regression/style با شناسهٔ `52088796823` موفق شد؛ compile ماژول‌های تغییرکرده، تست‌های هدفمند، و style check همگی PASS شدند. branch guard با شناسهٔ `52088796885` نیز PASS شد.
- **وضعیت main پس از PR #33:** نشست ورود با کد رزرو به همان booking محدود شده، جزئیات حساب مشتری از آن مسیر پنهان است و API/عملیات کامل حساب از آن نشست رد می‌شود. محدودیت data-plane باقی است: RouterOS identity و تجمیع grantها در سطح حساب مشتری هستند و برای هر رزرو hotspot identity مستقل ایجاد نمی‌شود.
- این ادغام deployment یا release جدید ایجاد نکرد؛ `main` روی commit بالا است، ولی شناسهٔ برنامه همچنان `alpha-7.2.0` است.

## اصلاح امنیتی ورود با کد رزرو — واردشده به main از طریق PR #33

- تغییرات پیاده‌سازی‌شده در PR #32 ابتدا در شاخهٔ یکپارچه‌سازی جمع شدند و سپس همراه PR #33 با squash به `main` رسیدند؛ PR #32 به‌تنهایی یک merge مستقل به `main` نیست.
- پس از merge، نشست کد رزرو به شناسهٔ همان رزرو محدود است؛ صفحه فقط اطلاعات همان رزرو را نشان می‌دهد، API مشتری و عملیات کامل حساب با ۴۰۳ رد می‌شوند و اتصال اینترنت به grant همان رزرو و بازهٔ معتبرش مشروط است. عمر نشست حداکثر تا پایان رزرو است.
- **محدودیت باقیماندهٔ data-plane:** RouterOS و `credits.usable_grants(account_id)` هنوز entitlementها را در سطح حساب مشتری تجمیع می‌کنند؛ این تغییر یک hotspot identity مستقل برای هر رزرو ایجاد نمی‌کند.
- آزمون‌های هدفمند در `tests/test_security_review.py` و `tests/test_reservation_internet.py` توسعه یافتند. focused self-test run `52100347020` و branch guard run `52100347065` روی head تاریخی `32246abf49c14e7e5bbb7eea16a4111686d05cfd` PASS شدند؛ سپس PR #33 نیز تمام checkهای exact-head خود را PASS کرد.
- وضعیت فعلی: کد به `main` ادغام شده است؛ این موضوع deployment یا تغییر نسخه ایجاد نکرده است.



## پیگیری‌های امنیتی و عملیاتی منتقل‌شده از نسخه‌های قبلی

این موارد در changelogهای تاریخی ثبت شده‌اند، اما وضعیت فعلی آن‌ها باید از شواهد جدیدتر خوانده شود:

- **کلید توسعهٔ قدیمی:** در یک ZIP تاریخی داخل تاریخچهٔ Git، فایل `data/.dev_secret_key` گزارش شده است. مقدار آن باید سوخته تلقی شود و هرگز دوباره استفاده نشود. هر محیطی که ممکن است از آن مقدار استفاده کرده باشد باید با کلید تازه و مستقل پیکربندی شود؛ این مستندات وجود یا استفادهٔ آن در محیط production را اثبات نمی‌کنند.
- **اعتبارنامه‌های احتمالی در audit تاریخی:** رکوردهای audit append-only هستند و پاک‌سازی/بازنویسی آن‌ها راه‌حل نیست. باید کلیدها و اعتبارنامه‌های فعالِ مرتبط با مواردی که احتمال دارد در رخدادهای قدیمی ثبت شده باشند شناسایی و rotate/revoke شوند؛ وضعیت تکمیل این بازبینی هنوز شواهد ثبت‌شده ندارد.
- **بکاپ واقعاً offsite:** انتقال backup و sidecarها به مقصد بیرونیِ مستقل و restore از همان مقصد هنوز نیازمند مقصد/اعتبارنامه و تمرین عملی است. آزمون Alpha 8 فقط restore میان دو دیتابیس مستقل روی runner را نشان می‌دهد، نه ماشین دوم یا مقصد remote.
- **Benchmark پارامترهای scrypt:** ابزار سنجش وجود دارد، اما پارامتر تولیدی تا زمان benchmark روی VPS مقصد تغییر نکند. VPS عملیاتی برای سنجش هنوز در دسترس نبوده است.
- **سازگاری macOS:** ماتریس Alpha 7.2 macOS را اجرا نکرده است. سابقهٔ Alpha 2.8 یک PASS تاریخی و changelog Alpha 3 وضعیت NOT RUN را ثبت می‌کنند؛ هیچ‌کدام اثبات سازگاری کد Alpha 7.2 نیستند. workflow مستقل macOS نیز در درخت فعلی `main` تأیید نشده است. این مورد باید جداگانه تصمیم‌گیری/آزمایش شود و نباید به‌عنوان تست موفق گزارش شود.
- **DNS rebinding وبهوک:** follow-up قدیمی Alpha 6 در سطح کد Alpha 7.2 با pin کردن IP تأییدشده، حفظ TLS hostname و غیرفعال‌کردن proxy محیطی پوشش داده شده است؛ این ادعا مبتنی بر تست نرم‌افزاری است و جای پذیرش محیط زنده را نمی‌گیرد.

## یکپارچه‌سازی شاخه‌ها (F-06)

شاخهٔ Alpha 7.1 دو commit اضافه دارد که فقط workflow شبیه‌سازی Alpha 7.1 را تغییر می‌دهند؛ آن دو commit قدیمی به‌صورت خام ادغام نشدند. سپس baseline کامل Alpha 7.2 از طریق PR #20 به `main` منتقل شد. ادغام مستقیم با شاخهٔ Alpha 7.1 انجام نشده است.

## مواردی که هنوز پذیرش عملی می‌خواهند

- نصب و آزمون واقعی systemd، Gunicorn، Nginx، DNS و HTTPS روی VPS مقصد.
- آزمون restore پشتیبان روی ماشین دوم، با همان `MASTER_KEY` و `SECRET_KEY`.
- آزمون MikroTik hAP ax³ و RouterOS Stable، captive portal و Wi-Fi واقعی.
- آزمون سندباکس/واقعی زرین‌پال، چاپگر و گردش کار صندوق.
- پایش بیرونی برای خاموشی کامل VPS؛ timer محلی هنگام خاموشی قادر به ارسال هشدار نیست.
- تکمیل محتوای سایت فقط پس از دریافت عکس واقعی، تلفن عمومی و متن نهایی قوانین از مالک.

**Snapshot تاریخی در ۲۰۲۶-۱۲-۲۷ (پیش از تجمیع Alpha 9):** `main` شاخهٔ canonical و محافظت‌شده بود؛ SHA پایهٔ آن پیش از ادغام PR #35 برابر `f5d3bc945c804d93503e3ec7d75714d0c68bf914` بود. کد Alpha 8/رزرو/CHR/Android از PR #33 با SHA `5f6d07f37aea41363d29b06b33c51a6771513da8` ادغام شد و PR #34 فقط مستندات را به‌روز کرد. روی SHA پایهٔ PR #35، branch guard، focused self-test/recovery، پنج job شبیه‌سازی سخت‌افزار و Alpha 8 focused regressions (با retry هدفمند attempt 2) همگی PASS هستند. benchmark هفتاد دستگاه در attempt 1 با p95=۲٫۵۵s FAIL شد؛ retry همان job در attempt 2 با p95=۱٫۴۰s PASS شد. شناسهٔ برنامه همچنان `alpha-7.2.0` است؛ Git tag، GitHub Release یا deployment ایجاد نشده است. پذیرش واقعی VPS، restore مستقل offsite، hAP ax³/Wi-Fi، پرداخت زنده، چاپگر و پایلوت محل همچنان به Beta منتقل شده‌اند؛ محدودیت هویت hotspot در سطح حساب برای رزرو نیز باقی است.
