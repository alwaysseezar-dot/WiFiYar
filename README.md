# WiFiYar

WiFiYar is a Python/Flask application for managing MikroTik hotspot access, customer accounts, reservations, orders, payments, and operations.

## Version and project status

- **Application version identifier:** `alpha-7.2.0`.
- **Canonical branch:** `main` remains protected and canonical at `3ef137e95edc1b67caf0ce42cc65affacd469ead`, with the reviewed Alpha 7.2.0 baseline and username-first customer accounts. It has not been changed by the current integration work.
- **Active consolidated server candidate:** `alpha_8_consolidated_integration_2026-12-27` is a separate integration branch based on that `main` commit. It contains Alpha 8 operational/cashier work (PR #19), reservation-code session scoping (PR #32), and the opt-in RouterOS CHR/QEMU virtual integration harness (PR #17). These changes are not in `main`, do not create a new application version/tag/GitHub Release, and are not deployed.
- The original Alpha 8, reservation-security, CHR, historical Alpha 6/7, and Android source branches are being preserved. Old Alpha 6/7 work and the separate Android app stream are not folded into this server candidate.
- **Current Alpha 7.2 scope and external acceptance status:** see [STATUS.md](STATUS.md), [Alpha 7.2.0 changelog](CHANGELOG_ALPHA_7_2_0_FA.md), and [Alpha roadmap](ALPHA_ROADMAP_FA.md).
- **Release history and packaging index:** see [docs/RELEASES_INDEX_FA.md](docs/RELEASES_INDEX_FA.md).

Merging code into `main` does not by itself create a version tag, GitHub Release, production deployment, or claim of production readiness. See the branch-specific status and acceptance documents for the exact software, virtual-hardware, and physical-hardware evidence.

## Documentation and development

- فارسی: [راهنمای اصلی پروژه](README_FA.md)
- Architecture and module boundaries: [docs/STRUCTURE_REFACTOR_ALPHA_2_8_FA.md](docs/STRUCTURE_REFACTOR_ALPHA_2_8_FA.md)
- Repository working agreement: [AGENTS.md](AGENTS.md) and [AI_WORKFLOW_PROTOCOL.md](AI_WORKFLOW_PROTOCOL.md); use the [pull request template](.github/PULL_REQUEST_TEMPLATE.md).
- Runtime installation: use `requirements-lock.txt` for the tested, pinned dependency set. `requirements.txt` remains the compatibility-oriented dependency declaration.
- Release packaging: run `python tools/make_release.py` only when a package is requested or a release-candidate milestone requires one. Generated archives are not committed as source files.
