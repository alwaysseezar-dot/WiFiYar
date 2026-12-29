# Cafe Pi live acceptance — execution log and remaining test plan

**Date of checkpoint:** 2026-12-29  
**Public site:** https://cafe-pi.ir/  
**Portal/API:** https://portal.cafe-pi.ir/api/v1  
**Purpose:** retain verified live-site evidence and the exact unfinished reservation/operational acceptance work. This is not a go-live approval.

## Environment and seed record

The VPS web service uses `APP_ENV=production`, project directory `/opt/wifiyar`, interpreter `/opt/wifiyar/venv/bin/python`, and database `/var/lib/wifiyar/wifiyar.db`. Its systemd unit reads `/etc/wifiyar/wifiyar.env`. Interactive SSH sessions do not automatically inherit that file; it must be explicitly loaded before running CLI commands that need the production environment.

The first `seed-pi-cafe` invocation from a temporary checkout did not have the service environment loaded. It selected the temporary checkout's development database and failed before the seeder ran. The production database was not affected by that first attempt. The later invocation used the production environment and the intended `/opt/wifiyar` checkout.

The seed command reported **9 resources created**. This means **7 public online booking resources** (`s1`–`s7`) plus **2 walk-in-only resources** (`mid-seat`, `mid-table`); it does not mean there are 9 online booking choices. Seeded prices are samples and must be replaced with owner-approved prices before normal commercial operation.

## Verified live results

| Area | State | Evidence |
|---|---|---|
| Public configuration | **PASS** | `/api/v1/public/config` returned seven public resources, nine price rules, `chair_booking_enabled=1`, `payments_enabled=false`, and Cafe Pi's configured booking hours/policies. |
| Daily availability | **PASS** | `/api/v1/public/day?date=2026-12-29` returned the seven public resources and 13 numbered chair records for table `s7`. |
| Floor plan and cards | **PASS** | Browser inspection of the public website displayed seven floor-plan pins, seven room/table cards, and the half-hour availability grid. Peak-rate periods were visually marked. |
| Chair-selection interface | **PASS** | Opening table 7 and selecting a future slot exposed chair buttons 1–13. Continue stayed disabled until a chair was selected. Whole-table reservation remained available as a separate choice. |
| One-chair quote | **PASS** | A read-only quote for one chair returned `valid=true`, `available=true`, 40,000 toman/hour, and `needs_approval=true`. |
| Whole-table quote | **PASS** | A read-only quote for all 13 chairs returned `valid=true`, `available=true`, 1,500,000 toman/hour, and `needs_approval=true`. |
| Side effects during those tests | **PASS — none observed** | The browser and quote tests stopped before submitting a reservation. No reservation or payment record was created by these checks. |

The quote checks used a future 10:00 Asia/Tehran slot on 2026-12-30. These are quote validations only; they do not prove reservation creation, approval, cancellation, or payment.

## Live cross-origin API acceptance — 2026-12-29

**Result: PASS for the tested origins and endpoints.** This is live runtime evidence, not a code change or a full API/security audit.

| Check | Result | Evidence |
|---|---|---|
| Browser request from `https://cafe-pi.ir` to the configured API | **PASS** | The page's `config.js` resolved `API_BASE=https://portal.cafe-pi.ir/api/v1`. A browser-context GET to `/public/config` with the custom `X-Wifiyar-Device` header completed with HTTP 200 and valid JSON; no CORS/preflight error was reported. |
| Read-only preflight for approved origin — `/public/config` | **PASS** | OPTIONS returned HTTP 200 and `Access-Control-Allow-Origin: https://cafe-pi.ir`. |
| Read-only preflight for approved origin — `/customer/credit` | **PASS** | OPTIONS returned HTTP 200 and the same exact allow-origin value. |
| Required request headers | **PASS** | Response allowed `Content-Type, Idempotency-Key, If-None-Match, Authorization, X-Wifiyar-Device`; methods were `GET, POST, OPTIONS`; `Vary: Origin` and `Access-Control-Max-Age: 600` were present; `ETag` was exposed. |
| Untrusted origin — `https://evil.example` | **PASS** | OPTIONS returned HTTP 200 but no `Access-Control-Allow-*` headers, including no allow-origin header. A browser therefore cannot use this response to authorize cross-origin access. |
| Credentialed cross-origin cookies | **PASS — not enabled** | `Access-Control-Allow-Credentials` was absent. The customer API is designed for bearer-token requests, not cross-origin session cookies. |
| Side effects | **PASS — none observed** | Checks used GET/OPTIONS only. No POST, login, reservation, payment, or database mutation was attempted. |

The source inspected on `main` SHA `1a912e3a5f0dfe565c85a3e18002466b3556ee46` restricts response headers to configured `SITE_ORIGINS` for the public and bearer-token customer API in `wifiyar/web/__init__.py`. Regression coverage is present in `tests/test_site_public_api.py` for the configured origin, an unapproved origin, and preflight headers. The live checks confirm the deployed behavior for the specific origin/routes above; they do not prove every API route or every deployment setting.

**Preview-mode check:** the HTML contains a preview notice element, but live HTTPS browser inspection confirmed `window.CAFE_PREVIEW_MODE` is falsy/undefined, `#previewNotice` remains hidden and invisible, and `API_BASE` is `https://portal.cafe-pi.ir/api/v1`. The repository's `preview-data.js` exits immediately on non-`file:` protocols; its local preview shim is not active on the deployed HTTPS site. This resolves the apparent notice/API mismatch. It does **not** establish a separate test database: the documented VPS service still points to `APP_ENV=production` and `/var/lib/wifiyar/wifiyar.db`. Do not submit a test booking until an isolated target is identified and verified.

## Important current limitations

- `payments_enabled=false`: no payment gateway is configured for this live environment. Payment acceptance is blocked until a sandbox gateway is configured. Do not initiate a real charge as a test.
- The current seeded prices are samples, not final owner-approved Cafe Pi prices.
- The reservation form's actual submit path has **not** been exercised. Do not claim that a customer can complete a booking yet.
- No real reservation, approval/rejection, expiry, cancellation, or availability-release lifecycle has been verified.
- A successful quote with `needs_approval=true` does not prove that the manager notification or approval action works.

## GitHub source correction and CI checkpoint

- Repository: `alwaysseezar-dot/WiFiYar`.
- Pull request: [#51](https://github.com/alwaysseezar-dot/WiFiYar/pull/51). Base branch main; base SHA `b4fe2fdf0f16d3cbaacd134b67cf78391af50626`.
- Exact source candidate tested: `09716b0c112cf4711b310177223a0fe395b01d19`.
- The module dispatch guard now follows the `seed_pi_cafe()` definition. The new subprocess regression exercises the supported invocation with an isolated temporary database, checks seven public resources plus two walk-in-only resources, then runs the command again to verify no duplicates.
- **PASS:** Actions run [52487925370](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52487925370) completed successfully on that exact SHA. The changed-path selector chose `tests.test_cli_developer` and `tests.test_documented_commands`; 4 tests passed in 1.347 seconds. Static/style/compile/website JavaScript, Bandit and locked dependency audit all passed. Full-suite fallback and Chromium were intentionally skipped.
- **Subsequently merged:** the CLI module-entry fix and its subprocess regression were included in consolidated PR [#55](https://github.com/alwaysseezar-dot/WiFiYar/pull/55), squash commit `36291f2becc90baa7504d019e5e1efc54aababc9`. The consolidated candidate passed [run 52523821529](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52523821529), including the complete Python/Chromium suite (1,199 tests, 2 skipped, 0 failures). The earlier VPS-local hotfix is not evidence that the new GitHub source was deployed. No deployment, live migration, real booking, router action, or payment was performed by this source correction.

## Remaining acceptance work — execute in this order

### A. Real reservation lifecycle

- [ ] Submit a clearly identified test guest reservation for one room using reserved/fake test contact data, after confirming the intended DB is the test target.
- [ ] Submit a one-chair reservation at table 7.
- [ ] Submit a multi-chair reservation at table 7.
- [ ] Submit a whole-table reservation and verify the resulting status and requested seat numbers.
- [ ] Confirm each test request appears in the staff reservation panel.
- [ ] Confirm the staff Telegram notification arrives, if the notification channel is configured.
- [ ] Approve one request and verify the customer-facing status.
- [ ] Reject another request and verify the customer-facing status and release of availability.
- [ ] Verify guest reservation tracking with the required reservation code and phone.
- [ ] Verify account reservation history for an authenticated customer.
- [ ] Cancel a reservation through the supported customer path and confirm the seat/time becomes available again.
- [ ] Verify the pending-reservation hold/expiry behavior and the resulting customer/staff status.

### B. Availability, allocation, and race conditions

- [ ] Attempt to reserve the same chair twice for overlapping times; the second request must be rejected.
- [ ] Reserve different chairs at the same time; independent chair allocations must work.
- [ ] Verify a whole-table booking conflicts with every individual chair booking.
- [ ] Verify a chair booking conflicts with a whole-table booking.
- [ ] Test overlapping intervals at half-hour boundaries and adjacent slots.
- [ ] Send two concurrent requests for the same chair; only one may succeed.
- [ ] Verify walk-in allocation and online reservations cannot occupy the same physical capacity.
- [ ] Verify cancellation, rejection and expiry each restore only the capacity they release.

### C. Customer journey and browser coverage

- [ ] Register a customer, log in, log out, and re-enter.
- [ ] Complete a guest reservation without creating an account.
- [ ] Verify reservation details, contact fields, status, tracking, history and cancellation.
- [ ] Verify the existing owner decision: phone confirmation/OTP must not be imposed on reservation contact details.
- [ ] Exercise desktop and mobile layouts, including room selection, table 7 chair selection, errors and confirmation.

### D. Staff, cashier, café and accounting

- [ ] Test staff notification and approve/reject actions from the intended staff workflow.
- [ ] Test cashier walk-in seating for a single middle-table chair, several chairs and the complete table.
- [ ] Test room/table check-in and checkout, elapsed-time calculation and final charge.
- [ ] Test customer debt, cash/card settlement and the accounting journal/report.
- [ ] Test online food order, cashier order, kitchen/barista queue and staff notification.
- [ ] Verify permissions for cashier, manager, owner and Developer where applicable.
- [ ] Verify audit entries for approval, rejection, cancellation, check-in, checkout and financial corrections.

### E. Payment sandbox — currently blocked

- [ ] Configure a payment gateway sandbox and verify `payments_enabled=true` only in the intended test environment.
- [ ] Test success, failure, user cancellation, browser close, timeout and delayed callback.
- [ ] Test duplicate callback and repeated payment attempts; no duplicate charge or credit may be created.
- [ ] Verify amount/currency against the reservation quote and server-side amount.
- [ ] Test payment retry and sandbox refund.
- [ ] Reconcile reservation/order/wallet records with the sandbox transaction report.

**Boundary:** any live merchant activation, real low-value transaction, refund or settlement test requires separate owner approval and an agreed reversal procedure.

### F. Server, recovery, security and alerts

- [ ] Verify Web, Worker and Watchdog health independently.
- [ ] Restart Web and Worker in the test window; confirm no duplicate reservation, payment, sale or notification occurs.
- [ ] Reboot the VPS in a controlled maintenance window and verify service recovery.
- [ ] Create a database backup, inspect its manifest, and restore it on a separate test machine.
- [ ] Verify an off-site copy exists and is recoverable; a backup on the same VPS is not enough.
- [ ] Test Telegram/webhook alert delivery and recovery after temporary network failure.
- [ ] Recheck admin/API access restrictions, HTTPS and audit integrity.

### G. Real network and physical acceptance

- [ ] Verify the actual MikroTik model/RouterOS release and the secured VPS-to-router tunnel.
- [ ] Test hotspot redirect/captive portal on real Android, iOS and Windows devices.
- [ ] Test RouterOS user/profile creation, time/data/speed/device limits, disconnect, reconnect and router reboot.
- [ ] Test 10 concurrent real client devices and measure DNS, captive portal, packet loss and throughput.
- [ ] Test the actual printer, retry behavior, duplicate-print prevention and cashier shift close.
- [ ] Run a limited staff/customer pilot and reconcile reservations, orders, internet usage, alerts and cash/card totals each day.

## Acceptance rule

Only mark a row PASS after collecting evidence for the exact environment and operation. Mark unattempted work **NOT RUN**, unavailable dependencies **BLOCKED**, and simulations separately from real router/phone/payment/printer tests. A successful CI run, UI preview or quote is not a substitute for a completed customer transaction.

**Next action (BLOCKED — safe target not established):** first identify or provision a separate test instance/database and verify its service `WorkingDirectory`, interpreter, `APP_ENV`, `DB_PATH`, and deployed code SHA. The recorded VPS service points to `APP_ENV=production` and `/var/lib/wifiyar/wifiyar.db`; no isolated staging/test database has been evidenced. The browser's preview-mode notice is not sufficient proof of isolation. Do not create a test booking in the production database. Once an isolated target is confirmed, execute section A with reserved fake contact details, verify staff notification/approval/rejection, then cancel and confirm availability restoration; do not enable or attempt a real payment.
