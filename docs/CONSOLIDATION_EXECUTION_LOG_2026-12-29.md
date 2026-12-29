# Cafe Pi and CI consolidation — execution log

**Date:** 2026-12-29  
**Repository:** `alwaysseezar-dot/WiFiYar`  
**Base branch:** `main`  
**Base SHA:** `b4fe2fdf0f16d3cbaacd134b67cf78391af50626`  
**Work branch:** `integration/cafe-pi-ci-consolidation-2026-12-29`  
**Consolidated PR:** [#55](https://github.com/alwaysseezar-dot/WiFiYar/pull/55)  
**Merged main commit:** `36291f2becc90baa7504d019e5e1efc54aababc9`  
**Tested candidate head:** `692e17669fbfbf177db7d22fa44fb55f68a28d55`

## Consolidated inputs

| Source | Work carried forward | Original head |
|---|---|---|
| [PR #51](https://github.com/alwaysseezar-dot/WiFiYar/pull/51) | CLI module dispatch ordering fix and real `python -m` subprocess regression; session startup/recovery checklist; Cafe Pi live-acceptance tracker; current workflow instructions | `fc40c64d88cab6f97463efa16b942112f1445704` |
| [PR #53](https://github.com/alwaysseezar-dot/WiFiYar/pull/53) | Public tariff feed hides walk-in-only `mid-table` while retaining `mid-seat`; cashier continues pricing via `s7`; legacy installer test-harness corrections | `62d67a1d373887cd2b8bab2fec14417dd74a79d1` |
| [PR #54](https://github.com/alwaysseezar-dot/WiFiYar/pull/54) | Table 7 separate chair/whole-table choices, API quote display, live selected-chair count, capped amount regression, booking/ticket copy correction | `e1c6c9afc91a166dc3c2acf24c3ce0932e0b0e81` |
| [PR #47](https://github.com/alwaysseezar-dot/WiFiYar/pull/47) | Selected Alpha 8 workflow path-filter narrowing only | `1840429ec388656f714df3dc908a88d4b6a7868b` |

## Conflict resolutions

- Merged the two changes to `tests/test_site_public_api.py`: public tariff/cashier separation and the Table 7 price-cap quote/booking regression.
- Merged the two changes to `site/pi-cafe-reservation/README_FA.md`: Table 7 booking UX plus public/cashier tariff-feed explanation.
- Consolidated `CHANGELOG.md` and `STATUS.md` into one shared candidate summary while retaining the PR #51 current session-startup/recovery notes.
- PR #47's branch-trigger changes were not applied where they contradicted current main: Alpha 7 branch guard remains Alpha-branch-only; Alpha 8 workflows keep current Alpha-branch push plus manual dispatch; Alpha 9 remains manual-dispatch-only. The selected Alpha 8 path filters are recorded separately in `docs/CI_TRIGGER_SCOPE_EXECUTION_LOG_2026-12-29.md`.

## Owner-policy boundaries preserved

- No legal-page content, cancellation cutoff, late fee, refund process, seller identity, contact value or tariff amount was invented or changed.
- No CSS/branding redesign was included; that work remains outside this implementation scope.
- No production API/config/database, payment, VPS deployment, RouterOS configuration, release or tag operation was performed. PR #55 is a source merge only.
- Live Cafe Pi reservations/approval/cancellation, sandbox payments, real router/mobile captive portal, printer, offsite restore and admin-perimeter checks remain separate acceptance work.

## Component validation (not combined-tree validation)

- PR #51: [run 52488185601](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52488185601), all four required checks passed; 4 focused tests passed including the real CLI subprocess test; full suite and Chromium were skipped by selector.
- PR #53: [run 52501039503](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52501039503), all four required checks passed; full Python/Chromium suite ran 1,196 tests with 2 skipped and no failures.
- PR #54: [run 52520075794](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52520075794), all four required checks passed; focused five-module job ran 93 tests, all passed. A non-failing Playwright ResourceWarning was observed at `tests/test_site_browser.py:352`.

## Combined candidate validation and merge

- **PASS — run [52523821529](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52523821529)** on exact candidate SHA `692e17669fbfbf177db7d22fa44fb55f68a28d55`. All four required checks passed: static/style/compile/JavaScript, Bandit application scan, locked dependency audit, and Python/Chromium regression suite.
- The selector detected `wifiyar/settings.py` as a global runtime module and ran the **complete Python/Chromium suite: 1,199 tests, 2 skipped, 0 failures** in 1,025.280 seconds. The full-suite step itself concluded success. Browser tests were included; Chromium setup succeeded.
- **MERGED:** PR #55 squash-merged on 2026-12-29. Resulting protected `main` commit: `36291f2becc90baa7504d019e5e1efc54aababc9`. The merged PR was re-fetched and GitHub reported `merged=true`; the `main` ref was verified at the same SHA.
- Superseded PRs #47, #51, #53 and #54 were commented and closed. Source branches remain preserved; no branch deletion or force-push occurred.
- Merge to main does not deploy or establish live/physical acceptance. No VPS, DB, migration, payment, router, release, tag or go-live action was performed.
