# Changelog

## Unreleased

### Independent post-audit remediation candidate — 2027-01-02

- Reworked the useful portions of agent PR #96 on a separate branch from current `main`; the agent branch and PR are not modified or merged.
- Preserve atomic TOTP-step claims and fail-closed secret handling; normalize validated Fernet keys before storing; keep duplicate registration checks inside the write transaction while avoiding unnecessary scrypt for obvious duplicates.
- Bound browser payment verification calls per payment, classify duplicate gateway transaction IDs with a typed error, and send only confirmed conflicts to the manager review queue with a compare-and-set state transition.
- Retain the documented guest-purchase contract: purchases with a recorded phone remain reclaimable by MAC plus the same phone; purchases without a phone require the buying browser's claim key. New DB rows store a one-way lookup fingerprint plus a Fernet-encrypted recovery copy, while legacy raw-key and keyless rows remain compatible. Idempotent retries reissue the original cookie, not a new capability; no-phone lost-cookie recovery remains unavailable.
- Preserve signed-in portal context by key presence, redact phone values from audit details and customer display names, include shared NULL-branch entries in branch journal/trial-balance reports, and commit expired-token status separately from its error response.
- Keep Telegram sale, token creation and encrypted code-recovery stash in one database transaction. Delivery retries reuse the committed sale; Telegram at-least-once duplicate-message and encrypted-stash retention limitations are documented.
- Harden release archives against secret/certificate names, sensitive `.env.*` directory components and their contents, and symlink entries. Disable forwarded-host trust in the app and set the forwarded host explicitly in supplied Nginx templates. Remove unused account-wide lockout constants/writes without deleting legacy database columns.
- Regression tests added/updated for the corrected failure windows. The final code/test candidate `75b33ba5601018a511a393f11522b817a8365c4b` passed exact-head workflow run [#53206578621](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53206578621): 96/100 focused tests passed and all five required jobs succeeded. Windows PowerShell runtime, real gateway, live Telegram, RouterOS and deployed Nginx remain external acceptance items.

### Fast PR finalization and merge discipline — 2027-01-01

- Standardize a single-pass PR closeout: complete the substantive diff/review/documentation pass before final validation; freeze the head/base while checks run; defer non-blocking polish; and merge in the same session once exact-head checks, required reviews and mergeability are confirmed and the owner has authorized it.
- Genuine correctness, security, required-documentation or release blockers must be fixed even if that invalidates prior checks; run one refreshed exact-head gate rather than relying on stale success. After merge, compare the merged and tested trees and skip redundant tests when they match.
- This is process documentation only. It does not change application behavior, deployment configuration, branch protections or production state.

### Main PR documentation-only fast path — 2027-01-01

- Added a count-verified, fail-closed classifier for the main PR workflow. Verified docs-only changes run a lightweight whitespace check and skip the expensive static/dependency/security/regression job bodies while preserving the four existing required check names; mixed, unknown, malformed, stale, or incomplete scopes use the normal gate.
- Added bounded tooling-group regression coverage and documented the skip/failure semantics. Exact-head run [#53183127657](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53183127657) passed all five jobs; 92 focused tooling cases passed with zero failures. The fast-path skip branch has classifier unit coverage but awaits a live docs-only PR measurement. This is a CI/workflow process change only; it does not create an application release or deploy to the VPS or production.

### Keep Android CI out of unrelated pull requests — 2027-01-01

- Restrict automatic Android Alpha push and pull-request triggers to changes under `android/**`. Editing the workflow file or unrelated backend/docs files no longer starts Android lint, APK assembly or artifact upload; intentional manual dispatch remains available.
- Record the PR #91 trigger mistake: workflow run [#53148312101](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53148312101) ran Android lint, assembled a debug APK and uploaded Actions artifact `18404364224` (2.55 MB). It was not an app-store release or deployment.
- PR #92 exact-head run [#53179711685](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53179711685) passed all four required checks against the post-PR-93 base. The changed-path selector chose 0 product tests; full-suite discovery, Chromium and the Android build workflow were skipped. PR #92 was squash-merged at `51ee6f480a6aa346b5998c19ace8b222825ddc0d`; the merged tree matched the tested candidate.

### Domain-owned test groups and focused CI selection — 2027-01-01

- Added 28 non-overlapping domain suite entrypoints in tests/groups/. Split the oversized authorization, payment, reservation and RouterOS bundles into smaller feature subgroups after CI counted 135, 169, 134 and 156 cases; then separated customer API, commerce, reservation lifecycle/journeys, portal routes and Cafe Pi public-site coverage to keep common changed-path selections below 100. Preserved concrete module paths for fixtures and historical workflows.
- Replaced flat changed-path module lists with domain-group mappings; CI reports the selected groups and expanded concrete modules, and only browser-group changes install Chromium.
- Added registry safeguards for one-owner-per-test-module, valid group imports and the absolute 100-case group ceiling. Group selection is still preflighted by the bounded runner before execution.
- Updated contributor instructions, test policy, README and manual bounded regression examples. No application runtime behavior changes are included.
- Exact code candidate `7697277bf98c552eb94b6293b2efe52d9884992c` passed the initial four-check gate in [run #53177879982](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53177879982): 78 selected tooling tests, zero failures, all 28 groups import/ownership/size checks green, and representative changed-path mappings all below 100 cases. The final documentation-corrected PR head `3f0e72a996f44752de83f949d8231de1679fdda7` also passed all four checks in [run #53179154779](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53179154779), with 78 tests and zero failures. PR #93 was squash-merged to protected `main` at `e7cb8aa614e50547f69f644533ca4fe1afae0025`; its merged tree exactly matched the tested candidate tree.

### Absolute bounded testing and owner-audit regression corrections — 2027-01-01

- Enforce a hard ceiling of 100 individual test cases for every test execution. Add a shared exact-count preflight runner, cap the legacy per-file runner, remove full discovery from automatic/manual main workflows, route legacy Python workflows through the capped runner, and disable unbounded Android Gradle unit-test execution.
- Correct the reservation RouterOS connection regression to expect the successful API-mode HTTP 200 page. Isolate phone-rate-limit fixture requests from the separate pending-request ceiling without changing either production anti-abuse limit.


### Owner audit security and integrity remediation — 2027-01-01

- Harden the Telegram staff bot so password-change gates, mandatory-role TOTP and staff-enabled TOTP apply to private commands, buttons and group reservation approvals; TOTP sessions are short-lived and replay-protected.
- Restrict cashier sale correction to the cashier's own sale from the current open shift; default Windows autostart to loopback and require explicit `-Lan` opt-in for trusted test-LAN binding.
- Remove the obsolete Alpha5 archive-integration workflow that could attempt direct pushes to the selected branch.
- Move reservation RouterOS work outside the SQLite write transaction with an expiring connection lease and post-action eligibility check; invalidate cached router adapters when connection settings change.
- Add indexed normalized-phone lookups and reservation anti-abuse counts; prevent API-key tab actions from being attributed to an owner and require a human for drawer/bank collections.
- Validate discount plan references, degrade safely on malformed persisted health details, render unknown ledger codes, return exact receivables totals from one aggregate query, and publish backup manifests atomically with restrictive permissions.
- Add owning-test mappings for affected services/APIs and document additive migration mappings 0042–0044. Existing passwordless external-account claim is intentionally deferred pending verified phone possession.
- **Merged:** PR #91 at `3ae46febc9296653eea3f0c1276966bc4165cb2c`. Exact-head [run #53148312170](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53148312170) passed all four required checks; the explicit regression selection preflighted and executed 71 cases / 100 maximum with 0 failures. No production migration or deployment is implied.


### PR #91 initial CI triage and repair — historical diagnostics (2027-01-01)

- Initial exact-head run [#53138548830](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53138548830) failed: dependency audit and Bandit passed; formatting/static checks and Python/Chromium regression failed. Full discovery ran 1,239 tests (4 failures, 13 errors, 2 skipped). Browser evidence: artifact 18401757706.
- Root causes: backup verification omitted the migration-0042 SQLite phone-normalization function on its independent read-only connection; the reservation Internet regression module was truncated; cashier, phone-rate-limit and RouterOS adapter-pool fixtures no longer represented the conditions under test; ledger and Telegram formatting needed deterministic reflow.
- Repairs committed through code checkpoint `37617b73a50e848b5097955ca26c4eaa2929d291`: centralize UDF registration in `wifiyar/db.py` and reuse it in backup verification; add an expression-index backup regression; restore reservation Internet coverage and retain the RouterOS transaction-boundary test; correct fixture setup without weakening assertions; apply the formatter's changes.
- Second gate attempt [#53142665108](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53142665108) passed dependency audit and Bandit but found one remaining Telegram reflow difference (`805 -> 813` lines); the regression job was cancelled on branch advancement. The final audit-log reflow was committed as `b01e61436fb0c3aed4bbbc82afee27e119c82cca`. The final documentation-synced gate remains pending.
- The failed and cancelled runs are retained as diagnostic history. Final validation passed on PR #91 head `88aa2be8cd440352cc32f8bf48646783712e19ad` / base `bce32205d43ae016a8aa12fd7fcd83e6dba6e644` in [run #53148312170](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53148312170): 71 tests, 0 failures, all four required checks passed. PR #91 merged to `main` at `3ae46febc9296653eea3f0c1276966bc4165cb2c`; no deployment or production migration followed.

### Main merge-validation discipline — 2027-01-01

- Require the four current PR checks to validate the latest PR head/base pair and use the final candidate's selector over the complete diff; earlier test scopes are not additive evidence.
- Avoid a duplicate full Python/Chromium run after an ordinary merge when the merged `main` tree matches the tested candidate tree. Recheck a different tree and reserve full-suite runs for selector/risk fallback, milestones, release candidates or explicit owner requests.

### Cafe Pi Pi Sun integration merged to main — 2027-01-01

- PR #88 squash-merged at `500d66fbfb81d2a868eb77c8b4457780c85e70d0`. Exact-head run #53125698191 passed all four required checks; focused coverage ran 29 modules / **562 tests, 0 failures**, Chromium enabled, with the full-suite fallback skipped.
- The merged tree exactly matched tested merge candidate `305174994447bf0cac100c8ac635a3823cb7e8bf`. Browser evidence artifact 18395499974 contains 27 PNGs. No deployment or live-system acceptance is implied.

### PR #88 CI and public-site self-test corrections — 2027-01-01

- Fix the About-page local menu-preview destination and keep the deployed `/order` routing unchanged.
- Extend the read-only self-test's packaged-file and JavaScript syntax inventories to cover the Pi Sun, navigation and local-preview files currently shipped.
- Repair consolidated regression-test fixtures/imports, accessibility helper references, missing test imports and style violations. Keep instant scrolling scoped to the public-site browser test rather than changing shared test infrastructure.
- Map the consolidated `wifiyar/selftest_alpha7.py` source file to `tests.test_selftest` so this rename/consolidation receives its owning regression module rather than an unnecessary full-suite fallback.

### Test suite consolidation — 2027-01-01

- Reduced the discoverable test-module inventory from 106 to 85 by grouping historical test files under current subsystem owners; assertions were preserved except for one duplicate Section 5 smoke test superseded by fuller coverage.
- Consolidated self-test/VPS variants, worker/systemd, web supervisor/liveness/benchmark, watchdog/dashboard, site content/accessibility, public API/route registry, branch isolation, input hardening, payment verification, reservation occupancy, refunds, Telegram configuration, token digits, timezone and version metadata.
- Updated the changed-path CI selector and regression tests to select the new owning modules.
- Fixed the portal dark-mode test initializer and public contact-hours expectation identified by exact-head run #53113105043. The consolidated suite's owning regressions were included in PR #88's final focused gate (562 tests, 0 failures); the full suite was not run.

## Unreleased

### Cafe Pi source-content alignment — 2027-01-01

- Corrected the imported public About/footer hours to 10:00–23:00 while retaining the 22:30 final reservation cutoff.
- Changed the map from an unconfirmed point coordinate to an approximate Food Court Borj-e Bolour / University Square area search; removed exact-coordinate directions.
- Removed the seven-day cancellation start-date explanation from the customer-facing Terms page, retaining the seven-day right and refund contact instruction.
- Added/updated site-content tests for these boundaries. The separate local-preview files remain unchanged. Exact-head validation is pending.

## Unreleased

### Cafe Pi site refresh from Claude branch — 2027-01-01

- Imported the supplied landing page, About, Terms, Pi Sun, navigation, portal template, and related browser/content-test files from `claud-site-work`.
- Added the responsive mobile navigation overflow control, Cafe Pi additions styling and About image, refreshed customer portal page, and applied the supplied patch's matching final page files.
- The source ZIP and patch were cross-checked by Git blob hashes across all 13 files. One trailing-whitespace-only line was removed from About HTML after the repository whitespace check flagged it.
- Added a CSP-safe portal dark-mode cloud regression using a DOM-backed probe; exact-head validation is pending. No API/payment/database behavior, merge, or deployment is included.

## Unreleased

### Cafe Pi hero refinement v2 — 2027-01-01

- Applied the owner-supplied Claude patch's final two-commit state: smaller clouds constrained to open sky lanes, responsive mid-width placement, cloud fade at dusk/night, quieter hero treatment, simplified night formulas, six wide/two mobile white-and-blush water lilies, and a plain stone pool edge.
- Aligned booking-grid availability colours with the legend, clarified the colour roles (gold actions; cherry for selected states), and added pale hatching for past slots.
- Added browser regressions for night-time hero clouds, slot/legend colour agreement, and portal clouds hidden under dark-mode preference. The portal static asset is mapped to portal-browser coverage only.
- **Validation pending** on the exact source-and-test commit. The uploaded patch's local test summary is unverified input, not accepted CI evidence. No payment/API behavior, merge or deployment is included.

## Unreleased

### Cafe Pi Pi Sun cloud placement and waiter-queue isolation — 2027-01-01

- Refined the animated homepage clouds: reduced their visual weight, kept them in clear sky areas, and masked the Pi dial plus desktop hero copy. Actual Chromium canvas-pixel assertions require zero overlap with those protected areas at 360px and 1440px; both rendered screenshots were inspected and show the clouds still visible and animated without covering the dial or headline.
- Added a two-branch waiter-queue regression: each manager sees and completes their own branch's calls, cannot view or complete another branch's calls, and both can see shared-resource calls. A foreign completion returns 404 without changing the request.
- Exact product-code head `b7797e6d136a88fd72120d73db53fdb1a48c9288` passed all four required PR checks in [run #53094301993](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53094301993): 22 selected modules, 311 tests, 0 failures, 81 of 103 modules excluded, Chromium enabled, and the full suite skipped by design. Browser evidence: [artifact 18383995980](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53094301993/artifacts/18383995980).
- No payment service/API change, merge, or deployment is included.

## هماهنگی صفحه‌های مشتری با طرح خورشید π — 2027-01-01

- صفحه‌های پورتال، سفارش، حساب، خطا، «درباره ما» و «قوانین» با طرح صفحهٔ اصلی هماهنگ شدند؛ پنل مدیریت تغییر نکرده است.
- حالت روشن/تاریک پیش‌فرض تابع تنظیم گوشی است.
- تأیید نهایی PR روی commit `1868eb756ceec6e46b18f8b4f856114c3f77f0d6` و [run #53045514202](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53045514202): چهار بررسی اصلی موفق، ۲۲ ماژول و ۳۱۰ تست بدون شکست؛ مجموعهٔ کامل اجرا نشد. ۲۷ تصویر مرورگر در [artifact 18363795800](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53045514202/artifacts/18363795800) ثبت شد.
- تست مرورگر وجود و حرکت ابرها پشت خورشید را در نمای موبایل و دسکتاپ بررسی می‌کند و تصویر تازه می‌گیرد؛ وضعیت سفارش نیز در چهار مرحلهٔ پرداخت، آماده‌سازی، آماده و تحویل‌شده با تعداد پرتوهای مشخص خورشید ثبت می‌شود.
- این تغییرات منطق پرداخت یا API پرداخت را عوض نمی‌کنند؛ گزارش یک خطای گذرای پرداخت هنوز به نام تست و لاگ دقیق نیاز دارد.
- لمس آب روی موبایل از زیر متن هم موج می‌سازد؛ کنتراست متن معرفی و دکمهٔ بستن اصلاح شد.
- ابرهای متحرک، نیلوفرهای آبی، رنگ آسمان بر اساس ساعت، فرمول‌های π در حالت تاریک و خورشیدِ وضعیت سفارش.
- صفحهٔ ورود وای‌فای جمع‌وجورتر شد، سربرگ سفارش فشرده شد و در موبایل همهٔ لینک‌های منوی سایت دیده می‌شوند.

## [Unreleased]

### Cafe Pi Pi Sun website and waiter calls — 2026-12-31

- Integrated the owner-supplied Pi Sun visual layer and artwork into the current Cafe Pi website while retaining the current reservation/API implementation and the existing mobile navigation fixes. The default display mode follows the device preference; visitors can still choose light or dark explicitly.
- Set Table 7 as the initial room in the reservation-view selector. Whole-only resources no longer display seat/person counts in price cards or availability rows.
- Added coworking-focused introduction copy, an empty gallery section ready for owner-approved real photos, and a Google Maps address-search panel near the page footer. The current map query uses the approximate published area and is not an owner-confirmed exact pin.
- Added a public, rate-limited, idempotent waiter-call endpoint with durable request records, optional Telegram outbox notification when Telegram is configured, and a staff queue protected by `queue.manage`.
- Fix waiter-call retries after a lost response by retaining the pending idempotency key until success. A changed payload rotates the key only after the backend explicitly reports an idempotency conflict, preventing duplicate staff calls and notifications.
- Map only the isolated `0041_cafe_service_calls.sql` migration to focused acceptance tests; unrecognized migrations still require the full suite.
- Applied the Pi Sun night-mode layer to the About and Terms pages. No production deployment or merge to `main` is part of this branch.
- Fixed mobile Pi Sun pool hit-testing: the text keeps its layout but no longer blocks pool taps; the hero booking/menu links retain pointer access. Added Chromium coverage for moving water frames and tap-generated ripples at 320px and 360px.



### Cafe Pi website CI selection — 2026-12-31

- Scope static public-site asset changes to site browser, content, consistency and accessibility regressions; reservation public-API tests remain selected for API implementation changes, not static-only changes.
- Extend public website JavaScript syntax checks to include one-level design-slot scripts.
- Add selector regressions proving the narrow public-site selection and preserving public-API coverage for API changes. This is a CI-only change; it does not import or alter any of the three Cafe Pi design implementations.


### VPS-derived deployment configuration fixes — 2026-12-31

- Expand the configured Let's Encrypt webroot into generated Nginx ACME challenge locations instead of emitting the literal `$ACME_ROOT` variable. Add a regression covering both certificate and no-certificate virtual-host generation.
- Set the Cafe Pi customer site's public API endpoint to `https://portal.cafe-pi.ir/api/v1` and add a regression preventing the deployment placeholder from returning.
- These are source fixes only; no VPS deployment, service reload, or data operation is included.

### Final ordered source-PR integration — 2026-12-29

- PR #58 live CORS evidence merged to protected main at `18fe95766210bc7523c59bf4a1b31f652c870818`; all four required jobs passed on exact source head `b5ccde4abaf3c4caf454b789d6f843567b148037`.
- PR #59 six owner-finding remediations merged at `9b610a212c98e7f0f3f619c7a0a2745301f407d9`; refreshed exact head passed all four checks and 25 focused modules / 324 tests / 0 failures.
- PR #61 mobile first-screen improvements merged at `91d41b50d19d52874acf60d7836924946112928c`; refreshed exact head passed all four required checks and uploaded browser evidence artifact `18173963270`.
- PR #62 cancellation enforcement/Terms alignment merged at `fc8a8020391db958a64f091045f6cb32732bc42b`; refreshed exact head passed all four required checks; full Python/Chromium suite: 1,208 tests, 2 skipped, 0 failures; artifact `18177930083`.
- The ordered source integration preserves Table 7 whole-table/chair-mode behavior and the mobile first-screen regression while adding the owner-approved cancellation window. PR #60 was subsequently squash-merged at `f299e49275ddbdbdda658b06405947dc0498d005` after all four exact-head required checks passed.

### Same-host staging listener fix — merged to main 2026-12-30

- Merged PR [#64](https://github.com/alwaysseezar-dot/WiFiYar/pull/64) to protected `main` at `3dd7a49e8861e5557cc59427af9a3277b19689ff`.
- Optional `WIFIYAR_WEB_BIND` selects a validated loopback listener; Gunicorn and the supervisor probe derive from the same value, and the watchdog uses that shared probe URL. The unset/empty production default remains `127.0.0.1:8000`. Production Nginx routing and existing service units are unchanged.
- Added focused regressions for default/empty/custom/IPv6/invalid binds, supervisor listener/probe alignment, and watchdog alignment. **PASS** on final PR head `be72c757732e49e628d9ffafcc45b0b134a2b3bc` in [run 52612335221](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52612335221): all four required jobs passed; 12 selected modules / 69 tests / 0 failures.
- Added `docs/STAGING_SAME_HOST_FA.md` and the execution log with the isolated same-host service/environment/data layout. No VPS or staging changes were made; operational staging remains outstanding.
- Source merges do not imply VPS deployment, migration, live payment activation, RouterOS/printer acceptance, operational Beta acceptance or go-live.
### Owner-supplied six findings — 2026-12-29

- Fix Cafe Pi's Table 7 first-run policy: the seed enables individual chair sales only when no explicit setting is saved; re-seeding preserves an owner's saved choice. The cashier UI/server now support whole-table-only mode when chair sales are disabled.
- Make Table 7 map/day availability require all 13 chairs when chair sales are off; keep chair-count APIs and the existing whole-table pricing/booking path intact. Clarify that the local preview mirrors the Cafe Pi first-run seed.
- Correct the Telegram manual with `/myid` and the Telegram-user-to-active-staff mapping required for reservation-button actions.
- Mark the `WEBHOOK_ALLOW_PRIVATE` instruction in the legacy security review as superseded by `WEBHOOK_PRIVATE_ALLOWLIST`; add `accounting:write` to the API scope list and correct the reservation-code guard's current-main status.
- Restrict `link_put`'s fixed 409 response to SQLite uniqueness conflicts; let unexpected faults reach the generic request-ID 500 handler.
- Add regressions in `tests.test_site_public_api`, `tests.test_site_browser` and `tests.test_api_input_checks`. **CI PASS** on exact candidate SHA `2a8d8e968c20e18c2166371879ecf2dd42a22090`: [run 52560958226](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52560958226), all four required jobs passed; focused selector ran 25 modules / 324 tests with 0 failures, Chromium enabled, full suite skipped by design. A non-fatal ResourceWarning from the existing ICS-download browser test was emitted.
- Final code-bearing head `d34a42aca0917946aa7978e20cad67fdca901600` passed all four required jobs in [run 52562938217](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52562938217): 25 focused modules / 324 tests / 0 failures with Chromium enabled; static/style/compile/JavaScript, Bandit and locked dependency audit passed. The follow-up status correction records that PR #59 is open for review, not draft. The documentation-only follow-up itself is subject to its new exact-head PR checks.

### Cafe Pi mobile booking first-screen improvements — 2026-12-29

- Keep the short welcome copy, booking CTA and menu CTA visible on narrow screens; present the header navigation as a dedicated horizontally scrollable second row.
- Keep the alternate-date control immediately after the date chips and before the map/time selection; show the date-selection heading on mobile.
- Add Playwright coverage at 320px and 360px for these controls and document-level horizontal overflow, while retaining the existing 360px/1440px screenshot test.
- Candidate branch: `fix/cafe-pi-mobile-first-screen-2026-12-29`; exact head `e72f88aa3dd893e8567236b5c0f4e3cb8b528ba3` passed all four required PR jobs in [run 52570953061](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52570953061). The Chromium regression ran 95 tests with 0 failures and uploaded screenshot evidence [18166950776](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52570953061/artifacts/18166950776). Real deployed-site/mobile-device acceptance remains separate.

### Consolidated Cafe Pi booking, tariff and CLI fixes — 2026-12-29

- Fix the real `python -m wifiyar.cli seed-pi-cafe` entry-point ordering and add a subprocess regression on a fresh temporary SQLite database, including idempotent rerun coverage.
- Filter the public tariff feed to public-bookable resources plus the required `mid-seat` exception; keep walk-in-only `mid-table` pricing out of customer tariff text while retaining cashier occupancy and canonical `s7` pricing.
- Add distinct Table 7 chair and whole-table booking paths, server-derived prices for the selected time range, live selected-chair count, and a regression proving chair totals cannot exceed the whole-table quote or saved booking amount.
- Keep cancellation/refund wording in the legal section only; no cancellation cutoff, fee, refund rule, legal-page text, or owner contact detail is changed.
- Add regression corrections for two legacy installer test harnesses; no installer behavior is changed.
- Individual source PR gates passed on their own exact heads: PR #51 run [52488185601](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52488185601), PR #53 run [52501039503](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52501039503), and PR #54 run [52520075794](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52520075794). Final consolidated PR #55 gate also passed on exact candidate head `692e17669fbfbf177db7d22fa44fb55f68a28d55`: [run 52523821529](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52523821529), all four required jobs green, full Python/Chromium suite **1,199 tests, 2 skipped, 0 failures**. PR #55 was squash-merged to protected `main` at `36291f2becc90baa7504d019e5e1efc54aababc9`. This is a source merge only, not a deployment.
- Safely narrow Alpha 8 operational and simulated-hardware push path filters without changing the existing branch filters or adding PR triggers. Alpha 7 workflow filters and Alpha 9 manual-dispatch-only behavior are preserved.

### Sustainable CI and Beta milestone plan — 2026-12-29

- Replace the every-PR full Python/Chromium suite with changed-path regression selection and a conservative full-suite fallback for global/dependency/migration/shared-fixture/unclassified source changes.
- Keep static/style/compile/JavaScript checks, Bandit and locked dependency audit on the PR; install Chromium only when selected browser tests require it.
- Move the complete Python/Chromium suite to a manual milestone workflow and remove the duplicate full-suite run after ordinary merges.
- Restrict all legacy Alpha workflows, including Alpha 7.2 branch guard, to their workstream branches or manual dispatch. Require the four current main PR checks instead of the obsolete Alpha context.
- Add `docs/BETA_MILESTONES_FA.md`, an ordered VPS-first Beta tracker covering server qualification, deployment, access security, recovery, offsite backup/restore, real RouterOS, customer journeys, payment, physical printing, pilot and go-live.
- VPS procurement and SSH access are recorded as ready; operational acceptance remains pending until evidence is collected.
- **PASS — code-change head `0d86bf014de8db599996cf04f866ae4b18ec554a`:** [run 52464798559](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52464798559) passed all four required checks; 12 selector tests passed; the full suite and Chromium were skipped.
- **PASS — final documentation-only head `49ff7a8b4ddd3298e1877d5280a23864b7af86b8`:** [run 52465005215](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52465005215) passed all four required checks; the selector correctly found no product tests to run.
- The first squash merge attempt exposed an obsolete required check, `Alpha 7.2 branch guard`. Updated `main` protection to require the four current PR gate checks while preserving admin enforcement, strict status checks, linear history, and conversation resolution.


### Developer first-account bootstrap correction — 2026-12-29

- Fix the first-Developer bootstrap deadlock: the default Owner/Manager TOTP requirement prevented an Owner without TOTP from opening staff management, even though Developer itself is TOTP-optional by default.
- Add a VPS-local `python -m wifiyar.cli create-developer` command. It requires an existing active Owner, prompts for the temporary password without placing it in shell arguments, creates a global Developer account with mandatory first-login password change, and records the creation in the audit chain.
- Keep the web 2FA gate and `REQUIRE_2FA_ROLES=owner,manager` unchanged; no public bootstrap route or Manager account is needed.
- Add an explicit installer `ADMIN_ACCESS_MODE=public-test` for temporary testing: it removes only Nginx source-IP restrictions on `/admin` and staff login, while HTTPS and application authentication remain active. `restricted` remains the default and restores the tunnel/allowlist gate.
- Add two focused CLI bootstrap regressions for successful creation/no Developer TOTP and refusal without an active Owner.
- **Validation PASS** on exact head `4f041bd2fb30dd8bde1ff4c5947baa4e8ef4fb6c`: [run 52467286217](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52467286217) passed all four required jobs. The focused selector ran 51 tests across nine selected modules in 24.554s; the four new admin-mode tests passed. Chromium and the full-suite fallback were skipped. No production deployment or Developer account creation was performed.
- **Merge checkpoint — 2026-12-29:** PR #49 merged into protected `main` at `b4fe2fdf0f16d3cbaacd134b67cf78391af50626` from PR head `db8375aac9c3c6a1eadec0e4a43760ba5c317520`. The four required checks passed on that PR head; no workflow ran for the merge commit's `push` event. This is a source merge only: no VPS deployment, Nginx access-mode change, database migration, or Developer account creation was performed.


### Full-access Developer role — 2026-12-29

- Add a distinct `developer` staff role with the same complete permission set as `owner`, including Owner-level unrestricted sale correction and tab-limit override paths.
- Add migration 0040 to permit `developer` in `staff.role` while preserving existing staff/TOTP data and rejecting newly introduced foreign-key violations without blocking on unrelated pre-existing legacy orphans.
- Keep the installed default `REQUIRE_2FA_ROLES=owner,manager`; Developer accounts are not forced to enroll TOTP by default.
- Cover Developer's full HTML/API access, staff creation and default no-2FA behavior with focused RBAC regressions; the 2FA test restores shared configuration so it cannot affect later role checks.
- **Validation PASS** on exact feature head `73d8e1ae1ff8b16bab7a4cc872cb537fb5c96bca`: main PR full gate [run 52404169636](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52404169636) passed all four jobs; Python/Chromium ran 1,177 tests with 2 skipped and 0 failures. Dependency audit, Bandit static security scan, Python/style/compile and website JavaScript checks all passed.
- **Supporting workflow PASS** on the same SHA: Alpha 7.2 branch guard [52404169513](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52404169513), Alpha 7.x recovery [52404169519](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52404169519), Alpha 8 operational [52404169565](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52404169565), Alpha 9 reservation identity [52404169618](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52404169618), and simulated hardware [52404169604](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52404169604).
- Alpha 8's 70-client shared-NAT benchmark passed: aggregate p95 1.45s, zero 5xx/network errors and zero 429 responses. The migration 0039 test fixture was isolated in commit `73d8e1ae` so it applies only 0039; the full gate then passed with migration 0040 acceptance coverage.
- Documentation PR #45 was squash-merged into `main` at `ccbe31e31bf84dc5a50fcf176f753d0148271ca9`. The Developer branch was synchronized to that base through merge commit `21814e7c133ec37159e9459e06f473eb4629988e` without force-push; PR #46 now compares directly against current `main` and contains exactly 15 Developer-related files. Fresh Actions on synchronized head `8d861760501e1905e40ac079c171513a1e5804b9` all completed successfully: full gate [52444908150](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444908150), Alpha 8 [52444908103](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444908103), simulated hardware [52444908209](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444908209), Alpha 9 isolation [52444908171](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444908171), Alpha 7.x recovery [52444908120](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444908120), and branch guard [52444908105](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52444908105). The full gate ran 1,177 Python/Chromium tests, 2 skipped, 0 failures; the 70-client benchmark passed at aggregate p95 1.98s with zero 5xx/network errors and zero 429s. PR #46 remains Draft; the Developer feature is not merged, released, migrated to production, deployed or provisioned as an account.

### Alpha 9 merged to protected main — 2026-12-28

- PR [#41](https://github.com/alwaysseezar-dot/WiFiYar/pull/41) was squash-merged into protected main. Merge commit and current main head: 36feeeed9554fd267fd97c357f790cfddb25e92d. Original source branches remain preserved.
- The merged stack includes the reviewed Alpha 9 workstreams, owner findings R-02/R-03/R-05/R-08/R-09/R-10/R-12, migrations 0038/0039 and secure CHR API-SSL acceptance.
- On pre-merge code head 6ecd284da4b7ca11c6ede59ea423ecd31f4f4a64, both PR [full gate 52352409916](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52352409916) and push [full gate 52352403730](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52352403730) passed all four jobs. Python/Chromium: 1,174 tests, 2 skipped.
- The browser regression test now reselects its intended booking date after reload and waits for the target slot; its payment and account-isolation assertions remain unchanged.
- The supplemental 70-client shared-NAT benchmark did not meet its strict aggregate p95 target: attempt 1 = 2.81s; targeted retry = 2.01s; required <2.00s. Both attempts had zero 5xx/network errors and zero 429 responses. See [run 52352409982](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52352409982); this is a performance-threshold failure, not a functional/API error.
- Post-merge branch guard, Alpha 8 operational and 70-device shared-NAT benchmark (p95 1.75s; zero 5xx/network errors and zero 429s), simulated hardware, and self-test/recovery passed on main SHA 36feeeed. The post-merge complete Python/Chromium full gate remained in progress at this documentation snapshot. No release, live migration or deployment was created.

### Browser regression synchronization fix — 2026-12-28 (validated before merge)

- Updated `test_late_wallet_payment_response_after_account_switch_is_not_shown` to reselect the intended booking day after page reload and wait for the corresponding `s4` 14:00 slot before interacting.
- Kept the wallet debit, account-switch, late-response and no-double-debit assertions unchanged. Focused site regressions passed, and the final PR/push full gates passed on exact code head 6ecd284da4b7ca11c6ede59ea423ecd31f4f4a64 (1,174 Python/Chromium tests; 2 skipped).

### Alpha 9 final integration stack and exact-head gate — 2026-12-28 (pre-merge snapshot)

- Integrated owner-finding fixes from PR #43 into PR #42 (merge commit 7b6551ee87231ee633737b2b51cbe5eaa9cd5ff7), secure CHR API-SSL hardening from PR #44 into PR #42 (merge commit bace9e80873bd22d1bf33e8ae98eac1600a38571), then PR #42 into the PR #41 integration branch (merge commit 1198bf4c524f723307bc1981207147ecb969b78b). Original source branches remain preserved.
- PR #41 contains the complete stack at exact code head ff9b8248e5fa59ea3a6dfdf7332d5a2031600e09, based on unchanged main SHA f40dc4191c7dcb0350deb3a8f1112583f0cc23fc. PR #41 is still open and Draft; no merge to main, release or deployment is claimed.
- Secure CHR acceptance passed on the hardening branch in [run 52340286070](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52340286070), then again on PR #42 head in [run 52340775852](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52340775852). The latter verified disposable SQLite migrations 0038/0039 and RouterOS CHR 7.25.3 API-SSL with SHA-256 certificate pinning.
- On the exact PR #41 head, push full-gate [52342895806](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52342895806) passed all four jobs, including 1,174 Python/Chromium tests with 2 skipped. The matching PR-triggered run [52342904506](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52342904506) passed the security, style/compile/JavaScript and dependency-audit jobs but failed the complete browser suite with one error and 2 skipped.
- The PR-only failure is tests.test_site_browser.TestSiteInBrowser.test_late_wallet_payment_response_after_account_switch_is_not_shown: after reload the test attempts to select the s4 14:00 slot before the calendar grid is ready. The same test passed in the push run on the identical SHA, so a browser synchronization race is suspected but not yet proven. Keep PR #41 unmerged until this discrepancy is resolved and the final PR gate is green.
- On that same candidate SHA, focused public-site, reservation-identity, Alpha 8 operational, self-test/recovery, branch-guard and simulated-hardware workflows all passed (runs 52342904460, 52342904467, 52342904474, 52342904475, 52342904490 and 52342904578).
- Production migrations, live customer-data audit, VPS deployment, physical hAP ax³, live payment and physical printer acceptance remain outside this source-integration milestone.
### Alpha 9 owner-finding focused acceptance — 2026-12-28
- **PASS:** PR #43 workflow [52331481211](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52331481211) tested the PR merge commit `d78809db6da3035d3a9ec26160b0ad1947296d45` (source head `8871ba24fe85e4196ec6e8568e780157737b2fe6`, base PR #42 head `051a0913b1f040eeef2c35ab6c14b3e9c8df0d2e)).
- The focused workflow passed **48 tests in 54.667 seconds**, covering customer credentials and Iranian phone normalization, reservation contact/migration 0039, legacy migration 0038, reservation-code access, staff numbered-chair walk-ins, shared online/cashier whole-table pricing, food-order windows and relevant portal/site browser flows.
- Compilation, deterministic formatting, project reflow/style checks, website JavaScript syntax, and mobile/desktop browser evidence upload also passed. Evidence artifact: [18064772822](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52331481211).
- Scope is focused acceptance, not the complete repository suite or production acceptance. The live customer database audit, production migration 0039 and operational rollout have not been performed.

### Alpha 9 owner findings implemented on candidate branch — 2026-12-28

- **R-02:** add migration 0039 for reservation-owned contact phones, backfill existing reservations from account phone, and use the booking contact for follow-up, customer history, reservation-code login, payment retry and staff views.
- **R-03:** require explicit numbered chairs for staff mid-seat walk-ins, keep whole-table walk-ins separate, and remove public s7 from the generic staff walk-in resource list.
- **R-05:** require ASCII/Latin input for new customer usernames and new/reset passwords while preserving authentication for legacy non-Latin usernames and existing Unicode password hashes. Add a count-only credential audit CLI command.
- **R-08:** canonicalize Iranian mobile formats and make customer creation duplicate checks atomic; ambiguous legacy collisions fail closed without account auto-merging.
- **R-09:** use public s7 as the shared editable whole-table tariff for online reservations and cashier mid-table sessions; retain but stop applying legacy mid-table-specific price rules.
- **R-10:** derive online food-ordering hours from café opening/closing with 30-minute offsets and show the derived values as read-only.
- Add focused regression tests and a dedicated Alpha 9 owner-findings GitHub Actions workflow. The exact-head focused acceptance later passed as recorded above. PR #43 remains a candidate stacked on PR #42 pending ordered integration and the final full gate; no merge to main, live migration, deployment or release is claimed at this checkpoint.


### R-12 disposable GitHub database and RouterOS acceptance — 2026-12-28
- Add an isolated GitHub-hosted acceptance path for reservation HotSpot identity: a disposable SQLite database is built through schema 37 and migration 0038 is applied and checked without touching any external database.
- Extend the opt-in RouterOS CHR workflow to the Alpha 9 integration/acceptance branches. On exact commit `b9efecf4858586b7eddaa8adec2063baf7f50203`, run [52243768304](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52243768304) passed both jobs: migration 0038 acceptance and MikroTik CHR 7.25.3 / QEMU TCG integration.
- The CHR tests verified RouterOS API profile/user lifecycle, two distinct reservation principals and their independent time/data limits, account-wallet isolation, and independent revocation. The disposable VM was stopped and removed successfully.
- This is Level 1 disposable-database and Level 2 virtual RouterOS evidence. It does not validate physical hAP ax³ Wi-Fi/radio, live VPS/network behavior, production database migration, payment integration, or production rollout. No production service or secret was accessed.


### Alpha 9 finding disposition and documentation synchronization — 2026-12-28
- Reconcile `docs/OPEN_ISSUES_REGISTER.md` against the integrated implementation: R-01, R-04's original stale expectations/coverage gap, R-06, R-07 and R-11 are resolved in software; R-12's reservation-scoped isolation is implemented in integration code but its live migration/RouterOS rollout remains pending.
- Record R-03 as partial because the public table/spot picker exists but the staff present-guests path still does not wire numbered chair selection into the seat-start service. Keep R-02, R-05, R-08, R-09 and R-10 open. Correct README/STATUS to distinguish current `main` base `f40dc419...` from dated historical SHA snapshots, resolving R-13's current-facing documentation conflict.
- Evidence was checked on integration code head `6a0bdb5282fcba14220d544c312a059c9774e62c`. PR-triggered full gate [52182685049](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182685049) passed all four jobs; Alpha 8/archive scan [52182685024](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182685024), reservation isolation [52182685047](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182685047), and public terms/Chromium [52182685133](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182685133) also passed. A separate push-triggered full gate on the same SHA failed one additional browser regression; the exact test and failure are retained in `STATUS.md` and the open-issues register.
- This update changes documentation only. No application version bump, product code, live migration, merge to `main`, release or deployment is included.

### Historical archive scanner test-fixture handling — 2026-12-28
- Treat URL credentials targeting reserved example/testing host suffixes as non-live fixtures; continue flagging credential-bearing URLs for non-reserved hosts.
- Add focused regression cases for the reserved `.example` test host and a non-reserved synthetic host. Historical audit output remains redacted; known development-key filenames and credential-assignment review candidates remain separately reported.
- The initial strict scan on `4b7706492c7d513fd93ca1518036fecb36aec09c` failed on the deliberately credential-bearing reserved-host test fixture after 130 focused tests passed. The scanner correction and regressions then passed in the Alpha 8 operational workflow on integration head `6a0bdb5282fcba14220d544c312a059c9774e62c`, run [52182685024](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182685024).

### Alpha 9 integration consolidation — 2026-12-28
- Consolidate the accessibility/RBAC/security work (#36), Cafe Pi terms and payment links (#38), reservation-specific hotspot identity (#37), fixed-ZIP remediation (#40), and owner open-issues register (#39) on `integration/alpha9-consolidation-2026-12-28`.
- Resolve overlapping source changes by preserving both sides' behavior in a two-parent integration tree; keep all original source branches intact. The integration branch remains separate from protected `main`.
- Merge commits: #36 `5bfcb6f8e116bf93a84f8c6c20c0dd98736d0916`; #38 `c8a8fcef6f5beb1db0ddd376fee8095ceb06003d`; #37 `e3c8d51865107180d4d95d9617075a770d57cbd3`; #40 `b8700cc2b60ebf64b73e98365818973629eecd19`; #39 `deedfd5526720aae4963aec560fc125b803349e8`.
- Public terms and contact site coverage passed Chromium on exact integration commit `b8700cc2b60ebf64b73e98365818973629eecd19` in run [52181262362](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52181262362). The earlier mobile-overflow failure was fixed and retained as historical evidence.

### Main PR full-gate correction — 2026-12-28
- Correct unittest discovery to `python -m unittest discover -v -s tests -t . -p "test_*.py"`, ensuring tests with relative imports load through the `tests` package.
- Split static/style checks, the complete Python/Chromium suite, `pip-audit`, and Bandit into independent jobs so a test failure cannot suppress security checks.
- Trigger the workflow on every PR to `main`, every push to `main` and the integration branch, plus manual dispatch; no path filters are used.
- On exact integration code head `6a0bdb5282fcba14220d544c312a059c9774e62c`, PR-triggered run [52182685049](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182685049) passed all four full-gate jobs, including complete Python/Chromium discovery.
- The separate push-triggered run [52182677524](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182677524) on the same SHA failed the full browser suite after 1,161 tests on `test_late_wallet_payment_response_after_account_switch_is_not_shown` (missing `s4` 14:00 slot). Its style/compile, dependency and Bandit jobs passed. This independent browser failure remains a follow-up; do not report the combined CI state as uniformly green.

### Reservation hotspot identity isolation — integrated into Alpha 9 work branch 2026-12-28
- Integrate PR #37's reservation-scoped RouterOS principal, migration 0038, reservation-only credit grant selection, session/usage attribution, reconciliation and device-limit behavior into `integration/alpha9-consolidation-2026-12-28`.
- Preserve the original PR #37 source branch and its exact head `cbaa68dda9caa8786ddec7f896f38761f69ed0e9`; shared-file conflicts were resolved in the integration tree without overwriting the accessibility/site work from PRs #36 and #38.
- Retain the existing Alpha 9 simulated-hardware workflow's additional PR #36 regression while keeping PR #37's guest-internet and reservation-internet regression coverage.
- The reservation identity and grant-isolation workflow passed on the exact integration code head `6a0bdb5282fcba14220d544c312a059c9774e62c` in run [52182685047](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182685047). Alpha 8 focused regressions including the corrected historical archive scan also passed in [52182685024](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182685024).
- Migration 0038 has not been applied to a live database or production router. This is integration-branch work only; no merge to `main`, release or deployment is implied.

### Login throttling canonicalization
- Customer and reservation login throttle keys now use the same NFKC/casefold username normalization and Iranian phone normalization as account lookup, preventing equivalent Unicode or phone spellings from splitting the pair-scoped failed-login budget.
- Added focused regression tests for full-width username variants and alternate Iranian phone spellings. No global or shared-IP hard lock was introduced.

### Contact information fallback (R-06) — 2026-12-28
- Fixed the reservation site's footer so blank optional contact settings no longer erase the static café address, published hours or visit link.
- Configured address, phone, Instagram and HTTPS map settings update only their own contact elements. Clearing values removes only those optional links and restores the static address fallback.
- Added a browser regression covering blank, configured and cleared settings. Run [52174209868](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52174209868) passed the new test, both corrected ZIP browser tests, and mobile/desktop visual-acceptance screenshots on exact commit `fd251ef1f86cf4b98ee525653b7ceee8deacdbc1`. The same run passed 12 login-throttling and 17 input-hardening tests. A small test-harness file/socket cleanup is being separately validated.

### Browser test expectation cleanup (2026-12-28)
- Kept the portal browser test aligned with the actual sign-in form's `username` field.
- Reworked the site browser source check to allow exactly one legitimate sign-up label (`نام نمایشی`) while still scanning the remaining source for accidental demo text; it no longer strips that phrase globally before testing.
- Added both specifically corrected Chromium browser tests to the fixed-ZIP focused Actions workflow. Run [52173910772](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52173910772) passed both browser tests on commit `9a888e03a3f4ac386b9002e1e736235e49335300`; it also passed the 12 login-throttling tests and 17 imported input-hardening tests. A non-fatal existing `ResourceWarning` for an unclosed socket remains visible in the log. This is focused validation, not a full-suite result.

### Floor order branch routing (R-11) — 2026-12-28
- Floor orders now derive their branch from the validated seat session, not the current staff member. A global manager's order is therefore routed to the kitchen for the floor's branch.
- Menu item validation uses that same session branch; a manager cannot add an item belonging to a different branch to the session's order.
- Added a regression for the global-manager case. Focused run [52174464470](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52174464470) passed on commit `fa9028706ff01fe1d96304e8deeb7e7cf83f765d`, including 21 floor tests and 7 project style tests; 12 login, 17 input-hardening and 4 browser tests also passed.

### R-04 contract assertion and browser harness cleanup — 2026-12-28
- Strengthened the third stale registration test so a wrong-typed public-registration payload must return exactly `422 invalid_input`; the previous conditional assertion could silently pass on any other status.
- Browser test teardown now closes its underlying HTTP server sockets, and static source files are read with context managers to avoid ResourceWarnings.
- Validation passed: run [52174839697](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52174839697) on exact commit `6bd97af65cebd926e542114e4361997f2926e8e8` passed 12 login, 17 input-hardening, 17 legacy contract, 21 floor and 7 style tests plus 4 Chromium browser tests. No ResourceWarnings were present after cleanup. Screenshot artifact [18002775195](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52174839697/artifacts/18002775195) uploaded successfully.

### Main PR CI gate
- Added `.github/workflows/main-pr-full-gate.yml`, triggered for every pull request targeting `main` and every push to `main`, with no branch-level or path-level skip filters.
- It runs Python 3.12 compilation, Node syntax checks, complete unittest discovery with pinned Chromium, `pip-audit` for the lock file and Bandit at the repository's existing `-ll` threshold.
- It keeps Android CI and optional CHR/virtual-hardware acceptance separate. It has not yet been exercised by a PR to `main`; no branch-protection required-check setting was changed.

### R-12 reservation session isolation regression
- Added `test_guest_phone_matching_an_account_stays_reservation_scoped` to verify that an unverified external booking may associate to an existing account but the issued reservation session can only view that booking; customer wallet/reservation APIs return `403 reservation_scope`. Run [52175378348](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52175378348) passed on exact commit `9d98c435745b07afe7a883925571053d575cdeda`; the reservation-internet suite passed 12 tests, including the new isolation regression.

### Input hardening (2026-12-27)
- `GET /public/quote` and `/price-preview`: the minimum-notice and single-chair refusals now answer 200 with `valid=false` and a reason (were 500).
- `POST /customer/logout` with a cookie session now ends that session and removes the cookie.
- Unparsable `Origin`/`Referer` are refused (403); unparsable hotspot `link-login-only`/`link-orig` are ignored.
- JSON API: an object or list in a text field is `422 invalid_input`; null/unknown values in required sale, staff, router, discount and plan fields are 422 instead of 500.
- API keys: name, scopes, `per_minute` (>= 1) and `expires_at` (ISO 8601 with a zone, stored as UTC) are validated; an old key with an unreadable expiry is refused (401). **Stricter than before.**
- Settings: wrong types are refused instead of converted (objects, null, fractions, unknown switch words). **Stricter than before.**
- Public registration: every non-text field, including a numeric phone, is `invalid_input`.
- Staff forms: unreadable plan / menu-id values show a message; an unreadable tab quantity records nothing (before, that line was silently dropped).
- Superscript digits no longer pass as ids (`isdecimal`).
- Tests: `tests/test_input_hardening.py`. Application version unchanged.
- Two outdated browser tests updated: the portal sign-in field is `username`; the sign-up label «نام نمایشی» is not leftover demo text.

### Alpha 9 follow-up hardening — work in progress 2026-12-27
- Add skip links, main landmarks, labelled forms, polite/assertive live regions, accessible dialog titles, focus trapping/restoration, Jalali date grouping and responsive keyboard regressions for the reservation site, customer portal and staff login.
- Add a WCAG AA contrast guard for the public site's primary text tokens and improve the error token used on the dark site surface.
- Lock the current full staff role permission matrix with independent regression tests; no role grant is changed pending owner decisions on cashier financial actions and support account/session powers.
- Reject development-prefixed \`SECRET_KEY\` values when \`APP_ENV=production\`; add a redacted scanner for ZIP archives reachable through Git history, including text and SQLite members. The scanner never prints matched secret values.
- Expand simulated CI coverage for guest internet, RouterOS reconnect/waiting behavior, ambiguous payment initiation/reconciliation, infrastructure failures, backup/restore and browser-printer lifecycle.
- Document the reservation-specific hotspot identity data-plane, then integrate its per-reservation principal/grant/session/reconciliation implementation through PR #37 into the Alpha 9 integration branch. Live migration and RouterOS rollout remain pending.
- Document production credential triage/rotation steps and the exact owner inputs needed for genuine gallery photographs, a public phone number and approved café rules. No production credential is rotated and no website content is invented.
- Add an Enamad/payment-acceptance readiness checklist for the Cafe Pi site: identity/domain/address/bank/provider inputs, public legal-page requirements, official badge-only display, and an online-payment go-live gate. The supplied terms file is not publication-ready while seller/contact/date placeholders remain; no online-payment, badge, or production setting is changed.
- Publish the owner-supplied Cafe Pi terms as a separate public RTL page at `site/pi-cafe-reservation/terms.html`, preserve the exact original Markdown at `site/pi-cafe-reservation/cafe-pi-terms-final-FA.md`, and link it from the reservation site, About page, local previews, live `/order` and order-status pages. The applicant/contact placeholders remain visible and require owner completion.
- This is an unmerged working branch; no application version bump, tag, release, deployment or physical Beta acceptance is implied.


### Documentation synchronization after PR #33 — merged 2026-12-27
- PR #34 was a documentation-only squash merge into protected `main`; resulting `main` commit and pre-merge base SHA for PR #35: `f5d3bc945c804d93503e3ec7d75714d0c68bf914`. The code integration itself remains PR #33 merge commit `5f6d07f37aea41363d29b06b33c51a6771513da8`.
- Updated the current-facing status, readme, Alpha 8 changelog, release index and consolidation execution record to distinguish the PR #33 code merge from the later documentation merge.
- Post-PR #34 checks on exact SHA `f5d3bc9...`: branch guard (`52107080800`), focused self-test/recovery (`52107080801`) and all five simulated-hardware jobs (`52107080792`) passed.
- Alpha 8 focused workflow run `52107080784` failed its 70-device latency gate on attempt 1 (aggregate p95 2.55s; required <2.00s), with zero 5xx/network errors and zero 429 responses. A retry of only that job passed on attempt 2 / job `161125354428`: aggregate p95 1.40s; endpoint p95 values were entry 0.68s, home 0.91s, register 1.66s, account 0.73s, connect 0.49s, net_state 0.26s, site_config 0.55s and site_day 0.20s. 5xx/network errors and 429 responses remained zero. Both attempts are recorded; this is hosted-runner/local-Gunicorn simulation, not VPS performance evidence.
- This is an automated shared-runner benchmark on a documentation-only commit; it is not a code change or a VPS performance measurement. Application version remains `alpha-7.2.0`; no tag, release or deployment was created.

### Consolidated Alpha 8 and Android integration — merged 2026-12-27
- Squash-merge PR #33 into protected `main` at commit `5f6d07f37aea41363d29b06b33c51a6771513da8`; the reviewed PR head was `2ab488f084bf27230952a88f360d0bc568161141`.
- Integrate Alpha 8 operational/POS reliability, reservation-code session scoping, the opt-in MikroTik CHR/QEMU integration harness, repository working-agreement updates, and the selectively imported Android Alpha 0.3 client under `android/`.
- PR-head CI: all nine check runs passed on the exact PR head. Main workflow runs: Alpha 8 operational `52102271877`, simulated-hardware acceptance `52102271837`, focused self-test/recovery `52102271805`, Android Alpha `52102271823`, and branch guard `52102271821`.
- Post-PR #33 CI on its exact integration commit `5f6d07f...`: Alpha 8 focused regressions, focused self-test/recovery, branch guard, infrastructure/backup recovery, Chromium label-print simulation, Zarinpal simulator, and RouterOS API/hotspot simulation all passed.
- Real hAP ax³/Wi-Fi, phone captive-portal, VPS, live payment, printer mechanics, and remote/offsite restore remain Beta acceptance; no deployment, tag, or GitHub Release was created. Application version metadata remains `alpha-7.2.0`.

### Android client
- Selectively import the Android Alpha 0.3 embedded-browser client under `android/`, including HTTPS-only server-address validation, strict same-origin WebView navigation, session-safe server switching, safer download handling, lifecycle-aware back navigation, and unit tests.
- Add a dedicated Android CI workflow for unit tests, lint, and debug APK assembly; the workflow and selectively imported Android Alpha 0.3 client were merged into `main` through PR #33. The older Android branch's backend/auth/installer/configuration snapshot is intentionally not imported.

### Customer Accounts
- Make username + password the standard customer-account login; new usernames are case-insensitive, support Persian/Latin letters and separators, and phone is optional contact data rather than the login identity.
- Strengthen new/reset customer passwords to at least 12 characters (128-character default maximum), without forced character classes; reject common/simple values and retain scrypt hashing.
- Add migration 0037 with a nullable unique username so existing accounts, balances, reservations and history remain intact; keep phone + password as a temporary login alias until each existing customer chooses a username.
- Update the hotspot portal and Cafe Pi reservation website to register and log in with usernames while preserving account-free guest purchasing and reservation flows.

### Security
- Fail closed on HTTP until the installer has successfully issued and loaded the HTTPS certificate; expose only the ACME challenge path in that state.
- Pin webhook connections to the DNS addresses that passed validation, while preserving the original hostname for HTTPS SNI and certificate checks; disable environment proxy routing.
- Run webhook DNS resolution in a killable child process with a hard timeout rather than leaving resolver threads occupied.
- **Merged to `main` via PR #33 (squash SHA `5f6d07f37aea41363d29b06b33c51a6771513da8`; reservation-scope work originated in PR #32):** bind reservation-code portal sessions to one exact booking, hide customer-account details, reject customer API/full-account actions from that session, and require the matching booking's own internet grant for reservation-connect. Reservation sessions expire at the booking end. The existing RouterOS identity and grant aggregation remain account-scoped; this does not create a separate hotspot identity per reservation.

### Reliability
- Run webhook delivery after core Worker tasks, at most one event per cycle, with bounded connect/read timeouts.
- Treat Worker progress as stale at the exact configured threshold in both health reporting and the independent watchdog.

### Fixed
- Accept ASCII, Persian and Arabic numerals in public reservation tracking and cancellation codes without altering stored public IDs.
- Add mobile (360px) and desktop (1440px) browser visual-evidence tests for the reservation site, customer portal and staff login.

### Notes
- Customer-account work in this Unreleased section was merged to protected `main` through PR #30 on 2026-12-27 (squash merge `b0f36d8f8b293de170318b8863014cebd9cda6bb`). The focused post-merge regression/style workflow (`52088796823`) and Alpha 7.2 branch guard (`52088796885`) both passed on that exact commit.
- The application version identifier remains `alpha-7.2.0`. No version tag, GitHub Release, or production deployment was created by this merge.
- Alpha 8 PR #19, reservation-session security changes from PR #32, CHR/QEMU integration from PR #17, repository guidance, and the selective Android Alpha 0.3 client were integrated into PR #33 and squash-merged into `main` at `5f6d07f37aea41363d29b06b33c51a6771513da8`. Source and integration branches remain preserved.
- Alpha 7.2.0 was promoted to the canonical `main` branch through PR #20 on 2026-12-26 (merge commit `e3b34b6e24958d031b81fdd592a31cf58e485b97`). The source branch `alpha_7_2_fail_safe` remains preserved.
- This promotion is a reviewed software baseline, not a Git tag, GitHub Release, production deployment, or live-system acceptance.
- The Alpha 7.2.0 full CI result (8/8 jobs) did **not** include a macOS job; macOS compatibility for this code baseline remains unverified. Historical macOS results from earlier Alpha branches do not substitute for a current-commit run.
- VPS/systemd, physical-router/Wi-Fi, live payment, printer, independent offsite restore, and other operational acceptance remain outstanding. See `STATUS.md` and `docs/HARDWARE_ACCEPTANCE_FA.md`.

## [alpha-7.0.0] - 2026-12-25

### Added
- Publish the supplied Cafe Pi location and 10:00–22:30 opening hours on the customer website.
- Add visit/location details and a reservation call-to-action to the About page; keep the local preview aligned.
- Add static regression coverage for the location and closing time.
- Add the Alpha 7 content-scope note and Persian release changelog.

### Changed
- Update the application version and project documentation to Alpha 7.0.0 on branch `alpha_7`.
- Keep pricing, capacity, availability, payment and cancellation rules server-driven.
- Remove legacy Alpha 4, Alpha 5 and Android ZIP bundles from the Alpha 7 branch; release packaging excludes nested ZIP files.
- Run the full validation workflow on `alpha_7` with Alpha 7 artifact names.

### Notes
- Café closing time is 22:30. The online reservation window also ends at 22:30.
- GitHub Actions run `51824317688` passed all eight jobs on code commit `ce43a1e4f54db18841856aa542f9b21727b4b1d`; the package archive was built and verified.
- No unverified phone number, precise postal address, gallery photo or custom policy has been invented.
- No tag, GitHub Release, merge to `main` or deployment is created by this branch build.

## [alpha-6.0.1] - 2026-12-25

### Added
- Enforce transactional whole-room occupancy and shared-space capacity invariants, including the cashier floor-map endpoint.
- Add a controlled RouterOS upgrade policy for the hAP ax³ target: Stable-only initial installation, no unattended upgrades, encrypted backups, manual acceptance, and documented recovery.
- Extend the guided self-test with read-only checks for update-channel security, scheduled package installs, CMR upgrade rules, auto-install packages, and RouterBOOT firmware status.
- Add a source-package build and archive-security verification job to the Alpha 6 GitHub Actions workflow.
- Add bounded RouterOS API word/sentence/command processing and absolute command deadlines.
- Add a target-host scrypt benchmark utility to measure candidate password-hashing profiles under representative concurrency before changing production parameters.
- Add audit-chain incremental verification and periodic full verification/checkpointing, plus backup-sidecar metadata derived from the exact SQLite backup snapshot.
- Add token-brake health degradation, threshold alerting, and recovery notification while retaining the safe warn-by-default policy.

### Changed
- Clarify in the cashier and floor-map interfaces that override applies only to future-reservation warnings, never current occupancy or physical capacity.
- Document the existing local `img/logo.webp` hero fallback; the optional real `cafe.jpg` asset has not been supplied.
- Scope authentication hard lockouts to the source-IP/submitted-identifier pair; shared-IP and identifier history can add only a small bounded delay, not a site-wide or cross-IP account lock.
- Make public registration rejection responses uniform for duplicate and invalid customer details, with low-volume velocity auditing.
- Encrypt webhook destination URLs at rest, redact endpoint paths/query strings from owner-facing views and audit details, validate destinations on creation and delivery, require HTTPS for public endpoints, restrict private destinations to an explicit allowlist, and disable redirects.
- Pin reviewed GitHub Actions dependencies to full commit SHAs, add weekly Dependabot updates, and remove the obsolete workflow that copied ZIP contents over Git-tracked source.
- Add TLS 1.2 and TLS 1.3 to the sample Nginx configuration.
- Preserve the existing scrypt parameters pending measurement on the actual target VPS; no unbenchmarked increase in CPU or memory cost is enabled.

### Fixed
- Align floor occupancy tests with the current Cafe Pi seed resource codes.
- Align the room-occupancy assertion with the enforced occupied-room invariant.
- Fix a test import line that exceeded the repository's 110-character style limit.
- Make browser timing deterministic and reset editable café settings between browser cases to prevent cross-test state leakage.

### Security
- Remove the production RouterOS legacy MD5 challenge-response fallback. RouterOS API login support is explicitly limited to RouterOS 6.43+; use API-SSL with certificate validation/pinning or a secure tunnel.
- Reject an explicit insecure Secure-cookie opt-out in production and apply the central secure-cookie setting to the guest claim cookie.
- Reduce login/account-enumeration exposure through pair-scoped throttling and uniform public credential failures.
- Store webhook URLs encrypted and avoid persisting raw delivery exception text or URL credentials in audit/error output.

### Security review disposition — 16 findings
- **#1 Browser timing:** deterministic backend/browser time and test-isolation fixes are in place; the Chromium regression passed three consecutive runs on the final commit.
- **#2 Password hashing:** benchmark utility added. Production scrypt parameters remain unchanged until the target VPS benchmark demonstrates acceptable latency and memory headroom.
- **#3 Worker polling:** reviewed; no reproducible material polling defect was found, so no speculative scheduling change was made.
- **#4 Branch isolation:** existing branch-scope checks and regression coverage were retained; no new defect was confirmed.
- **#5 API-key writes:** existing transactional writes and hashed-secret handling were verified; no code change was required.
- **#6 and #14 Login lockout/enumeration:** hard limits are pair-scoped, with bounded shared counters and existence-independent failure handling; there is no global username lockout.
- **#7 Environment parsing:** existing comment/trailing-value parsing behavior was reviewed and retained; no defect was confirmed.
- **#8 Action pinning:** reviewed workflow actions are pinned to immutable full commit SHAs; Dependabot is configured for weekly Actions updates. Android workflow pins are maintained separately on `android_alpha_0_2_security_pins`.
- **#9 Nginx TLS:** sample configuration explicitly permits TLS 1.2 and TLS 1.3 and passes `nginx -t` in CI.
- **#10 RouterOS protocol bounds:** length, word, sentence, command, and deadline limits are enforced and covered by software tests; real-router acceptance remains deferred.
- **#11 Audit integrity/retention:** incremental and full-chain verification plus exact-backup-snapshot sidecar metadata are implemented; audit rows remain append-only and are not pruned.
- **#12 Secure cookies:** production configuration rejects an insecure cookie setting; guest claim cookies use the central secure-cookie policy.
- **#13 Token guessing:** threshold alerts and health degradation/recovery are implemented; global redemption blocking remains opt-in and the default remains warn.
- **#15 Registration enumeration:** duplicate and invalid customer input share the same public rejection shape; phone ownership still requires a future OTP flow.
- **#16 Webhooks:** encryption, redaction, destination allowlisting, per-delivery revalidation, HTTPS enforcement for public endpoints, and redirect suppression are implemented. DNS rebinding between validation and the HTTP client's own resolution remains a documented follow-up.

### Validation
- Final branch commit tested by CI before this documentation-only update: `ec7573deb1e9741e2aaf7a12248f2cc944cc0ae4` on `alpha_6_security_hardening`.
- GitHub Actions run `51796135087`, attempt 3, completed successfully with all 8 jobs green: Python 3.11/3.12/3.13 regression, Chromium browser regression, Windows smoke, static/Nginx checks, dependency/Bandit audit, and source-package verification.
- Chromium browser regression passed three consecutive runs on the same code commit (attempts 1, 2, and 3).
- The source package was built by the same successful workflow. This is software-CI evidence, not a substitute for VPS, live-service, or physical-hardware acceptance.

### Notes and remaining gates
- Application version metadata is `alpha-6.0.1`.
- The working branch is `alpha_6_security_hardening`; its base is `alpha_6_routeros_upgrade_governance`. The `main` branch remains untouched.
- Real-router, payment-gateway, printer, production-site, and restore-drill acceptance are deferred to a later hardware/pilot stage and tracked in `docs/HARDWARE_ACCEPTANCE_FA.md`.
- The target-VPS scrypt benchmark remains pending because the production VPS is not available for measurement.
- Webhook DNS-rebinding mitigation by connecting to the already-validated IP while preserving TLS SNI/Host remains follow-up work.
- OTP-based phone ownership verification, rotation of any credentials that may exist in historical audit records, and independently controlled offsite preservation of backup sidecars remain operational/future work.
- This branch build does not create a Git tag, GitHub Release, merge to `main`, or deployment.

All notable project changes are documented here. Historical Alpha notes remain in their corresponding `CHANGELOG_ALPHA_*_FA.md` files.

## [alpha-4.0.1] - 2026-12-23

### Added
- A deployable standalone Cafe Pi About page, plus independent local previews for the home page, About page, and menu/order page.
- A release index that points to current and historical project documentation.

### Changed
- Aligned project version metadata and its regression test with `alpha-4.0.1`.
- Integrated the 13 numbered middle-table seats (`s7`) through reservation preview, API, and service validation.
- Set the reservation closing time to 22:30 in the current configuration and preview data.
- Updated the Cafe Pi site navigation for the operational `/order` route and standalone About page.
- Flattened the release archive to a repository-root layout and aligned the selected CI workflows with the Alpha 4.0.1 branch layout.
- Updated status and README references while preserving historical Alpha 1–3 changelogs.

### Notes
- This archive is a reviewable working package; it does not itself create a Git branch, tag, hosted release, merge, or deployment.
- Clarified the cashier and floor-map override controls: they apply only to future-reservation warnings; current occupancy and physical capacity remain non-overridable.
- Added a current Bandit triage report with exact run metrics, B324 removal, and reviewed B608/B104/B704 classifications.
- Added a UI regression test that preserves the distinction between a future reservation warning and a hard occupancy/capacity rejection.

## [Unreleased — workflow documentation] - 2026-12-31

### Added
- Added a repeatable AI collaboration workflow covering live-state session resumption, branch/PR discipline, focused test selection, exact-SHA evidence, bounded VPS operations, separate acceptance gates and concise handoffs.
- Codified the strict boundary between the main WiFiYar application and the existing private preview/operations environment, including the documented shared-database reservation caveat and payment-disabled state.
- Reinforced the owner-confirmed testing/Beta-preparation policy: the test deployment may be rebuilt from an approved GitHub SHA, but real customer/financial activity and live external systems remain protected.

### Notes
- Documentation/process changes only. No application behavior, database, VPS, preview deployment, payment, router or production state was changed by this work.
