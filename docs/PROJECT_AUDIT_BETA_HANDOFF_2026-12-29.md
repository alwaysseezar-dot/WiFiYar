# WiFiYar project audit and Beta handoff

**Audit date:** 2026-12-29  
**Repository:** alwaysseezar-dot/WiFiYar  
**Canonical branch:** main  
**Exact main SHA at audit:** 1a912e3a5f0dfe565c85a3e18002466b3556ee46  
**Branch protection:** enabled; four required main PR checks  
**Purpose:** capture the product shape, current repository/live-system evidence, project stage, blockers and the ordered next work.

## Executive assessment

WiFiYar is a substantial, integrated café/coworking and MikroTik hotspot management platform. Its main Alpha software streams are consolidated into protected main, and the combined Cafe Pi/CI integration candidate passed the complete Python/Chromium suite. The project has crossed from primarily feature implementation into deployment reconciliation and real-environment Beta acceptance.

**Current stage: late Alpha software baseline / Beta preparation.** This is not a claim that the Beta gates have passed, that the latest main is deployed, or that the system is ready for unrestricted public operation. The application version identifier remains alpha-7.2.0; no new version tag or GitHub Release is recorded.

## Product and architecture

The system is one centrally hosted Python/Flask application with one SQLite WAL database and a single background Worker. The public site, customer portal, staff/admin panel, cashier, Android client, staff messaging bot and accounting integration are clients of the same backend/API. The VPS is intended to be the permanent application host; a café workstation is a browser client, not a required server.

The product has two connected operating areas:

1. **Internet and MikroTik operations:** customer accounts, prepaid plans, vouchers/tokens, hotspot authentication, time/data/speed/device limits, session accounting, disconnection, RouterOS reconciliation, alerts and reporting.
2. **Cafe Pi and coworking operations:** public booking, room/table/chair allocation, customer accounts and wallet, cashier/POS, food orders, kitchen/barista queue, shifts, payments/refunds, accounting, staff permissions and notifications.

The central architecture is documented in docs/ARCHITECTURE_SHARED_DB_FA.md and README_FA.md. The server/router connection is intended to use a private WireGuard path and secured RouterOS API-SSL; the RouterOS API must not be exposed publicly.

## Repository state verified for this audit

- Protected main was read directly from GitHub at **1a912e3a5f0dfe565c85a3e18002466b3556ee46**.
- The application version identifier remains alpha-7.2.0. Alpha 9, Developer bootstrap and role work, and the Cafe Pi/CI consolidation have source changes merged, but a merge is not a deployment or release.
- PR #55 consolidated Cafe Pi CLI, public tariff feed, Table 7 booking/pricing paths and safe CI workflow-scope changes. Its exact combined candidate head 692e17669fbfbf177db7d22fa44fb55f68a28d55 passed all four required jobs; the full Python/Chromium suite ran 1,199 tests, 2 skipped, 0 failures (run 52523821529).
- PR #59 is **open and unmerged**, based on the audited main SHA. Its current head is d8d26f74c2ac4c675370b6c75ca9b660cd9e074b. All four required jobs passed on that exact head (run 52568549940); the focused selector ran 25 modules / 324 tests with no failures, including Chromium/browser checks. It contains the six-finding Cafe Pi/API remediation and its final review-status documentation.
- PR #58 is **open and unmerged**, based on the audited main SHA. Its head is b5ccde4abaf3c4caf454b789d6f843567b148037. All four required jobs passed on that exact head (run 52544467763). It records live CORS evidence; it did not change application or production configuration.
- Issue #52 remains open for the customer-facing Cafe Pi website backlog: approved pricing presentation, content/legal details, menu, mobile booking usability, visual consistency and complete customer journey.
- Main currently requires four PR checks: Python/style/compile/website JavaScript; application static security scan; locked dependency vulnerability audit; focused Python and Chromium regression tests.

### Work started after the initial audit snapshot — 2026-12-29

- **PR #61 — mobile first-screen usability:** branch `fix/cafe-pi-mobile-first-screen-2026-12-29`; source/test head `e72f88aa3dd893e8567236b5c0f4e3cb8b528ba3`; final documentation-inclusive PR head `4a0f3e182b60f6d35674ebb09d319b38057531b8`. All four required checks passed on that current PR head in [run 52571618556](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52571618556); focused Chromium ran 95 tests with 0 failures and uploaded [browser evidence artifact 18166437741](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52571618556/artifacts/18166437741). This is automated responsive-browser acceptance, not real-device or deployed-site acceptance.
- **PR #62 — reservation cancellation enforcement and legal notice:** branch `fix/cafe-pi-reservation-cancellation-window-2026-12-29`; current exact code/test head `3707cbc4f601fc060966b05829670818fc03ba9f`; [run 52577532111](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52577532111) is re-running the full Python/Chromium suite on that head. Style/compile/JavaScript, Bandit and locked dependency audit have passed. The preceding code head `04cd42b139c93e78c8941a624553573de5fe5e1b` passed 1,200 tests, 2 skipped, 0 failures in [run 52571489887](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52571489887). The latest follow-up removes the private late-fee field from local preview data and adds a regression assertion. Work moves the internal no-fee anchor to reservation creation time, removes obsolete public cancellation/refund settings and hides the late-fee percentage from public config while keeping manager edit access. No production settings or data were changed.
- **Owner decision recorded in Issue #52:** seven-day no-fee reservation cancellation is measured internally from the reservation record's creation date; the short notice and refund phone instruction appear only in Terms. The actual number remains an owner-supplied contact detail.
- Issue #52 now records PR #55's completed public tariff/Table 7 test coverage and the separate open mobile/cancellation PRs. The production customer journey, actual mobile devices, isolated test DB, payment and operational acceptance remain open.
- All PRs #58–#62 remain open and unmerged at this checkpoint. Merging and production deployment remain owner-controlled.
- **Integration warning:** these five candidates were independently built from the same `main` SHA. PR #59 and #62 both edit `wifiyar/services/reservations.py` and `site/pi-cafe-reservation/preview-data.js`; PR #59, #61 and #62 edit `tests/test_site_browser.py`; PR #58–#62 add overlapping top-of-file documentation in `STATUS.md` and/or `CHANGELOG.md`. The code hunks are mostly separate, but the documentation insertions can conflict. Integrate one PR at a time, refresh/rebase the remaining branches against the new `main`, resolve any conflicts, and rerun all four checks on each new exact head. Treat PR #60 as the final audit snapshot and refresh it after source-PR disposition.


Neither open PR is to be installed on the VPS before it is reviewed and merged through the protected-main process. The owner retains the merge decision.

## Live Cafe Pi evidence and limits

The repository acceptance log records the public site and portal/API as live. Read-only checks verified public configuration, seven public booking resources, the Table 7 chair selector, and server-calculated quotes for an individual chair and the whole table.

The CORS verification recorded in PR #58 is deliberately narrow: browser-context GET to public configuration and read-only OPTIONS checks for selected routes and origins. It is not a complete API security assessment and did not exercise login, POST, booking, payment or database mutation.

The live public configuration recorded in the acceptance log reports payments disabled and an empty online menu. The order page says online ordering is unavailable. Seeded price values are samples until approved; public quote success does not make them approved commercial tariffs.

The reservation acceptance log states that no real reservation submission, staff notification/approval/rejection, customer tracking, cancellation, expiry or capacity-restoration lifecycle was executed. No test reservation should be created in the production database. A separate test instance/database has not been evidenced.

## VPS and deployment evidence

The recorded production layout is:

- Application checkout: /opt/wifiyar
- Interpreter: /opt/wifiyar/venv/bin/python
- Environment file: /etc/wifiyar/wifiyar.env
- Database: /var/lib/wifiyar/wifiyar.db
- Environment: APP_ENV=production
- Previously reported schema version: 40

The last owner-confirmed deployed source SHA in STATUS.md and the execution logs is f852d7e535f66a6b20b47b50b4f04050fd4d3719. GitHub main is now 1a912e3a5f0dfe565c85a3e18002466b3556ee46. The post-f852 source merges and the latest main-to-VPS deployment have not been verified. The current VPS checkout SHA, dirty state, running service definitions, active environment identifiers and database migration version must therefore be re-read from the VPS before further operations.

The VPS purchase and SSH access are complete and must not be listed as procurement work again. The operating-system baseline, current deployed source, service health, HTTPS, restricted admin perimeter, backup/offsite configuration and independent restore still require evidence.

This audit session used GitHub repository access only; it did not have a remote SSH execution channel. No VPS command, production database operation, configuration change, deployment, migration, payment, router operation or staff-account creation was performed.

## Stage assessment

| Workstream | Assessment |
|---|---|
| Core backend, customer accounts, reservations and service modules | Substantially implemented; source is in main |
| Internet packages, tokens, accounting and RouterOS adapter | Software implemented; physical router acceptance remains |
| Cafe Pi website and public booking interface | Live and read-only checked; booking lifecycle is not accepted |
| Cashier, orders, staff, accounting and notifications | Software implemented; real operating workflow acceptance remains |
| Android client | Present in the repository with separate Android CI; physical device acceptance remains |
| GitHub CI and branch protection | Current main protection and PR checks verified |
| Latest six Cafe Pi/API findings | Implemented on open PR #59; not merged |
| CORS evidence | Narrow live checks recorded on open PR #58; not merged |
| VPS deployment | Prior deployment reported; current source/runtime SHA not reconciled |
| Real payment, physical router, customer devices and printer | Not accepted |
| Independent offsite restore and operational pilot | Not accepted |
| Formal release and go-live | Not completed |

## Ordered next work

### 1. Close the source-review boundary

- Review PRs #58, #59, #61 and #62 against their exact current heads and the audited main base. Resolve them sequentially; refresh remaining PR branches and rerun exact-head checks after every base change. Merge/update the PR #60 audit snapshot last, after the source-PR disposition is known.
- Keep each PR's four required checks tied to the exact head SHA.
- Obtain the owner's merge decision; do not bypass branch protection or deploy unmerged branches.
- After any merge, re-fetch main and record the new exact SHA before selecting a Beta candidate.

### 2. Complete Beta B0 — baseline and safe test boundary

- Select the intended Beta candidate from protected main after the reviewable PRs are resolved.
- **Source-supported staging path (not created or VPS-verified):** `wifiyar/config.py` reads `DB_PATH` and `BACKUP_DIR` from the environment; `db.connect(path)` creates the parent directory and enables SQLite WAL. The deploy templates run separate web and worker systemd units from an `EnvironmentFile`; the worker must run exactly once for each independent environment.
- A safe staging instance needs its own checkout/venv, web and worker units, environment file, loopback/VPN-restricted listener, `DB_PATH` such as `/var/lib/wifiyar-staging/wifiyar.db`, and distinct `BACKUP_DIR` such as `/var/lib/wifiyar-staging/backups`. Use `APP_ENV=production` with newly generated staging-only `SECRET_KEY` and `MASTER_KEY`, a fresh synthetic database, blank `PAYMENT_GATEWAY`, and no production router credentials, merchant ID, Telegram or webhook destinations. Do not copy the production database or point staging at production paths. If the watchdog is enabled, it also needs its own unit/timer and staging environment file.
- **Same-host web limitation:** `wifiyar/web_supervisor.py::gunicorn_command()` currently binds `127.0.0.1:8000` and its default liveness probe targets that port; `deploy/nginx.conf` also proxies to `127.0.0.1:8000`. A second web instance on the same VPS would therefore collide or be routed to production. Issue [#63](https://github.com/alwaysseezar-dot/WiFiYar/issues/63) tracks a backward-compatible configurable bind and matching health probe. Until that is implemented, same-host staging is blocked unless a separate network namespace/host is used.
- These are design requirements derived from current source/templates, not facts about the purchased VPS. First perform the read-only VPS inventory, confirm available resources/paths and firewall, and capture a recoverable baseline. Only then create isolated staging services under a separately approved change.
- Record the exact application SHA, open migrations, active services, production/test domains, router, sandbox gateway and printer.
- Identify or provision a separate test instance/database. Until this exists, reservation lifecycle and other write tests remain blocked; never use the live customer database for test records.
- Identify the backup and confirm it is recoverable before a deployment or migration.
- Keep GitHub source state, deployed VPS state and any manual server edits as separate recorded facts.

### 3. Complete VPS B1–B5

- Read the actual systemd units and verify WorkingDirectory, ExecStart, EnvironmentFile, APP_ENV and DB_PATH. Do not print secrets or the full environment file.
- Record Ubuntu/Python versions, patches, timezone/NTP, resources, disk/inodes, service account, file permissions, SSH access and provider/UFW firewall.
- Reconcile deployed code with the approved main SHA using a controlled deployment, backup and migration plan.
- Verify HTTPS, domain routing, admin/API perimeter, web/worker/watchdog health, independent outage alerting, backup/offsite copy and a full restore on a separate machine.
- Do not run a database-changing CLI command until the actual service checkout and database target are established.

### 4. Complete Cafe Pi B7 and the customer-facing backlog

- In the isolated test environment, exercise guest and signed-in journeys, room and Table 7 chair/whole-table booking, competing bookings, staff notification, approval/rejection, tracking, cancellation, expiry and capacity restoration.
- Verify cashier walk-ins, check-in/check-out, shifts, orders, kitchen/barista notifications, accounting journal and audit events.
- Resolve Issue #52 using owner-approved prices, content and business contact details; complete mobile and desktop acceptance on the deployed candidate.
- Do not invent menu items, tariffs, seller identity or contact details.

### 5. Complete B6 and B8–B11

- Accept the real MikroTik, private WireGuard path, API-SSL, HotSpot, limits, reconnect/reboot and real Android/iOS/Windows captive portal.
- Test Zarinpal sandbox, callbacks, retries, duplicate handling, reconciliation and sandbox refunds. Live merchant activation or a real transaction requires separate approval.
- Accept the physical printer and cashier shift/settlement behavior.
- Run a limited, monitored pilot; reconcile financial, reservation and internet usage records.
- Exercise rollback and obtain the owner's explicit go-live decision.

## Acceptance and reporting rules

- Mark an item PASS only with evidence from the exact environment and source version.
- Keep software CI, FakeRouterOS simulation, CHR virtual RouterOS, production VPS, physical router/device, payment sandbox/live, and printer evidence distinct.
- Use NOT RUN for work not attempted, BLOCKED where a prerequisite is unavailable, and FAILED only for an observed failure.
- A successful quote, public page load, CORS preflight, CI run, simulation or code merge is not equivalent to a completed customer transaction or production acceptance.
- Preserve the current owner requirement that production operations, payment activation, migrations and go-live are separately controlled.

## Primary records

- AGENTS.md and AI_WORKFLOW_PROTOCOL.md
- STATUS.md and CHANGELOG.md
- docs/SESSION_STARTUP_CHECKLIST_2026-12-29.md
- docs/BETA_MILESTONES_FA.md
- docs/CAFE_PI_ACCEPTANCE_EXECUTION_LOG_2026-12-29.md
- docs/HARDWARE_ACCEPTANCE_FA.md
- docs/SERVER_INSTALL_FA.md
- docs/ARCHITECTURE_SHARED_DB_FA.md
- docs/OPEN_ISSUES_REGISTER.md
