# WiFiYar

WiFiYar is a Python/Flask application for managing MikroTik hotspot access, customer accounts, reservations, orders, payments, and operations.

- فارسی: [راهنمای اصلی پروژه](README_FA.md)
- Current version candidate: `alpha-3.0.2` (branch `alpha-3.0.2`; based on Alpha 3.0.1). Status and validation gates: [STATUS.md](STATUS.md). Patch notes: [CHANGELOG_ALPHA_3_0_2_FA.md](CHANGELOG_ALPHA_3_0_2_FA.md). The earlier Alpha 3 macOS CI job was cancelled; macOS validation remains unconfirmed.
- Architecture and module boundaries: [docs/STRUCTURE_REFACTOR_ALPHA_2_8_FA.md](docs/STRUCTURE_REFACTOR_ALPHA_2_8_FA.md)
- Release packaging: run `python tools/make_release.py` from the project root. Generated archives are not committed as source files.
- Runtime installation: use `requirements-lock.txt` for the tested, pinned dependency set. `requirements.txt` remains the compatibility-oriented dependency declaration.
