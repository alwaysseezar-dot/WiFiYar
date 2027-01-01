# Test groups

Run bounded feature suites by their domain entrypoint instead of selecting a
broad test directory or invoking unrestricted discovery.

## Common development commands

```bash
python tools/run_bounded_tests.py --plan tests.groups.customer_api
python tools/run_bounded_tests.py --run tests.groups.customer_api

python tools/run_bounded_tests.py --plan tests.groups.reservation_lifecycle
python tools/run_bounded_tests.py --run tests.groups.reservation_lifecycle

python tools/run_bounded_tests.py --plan tests.groups.ledger_commerce
python tools/run_bounded_tests.py --run tests.groups.ledger_commerce

python tools/run_bounded_tests.py --plan tests.groups.portal_routes
python tools/run_bounded_tests.py --run tests.groups.portal_routes

python tools/run_bounded_tests.py --plan tests.groups.cafe_public_site
python tools/run_bounded_tests.py --run tests.groups.cafe_public_site
```

Always use --plan first. The shared runner refuses any selection above 100
individual cases before starting tests. The registry test verifies that every
group imports, every concrete test module has exactly one owner, and every
group contains at most 100 cases. The selector's aggregate-path guard also
checks that common application source paths do not select an oversized
combination of groups.

## Available groups

- identity — login, password recovery, password hashing and sessions
- customer_api — registered-customer accounts, tab views and customer permissions
- customer_public_api — public/customer API contracts, guest abuse limits and reservation endpoints
- access_control — branch isolation, roles and administrative access boundaries
- request_hardening — input validation, rate limits and security-review edges
- reservation_lifecycle — booking lifecycle, migration and time-mode transitions
- reservation_journeys — cross-screen end-to-end reservation journeys
- floor_seating — floor layout, table/chair selection and availability
- reservation_connectivity — connect leases, internet windows and reconnects
- guest_access — vouchers, tokens and guest network isolation
- reservation_payments — reservation payment verification and idempotency
- refunds_wallet — refund races, wallet and stored-value edge cases
- ledger_commerce — cafe online/counter orders, wallet spending, refunds and ledger flows
- cafe_operations — catalog, pricing, shifts and counter-operation rules
- portal_routes — authenticated portal and staff-shell browser routes
- cafe_public_site — Cafe Pi public booking site, accessibility and browser behavior
- site_content — shared site consistency, shell and UI-level contracts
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

The groups are non-overlapping. Every concrete test module has exactly one
owning group. The Beta simulation and CHR groups are opt-in and do not prove
real production, physical router or payment acceptance.

Concrete module files stay at their existing tests/test_*.py paths (and under
the existing beta_simulation/ and chr_integration/ packages) because fixtures,
review probes and historical workflows import those locations. New development
and the changed-path CI selector use the named domain groups.
