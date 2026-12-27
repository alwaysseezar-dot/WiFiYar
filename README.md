# WiFiYar

WiFiYar is a Python/Flask application for managing MikroTik hotspot access, customer accounts, reservations, orders, payments, and operations.

## Version and project status

- **Application version identifier:** `alpha-7.2.0` (unchanged; no new version tag was created).
- **Canonical branch:** protected `main` remains the canonical branch. PR #35 was prepared against base SHA `f5d3bc945c804d93503e3ec7d75714d0c68bf914`.
- **Code integration:** PR [#33](https://github.com/alwaysseezar-dot/WiFiYar/pull/33) was squash-merged at `5f6d07f37aea41363d29b06b33c51a6771513da8`. It brings Alpha 8 operational/POS work, reservation-code session scoping, the opt-in RouterOS CHR/QEMU harness, repository working guidance, and the selectively imported Android Alpha 0.3 client into `main`. All nine PR-head check runs passed.
- **Documentation follow-up:** PR [#34](https://github.com/alwaysseezar-dot/WiFiYar/pull/34) was a documentation-only squash merge; it moved `main` to `f5d3bc945c804d93503e3ec7d75714d0c68bf914` (the base SHA for PR #35) and did not change application code.
- **Post-PR #34 checks on PR #35's base `main` SHA:** branch guard, focused self-test/recovery, all five simulated-hardware jobs, and Alpha 8 focused regressions all passed (the benchmark job succeeded on attempt 2). The shared-IP benchmark first failed at aggregate p95 2.55s, then passed on retry at 1.40s; both attempts had zero 5xx/network errors and zero 429s. See `STATUS.md` for endpoint metrics and the separate attempt records.
- **Preserved history and acceptance boundary:** integration and source branches remain available; Android files are under `android/` and old Android backend/auth/installer changes were excluded. CHR/QEMU is virtual RouterOS control-plane evidence only; physical hAP ax³/Wi-Fi, phones, VPS, live payment, printer mechanics, remote backup/restore, and production pilot remain Beta work.
- **Release status:** no Git tag, GitHub Release, deployment, or go-live was created by these merges.

Merging code into `main` does not by itself create a version tag, GitHub Release, production deployment, or claim of production readiness. See the branch-specific status and acceptance documents for the exact software, virtual-hardware, and physical-hardware evidence.

## Documentation and development

- فارسی: [راهنمای اصلی پروژه](README_FA.md)
- Architecture and module boundaries: [docs/STRUCTURE_REFACTOR_ALPHA_2_8_FA.md](docs/STRUCTURE_REFACTOR_ALPHA_2_8_FA.md)
- Consolidation and test evidence: [execution log](docs/CONSOLIDATION_EXECUTION_LOG_2026-12-27.md).
- Repository working agreement: [AGENTS.md](AGENTS.md) and [AI_WORKFLOW_PROTOCOL.md](AI_WORKFLOW_PROTOCOL.md); use the [pull request template](.github/PULL_REQUEST_TEMPLATE.md).
- Runtime installation: use `requirements-lock.txt` for the tested, pinned dependency set. `requirements.txt` remains the compatibility-oriented dependency declaration.
- Release packaging: run `python tools/make_release.py` only when a package is requested or a release-candidate milestone requires one. Generated archives are not committed as source files.
