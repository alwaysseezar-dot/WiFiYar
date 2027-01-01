# Test groups

Run bounded feature suites by their domain entrypoint instead of selecting a
broad test directory or invoking unrestricted discovery.

## Common development commands

```bash
python tools/run_bounded_tests.py --plan tests.groups.identity
python tools/run_bounded_tests.py --run tests.groups.identity

python tools/run_bounded_tests.py --plan tests.groups.reservation_lifecycle
python tools/run_bounded_tests.py --run tests.groups.reservation_lifecycle

python tools/run_bounded_tests.py --plan tests.groups.floor_seating
python tools/run_bounded_tests.py --run tests.groups.floor_seating

python tools/run_bounded_tests.py --plan tests.groups.reservation_payments
python tools/run_bounded_tests.py --run tests.groups.reservation_payments

python tools/run_bounded_tests.py --plan tests.groups.refunds_wallet
python tools/run_bounded_tests.py --run tests.groups.refunds_wallet

python tools/run_bounded_tests.py --plan tests.groups.site_browser
python tools/run_bounded_tests.py --run tests.groups.site_browser

python tools/run_bounded_tests.py --plan tests.groups.site_content
python tools/run_bounded_tests.py --run tests.groups.site_content
```

Always use --plan first. The shared runner refuses any selection above 100
individual cases before starting a test. The registry test verifies that every
group imports, every concrete test module has exactly one owner, and every
group contains at most 100 cases. When multiple groups are required for a
cross-domain change, plan the combined selection and run it only when the
combined count also fits the cap.

## Available groups

- identity — customer credentials, login, recovery and sessions
- access_control — role checks, branch isolation and administrative access
- request_hardening — input validation, rate limits and security-review edges
- reservation_lifecycle — booking lifecycle, occupancy, migration and journeys
- floor_seating — floor layout, tables, seats and availability
- reservation_connectivity — connect leases, internet windows and reconnects
- guest_access — vouchers, tokens and guest network isolation
- reservation_payments — reservation/payment verification and idempotency
- refunds_wallet — refunds, stored value, wallet and payment-race regressions
- cafe_operations — counter sales, food, tabs, pricing and shifts
- public_api — customer-facing API contracts
- site_browser — Chromium/browser journeys; triggers browser setup only when selected
- site_content — public content, accessibility, layout and consistency
- router_protocol — RouterOS transport, adapters, serialization and limits
- router_operations — router purge, self-test and operational monitoring
- service_runtime — watchdog, worker, web supervisor and liveness
- backup_configuration — database connection, backup, environment and off-site reminders
- deployment — installer and Windows service scripts
- cli — application CLI and documented commands
- tooling — bounded runner, selector, style and release tooling
- telegram — staff-bot authentication, roles and TOTP
- legacy_cross_domain — opt-in historical Alpha regression bundle
- beta_simulation — opt-in simulated-infrastructure scenarios
- chr_integration — opt-in integration tests requiring the disposable CHR target

The groups are non-overlapping. A concrete module can belong to only one group.
The Beta simulation and CHR groups are opt-in and do not prove real production,
physical router or payment acceptance.

Concrete module files stay at their existing tests/test_*.py paths (and under
the existing beta_simulation/ and chr_integration/ packages) because fixtures,
review probes and historical workflows import those locations. New development
and the changed-path CI selector use the named domain groups.
