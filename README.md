# WiFiYar

WiFiYar is a Python/Flask application for managing MikroTik hotspot access, customer accounts, reservations, orders, payments, and operations.

- فارسی: [راهنمای اصلی پروژه](README_FA.md)
- Application version string: `alpha-4.0.1` (intentionally unchanged). Current isolated preparation branch: `alpha_6_routeros_upgrade_governance`; it is not an official Alpha 6 release. Scope and validation status: [STATUS.md](STATUS.md), [Alpha 6 preparation notes](CHANGELOG_ALPHA_4_0_2_FA.md).
- Architecture and module boundaries: [docs/STRUCTURE_REFACTOR_ALPHA_2_8_FA.md](docs/STRUCTURE_REFACTOR_ALPHA_2_8_FA.md)
- Release packaging: run `python tools/make_release.py` from the project root. Generated archives are not committed as source files.
- Runtime installation: use `requirements-lock.txt` for the tested, pinned dependency set. `requirements.txt` remains the compatibility-oriented dependency declaration.
