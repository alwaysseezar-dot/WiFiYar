# Test-group reorganization — execution log (2027-01-01)

**Repository:** alwaysseezar-dot/WiFiYar  
**Base:** 3ae46febc9296653eea3f0c1276966bc4165cb2c  
**Final candidate:** 7697277bf98c552eb94b6293b2efe52d9884992c  
**Pull request:** [#93 — refactor(testing): organize regressions into bounded domain groups](https://github.com/alwaysseezar-dot/WiFiYar/pull/93)  
**Initial code-candidate CI run:** [#53177879982](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53177879982)  
**Final PR head:** `3f0e72a996f44752de83f949d8231de1679fdda7`  
**Final PR gate:** [#53179154779](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53179154779)  
**Merge commit:** `e7cb8aa614e50547f69f644533ca4fe1afae0025`

## Goal

Give tests clear feature/domain ownership and select only relevant coverage for changed code, without unrelated suites or long CI cycles. The absolute 100-case ceiling remains mandatory.

## Findings

- The live test tree contained 89 existing discoverable modules, including separate Beta simulation and CHR integration modules.
- `tools/ci_select_tests.py` used overlapping flat module tuples for authentication, authorization, reservations, payments, RouterOS, web, website and infrastructure. Some backend API changes selected browser tests and multiple broad feature modules.
- Existing tests import other test modules and shared fixtures by their current paths. Physically moving the legacy `tests/test_*.py` modules would break those imports and historical workflows. This change therefore keeps those module paths stable and assigns every concrete test module to one new, named group entrypoint.

## New domain groups

Added 28 non-overlapping entrypoints under `tests/groups/`:

1. identity
2. customer_api
3. customer_public_api
4. access_control
5. request_hardening
6. reservation_lifecycle
7. reservation_journeys
8. floor_seating
9. reservation_connectivity
10. guest_access
11. reservation_payments
12. refunds_wallet
13. ledger_commerce
14. cafe_operations
15. portal_routes
16. cafe_public_site
17. site_content
18. router_protocol
19. router_operations
20. service_runtime
21. backup_configuration
22. deployment
23. cli
24. tooling
25. telegram
26. legacy_cross_domain
27. beta_simulation
28. chr_integration

The four initially broad groups were split after CI measured their original sizes: authorization 135, payments 169, reservations 134 and RouterOS 156 cases. No ceiling was raised. New endpoint-specific groups also separate customer API, customer-facing public API, commerce, reservation lifecycle/journeys, portal routes and the Cafe Pi public site.

## Selector behavior

- `tools/ci_select_tests.py` selects group entrypoints by changed source/test path and reports selected groups plus expanded concrete test modules.
- Backend/customer/commerce/reservation/portal/site/router paths now map to dedicated feature owners. For example, a customer API change selects `customer_api`; commerce selects `ledger_commerce`; reservation APIs select `customer_public_api` plus `reservation_lifecycle`; portal HTML selects `portal_routes`; Cafe Pi public site assets select `cafe_public_site`.
- Chromium is installed only when `portal_routes` or `cafe_public_site` is selected.
- Unmapped/global database/config/dependency/shared-fixture changes remain fail-closed. They do not fall back to unrestricted discovery.
- The manual bounded regression workflow now accepts domain-group entrypoints as well as concrete modules/cases.

## Registry safeguards

`tests/test_group_registry.py` verifies:
- every discoverable concrete test module has exactly one group owner;
- each group imports without `_FailedTest` entries;
- every group has between 1 and 100 individual test cases;
- representative changed source paths map to no more than 100 combined cases.

All 28 groups passed import/ownership checks. The largest group is `reservation_payments` at **94 cases**. Other measured examples include `guest_access` 92, `router_protocol` 85, `floor_seating` 67, `ledger_commerce` 66, `cafe_public_site` 55, and `customer_api` 45.

The common path matrix is bounded as follows (cases):

| Changed path | Selected group(s) | Cases |
|---|---|---:|
| `wifiyar/cli.py` | cli | 5 |
| `wifiyar/services/orders.py`, `credits.py`, `food.py`, `ledger.py` | ledger_commerce | 66 |
| `wifiyar/services/reservations.py` | reservation_lifecycle | 37 |
| `wifiyar/web/api_customers.py` | customer_api | 45 |
| `wifiyar/web/api_catalog.py` | cafe_operations | 54 |
| `wifiyar/web/api_commerce.py` | ledger_commerce | 66 |
| `wifiyar/web/api_reservations.py` | customer_public_api + reservation_lifecycle | 84 |
| `wifiyar/web/portal.py` | portal_routes | 18 |
| `wifiyar/web/seats.py` | floor_seating | 67 |
| `wifiyar/web/api_auth.py` | identity | 25 |
| `wifiyar/routeros/adapter.py`, `wifiyar/network.py` | router_protocol | 85 |
| `site/pi-cafe-reservation/index.html` | cafe_public_site | 55 |
| `tools/benchmark_portal.py` | tooling | 78 |

## Exact-head validation

**Accepted:** [PR run #53177879982](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53177879982), exact head `7697277bf98c552eb94b6293b2efe52d9884992c`, base `3ae46febc9296653eea3f0c1276966bc4165cb2c).

| Required check | Result |
|---|---|
| Python, project style and website JavaScript checks | Passed |
| Locked dependency vulnerability audit | Passed |
| Application static security scan (Bandit) | Passed |
| Focused Python and Chromium regression tests | Passed |

The changed-path selector chose only the `tooling` group, which expanded to seven concrete modules. Exact preflight: **78 cases / 100 maximum**. Execution: **78 tests in 7.305 seconds, zero failures**. Chromium was correctly skipped because no browser group was selected. Full-suite discovery remained disabled.

Earlier validation attempts found and corrected: direct-script import-path setup, mapping of nested/flat test paths, four oversized groups, aggregate source-path combinations and one alphabetic-order assertion. The first two failures occurred before any test execution; subsequent runs remained under 100. These are diagnostic history only; the accepted evidence is the final exact-head run above.

## Project updates

Updated:
- `tests/groups/` suite entrypoints and group README;
- `tools/ci_select_tests.py` and `tests/test_ci_test_selection.py`;
- `tests/test_group_registry.py`;
- `.github/workflows/main-pr-full-gate.yml` summary and `.github/workflows/main-full-regression.yml` examples/default;
- `AGENTS.md`, `AI_WORKFLOW_PROTOCOL.md`, `docs/AI_COLLABORATION_WORKFLOW.md`, `docs/CI_TESTING_POLICY.md`, `README.md`, `STATUS.md` and `CHANGELOG.md`.

## Final PR gate and merge

- Final exact PR head `3f0e72a996f44752de83f949d8231de1679fdda7` / base `3ae46febc9296653eea3f0c1276966bc4165cb2c` passed all four required checks in [run #53179154779](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53179154779).
- The final selector chose only the `tooling` domain, expanded seven concrete modules, preflighted **78 cases / 100 maximum**, and executed **78 tests in 9.295 seconds with zero failures**. Chromium and full-suite discovery were disabled.
- PR #93 was squash-merged to protected `main` at `e7cb8aa614e50547f69f644533ca4fe1afae0025`. The merge tree is identical to the tested candidate tree, so a redundant post-merge run was not triggered.

## Scope and disposition

- No legacy concrete test module was moved, deleted, weakened or skipped; the stable import paths are preserved.
- No application source/runtime behavior changed.
- No VPS, database, deployment, payment, router, customer or production state changed.
- PR #93 is merged to protected `main`; merge commit `e7cb8aa614e50547f69f644533ca4fe1afae0025`. No application runtime change or deployment is part of this refactor.
