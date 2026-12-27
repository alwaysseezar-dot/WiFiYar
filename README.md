# WiFiYar

WiFiYar is a Python/Flask application for managing MikroTik hotspot access, customer accounts, reservations, orders, payments, and operations.

## Version and project status

- **Application version identifier:** `alpha-7.2.0` (unchanged by the integration; no new version tag was created).
- **Canonical branch:** protected `main` is at `5f6d07f37aea41363d29b06b33c51a6771513da8`.
- **Consolidated integration:** PR [#33](https://github.com/alwaysseezar-dot/WiFiYar/pull/33) was squash-merged on 2026-12-27. It brings the Alpha 8 operational/POS work, reservation-code session scoping, the opt-in RouterOS CHR/QEMU harness, repository working guidance, and the selectively imported Android Alpha 0.3 client into `main`. The exact PR head was `2ab488f084bf27230952a88f360d0bc568161141`; all nine PR-head check runs passed.
- **Post-merge checks:** on the exact `main` SHA, the Alpha 8 focused regressions, focused self-test/recovery, branch guard, infrastructure/backup, Chromium label-print, and Zarinpal simulator jobs passed; the RouterOS API/hotspot simulator was still in progress at the last verification.
- **Preserved history:** integration and historical source branches remain available; no branch was reset or force-pushed. Android files are under `android/`; old Android backend/auth/installer changes were excluded.
- **Acceptance boundary:** CHR/QEMU is virtual RouterOS control-plane evidence only. Physical hAP ax³/Wi-Fi, phones, VPS, live payment, printer mechanics, remote backup/restore, and production pilot remain Beta work.
- **Release status:** no Git tag, GitHub Release, deployment, or go-live was created by this merge.



Merging code into `main` does not by itself create a version tag, GitHub Release, production deployment, or claim of production readiness. See the branch-specific status and acceptance documents for the exact software, virtual-hardware, and physical-hardware evidence.

## Documentation and development

- فارسی: [راهنمای اصلی پروژه](README_FA.md)
- Architecture and module boundaries: [docs/STRUCTURE_REFACTOR_ALPHA_2_8_FA.md](docs/STRUCTURE_REFACTOR_ALPHA_2_8_FA.md)
- Consolidation and test evidence: [execution log](docs/CONSOLIDATION_EXECUTION_LOG_2026-12-27.md).
- Repository working agreement: [AGENTS.md](AGENTS.md) and [AI_WORKFLOW_PROTOCOL.md](AI_WORKFLOW_PROTOCOL.md); use the [pull request template](.github/PULL_REQUEST_TEMPLATE.md).
- Runtime installation: use `requirements-lock.txt` for the tested, pinned dependency set. `requirements.txt` remains the compatibility-oriented dependency declaration.
- Release packaging: run `python tools/make_release.py` only when a package is requested or a release-candidate milestone requires one. Generated archives are not committed as source files.
