# Test-group reorganization — execution log (2027-01-01)

**Repository:** alwaysseezar-dot/WiFiYar
**Base:** 3ae46febc9296653eea3f0c1276966bc4165cb2c
**Branch:** refactor/domain-test-groups-2027-01-01
**Purpose:** give each test module one domain owner and prevent unrelated feature groups from running for routine code changes.

## Findings from the live main branch

- The test tree contained 89 discoverable test modules, including separate Beta simulation and CHR integration modules.
- tools/ci_select_tests.py used overlapping flat module lists for identity, authorization, reservations, network, payments, RouterOS, web, site and infrastructure. Some web/API mappings included browser tests even when only backend API behavior changed.
- Concrete tests are imported by other test modules, review probes and fuzz tools. Moving their files would break established imports and historical workflows, so this change preserves their paths and adds domain-owned test entrypoints.
- The 100-case ceiling already existed and remains unchanged. No increase, parallel splitting or broad fallback is allowed.

## Implemented on the feature branch

- Added 28 bounded domain entrypoints under tests/groups/: identity, customer API/public API, access control, request hardening, reservation lifecycle/journeys, floor/seating, reservation connectivity, guest access, reservation payments, refunds/wallet, ledger/commerce, cafe operations, portal routes, Cafe Pi public site, site content, RouterOS protocol/operations, service runtime, backup/configuration, deployment, CLI, tooling, Telegram, legacy cross-domain, Beta simulation and CHR integration.
- The first registry gate measured four initially oversized groups: authorization 135, payments 169, reservations 134 and RouterOS 156. Each was split along feature ownership; no group-size limit was raised.
- Added a central registry that maps every concrete test module to one group and rejects duplicate ownership.
- Added a registry test that checks every discoverable test module has exactly one owner, all groups import without _FailedTest entries, and every group has 1–100 cases. Counting the group suite does not execute its test cases.
- Reworked changed-path selection to return group entrypoints, expand and report their concrete modules, and request Chromium only for site_browser coverage. Backend API changes no longer automatically include browser suites.
- Preserved narrow explicit named cases for the owner-audit regression bundle and fail-closed handling for global DB/config/dependency changes, shared test support and unmapped migrations.
- Updated the PR workflow summary, manual bounded workflow default, README, AGENTS.md, AI_WORKFLOW_PROTOCOL.md, AI collaboration guide, CI test policy, STATUS.md and CHANGELOG.md.

## Validation plan and current evidence

- [x] Base branch SHA and existing open PRs checked.
- [x] Live AGENTS.md, AI_WORKFLOW_PROTOCOL.md, STATUS.md, CHANGELOG.md, test policy, selector and workflow read.
- [x] 89 existing test modules catalogued; feature group ownership authored, plus the new registry test module.
- [ ] Confirm the registry selection itself is <=100 before any test starts.
- [ ] Confirm registry imports and all group sizes are valid (the registry test checks group case counts only; it does not execute all domain groups).
- [ ] Run focused selector regressions and registry test through the bounded PR gate; inspect its exact selection, selected/excluded modules, exact count and final logs.
- [ ] Fix any discovered grouping/import/selector issues; rerun only the affected focused gate under the 100-case cap.
- [ ] Review the complete final diff and merge only after owner approval.

No test suite has been executed as part of this task checkpoint yet. No VPS, production runtime, payment, router, customer or database state was changed. The existing concrete test modules were not moved, deleted, weakened or skipped.
