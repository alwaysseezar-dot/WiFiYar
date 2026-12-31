# WiFiYar and Cafe Pi — project overview

**Reviewed:** 2026-12-31  
**Canonical source:** [alwaysseezar-dot/WiFiYar](https://github.com/alwaysseezar-dot/WiFiYar)  
**Canonical branch:** protected main  
**Live source SHA at review:** ddcfdc8a811628745b446be78876cf04feea0f5e  
**Application version identifier:** alpha-7.2.0 (historical identifier; no new release or tag is implied).

## What the project is

WiFiYar is a centrally hosted Python/Flask platform for café/coworking operations and MikroTik hotspot management. A shared backend and SQLite database serve the public website, customer portal, staff/admin panel, cashier/POS, background worker, staff messaging integration and Android client.

The two main product areas are:

1. **Internet operations:** customer accounts, hotspot access, vouchers/tokens, plans and limits, session accounting, RouterOS synchronization, alerts and reporting.
2. **Cafe Pi operations:** public information and reservations, rooms/tables/chairs, customer accounts, cashier and orders, kitchen/barista workflow, shifts, payments/refunds, accounting, staff roles and notifications.

The intended router target is MikroTik hAP ax³ using RouterOS Stable. Router access is intended to travel over a private WireGuard path with secured RouterOS API-SSL; RouterOS management APIs must not be exposed publicly.

## What is established

- Protected GitHub main is the canonical application source. The live SHA above is the source reference for this review; always query GitHub again before work.
- The Alpha 9 source integration and later owner fixes are present in the current mainline history.
- The repository has a documented collaboration protocol, focused-test policy, execution logs and ordered Beta acceptance plan.
- A VPS and public Cafe Pi domains exist. The last recorded application deployment was b4fe2fdf0f16 (reported 2026-12-30); this is not a fresh verification of the current VPS checkout.
- The private WiFiYar-ops repository is the operations controller for the existing VPS runner and read-only diagnostics. Keep it separate from the public application source.
- The public Cafe Pi site and portal/API were previously inspected read-only. Seven public booking resources and table-7 chair selection/quotes were observed; this is not proof of a completed reservation lifecycle.

## What is not established

- Beta acceptance, production readiness, public go-live or a new release.
- Current VPS source SHA/dirty state reconciled to GitHub main.
- An isolated staging application and synthetic database.
- Full reservation lifecycle acceptance (submission, staff notification, approval/rejection, tracking, cancellation, expiry and capacity restoration).
- Payment sandbox acceptance; the last recorded live configuration had payments disabled.
- Physical hAP ax³/RouterOS and real-device captive-portal acceptance.
- Independent offsite backup restoration, physical printer acceptance and a real customer/staff pilot.

A green CI run, a merged PR, a successful quote, a preview, or a read-only VPS health check is not a substitute for these gates.

## Project boundaries

- **WiFiYar application:** source code, application configuration, tests and application documentation belong in this repository.
- **VPS operations:** the private WiFiYar-ops repository owns the controlled runner, operational helpers and operational execution records.
- **Cafe Pi design previews:** preview-only code, assets, preview deployment, configuration and data remain isolated from WiFiYar production and must not be merged into the application unless the owner explicitly approves a production integration.
- The currently documented preview reservation path can reach the shared WiFiYar database while payments are disabled. Do not call it isolated staging or reset its data without verifying the actual target and data effects.
- The three original Cafe Pi design systems must remain visually and behaviorally intact when presented through a switcher. Do not simplify, rewrite, mix or redesign their original implementations.

## Where to look next

- [Current status](../STATUS.md) — latest source/deployment checkpoint and open decisions.
- [Project roadmap](PROJECT_ROADMAP.md) — prioritized remaining work and acceptance gates.
- [AI collaboration workflow](AI_COLLABORATION_WORKFLOW.md) — session resumption, branch/PR discipline and handoffs.
- [Beta milestones](BETA_MILESTONES_FA.md) — ordered operational acceptance.
- [Cafe Pi acceptance log](CAFE_PI_ACCEPTANCE_EXECUTION_LOG_2026-12-29.md) — evidence and unfinished customer journey tests.
- [CI testing policy](CI_TESTING_POLICY.md) — focused CI and milestone testing.
- [VPS operations bridge](GITHUB_VPS_OPERATIONS_BRIDGE.md) — controlled read-only VPS diagnostics.
