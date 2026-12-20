# WiFiYar AI Change & Test Protocol

This document defines the mandatory process for every change or test requested by the repository owner.

## 1. Confirm the target before acting
- Confirm the repository, current branch, and requested scope from the latest GitHub state.
- For the current optimization work, use `optimization` unless the owner explicitly names another branch.
- Never write to `main` or any other branch without explicit authorization.
- Do not assume a prior branch, commit, workflow run, or test result is still current; re-check it.

## 2. Inspect before changing
- Read the relevant source, tests, workflow configuration, and recent history before editing.
- Identify the expected behavior and acceptance criteria.
- Prefer the smallest change that addresses the demonstrated cause.
- Do not weaken, skip, or relax a test merely to make CI green unless the owner explicitly approves that change and its rationale is documented.

## 3. Make changes safely on GitHub
- Commit requested repository changes to the confirmed target branch.
- Keep unrelated files and branches untouched.
- For an existing file, fetch its latest contents and SHA immediately before updating it.
- For a new file, verify that the path does not already exist.
- Report the exact commit SHA and changed paths after a successful write.

## 4. Run and verify tests
- Run only the requested tests when the owner asks for a targeted run; run broader regression tests when the change requires them.
- Check the actual job and step results, not just the overall workflow conclusion.
- Distinguish clearly between `success`, `failure`, `cancelled`, `queued`, `in_progress`, and `skipped`.
- A queued or cancelled job is not an executed test. Never describe it as passed.
- If a hosted runner is unavailable, state that the test has not run and identify the external blocker. Do not claim to have bypassed a queue or forced a runner unless the platform confirms it.
- Never silently retry, duplicate, or broaden a run when the owner requested a single targeted run.
- Preserve failing logs and investigate the cause; do not hide failures behind non-blocking workflow settings.

## 5. Final verification and reporting
For each request, report:
1. Repository and branch.
2. Files changed, or tests requested.
3. Commit SHA, if a commit was created.
4. Workflow run URL and job/step status, if tests were run.
5. Actual failures, blockers, and tests not run.
6. What remains to be done.

Do not claim a change, test, or deployment is complete until GitHub confirms the corresponding result. Accuracy is more important than speed. If an action cannot be performed with the available permissions or tools, say so plainly and do not imply otherwise.

## 6. No unapproved scope changes
- Do not modify production configuration, secrets, branch protection, deployment targets, or unrelated branches without explicit approval.
- Do not change test thresholds to conceal performance regressions.
- Do not merge changes into `main` unless explicitly instructed.
