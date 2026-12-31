# WiFiYar and Cafe Pi — condensed roadmap

**Reviewed:** 2026-12-31  
**Source baseline:** main at ddcfdc8a811628745b446be78876cf04feea0f5e  
**Rule:** this is a navigation and priority summary, not a replacement for detailed acceptance checklists or live execution logs. Refresh live refs and evidence before marking anything complete.

## Current stage

**Late Alpha / Beta preparation. Not Beta-accepted and not approved for public go-live.**

The application source has a substantial integrated feature set and the collaboration/CI workflow is documented. The remaining risk is concentrated in source-to-VPS reconciliation, safe test isolation, real customer workflows and external/physical-system acceptance.

## Priority 0 — establish a trustworthy test and deployment baseline

- [ ] Re-run the approved read-only VPS preflight and establish the current service checkout, exact Git SHA, branch/detached state, tracked/untracked changes, interpreter, systemd units, environment identifiers, database path and schema.
- [ ] Reconcile the VPS checkout with the approved GitHub source. Preserve and inspect local changes before proposing any cleanup or deployment; do not overwrite or reset server state.
- [ ] Review database and backup filesystem permissions before real customer data is used.
- [ ] Provision or verify an isolated staging checkout, service account, environment, keys, synthetic database, backup path, worker lock and service units. Verify web/worker/watchdog isolation and health.
- [ ] Close Issue #63 only after the staging setup and isolation are verified on the VPS.
- [ ] Keep the existing private operations controller and least-privilege runner boundary; do not give the runner arbitrary shell or general sudo.

**Exit condition:** current runtime and data targets are known, source drift is understood, and a disposable test environment is demonstrably separate from production and preview-shared data.

## Priority 1 — Cafe Pi customer and staff acceptance

- [ ] Confirm owner-approved prices, hours, capacity and public commercial/contact content. Seeded prices are samples until explicitly approved.
- [ ] In isolated staging, test guest and authenticated reservation submission, including single-chair, multi-chair and whole-table bookings.
- [ ] Verify staff visibility/notification, approval and rejection, customer tracking/history, cancellation, expiry and exact capacity restoration.
- [ ] Test conflicts, overlapping intervals, adjacent half-hour boundaries, concurrent requests, walk-in allocation and whole-table/chair mutual exclusion.
- [ ] Test cashier check-in/checkout, elapsed-time charges, cash/card settlement, accounting journal, food orders, kitchen/barista queue, shifts, permissions and audit events.
- [ ] Complete mobile and desktop customer-journey acceptance on real devices; close Issue #52 only with the required evidence.

**Safety boundary:** do not submit test bookings to the production database. Do not enable payments or perform real charges/refunds as a test.

## Priority 2 — security, payment and recovery gates

- [ ] Verify admin perimeter, HTTPS, cookies, CSRF, rate limits, lockouts, roles/permissions, audit integrity and secret recovery in the intended test environment.
- [ ] Configure a payment-provider sandbox and test success, failure, cancellation, timeout, delayed/duplicate callbacks, retries, refunds and reconciliation.
- [ ] Create and inspect backups; configure offsite storage; restore to a separate machine with the required keys; verify accounts, balances, reservations, orders and audit integrity.
- [ ] Verify alerts, Worker/watchdog behavior, controlled service restarts, reboot recovery and idempotency after interruption.

## Priority 3 — physical network and café acceptance

- [ ] Record the actual MikroTik hAP ax³ model and RouterOS Stable version.
- [ ] Validate WireGuard, private routing, API-SSL certificate validation/pinning, hotspot lifecycle, reconnects and recovery on the real router.
- [ ] Test captive portal on real Android, iOS and Windows devices and measure real Wi-Fi/DNS/throughput behavior.
- [ ] Test the actual printer, retry/duplicate-print prevention, cashier shift close and physical workflow.
- [ ] Run a limited, explicitly approved pilot and reconcile reservations, internet usage, orders, alerts and cash/card totals.

## Parallel workstream — Cafe Pi website designs

The live source review found these open PRs; their status must be refreshed before acting:

| PR | Workstream | Recorded state at review |
|---|---|---|
| [#73](https://github.com/alwaysseezar-dot/WiFiYar/pull/73) | Three-slot design-switch baseline | Draft; open |
| [#74](https://github.com/alwaysseezar-dot/WiFiYar/pull/74) | Luxe Shamseh design 1, stacked on #73 | Draft; open |
| [#75](https://github.com/alwaysseezar-dot/WiFiYar/pull/75) | Three independent visual systems | Draft; open; candidate source and browser evidence on its branch |
| [#76](https://github.com/alwaysseezar-dot/WiFiYar/pull/76) | Focused public-site CI and design handoff docs | Open; not merged at review |

- [ ] Review the latest PR #75 candidate and its exact source provenance; do not assume the draft is owner-approved or production-ready.
- [ ] Preserve the three supplied designs intact. Use an isolated wrapper/switcher; no design mixing, layout rewriting or shared CSS leakage.
- [ ] Keep preview deployment and preview-only infrastructure in the private operations/preview boundary. No production deployment is authorized by design review.
- [ ] Visually compare each design at documented desktop and mobile widths; obtain owner acceptance before promoting any implementation.

## Required delivery gates

| Gate | Required evidence | Current disposition |
|---|---|---|
| Source/CI | Current main SHA; four required PR checks on exact candidate SHA | CI policy exists; refresh exact run per PR |
| VPS baseline | Current checkout, services, safe env identifiers, DB/schema and permissions | Partial/read-only evidence; source reconciliation pending |
| Isolated staging | Separate checkout, DB, keys, services and verified health | Not established |
| Cafe Pi lifecycle | Full reservation-to-cancellation journey in isolated staging | Not accepted |
| Payments | Provider sandbox and transaction reconciliation | Blocked; last recorded payments disabled |
| Backup/recovery | Offsite backup and successful separate-machine restore | Pending |
| Router/network | Real hAP ax³, RouterOS Stable, WireGuard and real client devices | Not accepted |
| Printer/POS | Physical print and cashier/shift acceptance | Not accepted |
| Pilot/go-live | Owner-approved pilot, reconciled operations and explicit go-live decision | Not authorized |

## Working rules

- Main is protected; work on task-specific branches and reviewed PRs.
- Before any change, read live AGENTS.md, AI_WORKFLOW_PROTOCOL.md, STATUS.md, the relevant execution log and acceptance tracker.
- Test changed behavior only by default; inspect and report the exact selected/excluded test modules before every CI run. Reserve full-suite validation for integration milestones or release candidates.
- Keep completed, pending, blocked, failed, skipped and not-run items distinct. Cite exact commit SHA and evidence.
- Never deploy, migrate, reset data, activate payments, operate a router, or conduct a live pilot without the appropriate explicit authorization.
- Update the relevant status, changelog and execution record when a milestone or acceptance state actually changes.

## Authoritative detailed trackers

- [Beta milestones](BETA_MILESTONES_FA.md)
- [Cafe Pi live acceptance](CAFE_PI_ACCEPTANCE_EXECUTION_LOG_2026-12-29.md)
- [Same-host staging design](STAGING_SAME_HOST_FA.md)
- [Staging execution log](STAGING_SAME_HOST_EXECUTION_LOG_2026-12-30.md)
- [CI testing policy](CI_TESTING_POLICY.md)
- [Hardware acceptance](HARDWARE_ACCEPTANCE_FA.md)
- [Session startup checklist](SESSION_STARTUP_CHECKLIST_2026-12-29.md)
