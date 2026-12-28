# WiFiYar

WiFiYar is a Python/Flask application for managing MikroTik hotspot access, customer accounts, reservations, orders, payments, and operations.

## Version and project status

- **Application version identifier:** `alpha-7.2.0` remains unchanged; no version tag or GitHub Release is implied by the Alpha 9 integration.
- **Protected baseline:** `main` remains at `f40dc4191c7dcb0350deb3a8f1112583f0cc23fc` until PR [#41](https://github.com/alwaysseezar-dot/WiFiYar/pull/41) is accepted and merged.
- **Alpha 9 integration:** PR #41 consolidates accessibility/RBAC/security, Cafe Pi terms and payment-readiness links, reservation-scoped hotspot identity, fixed-ZIP remediation, the owner findings, migrations 0038/0039 and secure RouterOS CHR API-SSL acceptance. The source branches remain preserved.
- **Current browser-gate remediation:** the wallet/account-switch browser regression now explicitly reselects its intended booking date after reload and waits for the matching calendar slot before proceeding. The assertions remain unchanged. Focused and final CI validation on the resulting commit are pending; see `STATUS.md`, `docs/OPEN_ISSUES_REGISTER.md` and the [Alpha 9 execution log](docs/ALPHA9_CONSOLIDATION_EXECUTION_LOG_2026-12-28.md).
- **Acceptance boundary:** CI and CHR/QEMU provide software and virtual RouterOS control-plane evidence only. Physical hAP ax³/Wi-Fi, real phone captive portal, VPS, live payment, printer, independent offsite restore and production data migration remain separate Beta/rollout gates.
- **Release status:** no Git tag, GitHub Release, production deployment, live migration or go-live is created by this integration.

Merging code into `main` does not itself create a version tag, GitHub Release, production deployment, or claim of production readiness. See the branch-specific status and acceptance documents for the exact software, virtual-hardware, and physical-hardware evidence.

## Documentation and development

- فارسی: [راهنمای اصلی پروژه](README_FA.md)
- Architecture and module boundaries: [docs/STRUCTURE_REFACTOR_ALPHA_2_8_FA.md](docs/STRUCTURE_REFACTOR_ALPHA_2_8_FA.md)
- Consolidation and test evidence: [execution log](docs/CONSOLIDATION_EXECUTION_LOG_2026-12-27.md).
- Repository working agreement: [AGENTS.md](AGENTS.md) and [AI_WORKFLOW_PROTOCOL.md](AI_WORKFLOW_PROTOCOL.md); use the [pull request template](.github/PULL_REQUEST_TEMPLATE.md).
- Runtime installation: use `requirements-lock.txt` for the tested, pinned dependency set. `requirements.txt` remains the compatibility-oriented dependency declaration.
- Release packaging: run `python tools/make_release.py` only when a package is requested or a release-candidate milestone requires one. Generated archives are not committed as source files.
