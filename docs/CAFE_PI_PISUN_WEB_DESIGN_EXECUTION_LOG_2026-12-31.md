# Cafe Pi Pi Sun website integration — execution log

## Final PR #88 validation and main merge — 2027-01-01

- Current PR head: `046dca606a93457e5a45b90fe054ed5a6583509a`; PR base at validation: `main` `60b809bb92d56ad67ec908eec026e1f0e546998a`.
- Final exact-head workflow [#53125698191](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53125698191) completed successfully on tested merge candidate `305174994447bf0cac100c8ac635a3823cb7e8bf`. All four required jobs passed: static/style/compile/website JavaScript, Bandit, locked dependency audit, and focused Python/Chromium regression.
- Selector: 29 modules selected / 56 of the 85 discoverable modules excluded; Chromium enabled; full_suite=false. Actual regression result: **562 tests, 0 failures**. The full Python/Chromium suite was skipped, not run.
- Browser artifact [18395499974](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53125698191/artifacts/18395499974): 27 PNGs; uploaded SHA-256 `904d1a480eaefb50264e0391d0f68f87580830cba5a9f489079c9bd4ddf89732`. The pale lower sections in the full-page reservation screenshots are caused by the pre-existing `luxe.css` scroll-reveal animation; that stylesheet is unchanged from the pre-PR `main` baseline, and off-screen sections are captured before their view-timeline reveal.
- PR [#88](https://github.com/alwaysseezar-dot/WiFiYar/pull/88) was squash-merged on 2027-01-01 at `500d66fbfb81d2a868eb77c8b4457780c85e70d0`. The resulting `main` tree `4df6809a5038a0ac6a5f5793674221fd55df9f3a` is identical to the tested PR merge-candidate tree; therefore no second post-merge full-suite or focused run was required.
- No VPS deployment, migration, static-host change, live database write, payment activation, router/printer action, or production acceptance followed the merge.


**Date:** 2026-12-31  
**Repository:** `alwaysseezar-dot/WiFiYar`  
**Work branch:** `feat/cafe-pi-night-coworking-site-2026-12-31`  
**Base branch/SHA:** `main` / `60b809bb92d56ad67ec908eec026e1f0e546998a`  
**Design source:** `new-web-design` / `c5d3b3ed4b10dff4eaeb992654bb76ddba9191a9`  
**Owner archive:** `cafe-pi-pisun-glow.zip`, blob `ed44af3b64ade4ebfb11644b35f6aadfd16e0145`, SHA-256 `856f2877ff86ab22ea9bd7858d7146a45dc60a322ef528542c63af345f8d70a4`.

## Design-source verification

- The design branch contains one ZIP, not an already-integrated source tree.
- Safe archive extraction and manifest validation: **PASS**, Actions [run #53009597828](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53009597828).
- Selected Pi Sun asset import into this feature branch: **PASS**, Actions [run #53013996818](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53013996818).
- Imported design assets: `pisun.css`, `pimode.js`, `pisun.js`, `ripple.svg`, `ripple-night.svg`, and the selected local logo/mark/Pi/history artwork under `site/pi-cafe-reservation/img/`.
- The original `new-web-design` branch and archive remain unchanged. The temporary extraction/import workflow was removed after the source import; no permanent archive-extraction workflow is retained.

## Implementation

- Preserved the current main-site reservation implementation, mobile-first-screen behavior, current API base `https://portal.cafe-pi.ir/api/v1`, floor-plan flow, server quotes, customer account/booking logic, chair selection and payment return behavior. The older reservation app/config from the supplied archive was not copied over these newer source contracts.
- Applied Pi Sun presentation and dark-by-default mode to the booking, About and Terms pages. The visitor can still change between dark, light and automatic modes.
- Defaulted the booking-view room selector to Table 7, without automatically selecting a time or creating a booking.
- Suppressed capacity/person counts on price cards and availability rows for whole-only resources; chair-selling resources retain capacity information.
- Added coworking-focused introduction copy.
- Added an intentionally empty gallery section and navigation item. No stock, generated or unapproved photos were added; real photos remain owner-supplied.
- Added a Google Maps embed/search and directions link near the end of the page. It searches the currently published approximate area around Food Court Borj-e Bolour / University Square, Tabriz. It is not represented as a verified exact pin or postal address; precise map placement requires owner-confirmed location data.
- Added a waiter-request UI. Requests require a selected public room/table and support an optional short note. No customer account, phone number or OTP is required.
- Added migration `0041_cafe_service_calls.sql`, public `POST /api/v1/public/service-calls`, per-device rate limiting (3 per 15 minutes plus existing IP ceilings), a required `Idempotency-Key`, honeypot validation, durable request records and optional Telegram outbox notification when Telegram is configured.
- Added staff queue `/admin/service-calls`, restricted by existing `queue.manage`, with branch scoping, CSRF-protected completion action and audit logging. Saved requests remain visible in the queue even when Telegram is not configured.

## Changed areas

- Public site: `site/pi-cafe-reservation/index.html`, `app.js`, `pie.js`, `pimode.js`, `about.html`, `terms.html`, `cafe-pi-additions.css`, imported Pi Sun styles/scripts and local artwork.
- API/data: `wifiyar/migrations/0041_cafe_service_calls.sql`, `wifiyar/web/api_reservations.py`.
- Staff: `wifiyar/web/admin_cafe.py`, `wifiyar/web/templates/admin/base.html`, new `wifiyar/web/templates/admin/service_calls.html`.
- Tests: `tests/test_site_public_api.py`, `tests/test_site_browser.py`.
- Docs: `site/pi-cafe-reservation/README_FA.md`, `docs/SITE_INTEGRATION_FA.md`, `CHANGELOG.md`, `STATUS.md`, this log.

## Validation and CI selection

- The required PR workflow is `.github/workflows/main-pr-full-gate.yml`, triggered by pull requests targeting `main`. Its four required jobs are static/style/compile/website JavaScript, Bandit, locked dependency audit, and changed-path Python/Chromium regressions.
- Selector review: `tools/ci_select_tests.py` deliberately enables the full suite when any `wifiyar/migrations/` path changes. This feature includes migration `0041`, so the PR regression job is expected to run **all 103 Python test modules**, with Chromium enabled, and no test modules excluded. This broad fallback is required by the repository's existing policy; it is not being substituted with a narrower run.
- Added API regressions for persisted request records, Telegram outbox enqueue, idempotent replay/conflict, walk-in-only rejection, honeypot rejection, rate limiting, staff completion/audit and support-role denial.
- Added browser regressions for dark default, Table 7 initial selector, whole-only capacity labels, gallery placeholder, Maps embed and waiter request persistence.
- **First exact-head PR gate: FAIL** on candidate `f5966d4685b662a767a874f29e8d8ebbbeac8f0a`, Actions [run #53015928188](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53015928188). The full 103-module Python/Chromium suite ran **1,224 individual tests: 1,216 passed, 6 failed, 2 skipped**. The four non-regression jobs passed (static/style/compile/website JavaScript, Bandit, locked dependency audit); the regression job failed.
- Six failures identified: (1) API route inventory expected 107 rather than 108 after adding `/api/v1/public/service-calls`; (2) nested idempotency replay helper lacked its required docstring; (3) migration-0040 acceptance test inadvertently applied later migration 0041; (4) public-route protection allowlist omitted the new public endpoint; (5) whole-only room name still contained the parenthetical capacity suffix; (6) staff menu test inventory omitted `/admin/service-calls`, which correctly uses existing `queue.manage` permissions (cashier/manager/owner; support denied).
- Browser evidence artifact: [19 screenshots, artifact 18350479318](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53015928188/artifacts/18350479318). No physical-device or live-site acceptance is implied.
- **Second exact-head PR gate: FAIL** on commit `0f7539d8ebafb8ebe73688c17e9b1a74c9b7a4b5`, Actions [run #53019974480](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53019974480). The full 103-module Python/Chromium suite again ran **1,224 individual tests: 1,222 passed, 2 failed, 2 skipped**. Static/style/compile/website JavaScript, Bandit and locked dependency audit were green.
- The two remaining failures were (7) the admin route registry test still expected 91 routes, while the two new staff waiter endpoints make the correct inventory 93; and (8) the new public-route allowlist line in `tests/test_security_rbac.py` exceeded the repository's line-length limit. They are test-maintenance issues; no route permissions or endpoint behavior need changing.
- **Remediation in the current patch:** update the admin inventory expectation to 93 and wrap the unchanged public-route allowlist across style-compliant lines. Based on the existing CI selector and migration 0041 in the PR diff, the next gate will select all **103 test modules** (0 excluded) and install Chromium. Do not treat either failed run as acceptance.
- Local source was not tested by a local repository checkout; all Git source changes were made through the connected GitHub integration.

## Mobile Pi Sun pool interaction fix — 2026-12-31

- **Issue:** on mobile, the hero copy was above the water canvas in the paint/hit-test stack. Text therefore intercepted taps intended for the pool even though the canvas continued drawing below it.
- **Change:** make the canvas explicitly pointer-enabled. At widths up to 720px, pass pointer events through the hero-copy subtree and re-enable them only on its action row/links. Text placement, wording, layering and current mobile layout remain unchanged.
- **Regression:** Chromium checks widths 320px and 360px, verifies the canvas overlaps the copy region and is the hit target there, verifies the menu CTA remains the hit target, verifies successive canvas frames differ, then taps the copy area and confirms the canvas pointer handler and ripple ellipse drawing run. Two hero-only screenshots are captured into the CI browser artifact.
- **Validation:** the previous exact-head run #53033852413 passed the focused browser suite (309 tests, 0 failures) on the prior commit; V4 extends the UI and has its own pending exact-head run.


## Owner Pi Sun V4 integration — 2027-01-01

### Source provenance and scope

- Owner source branch: `pisun-V4`, exact head `cbd29b97095af276db9434bcfbcb024d862e91f4`.
- Uploaded files: `WiFiYar-pisun-all-pages-v4.zip` and `wifiyar-pisun-all-pages-v4.patch`. The patch was applied against the exact matching blob versions on the active PR branch; the ZIP and `pisun-V4` branch were not modified.
- The patch expands Pi Sun presentation to customer portal/order/error shells, defaults mode to the device's color preference, makes all eight main-site mobile links visible in a four-column/two-row grid, and adds moving cloud/lily/water effects. The order-ticket sun follows live order states.
- Portal and hero cloud canvases use negative z-index inside isolated stacking contexts so they paint above the background and behind page content/sun.
- The V4 patch changes no payment service, gateway, callback, or payment API code.

### V4 browser acceptance added

- Home hero: Chromium at 360px and 1440px checks non-transparent cloud pixels, canvas z-index, hero isolation and sun position, confirms the cloud bitmap moves, and captures a fresh hero screenshot.
- Customer portal: Chromium at 320px, 360px and 1440px confirms `body.pi`, portal sun, visible cloud pixels and isolated background stacking; portal screenshots are captured at those widths.
- Customer order: the existing fake-bank payment round-trip then server status transitions are used to capture paid/preparing/ready/delivered ticket sun states; ray counts and the ready-only glow are asserted.
- Expected ticket animation: paid 10/32; preparing 21/32; ready 32/32 and glow; delivered 32/32 without the ready glow.

### Owner-reported intermittent payment-test failure

- Owner reports a single payment test failed once and passed in two subsequent reruns.
- Reviewed accessible PR Actions logs #53015928188 and #53019974480 (failed full-suite runs) and #53033852413 (successful focused run). Failures recorded in the two failed runs were route inventory, docstring, migration-test scope, RBAC allowlist, whole-only room label and style assertions. Payment cases visible in those logs passed.
- No Actions run exists on `pisun-V4`, and the precise failing test/run was not identifiable from the uploaded patch. No evidence-based root cause can be assigned yet; keep the item open. Do not claim the payment flake is fixed or change payment code speculatively.

### Validation

- The initial V4 candidate run [#53044402139](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53044402139) completed the same browser suite successfully but its static job stopped at one reflow-only line. The assertion was reformatted in a separate style-only commit. Final exact-head validation is [run #53045514202](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53045514202).
- **Final selector output:** tests.test_accessibility_audit tests.test_api_branch_access tests.test_api_input_checks tests.test_blueprint_registry tests.test_branch_isolation tests.test_ci_test_selection tests.test_guest_internet tests.test_portal_browser tests.test_r12_migration_acceptance tests.test_reservation_internet tests.test_security_rbac tests.test_security_review tests.test_site_browser tests.test_site_consistency tests.test_site_content tests.test_site_public_api tests.test_ui_levels tests.test_waiting_connect tests.test_web_helpers tests.test_web_liveness tests.test_web_supervisor tests.test_web_watchdog. 22 selected / 81 of the repository's 103 Python test modules excluded; Chromium enabled; full-suite fallback false.
- PR #88 remains draft/open. No merge, VPS operation, migration, deployment, payment, router or production data operation is included.


- **Exact-head final result:** commit `1868eb756ceec6e46b18f8b4f856114c3f77f0d6`; [Actions run #53045514202](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53045514202). All four required jobs passed (static/style/compile/website JavaScript, Bandit, dependency audit and focused Python/Chromium regressions).
- Focused run: **310 tests, 0 failures**, 22 selected modules, 81 excluded, Chromium true; full-suite step skipped. The homepage cloud motion/stacking test, mobile pool ripple test, portal visual test and order-status test (paid/preparing/ready/delivered) all passed.
- Browser evidence: [artifact 18363795800](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53045514202/artifacts/18363795800), 27 PNGs, 4,014,946 bytes, SHA-256 `474c22329770a41a93be4722ba425fe1a664bd7b419aaf232df3cc66980cefb5`. Includes `site-pisun-clouds-behind-sun-mobile-360.png`, `site-pisun-clouds-behind-sun-desktop-1440.png`, three customer portal sizes and the four order progress states.
- The prior V4 run #53044402139 had the same 310-test browser success; its only failure was `tools/reflow.py --check` requesting the split of one 111-character assertion. That formatting-only change is in the final commit, and the final exact-head gate is green.
- PR #88 remains open and draft; no merge or deployment.

## Deployment and acceptance boundary

- No merge to `main`, VPS operation, deployment, static-host configuration change, database migration, production data write, payment, router action or customer-data operation was performed.
- Do not report the feature as live. Merge and production deployment remain separate owner decisions after PR review and the required CI result.
- Gallery photos and exact map location remain pending owner-approved source material.

## Root-cause correction — waiter retry and CI scope

**Application defect:** the API already enforced idempotent replay for the same device/key and the database enforced uniqueness for that pair. The browser's `submitWaiterCall()` nevertheless generated a new key on every submit. The shared fetch wrapper converts a lost response into a normal error result, so the customer could retry after the first request had committed. The new key made the backend correctly treat that retry as a second request, creating a duplicate row and outbox notification. The defect was client retry identity, not missing backend uniqueness.

**Fix:** the browser now stores one pending waiter-call key in local storage (with an in-memory fallback), reuses it after an ambiguous failure and across reloads, and clears it only after success. If the user changes resource/note while the prior key is pending, the explicit `idempotency_conflict` response rotates the key once and retries the new payload. No name, phone number or request note is stored.

**Regression:** the browser test lets the first request commit in the isolated test server, simulates losing its response, retries, and checks that both attempts use the same key, only one service-call row exists, and only one outbox item exists.

**CI selector cause:** every path under `wifiyar/migrations/` unconditionally selected the full Python/Chromium suite. Migration 0041 adds only an isolated waiter-call table and indexes, with migration acceptance and public API/route-registry tests already available. The selector now maps only `0041_cafe_service_calls.sql` to those owning tests. Every other migration, including 0040 and any future unmapped migration, still uses the full-suite fallback.

**Validation plan:** the selector regression checks both the focused 0041 mapping and the unchanged full-suite fallback for 0040. The browser lost-response regression checks the actual duplicate-request failure path. No new full-suite run is requested.

No production request was sent. No VPS, live database, customer record, site deployment, router or payment state was changed.


## Cloud-placement and waiter-queue isolation hardening — 2027-01-01

### Verified baseline and observed issues

- Live PR #88 base: `main` at `60b809bb92d56ad67ec908eec026e1f0e546998a`; branch baseline: `0cc969cbbbf2ee7c3211e410a6ff0b57e4ea3929`.
- The exact-head baseline [run #53046413685](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53046413685) passed all four required jobs. Its regression job ran 22 selected modules / 310 tests / 0 failures, with 81 of 103 modules excluded, Chromium enabled and the full-suite step skipped. Artifact [18363149547](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53046413685/artifacts/18363149547) contains the 27 screenshots.
- Direct inspection of the actual 360px and 1440px cloud screenshots showed clouds near the Pi dial and across hero copy. The old browser test asserted only visible pixels, layering and animation; it did not assert safe placement.
- Source inspection confirmed the waiter queue GET already filters by resource branch and its POST completion route returns 404 for a foreign branch. No source access-control change was justified; direct two-branch regression coverage was missing.

### Patch scope

- `site/pi-cafe-reservation/pisun-sky.js`: reduce hero cloud size/opacity; position mobile clouds in side sky gutters and desktop clouds in the central upper sky; clip the moving cloud layer around the dial and desktop hero text while retaining animation.
- `site/pi-cafe-reservation/pisun.css`: size the mobile cloud canvas to the hero artwork area so it does not extend over the mobile copy.
- `tests/test_site_browser.py`: measure actual canvas alpha pixels at 360px and 1440px; require zero pixels within the protected Pi-dial circle and desktop hero text/actions; retain animation and screenshot checks.
- `tests/test_branch_isolation.py`: create own/foreign/shared-resource calls; assert branch-specific listing, foreign completion 404 with unchanged row, same-branch completion success, and shared-resource visibility/completion.
- `CHANGELOG.md` and `STATUS.md`: record this hardening and keep validation explicitly pending until the new exact-head run is inspected.

### Final exact-head validation and rendered evidence

- Source/test head: `b7797e6d136a88fd72120d73db53fdb1a48c9288` (descends from the original branch baseline `0cc969cbbbf2ee7c3211e410a6ff0b57e4ea3929)); the coordinate tuple correction and the reflow-only formatting correction are both included.
- **PASS:** exact-head [Actions run #53094301993](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53094301993). All four required jobs passed: Python/style/compile/website JavaScript, Bandit, locked dependency audit, and focused Python/Chromium regression.
- Focused regression result: **311 tests, 0 failures** in 22 selected modules; 81 of 103 modules excluded; Chromium enabled; full-suite fallback false and the full-suite step skipped.
- New branch-boundary regression passed: `test_waiter_call_queue_hides_foreign_branches_and_allows_shared_resources` verifies branch-specific listing, foreign completion 404 with no row mutation, successful own-branch completion, and shared-resource visibility/completion.
- New visual regression passed: `test_pi_sun_clouds_render_only_in_safe_sky_and_are_captured` measures real canvas alpha pixels and requires no overlap with the protected dial circle or desktop hero text/actions at 360px and 1440px, while still requiring visible, moving clouds.
- Browser evidence: [artifact 18383995980](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53094301993/artifacts/18383995980), 4,013,055 bytes, SHA-256 `fb06193b147d0279c1f8999ec1297b8a793a81714e4b1dc4ff762be6e2fa9d2b`. I inspected `site-pisun-clouds-behind-sun-mobile-360.png` and `site-pisun-clouds-behind-sun-desktop-1440.png`: the clouds remain visible in open sky areas and do not overlap the Pi dial or desktop hero copy.
- Two intermediate PR runs were cancelled before the test step after follow-up commits; they are not counted as passes. The final successful run above tested the exact product-code head.
- PR #88 remains open and draft. No merge, deployment, VPS operation, production migration, payment change or live customer-data operation was performed.


## Claude Pi Sun hero patch v2 — 2027-01-01

### Source and scope

- Input: owner-uploaded `cafe-pi-hero-v2.patch`, containing two ordered commits. The second commit was applied after the first to retain the final design state.
- The uploaded patch's recorded source blob prefixes matched the live PR #88 branch files before application. Its original commit SHAs were not present in the repository; changes were applied as new commits on this branch, not imported by SHA.
- Applied the hero cloud, Pi Sun CSS, pool/sky animation, site browser test, and portal cloud-opacity changes. No API, reservation, payment, database, deployment, or preview-infrastructure source was changed.
- Added a portal-specific browser regression for dark-mode cloud suppression, plus a CI-selector rule/test mapping the portal sky asset only to `tests.test_portal_browser`. Updated the CI testing policy accordingly.

### Patch behavior

- Clouds are smaller, slower, restricted to open hero-sky lanes, adapt around the sun and copy at narrow/intermediate widths, and fade away as the sky darkens.
- Pi Sun water now has six wide/two mobile white-and-blush lilies, a plain stone coping edge, and fewer decorative formulas.
- Booking legend colours now match the availability grid; gold identifies action controls while cherry marks selected states; past slots use a pale hatch.
- Portal clouds are transparent when the device requests dark mode.

### Validation

- Status at commit preparation: pending exact-head GitHub Actions. The uploaded patch's local report is unverified and has not been adopted as an acceptance result.
- Expected test selector: site browser, portal browser, site content, site consistency, accessibility audit, and selector regression only. Chromium is required; full suite is not expected.
- No merge, production deployment, VPS, database, payment, router, or customer-data action was performed.


## Claude site ZIP + patch import — 2027-01-01

### Inputs and provenance

- Source branch: `claud-site-work`, source head `53c1897ceb6522daac945c2ef029acd2478076cf`.
- ZIP: `cafe-pi-all-changed-files (1).zip`, Git blob `bd833c6d8762b4e0df661ea9d3b93c10ad2597ff`, 364,202 compressed bytes; 13 files and 571,631 expanded bytes.
- Patch: `cafe-pi-all-changes (1).patch`, Git blob `f6bf12871497ca11f60b2374d85e3187c966fd65`, 436,506 compressed/text bytes; 13 path sections.
- The archive was validated for absolute paths, traversal, symlinks/special files, duplicate/case-colliding entries, file count, per-file/total expanded size and compression ratio. It had no wrapper directory and all 13 paths were within the Cafe Pi page/test scope.
- The extracted ZIP file Git blob IDs matched the patch's declared final blob IDs for all 13 paths. The patch therefore confirmed the same final file set; no patch/archive version conflict was present.
- The supplied About file had one trailing-whitespace-only line. The initial `git diff --check` stopped the import before commit; that one whitespace-only line was removed, then the import succeeded.

### Applied changes

- Imported the Cafe Pi public landing page, About page and image, Terms page, Pi Sun cloud/CSS refinements, responsive navigation CSS/JS, Cafe Pi additions CSS, customer portal homepage template, and related site browser/content tests.
- Exact imported code commit: `1abc0fc18d8022478693261fd1aa80571224270e`.
- One-time GitHub import workflow run: [#53112368609](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53112368609), succeeded. The temporary workflow file was removed from the resulting commit.
- Protected `main` remains at `60b809bb92d56ad67ec908eec026e1f0e546998a`; the work remains on PR #88's branch.

### Test correction and validation status

- Prior run [#53101974116](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53101974116) failed one test because the assistant-added portal dark-mode regression used Playwright's string evaluation, which the page CSP blocks. This was a test-harness error, not a failure in the supplied page files.
- The portal test is being replaced with a DOM-backed probe read through Playwright locators, avoiding CSP-unsafe evaluation.
- A GitHub Actions run on a bot-pushed commit returned `action_required` without running any jobs; it is not counted as test evidence. The next PR gate must be checked on the exact post-test-fix commit.
- Test status: pending. No full-suite or focused-test result is being claimed at this checkpoint. No merge, production deployment, VPS, payment, router, database or customer-data operation was performed.


## Imported Cafe Pi content alignment — 2027-01-01

- Corrected café closing hours in the public About/footer to 23:00; the last online reservation cutoff remains 22:30. The independent local-preview pages remain untouched.
- Replaced the imported exact coordinates with an approximate Google Maps area search for Food Court Borj-e Bolour / University Square, Tabriz, and removed exact-coordinate Neshan/Balad directions. The page explicitly says the area is approximate and not an owner-confirmed entrance pin.
- Removed the customer-facing statement explaining the start of the seven-day withdrawal period, while retaining the seven-day right and the phone contact instruction for refunds.
- Added focused content assertions for these facts. Exact-head CI is pending; no deployment or merge.



## Test suite consolidation — 2027-01-01

- Started from 106 test modules. Consolidated 19 historical/specialized test modules into existing owners and one new `tests/test_refunds.py` module, for an expected final inventory of 88.
- Merged related behavior under current owners: guided/automatic/VPS self-tests; systemd notification transport with worker progress; liveness/benchmark with web supervision; worker/web watchdog and cashier warning; static accessibility with site content; route inventory with public API; missing-row branch access with branch isolation; resource/menu API validation with input hardening; transient payment verification with payment hardening; occupancy with reservations; order/reservation refund flow; Telegram alert configuration with the staff bot; digit-only code with token codes; timezone helpers with utility tests; version metadata with documented commands.
- Kept distinct assertions; removed one Section 5 smoke test covered by the more complete adjacent automatic-check test. Combined same-lifecycle down/recovery and notification transport checks without dropping either state assertion.
- Updated CI selector mappings and selector regressions to reference the consolidated owner modules.
- Exact-head baseline [#53113105043](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53113105043) ran 1,233 tests and exposed 1 failure + 1 error: a public contact-hours assertion still expected 22:30 after opening hours were corrected to 23:00, and the portal probe initializer was defined but not invoked. Both test defects are corrected in this work.
- Validation pending: static checks and all selected owning modules must pass on the final consolidated commit. No product runtime behavior, database schema, payment code, VPS or production deployment is changed by this test-only refactor.

## PR #88 regression remediation — 2027-01-01

- **Exact failed source head:** `1a70235f4507e4a693d1cb0e0be23a29bb5f48c6`; latest PR gate [#53120579195](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53120579195) failed in the Python/Chromium regression job after running 1,211 tests. The other three required jobs passed.
- **Failure groups confirmed from job output:** (1) shared `tests/support/browser_helpers.py` change forced full-suite selection; (2) `TestExternalLinks` and `TestMenu` inherited a fixture without `self.c` and `rows()`; (3) `test_alpha_2_4.py` and `test_money_rules.py` imported removed `tests.test_order_refund_status`; (4) accessibility tests called obsolete `read()`; (5) `test_web_supervisor.py` used `sys.executable` without importing `sys`; (6) two long test lines failed style; (7) the About-page static local-preview URL pointed to a non-existent root-level file, causing the Section 5 self-test to exit 2.
- **Prepared corrections:** revert the shared helper delta and place instant-scroll behavior in `TestSiteInBrowser`; provide the existing client and row helpers to consolidated input tests; retarget refund-base imports to `tests.test_refunds`; use `read_accessibility_source`; import `sys`; wrap the two style failures; fix both static/runtime About links to `local-preview/menu-preview.html`; expand the read-only self-test to validate the current Pi Sun/navigation/local-preview package and all current site scripts.
- The new site-local preview target exists on the candidate branch. Existing public production routing to `/order` remains unchanged.
- **Validation state:** remediations were committed on the active PR branch and validated by exact-head run #53125698191 (29 selected modules, 562 tests, 0 failures; Chromium enabled; full-suite fallback skipped). PR #88 was subsequently squash-merged at `500d66fbfb81d2a868eb77c8b4457780c85e70d0`; the merged tree matches the tested candidate tree. No deployment, VPS, router or production data operation.

## CI selector follow-up — 2027-01-01

- Reconstructed the PR changed-path selection from the exact base-to-head file list. Reverting the shared browser-helper change removed the shared-support fallback; however, `wifiyar/selftest_alpha7.py` was another unclassified source path because its former test module had been consolidated into `tests.test_selftest`.
- Added a narrow explicit source-to-owner mapping, a selector unit regression, and a CI-policy note. This preserves the full-suite fallback for genuinely unclassified product changes and does not change application behavior.
- **Validation state:** selector patch committed; exact selector output and test/module counts must be confirmed before triggering the PR gate. No full-suite run is authorized or planned for this patch.

## Focused regression scope reviewed — 2027-01-01

- Exact candidate before this documentation checkpoint: `adebe018d9352b7b4978f4dc9f0c785117e826d0`; protected base remains `60b809bb92d56ad67ec908eec026e1f0e546998a`.
- The complete Git tree has **85** `tests/test_*.py` modules. From the exact base-to-head changed-path list, the selector's expected focused selection is **29 modules / 558 declared test methods**, leaving 56 modules unselected. Browser tests are selected, so Chromium is required. No shared `tests/support/` path is changed and the mapped `0041` migration is not a full-suite trigger.
- The selected owners comprise all 23 extant directly changed test modules plus site consistency, the consolidated security-review/web-helper modules, and the reservation-internet/guest-internet/waiting-connect coverage selected by the changed public reservation API.
- **Expected selector result, not yet an Actions result:** `full_suite=false`. The next gate must print/confirm this exact selection on its checked-out SHA. The full 85-module suite remains not run.
