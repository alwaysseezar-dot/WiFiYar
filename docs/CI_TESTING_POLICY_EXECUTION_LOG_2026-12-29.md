# CI policy and Beta milestone correction — execution log

Date: 2026-12-29  
Repository: `alwaysseezar-dot/WiFiYar`  
Target branch: `main`  
Work branch: `fix/ci-targeted-pr-gates-2026-12-29`  
Base SHA: `f852d7e535f66a6b20b47b50b4f04050fd4d3719`

## Findings

The main PR workflow ran the complete Python/Chromium suite for every PR and also had a `push` trigger on `main`, repeating the full suite after merge. Several expensive legacy Alpha workflows also targeted `main`, including broad path filters. A subsequent protected-branch merge attempt exposed a stale required status check, `Alpha 7.2 branch guard`, left over from an older Alpha baseline. The live protection configuration was inspected and only that stale context was replaced with the four current main PR gate checks. The detailed Beta physical test matrix existed, but did not provide one ordered, VPS-first tracker.

## Intended policy

- Keep one automatic PR validation workflow for `main`.
- Run static/style/compile/JavaScript checks, Bandit and dependency audit on the PR.
- Select directly affected test modules for routine changes; install Chromium only for selected browser modules.
- Fall back to the full Python/Chromium suite for dependency locks, migrations/schema/database changes, shared test support, global runtime and unclassified source.
- Make the complete suite a manual milestone workflow and remove the duplicate post-merge run.
- Keep all legacy Alpha workflows, including the Alpha 7.2 branch guard, on their owning workstream branches or manual dispatch. Require the four current main PR gate jobs instead.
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

- **PASS — final code-change head `0d86bf014de8db599996cf04f866ae4b18ec554a`:** all four current required checks passed in [run 52464798559](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52464798559). Changed-path selection ran only `tests.test_ci_test_selection` (12/12 passed); Chromium install and full-suite fallback were skipped. The obsolete Alpha guard did not run on this `main` PR.
- **PASS — final documentation-only head `49ff7a8b4ddd3298e1877d5280a23864b7af86b8`:** all four current required checks passed in [run 52465005215](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52465005215). The selector correctly found no product test modules in the docs-only delta.

- Current protection read-back: require `Python, project style and website JavaScript checks`, `Application static security scan`, `Locked dependency vulnerability audit`, and `Focused Python and Chromium regression tests` (all from GitHub Actions app ID 15368). The obsolete Alpha context is no longer required.

- Branch creation from exact base SHA: passed.
- PR head when opened: 24 commits ahead of base, 0 behind. The branch subsequently gained correction commits for stale protection; exact current head is verified in the final PR report. No force-push.
- **PASS — CI selector tests:** 12 tests passed in 0.000s on exact PR head `032412dc0359cf9f788d9e668ce169dc67eb7a2d`; run [52463415459](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52463415459).
- **PASS — main PR fast gate and manual full-suite workflow:** four jobs succeeded on exact PR head `032412dc0359cf9f788d9e668ce169dc67eb7a2d`; full-suite fallback and Chromium install were skipped. Run [52463415459](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52463415459).
- **PASS — workflow trigger scope after final correction:** only the main fast gate runs for PRs to `main`; all Alpha workflows, including the obsolete Alpha 7.2 branch guard, are scoped to their workstream branches or manual dispatch. Android remains path-filtered to `android/**`.
- Initial squash merge attempt was **blocked** by the stale required context `Alpha 7.2 branch guard`. After inspecting live settings, `main` protection was updated to replace that one context with the four current PR gate checks. Admin enforcement, strict up-to-date status checks, linear history, and conversation resolution were preserved.
- Complete Python/Chromium suite: not run for this CI/documentation policy change; it remains a manual milestone gate.
- VPS purchase and SSH access: ready per owner confirmation.
- VPS baseline/configuration and live service acceptance: not verified as part of this repository change.
- Real RouterOS, payment sandbox/live settlement, physical printer, independent restore and go-live: pending Beta milestones.
- Merge attempt #1: **blocked** by obsolete required status check `Alpha 7.2 branch guard`; corrected the `main` required-check list to the four current PR gate checks instead of reviving an obsolete Alpha workflow.
- Branch protection update: **passed**; admin enforcement, strict status checks, linear history, and conversation resolution remain enabled. No bypass or weakening of branch protection was used.
- No production deployment or VPS change performed.
