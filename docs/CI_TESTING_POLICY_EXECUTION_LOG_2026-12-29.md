# CI policy and Beta milestone correction — execution log

Date: 2026-12-29  
Repository: `alwaysseezar-dot/WiFiYar`  
Target branch: `main`  
Work branch: `fix/ci-targeted-pr-gates-2026-12-29`  
Base SHA: `f852d7e535f66a6b20b47b50b4f04050fd4d3719`

## Findings

The main PR workflow ran the complete Python/Chromium suite for every PR and also had a `push` trigger on `main`, repeating the full suite after merge. Legacy Alpha workflows also targeted `main`, including broad path filters. The detailed Beta physical test matrix existed, but did not provide one ordered, VPS-first tracker.

## Intended policy

- Keep one automatic PR validation workflow for `main`.
- Run static/style/compile/JavaScript checks, Bandit and dependency audit on the PR.
- Select directly affected test modules for routine changes; install Chromium only for selected browser modules.
- Fall back to the full Python/Chromium suite for dependency locks, migrations/schema/database changes, shared test support, global runtime and unclassified source.
- Make the complete suite a manual milestone workflow and remove the duplicate post-merge run.
- Keep legacy Alpha acceptance on workstream branches or manual dispatch, not generic `main` PRs.
- Add an ordered Beta tracker that records VPS purchase/SSH availability as ready but leaves operational acceptance pending evidence.

## Files

- `.github/workflows/main-pr-full-gate.yml`
- `.github/workflows/main-full-regression.yml`
- `.github/workflows/alpha7-branch-guard.yml`
- `.github/workflows/alpha7-selftest.yml`
- `.github/workflows/alpha8-operational-checks.yml`
- `.github/workflows/alpha8-simulated-hardware.yml`
- `.github/workflows/alpha9-reservation-identity.yml`
- `.github/workflows/alpha9-site-focused.yml`
- `tools/ci_select_tests.py`
- `tests/test_ci_test_selection.py` (12 focused selector cases)
- `docs/CI_TESTING_POLICY.md`
- `docs/BETA_MILESTONES_FA.md`
- `AGENTS.md`
- `AI_WORKFLOW_PROTOCOL.md`
- `STATUS.md`
- `CHANGELOG.md`
- `docs/HARDWARE_ACCEPTANCE_FA.md`
- `README_FA.md`

## Validation checkpoint

- Branch creation from exact base SHA: passed.
- Change set at PR creation: branch was 24 commits ahead of base and 0 behind; each GitHub write used the latest blob SHA. No force-push.
- **PASS — CI selector tests:** 12 tests passed in 0.000s on exact PR head `032412dc0359cf9f788d9e668ce169dc67eb7a2d`; run [52463415459](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52463415459).
- **PASS — main PR fast gate and manual full-suite workflow:** four jobs succeeded on exact PR head `032412dc0359cf9f788d9e668ce169dc67eb7a2d`; full-suite fallback and Chromium install were skipped. Run [52463415459](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52463415459).
- **PASS — workflow trigger scope:** all workflow files inspected. For PR #50 only the main gate ran; no Alpha matrix ran. Android remains path-filtered to `android/**`.
- Complete Python/Chromium suite: not run for this CI/documentation policy change; it remains a manual milestone gate.
- VPS purchase and SSH access: ready per owner confirmation.
- VPS baseline/configuration and live service acceptance: not verified as part of this repository change.
- Real RouterOS, payment sandbox/live settlement, physical printer, independent restore and go-live: pending Beta milestones.
- No merge, branch-protection change, production deployment or VPS change performed.
