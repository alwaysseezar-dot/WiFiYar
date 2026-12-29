# WiFiYar project audit and Beta handoff

**Audit date:** 2026-12-29  
**Repository:** alwaysseezar-dot/WiFiYar  
**Canonical branch:** main  
**Exact protected-main SHA at final integration checkpoint:** `fc8a8020391db958a64f091045f6cb32732bc42b`  
**Application version identifier:** `alpha-7.2.0`  
**Branch protection:** enabled; four required PR checks  
**Purpose:** record the product architecture, completed source integration, current live/deployment evidence boundaries, project stage and ordered Beta work.

## Executive assessment

WiFiYar is an integrated café/coworking and MikroTik hotspot management platform. The four remaining source/documentation changes in this integration sequence have now been resolved in order: CORS acceptance (#58), six owner findings (#59), mobile first-screen UX (#61), and cancellation enforcement/Terms alignment (#62). The final protected `main` ref is `fc8a8020391db958a64f091045f6cb32732bc42b`.

**Current stage: late Alpha software baseline / Beta preparation.** The completed source merges and green CI do not mean Beta operational acceptance, VPS deployment reconciliation, production readiness, formal release or go-live. The application identifier remains `alpha-7.2.0`; no new Git tag or GitHub Release was created.

## Product and architecture

The system is one centrally hosted Python/Flask application with a SQLite WAL database and a single background Worker. The public site, customer portal, staff/admin panel, cashier, Android client, staff messaging bot and accounting integration are clients of the same backend/API. The VPS is intended as the permanent host; a café workstation is a browser client rather than a required application server.

The product has two connected operating areas:

1. **Internet and MikroTik operations:** customer accounts, plans, vouchers/tokens, hotspot authentication, time/data/speed/device limits, session accounting, disconnection, RouterOS reconciliation, alerts and reporting.
2. **Cafe Pi and coworking operations:** public booking, room/table/chair allocation, customer accounts and wallet, cashier/POS, food orders, kitchen/barista queue, shifts, payments/refunds, accounting, staff permissions and notifications.

The central architecture is documented in `docs/ARCHITECTURE_SHARED_DB_FA.md` and `README_FA.md`. Router access is intended to use a private WireGuard path and secured RouterOS API-SSL; the RouterOS API must not be exposed publicly.

## Final source integration record

| PR | Scope | Merged commit | Exact validated source head | CI evidence |
|---|---|---|---|---|
| #58 | Read-only Cafe Pi CORS evidence | `18fe95766210bc7523c59bf4a1b31f652c870818` | `b5ccde4abaf3c4caf454b789d6f843567b148037` | [Run 52544467763](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52544467763), all four required jobs passed |
| #59 | Six Cafe Pi/API owner findings | `9b610a212c98e7f0f3f619c7a0a2745301f407d9` | `64086fdef1f9b5b4fb701e0b5c7d710b4dc851e4` | [Run 52590456155](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52590456155), all four jobs passed; 25 modules / 324 tests / 0 failures |
| #61 | Mobile first-screen usability | `91d41b50d19d52874acf60d7836924946112928c` | `fd9540360c56480b0ceeb591733b1f95ff4ff552` | [Run 52591944479](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52591944479), all four jobs passed; browser artifact [18173963270](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52591944479/artifacts/18173963270) |
| #62 | Owner-approved cancellation window, Terms-only notice, public settings cleanup | `fc8a8020391db958a64f091045f6cb32732bc42b` | `8cc52eedc7a1e9dc6a69c00f345f36669ee9b9b4` | [Run 52593958441](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52593958441), all four jobs passed; full suite 1,208 tests / 2 skipped / 0 failures; browser artifact [18177930083](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52593958441/artifacts/18177930083) |

Each branch was refreshed onto the then-current protected main before its exact-head checks and merge. Shared files were combined deliberately rather than treating the original sibling branches as independent mergeable snapshots.

### What the integrated source changes cover

- **PR #58:** narrow live-browser evidence for the Cafe Pi origin, public config GET and selected OPTIONS preflights. It is not a full API security assessment.
- **PR #59:** Table 7 first seed enables chair sales only if no saved owner choice exists; an explicit disabled setting is preserved. Whole-table mode is enforced in cashier flow and availability requires all 13 chairs when chair sales are disabled. Telegram instructions include `/myid` and `TELEGRAM_STAFF_MAP`; webhook guidance is corrected; `accounting:write` is documented; unexpected `link_put` errors use the generic request-ID 500 path while SQLite uniqueness conflicts map to 409.
- **PR #61:** mobile layout restores welcome text and booking/menu actions, scrollable second-row navigation, date heading and alternate-date ordering. Automated browser coverage includes 320px and 360px viewports. Real-device and deployed-site acceptance remains open.
- **PR #62:** internal customer cancellation fee timing now uses the persisted reservation creation timestamp, not the visit start. The approved customer-facing notice is limited to the short seven-day no-fee line and the refund phone instruction in the legal Terms section; the internal anchor is not disclosed. Obsolete `cancel_free_minutes`/`refund_text` public settings are retired, and the late-fee percentage stays out of public configuration while manager-side controls remain available. Existing stored rows do not require a schema migration.

## Remaining review/documentation pull request

- PR [#60](https://github.com/alwaysseezar-dot/WiFiYar/pull/60) is the final documentation-only project audit/Beta handoff update. It is being refreshed against the completed `main` and will be merged last after its own exact-head required checks pass.
- Issue [#52](https://github.com/alwaysseezar-dot/WiFiYar/issues/52) remains open for customer-facing Cafe Pi content, approved commercial details, deployed-site and real-device acceptance, and complete customer journey acceptance.
- Issue [#63](https://github.com/alwaysseezar-dot/WiFiYar/issues/63) remains open for configurable web bind and matching health probe required before running parallel staging web services on the same host.

## Live Cafe Pi evidence and limits

The recorded live acceptance evidence confirms the public Cafe Pi site and portal/API were read-only inspected. The evidence includes public configuration, seven bookable resources, Table 7 chair selection and server-calculated quote checks. The CORS checks recorded through PR #58 used GET and OPTIONS only, including an allowed Cafe Pi origin and a denied origin. They did not exercise login, POST, booking, payment or data mutation.

The last recorded live public configuration reported `payments_enabled=false` and an empty online menu; the ordering page reported online ordering unavailable. Those are the previously recorded observations, not a fresh post-merge operational probe. Seeded price values remain samples until approved by the owner.

No real customer reservation submission and full lifecycle has been accepted in an isolated environment: staff notification/approval/rejection, customer tracking, cancellation/refund, expiry and capacity restoration remain open. A separate test instance/database has not been evidenced. **Do not create test reservations or payment transactions in the production database.**

## VPS and deployment evidence

The last recorded VPS layout is:

- Application checkout: `/opt/wifiyar`
- Interpreter: `/opt/wifiyar/venv/bin/python`
- Environment file: `/etc/wifiyar/wifiyar.env`
- Database: `/var/lib/wifiyar/wifiyar.db`
- Environment: `APP_ENV=production`
- Previously reported schema version: 40

The last owner-confirmed deployed source SHA in the existing status and execution records is `f852d7e535f66a6b20b47b50b4f04050fd4d3719`. It is historical evidence, not confirmation of the current VPS checkout. The current deployed SHA, dirty state, service definitions, active environment identifiers, database path and schema must be re-read from the VPS before any deployment or data operation.

The VPS purchase and SSH access are complete and must not be listed as procurement work again. The OS baseline, patch/resource inventory, current code reconciliation, service health, HTTPS, admin perimeter, backup/offsite setup and independent restore still require evidence.

This integration work used GitHub repository access and did not run remote SSH commands. No VPS command, production database operation, configuration change, migration, deployment, payment activation, router operation, printer acceptance, live booking/refund or staff-account creation was performed.

## Staging and test-data boundary

Source supports explicit `DB_PATH` and `BACKUP_DIR` overrides, and deploy templates define separate web and worker services. This establishes a design path for isolation, not an existing staging server.

A safe staging instance needs a separate checkout/venv, environment file, web and worker units, unique database and backup paths, fresh synthetic data, distinct application keys and a single worker for that instance. It must have no production merchant, router, webhook or Telegram credentials; `PAYMENT_GATEWAY` should be blank. If the watchdog is enabled, it also needs a separate unit/timer and environment.

**Same-host web blocker:** the current web supervisor and Nginx example use loopback port 8000. A second web service on the same VPS can collide with or route to production unless bind and liveness-probe configuration are made independently configurable or separate network isolation is used. Issue #63 tracks the source change. Staging has not been created or verified.

## Project stage assessment

| Workstream | Current assessment |
|---|---|
| Core backend, accounts, plans, reservations and service modules | Substantially implemented; source integrated into protected main |
| Cafe Pi Table 7 chair/whole-table behavior and mobile first-screen improvements | Source merged; automated regression checks passed; deployed/mobile real-world acceptance remains |
| Owner cancellation rule and Terms copy | Source merged; exact-head full Python/Chromium CI passed; production workflow remains unaccepted |
| CORS | Selected read-only live checks recorded; not a full API audit |
| Cashier, orders, staff, accounting and notifications | Software present; complete real operating workflow acceptance remains |
| Android client | Present in repository with separate Android CI; physical device acceptance remains |
| RouterOS adapter and hotspot logic | Software present; physical router, WireGuard and live captive-portal acceptance remains |
| Payment flow | Live config previously recorded payments disabled; sandbox and reconciliation acceptance remain |
| Printer and physical cashier workflow | Not accepted |
| VPS deployment | Previous deployment reported; current source/runtime SHA not reconciled |
| Separate staging database | Not evidenced; issue #63 is a same-host web blocker |
| Offsite backup and independent restore | Not accepted |
| Formal release, monitored pilot and go-live | Not completed |

## Ordered next work

### 1. Finish the source/documentation review boundary

- Complete PR #60 as the final documentation-only PR after it is refreshed against `fc8a8020391db958a64f091045f6cb32732bc42b` and its four required checks pass on the exact final head.
- After that merge, re-fetch protected main and record its resulting SHA. Do not assume the documentation merge is a release or a deployment.

### 2. Complete Beta B0 — baseline and safe test boundary

- Read-only inventory the real VPS: OS/version/patches, resources, firewall, service units, deployed SHA, active environment paths, database path/schema, backups and HTTPS. Do not reveal secret values.
- Select the Beta candidate only after the source integration and final documentation merge; record the exact SHA and migrations.
- Establish an independent synthetic test database and service environment. Until this exists, keep write acceptance blocked and never use the live customer DB.
- Resolve or safely work around issue #63 before creating same-host staging; use separate network isolation/host if configurable bind is not available.
- Capture a recoverable baseline before any server-side update or migration.

### 3. Complete VPS B1–B5

- Verify systemd WorkingDirectory, ExecStart, EnvironmentFile, `APP_ENV` and `DB_PATH` for web/worker/watchdog; ensure there is exactly one worker per environment.
- Record Ubuntu/Python versions, resources, storage, SSH/service account permissions and provider/UFW firewall.
- Reconcile the deployed checkout with the owner-approved protected-main SHA using a controlled backup/deployment/migration plan.
- Verify HTTPS, admin/API perimeter, service health, independent outage alerting and backup/offsite copy.
- Perform a complete restore on a separate machine and record observed RPO/RTO before accepting recovery.

### 4. Complete Cafe Pi B7 and issue #52

- In isolated staging, exercise guest/signed-in booking, room and Table 7 chair/whole-table booking, concurrent bookings, notification/approval/rejection, tracking, cancellation, expiry and capacity restoration.
- Verify cashier walk-ins, check-in/check-out, shifts, orders, kitchen/barista notifications, accounting journals and audit events.
- Complete site/mobile/desktop acceptance on the intended deployed candidate using owner-approved tariffs, menu and seller/contact details. Do not invent prices or business identity details.

### 5. Complete B6 and B8–B11

- Accept the real MikroTik, private WireGuard path, API-SSL, HotSpot, usage limits and reconnect/reboot reconciliation.
- Exercise payment sandbox callbacks, retries, duplicate handling, reconciliation and refunds. Any live merchant activation or real transaction needs separate owner approval.
- Accept the physical printer and cashier settlement behavior.
- Run a limited monitored pilot; reconcile financial, reservation and internet usage records.
- Exercise rollback and obtain the owner's explicit go-live decision.

## Acceptance and reporting rules

- Mark PASS only with evidence from the exact environment and source version.
- Keep software CI, FakeRouterOS simulation, CHR virtual RouterOS, production VPS, physical router/device, payment sandbox/live and printer evidence distinct.
- Use NOT RUN for unattempted work, BLOCKED when a prerequisite is unavailable, and FAILED only for an observed failure.
- A code merge, successful quote, public page load, CORS preflight, CI run or simulation is not a completed customer transaction or production acceptance.
- Production operations, payment activation, migrations and go-live remain separately controlled.

## Primary records

- `AGENTS.md` and `AI_WORKFLOW_PROTOCOL.md`
- `STATUS.md` and `CHANGELOG.md`
- `docs/SESSION_STARTUP_CHECKLIST_2026-12-29.md`
- `docs/BETA_MILESTONES_FA.md`
- `docs/CAFE_PI_ACCEPTANCE_EXECUTION_LOG_2026-12-29.md`
- `docs/CAFE_PI_CANCELLATION_EXECUTION_LOG_2026-12-29.md`
- `docs/HARDWARE_ACCEPTANCE_FA.md`
- `docs/SERVER_INSTALL_FA.md`
- `docs/ARCHITECTURE_SHARED_DB_FA.md`
- `docs/OPEN_ISSUES_REGISTER.md`
