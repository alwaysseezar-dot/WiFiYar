# WiFiYar

WiFiYar is a Python/Flask application for managing MikroTik hotspot access, customer accounts, reservations, orders, payments, and operations.

## Version and project status

- **Application version identifier:** alpha-7.2.0 remains unchanged; the Alpha 9 merge did not create a version tag or GitHub Release.
- **Protected canonical main:** PR [#41](https://github.com/alwaysseezar-dot/WiFiYar/pull/41) was squash-merged on 2026-12-28 and PR [#49](https://github.com/alwaysseezar-dot/WiFiYar/pull/49) on 2026-12-29. Do not treat this README as a live branch pointer: fetch the current `main` ref and read `STATUS.md` before each task.
- **Merged Alpha 9 scope:** accessibility/RBAC/security, Cafe Pi terms and payment-readiness links, reservation-specific hotspot identity, fixed-ZIP remediation, owner findings R-02/R-03/R-05/R-08/R-09/R-10/R-12, migrations 0038/0039 and secure RouterOS CHR API-SSL with SHA-256 certificate pinning. Original source branches remain preserved.
- **Browser regression:** the wallet/account-switch browser regression now reselects its intended booking date after reload and waits for the matching calendar slot. Its wallet, account-isolation and no-double-debit assertions were unchanged.
- **Exact pre-merge candidate CI:** on code head 6ecd284da4b7ca11c6ede59ea423ecd31f4f4a64, the PR full gate and push full gate both passed all four jobs. The complete Python/Chromium suite ran 1,174 tests with 2 skipped. See [PR run 52352409916](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52352409916) and [push run 52352403730](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52352403730).
- **Post-merge verification:** branch guard passed on merge commit 36feeeed ([run 52356395663](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52356395663)). Post-merge branch guard, Alpha 8 operational, simulated hardware and self-test/recovery workflows passed; the complete Python/Chromium post-merge gate remained in progress at this snapshot. See STATUS.md for run links.
- **Shared-NAT benchmark:** two pre-merge attempts on candidate SHA 6ecd284d missed the <2.00s aggregate p95 target (2.81s and 2.01s; zero 5xx/network errors and zero 429s). The post-merge run on actual main then passed: 70 clients, p95 1.75s, zero 5xx/network errors and zero 429s ([run 52356395713](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52356395713)).
- **Acceptance boundary:** CI and CHR/QEMU provide software and virtual RouterOS control-plane evidence only. Physical hAP ax³/Wi-Fi, real phone captive portal, VPS, live payment, printer, independent offsite restore and production data migration remain separate Beta/rollout gates.
- **Release status:** no Git tag, GitHub Release, production deployment, live migration or go-live is created by this integration.

Merging code into main does not itself create a version tag, GitHub Release, production deployment, or claim of production readiness. See the branch-specific status and acceptance documents for the exact software, virtual-hardware, and physical-hardware evidence.

## Current project references

- [Condensed project overview](docs/PROJECT_OVERVIEW.md) — purpose, architecture, project boundaries and verified limitations.
- [Condensed project roadmap](docs/PROJECT_ROADMAP.md) — prioritized remaining work and acceptance gates.
- [Live status](STATUS.md) — always verify the current GitHub and VPS state; this README is not a live branch pointer.

## Documentation and development

- فارسی: [راهنمای اصلی پروژه](README_FA.md)
- Architecture and module boundaries: [docs/STRUCTURE_REFACTOR_ALPHA_2_8_FA.md](docs/STRUCTURE_REFACTOR_ALPHA_2_8_FA.md)
- Consolidation and test evidence: [execution log](docs/CONSOLIDATION_EXECUTION_LOG_2026-12-27.md).
- Repository working agreement: [AGENTS.md](AGENTS.md) and [AI_WORKFLOW_PROTOCOL.md](AI_WORKFLOW_PROTOCOL.md); use the [pull request template](.github/PULL_REQUEST_TEMPLATE.md).
- Mandatory session startup/recovery: [session checklist](docs/SESSION_STARTUP_CHECKLIST_2026-12-29.md).
- Cafe Pi live reservation and operational acceptance: [acceptance execution log](docs/CAFE_PI_ACCEPTANCE_EXECUTION_LOG_2026-12-29.md).
- Runtime installation: use `requirements-lock.txt` for the tested, pinned dependency set. `requirements.txt` remains the compatibility-oriented dependency declaration.
- Release packaging: run `python tools/make_release.py` only when a package is requested or a release-candidate milestone requires one. Generated archives are not committed as source files.
- Targeted test development: use the [named domain test groups](tests/groups/README.md). The bounded runner's --plan command counts every expanded case before execution; CI reports and runs only the groups owned by changed paths.
