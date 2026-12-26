# WiFiYar

WiFiYar is a Python/Flask application for managing MikroTik hotspot access, customer accounts, reservations, orders, payments, and operations.

- فارسی: [راهنمای اصلی پروژه](README_FA.md)
- **Contributor and AI-agent rules:** [AGENTS.md](AGENTS.md) (quick working agreement) and [AI_WORKFLOW_PROTOCOL.md](AI_WORKFLOW_PROTOCOL.md) (detailed execution, testing, recovery, and evidence protocol).
- **Pull requests:** use the repository's [pull request template](.github/PULL_REQUEST_TEMPLATE.md).
- **Current development state:** read the branch-specific [STATUS.md](STATUS.md), changelog, and [release index](docs/RELEASES_INDEX_FA.md). Branch and version status can differ between workstreams; do not infer the active branch from this README.
- Architecture and module boundaries: [docs/STRUCTURE_REFACTOR_ALPHA_2_8_FA.md](docs/STRUCTURE_REFACTOR_ALPHA_2_8_FA.md)
- Release packaging: run `python tools/make_release.py` from the project root when a package is requested or a release-candidate milestone requires one. Generated archives are not committed as source files.
- Runtime installation: use `requirements-lock.txt` for the tested, pinned dependency set. `requirements.txt` remains the compatibility-oriented dependency declaration.
