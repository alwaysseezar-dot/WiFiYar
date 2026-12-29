# GitHub Actions trigger-scope correction — execution log

Date: 2026-12-29  
Repository: `alwaysseezar-dot/WiFiYar`  
Base branch: `main`  
Base SHA: `ccbe31e31bf84dc5a50fcf176f753d0148271ca9`  
Work branch: `fix/ci-trigger-scopes-2026-12-29`

## Finding

The legacy Alpha-specific workflows used `pull_request.branches: [main]`, which means the PR **target** is main; it does not restrict the PR source branch to an Alpha branch. Consequently, feature PRs targeting main could start Alpha 7 workflows. Broad `tests/**` and `wifiyar/web/**` filters also caused the simulated-hardware workflow to run for unrelated RBAC/application changes.

## Changes

- `.github/workflows/alpha7-branch-guard.yml`: remove `main` from push and pull-request branch filters. The branch guard now runs only for Alpha 7.2 branch activity.
- `.github/workflows/alpha7-selftest.yml`: remove `main` from push and pull-request branch filters. Preserve the existing Alpha 7 workstream filters and paths.
- `.github/workflows/alpha8-operational-checks.yml`: replace `wifiyar/web/**` with the web modules exercised by its acceptance job; remove the unrelated RBAC test as a standalone trigger; add the watchdog/liveness tests used by the job; remove self-triggering workflow-file paths. Its scoped post-merge main push checks remain.
- `.github/workflows/alpha8-simulated-hardware.yml`: replace generic `tests/**` and `wifiyar/web/**` with explicit RouterOS/payment/reservation/infrastructure/browser-printer tests and the application modules those scenarios exercise. Remove the self-triggering workflow path. The existing main/Alpha 8 push and main-targeted PR triggers remain scoped by these paths.
- `.github/workflows/alpha9-reservation-identity.yml`: replace `wifiyar/migrations/**` with `wifiyar/db.py` and reservation migrations 0038/0039; remove the self-triggering workflow path. A shared migration-runner change intentionally still runs reservation regressions.
- `CHANGELOG.md`: record the workflow-trigger correction.

## Expected behavior for Developer PR #46

Given its current changed files:
- Alpha 7.2 branch guard: **not triggered** (PR base is main, no longer in the branch filter).
- Alpha 7.x focused recovery: **not triggered** (PR base is main, no longer in the branch filter).
- Alpha 8 operational checks: **not triggered** (no changed file matches its scoped Alpha 8 paths).
- Simulated-hardware acceptance: **not triggered** (no changed file matches its explicit simulation test/module paths).
- Alpha 9 reservation identity: **triggered intentionally** because `wifiyar/db.py` changes the shared migration runner; the broad migration wildcard no longer makes an unrelated migration sufficient on its own.
- Main PR full gate: **still triggered** for every PR targeting main.

## Validation and boundaries

- Workflow trigger definitions were reviewed against the commands and modules actually used by each job.
- The current PR #46 change list was checked against the narrowed filters; no Alpha 7, Alpha 8 operational, or simulated-hardware filter match remains.
- GitHub Actions on the resulting review PR will provide the repository-native workflow parsing and main full-gate validation. No product test suite was manually rerun for this workflow-only change.
- No changes were made to `main`, existing Alpha source branches, repository settings, secrets, environments, production systems, or deployment targets.
- No workflow was manually dispatched and no historical run was cancelled as part of this correction.
