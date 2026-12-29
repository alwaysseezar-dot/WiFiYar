# Cafe Pi public tariff feed — execution log

**Date:** 2026-12-29  
**Repository:** alwaysseezar-dot/WiFiYar  
**Original work branch:** fix/cafe-pi-public-tariff-feed-2026-12-29  
**Original base:** main at b4fe2fdf0f16d3cbaacd134b67cf78391af50626  
**Consolidated PR:** [#55](https://github.com/alwaysseezar-dot/WiFiYar/pull/55)  
**Main merge SHA:** 36291f2becc90baa7504d019e5e1efc54aababc9

## Scope

Correct the customer-facing public tariff feed without changing tariff values or cashier behavior.

## Finding

wifiyar/settings.py::public_config() already excludes walkin_only=1 resources from the public resources list, but its price_rules query previously published all active rules. That exposed the obsolete walk-in mid-table rule in the customer's tariff list.

Two intentional boundaries must be preserved:

- The mid-seat rule remains public because online reservations for fewer than 13 chairs on s7 use that per-chair tariff.
- The mid-table occupancy resource and its stored pricing data remain available to the cashier. wifiyar/services/seats.py::_price() maps its amount to the canonical s7 tariff.

## Implemented

- wifiyar/settings.py: public price rules now include global rules, active rules for active non-walk-in resources, and the active mid-seat exception only.
- tests/test_site_public_api.py: regression checks seven public resources, preserves mid-seat, hides mid-table from customer tariff text, verifies the cashier continues to price via s7, and verifies an individual-chair quote remains valid.
- site/pi-cafe-reservation/README_FA.md: documents the public/cashier tariff boundary.
- STATUS.md and CHANGELOG.md: record the source change and validation state.

## Commit checkpoints

| Commit | Purpose |
|---|---|
| b05307387241cae5658b7122ea9336795a9620c0 | Public feed query fix |
| 66936d400253e3c3b273434e4d292300e557c97f | Regression coverage |
| <latest> | Documentation and this execution log |

## Validation

- Focused local test: not run locally; repository CI is the validation environment.
- **Base full-suite result:** [run 52495462189](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52495462189), exact base SHA b4fe2fdf0f16d3cbaacd134b67cf78391af50626. Complete discovery ran 1,195 tests, 2 skipped, 7 failed. Six legacy installer tests omitted the newly required validate_admin_access_mode helper when extracting write_nginx; one source assertion still expected the renamed allow_lines variable. The newer tests.test_installer_https coverage passed.
- **Test-harness corrections on this branch:** commit 66561c7cc82b3e905559244da00450c3a9f14abd makes the old Nginx harness source the current installer file and set restricted mode; commit 3ceb4eabb1154da9b335d2706bce4ad5399a3408 updates the source assertion to check the shared access_lines/proxy_conf template and deny rule. No installer implementation or production behavior changed.
- **PASS — component PR validation on exact head `62d67a1d373887cd2b8bab2fec14417dd74a79d1`:** [run 52501039503](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52501039503) passed all four required jobs. The changed-path selector ran the full Python/Chromium suite because `wifiyar/settings.py` is a global runtime module: **1,196 tests, 2 skipped, 0 failures**. Static/style/compile/JavaScript, Bandit and locked dependency audit also passed. This validates the component PR head, not the combined tree.
- **Combined PR #55 validation PASS:** run [52523821529](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52523821529) on candidate `692e17669fbfbf177db7d22fa44fb55f68a28d55`; all four required checks passed. The full Python/Chromium suite ran 1,199 tests, 2 skipped, 0 failures.
- PR #55 squash-merged to main at `36291f2becc90baa7504d019e5e1efc54aababc9`. No production API, cashier, VPS or customer records were touched.

## Owner decisions deliberately left unchanged

- Approved Table 7 prices and per-chair price values.
- Cancellation cutoff, late fee and refund procedure.
- Seller legal identity and public contact details.
- Actual Cafe Pi menu and online-ordering activation.
- Merchant gateway activation and live payments.
- Production admin access perimeter.

## Next steps

1. The source change and regression are carried into `integration/cafe-pi-ci-consolidation-2026-12-29` with PR #51 and #54. Run the required gate on the exact consolidated head; do not infer combined success from this component run.
2. Fix only demonstrated failures; rerun focused failed/unavailable jobs where possible.
3. Record the combined candidate SHA and Actions result in the consolidation execution log and current status.
4. No tariff values or production data are changed. Live tariff approval remains an owner decision.
