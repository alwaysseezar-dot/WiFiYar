# WiFiYar

WiFiYar is a Python/Flask application for managing MikroTik hotspot access, customer accounts, reservations, orders, payments, and operations.

## Version and project status

- **Application version identifier:** `alpha-7.2.0`.
- **Canonical integration branch:** `main` is protected and canonical. It contains the reviewed Alpha 7.2.0 baseline (PR #20, merge SHA `e3b34b6e24958d031b81fdd592a31cf58e485b97`) plus the username-first customer-account integration from PR #30, squash-merged on 2026-12-27 (current merge SHA `b0f36d8f8b293de170318b8863014cebd9cda6bb`). The application version identifier remains `alpha-7.2.0`; PR #30 did not create a new version tag or release. New Alpha and Android work remains isolated on its own branches until separately reviewed and approved.
- **Current Alpha 7.2 scope and external acceptance status:** see [STATUS.md](STATUS.md), [Alpha 7.2.0 changelog](CHANGELOG_ALPHA_7_2_0_FA.md), and [Alpha roadmap](ALPHA_ROADMAP_FA.md).
- **Release history and packaging index:** see [docs/RELEASES_INDEX_FA.md](docs/RELEASES_INDEX_FA.md).

Merging code into `main` does not by itself create a version tag, GitHub Release, production deployment, or claim of production readiness. See the branch-specific status and acceptance documents for the exact software, virtual-hardware, and physical-hardware evidence.

## Documentation and development

- فارسی: [راهنمای اصلی پروژه](README_FA.md)
- Architecture and module boundaries: [docs/STRUCTURE_REFACTOR_ALPHA_2_8_FA.md](docs/STRUCTURE_REFACTOR_ALPHA_2_8_FA.md)
- Runtime installation: use `requirements-lock.txt` for the tested, pinned dependency set. `requirements.txt` remains the compatibility-oriented dependency declaration.
- Release packaging: run `python tools/make_release.py` only when a package is requested or a release-candidate milestone requires one. Generated archives are not committed as source files.
