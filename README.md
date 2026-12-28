# WiFiYar

WiFiYar is a Python/Flask application for managing MikroTik hotspot access, customer accounts, reservations, orders, payments, and operations.

## Version and project status

- **Application version identifier:** `alpha-7.2.0` remains unchanged; no version tag or GitHub Release was created.
- **Current canonical `main` baseline (2026-12-28):** protected `main` is the base of PR [#41](https://github.com/alwaysseezar-dot/WiFiYar/pull/41) at `f40dc4191c7dcb0350deb3a8f1112583f0cc23fc`. The Alpha 9 integration work has not been merged to `main`; no change to main, release, migration or deployment is claimed.
- **Current integration review:** PR [#41](https://github.com/alwaysseezar-dot/WiFiYar/pull/41) is an open draft from `integration/alpha9-consolidation-2026-12-28`. It combines the Alpha 9 accessibility/RBAC/security work, Cafe Pi terms and payment-readiness links, reservation-specific hotspot identity, fixed-ZIP remediation and the owner findings register. Original source branches are preserved. See [the open-issues register](docs/OPEN_ISSUES_REGISTER.md) and [the Alpha 9 execution log](docs/ALPHA9_CONSOLIDATION_EXECUTION_LOG_2026-12-28.md) for verified dispositions and limits.
- **Current software CI evidence on code head `6a0bdb5282fcba14220d544c312a059c9774e62c`:** the PR-triggered full gate passed all four jobs in [run 52182685049](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52182685049); the reservation-isolation, public-terms, Alpha 8 operational, branch-guard, self-test/recovery and simulated-acceptance workflows also passed. A separate push-triggered run on the same SHA failed one browser test after 1,161 tests; the failure and exact test are recorded in `STATUS.md` and the issue register. Do not describe the overall CI result as uniformly green until that separate failure is resolved.
- **Alpha 9 finding disposition:** R-01, R-04's original stale expectations/coverage gap, R-06, R-07 and R-11 are resolved in integration code; R-12's reservation-scoped software isolation is implemented but not rolled out live. R-03 is partial. R-02, R-05, R-08, R-09 and R-10 remain open. R-13's current-facing documentation conflict is corrected.
- **Historical baseline:** PR [#33](https://github.com/alwaysseezar-dot/WiFiYar/pull/33) was squash-merged to `main` at `5f6d07f37aea41363d29b06b33c51a6771513da8`, bringing Alpha 8 operational/POS work, reservation-code session scoping, the opt-in RouterOS CHR/QEMU harness, repository guidance and the selectively imported Android Alpha 0.3 client. PR [#34](https://github.com/alwaysseezar-dot/WiFiYar/pull/34) then made a documentation-only update; its resulting `main` SHA `f5d3bc945c804d93503e3ec7d75714d0c68bf914` was the historical base for PR #35, not the current PR #41 base. Earlier benchmark and CI results remain attached to those exact historical commits.
- **Acceptance boundary:** Android remains under `android/`; older Android backend/auth/installer changes were excluded. CHR/QEMU is virtual RouterOS control-plane evidence only, not hAP ax³/Wi-Fi acceptance. Physical hAP ax³/Wi-Fi, phones/captive portal, VPS, live payment, printer mechanics, remote backup/restore and production pilot remain separate Beta gates.
- **Release status:** PR #41 is a draft integration review only. No Git tag, GitHub Release, production deployment, live migration or go-live has been created.

Merging code into `main` does not by itself create a version tag, GitHub Release, production deployment, or claim of production readiness. See the branch-specific status and acceptance documents for the exact software, virtual-hardware, and physical-hardware evidence.

## Documentation and development

- فارسی: [راهنمای اصلی پروژه](README_FA.md)
- Architecture and module boundaries: [docs/STRUCTURE_REFACTOR_ALPHA_2_8_FA.md](docs/STRUCTURE_REFACTOR_ALPHA_2_8_FA.md)
- Consolidation and test evidence: [execution log](docs/CONSOLIDATION_EXECUTION_LOG_2026-12-27.md).
- Repository working agreement: [AGENTS.md](AGENTS.md) and [AI_WORKFLOW_PROTOCOL.md](AI_WORKFLOW_PROTOCOL.md); use the [pull request template](.github/PULL_REQUEST_TEMPLATE.md).
- Runtime installation: use `requirements-lock.txt` for the tested, pinned dependency set. `requirements.txt` remains the compatibility-oriented dependency declaration.
- Release packaging: run `python tools/make_release.py` only when a package is requested or a release-candidate milestone requires one. Generated archives are not committed as source files.
