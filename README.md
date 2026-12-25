# WiFiYar

WiFiYar is a Python/Flask application for managing MikroTik hotspot access, customer accounts, reservations, orders, payments, and operations.

- فارسی: [راهنمای اصلی پروژه](README_FA.md)
- Application version string: `alpha-6.0.1` (Alpha 6.0.1 working build). Current isolated branch: `alpha_6_routeros_upgrade_governance`; no tag, GitHub Release, merge to `main`, or deployment has been created. Current scope and remaining items: [STATUS.md](STATUS.md), [Alpha 6.0.1 changelog](CHANGELOG_ALPHA_6_0_1_FA.md), and [release index](docs/RELEASES_INDEX_FA.md).
- Architecture and module boundaries: [docs/STRUCTURE_REFACTOR_ALPHA_2_8_FA.md](docs/STRUCTURE_REFACTOR_ALPHA_2_8_FA.md)
- Release packaging: run `python tools/make_release.py` from the project root. Generated archives are not committed as source files.
- Runtime installation: use `requirements-lock.txt` for the tested, pinned dependency set. `requirements.txt` remains the compatibility-oriented dependency declaration.
