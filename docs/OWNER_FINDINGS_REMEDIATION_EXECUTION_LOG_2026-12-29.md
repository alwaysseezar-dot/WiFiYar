# Owner findings remediation — execution log

**Date:** 2026-12-29  
**Repository:** WiFiYar  
**Base branch/SHA:** main / 1a912e3a5f0dfe565c85a3e18002466b3556ee46  
**Work branch:** fix/cafe-pi-owner-findings-2026-12-29  
**Last source/documentation checkpoint before this log:** d7db8bfd6be3f17002e040db861974d17982b776  
**Commit sequence:** c3fab6d23bc9d7863e6c6e651cce9039871710df (Table 7) → 9c8131603f9ec8a299af418f1fac164b87c4ab65 (link_put) → d7db8bfd6be3f17002e040db861974d17982b776 (manual/API/register corrections) → 023899ea30425a4eda46ad77b2b508e62ad5f89e (browser selector correction and ledger sync) → 3aa55824c9d2e1c157a569800d717db0a5454be1 (status/changelog/execution log) → 4952d4f1c29321e9135fce09e7f226f088e68d53 and 2a8d8e968c20e18c2166371879ecf2dd42a22090 (formatter-required line wraps).

## Findings and remediation

1. **Table 7 chair mode (medium) — implemented; CI pending.** The seed writes `chair_booking_enabled=1` only when no setting row exists; explicit 0/1 is preserved on reseed. `_availability_need` is shared by `day_summary` and `day_grid`. When chair sales are off, the map/day requires 13 free seats. The cashier form shows whole-table-only mode, auto-allocates seats 1–13 and 13 people, and rejects partial seat lists. Offline preview comment explains it mirrors the Cafe Pi first-run seed.
2. **Telegram setup (medium) — documentation corrected; CI pending.** §11 of docs/RAHNAMA_FA.txt now covers private `/myid`, `staff.id`, `TELEGRAM_STAFF_MAP`, active staff and `reservations.manage`. Group membership alone is no longer described as sufficient.
3. **Private webhook instruction (minor) — documentation corrected; CI pending.** The old `WEBHOOK_ALLOW_PRIVATE=1` advice in docs/SECURITY_REVIEW_FA.md is marked superseded and points to the explicit hostname/IP/CIDR allowlist.
4. **API scope list (minor) — documentation corrected; CI pending.** `accounting:write` is included in the API-key scope inventory.
5. **Reservation-code security paragraph (minor) — documentation corrected; CI pending.** docs/API_FA.md now states that main enforces `403 reservation_scope` for reservation-code sessions and points to current regression coverage.
6. **`link_put` error handling (low) — implemented; CI pending.** Only SQLite unique-constraint conflicts return fixed `409 ref_in_use`. Other integrity or application errors are re-raised to the shared generic 500 handler.

## File ledger

| File | Before blob SHA | Candidate blob SHA |
|---|---|---|
| wifiyar/cli.py | e2cf03788444bb3a2a4ea0979bc9f1aed559a69a | cf726bc212d3603e11ff71da8fee87f7665cb338 |
| wifiyar/services/reservations.py | bfa53f493022081b780782656413ae7d684f5a7f | a8faf5676f07f8b39e250fecc99a7fd1c3c29788 |
| wifiyar/web/admin_cafe.py | ba93c5532862c159585669b6000844eb67f12fd4 | 7a652e335a5725f1c57b3bbee636c18aff4ffdf6 |
| wifiyar/web/templates/admin/reservations.html | 824bfaf6d6059ffb5e434408c829b3b8981ab99d | 84eb0bdf269daa94d257a01379124b6e0ee2744e |
| wifiyar/web/static/reservation_seats.js | 9e78d3c665d2e4202288d3381f666a2fd0e70640 | c1a0e0b8185ed6e9eddaa2150e61b5f3bc71abf8 |
| site/pi-cafe-reservation/preview-data.js | f5fbb44176e91d3807ac168bfa9371e7a0b6716e | 7e4ef8f3aa7019f5a6e31b5313771726d16a1781 |
| tests/test_site_public_api.py | 0b2dcbfce5f0dfe565c85a3e18002466b3556ee46 | 2f14da5a48400f54330e1aaa7df915283bd442d8 |
| tests/test_site_browser.py | 8318258b5556bcf93a7789937ec314577389ba03 | edbb6dd7a263d64e0779f00d20b85a1dc99de0bb |
| wifiyar/web/api_operations.py | 093ad6f65d8a18eed23af95457dc805d39ca3dde | 1b86beac1d7c93d7e75bb838dd7b1ae82b5bca40 |
| tests/test_api_input_checks.py | 243fba47f193d366df5376e23010e4a0acc9a909 | 0c71d83a5e6a0eed748eed23b0df060c7c7aa10d |
| docs/RAHNAMA_FA.txt | e4db64956e51a5b06cc553e4b657dce04ac24d1e | 13bc0624eb6d01f5468472e674469e71f17e7571 |
| docs/SECURITY_REVIEW_FA.md | 8f550ef6965147d51b226e35d836dc7ce430bb12 | ee62550b96036e7dc7d7a1c43e892d287dd9b92f |
| docs/API_FA.md | 6b94425eef690185fbe1ade229bad77671913b17 | f6fd3cca22358fb4fb7e8ea33837357a832aca13 |
| docs/OPEN_ISSUES_REGISTER.md | 7655d22ce6f10367532cf9b33b42a651d09e16e7 | dd0403797e84948bdee7af8160b6a8c2d0a8a241 |
| STATUS.md | 83a5256c124e1043a7201e0f437b563ccd7859b4 | Pending this documentation commit |
| CHANGELOG.md | 4041909a1ed171a0e32024d5428b02ee1e185a51 | Pending this documentation commit |

## Regression plan

- `tests.test_site_public_api`: first-run default plus explicit-off preservation; partial-chair quote rejection and all-13 availability threshold; cashier whole-table-only behavior and rejection of partial chairs.
- `tests.test_site_browser`: site Table 7 hides individual-chair mode and retains the whole-table route when the policy is off.
- `tests.test_api_input_checks`: duplicate external reference remains a fixed 409; unexpected SQLite failure returns generic 500 without diagnostic text and rolls back the reference write.
- Main PR fast gate: inspect the selector's actual decision, every job and each relevant step on the exact tested SHA. No full-suite, skipped-suite or test count may be claimed until the workflow reports it.

## CI qualification — PASS

- **Exact code/test SHA:** `2a8d8e968c20e18c2166371879ecf2dd42a22090`.
- **PR:** [#59](https://github.com/alwaysseezar-dot/WiFiYar/pull/59), base `main` at `1a912e3a5f0dfe565c85a3e18002466b3556ee46`.
- **Workflow:** [run 52560958226](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52560958226), completed successfully. All four required checks passed:
  - Python/style/compile/website JavaScript — **PASS**; formatter, complete Python compile and public-site JavaScript syntax passed.
  - Bandit static security scan — **PASS**.
  - Locked dependency audit — **PASS**.
  - Focused Python/Chromium regression — **PASS**; selector chose **25 modules**: `tests.test_accessibility_audit`, `tests.test_api_branch_access`, `tests.test_api_input_checks`, `tests.test_branch_isolation`, `tests.test_cli_developer`, `tests.test_documented_commands`, `tests.test_e2e_journeys`, `tests.test_floor`, `tests.test_portal_browser`, `tests.test_reservation_internet`, `tests.test_reservation_occupancy`, `tests.test_reservation_payment`, `tests.test_reservation_refund_inperson`, `tests.test_reservation_wallet`, `tests.test_reservations`, `tests.test_security_rbac`, `tests.test_security_review`, `tests.test_site_browser`, `tests.test_site_consistency`, `tests.test_site_content`, `tests.test_site_public_api`, `tests.test_web_helpers`, `tests.test_web_liveness`, `tests.test_web_supervisor`, and `tests.test_web_watchdog`. **324 tests, 0 failures**, 367.868 seconds. Chromium was installed and browser tests ran. Full-suite fallback was false/skipped by design.
- Initial run [52560614219](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52560614219) failed only the formatter check (two long lines in `tests/test_site_public_api.py` and `wifiyar/web/admin_cafe.py`). Its test job was cancelled by the correction push before a test result was produced. The two lines were reformatted; the exact head above passed all required checks.
- A non-fatal `ResourceWarning` was emitted at `tests/test_site_browser.py:368` for an unclosed temporary ICS-download file handle. It did not fail the 324-test run and is recorded as a separate cleanup note, not one of the six owner findings.

## Current validation boundary

- **Local tests:** not run in this GitHub-only repository session.
- **GitHub Actions:** **PASS** on exact candidate code/test SHA `2a8d8e968c20e18c2166371879ecf2dd42a22090` in run `52560958226`; the final documentation checkpoint will be checked separately.
- **Migration:** none required or added.
- **Production/VPS/router/payment:** not touched or tested.
- **Merge/deploy/release:** not performed or authorized.
- Explicitly withdrawn concerns (whole-table booking path and heartbeat-gated watchdog): unchanged.

