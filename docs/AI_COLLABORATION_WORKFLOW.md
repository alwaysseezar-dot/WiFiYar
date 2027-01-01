# AI collaboration and execution workflow

**Purpose:** Make work with the owner continuous, low-friction, evidence-based and safe across sessions. This document supplements `AGENTS.md` and `AI_WORKFLOW_PROTOCOL.md`; it does not override a newer explicit owner instruction.

## 1. Start every session by resuming, not restarting

1. Identify the requested outcome and the exact project/repository. Do not infer the target from an old chat or a branch name.
2. Read the live `AGENTS.md`, `AI_WORKFLOW_PROTOCOL.md`, `STATUS.md`, current changelog section, relevant execution log, acceptance tracker and relevant subsystem docs.
3. Query live GitHub state: default branch SHA, active branch SHA, open PRs, base/head SHAs, exact-head workflow runs and required checks.
4. Compare the execution log's last confirmed SHA with the live branch. Inspect intervening commits if they differ. Resume at the first unfinished action; never recreate completed work.
5. Keep one concise current checkpoint with **completed / pending / blocked / failed / not run** states. Do not repeat findings already recorded unless new evidence changes them.

A memory, README hash, old CI run, prior assistant statement or local checkout is not authoritative when live repository evidence is available.

## 2. Keep project and environment boundaries absolute

- The WiFiYar application repository is the canonical source for the application. `main` remains protected and is never edited directly.
- The existing private preview/operations repository is the home for preview-only deployment control, operational helpers, preview infrastructure procedures and preview execution records. Do not create a duplicate preview repository or duplicate deployment stack.
- Never merge preview-only implementation, design assets, preview configuration, preview deployment workflows, preview data or preview infrastructure into WiFiYar `main`. Do not treat a preview branch or PR as approved application work.
- Keep preview and application PRs, CI evidence, deployment records and acceptance claims distinct. A preview deployment is not a WiFiYar application deployment or Beta acceptance.
- The current preview has a material data boundary: reservation submissions can write to the shared current WiFiYar database, while payments are disabled. Do not call it an isolated staging environment or assume its data is disposable. Confirm the actual target and data effects before any write or reset.
- Do not change production, customer, financial, payment, router, DNS, certificate, admin-access or live service state as an incidental part of development or preview work.

## 3. Plan one coherent change before touching files

Before editing, state the intended behavior, acceptance criteria, target branch/base SHA, expected files, explicitly protected files and focused validation. Inspect the actual implementation, tests, workflow definitions, docs and recent history that govern the change.

Make the smallest coherent patch. Do not combine unrelated cleanup, formatting, dependency upgrades, refactors or version changes. Fetch the latest file content/blob SHA before every update. If a branch moves, stop and rebuild against its new head; never force-push or overwrite another workstream.

For imported archives:
- Identify the exact user-supplied archive path/name for this task; never reuse a remembered ZIP filename.
- Inspect archive contents before extraction. Reject absolute paths, traversal, symlinks/special files, duplicate or case-colliding paths and unreasonable expanded size/file counts.
- Use the approved GitHub Actions extraction workflow when applicable. Verify the extracted manifest and source provenance. Never assume a ZIP is the repository root or silently import old backend/config/installer snapshots.
- Keep extraction, review, tests, packaging and deployment as separate operations.

## 4. Test only the affected behavior

- Focused tests are the default. Select tests from changed behavior and direct dependencies, not from broad module names or obsolete branch workflows.
- Before dispatch, inspect the diff and report exact selected and excluded domain groups, expanded concrete test modules and counts. The tests/groups/ suite entrypoints are non-overlapping and each concrete test module has one owner. Exclude unrelated groups with a documented reason; do not omit relevant regressions. Always preflight the expanded selection with tools/run_bounded_tests.py --plan before any test execution.
- Do not run the full suite after every small patch. Reserve full Python/Chromium or broad matrices for integration milestones, release candidates, cross-cutting changes, security/data-integrity risk or explicit owner request.
- For documentation-only changes, validate Markdown, links and referenced paths. Do not run product suites unless executable workflow/configuration behavior changed.
- Inspect workflow triggers, branch/path filters, permissions, concurrency, runner, job dependencies and commands before relying on or dispatching it.
- A run is evidence only for the exact candidate it checked out. For PRs, record the PR head SHA, base SHA and tested merge-candidate SHA; queued, waiting, running, skipped, cancelled, missing or failed jobs are not passes. If the head or base changes, wait for refreshed checks.
- The final candidate's selector covers the complete diff against the current base. Earlier runs on older commits or partial scopes are not additive evidence for merging.
- Do not rerun the full suite merely because a normal merge completed when the required final-candidate checks passed and the resulting `main` tree matches the tested candidate tree. If the tree differs, rerun applicable checks; broaden only when the selector/risk policy or a milestone/release gate requires it.
- Do not launch duplicate or overlapping workflows. Retry only a failed/unavailable job when supported and justified. Never run obsolete Alpha workflows for unrelated current branches.
- Report the actual selected/excluded test counts, commands, exact SHA, run URL and job outcomes. A focused pass is not a full-suite pass.

### Final validation and merge — one pass

1. Before the final gate, finish the substantive review: inspect the complete diff, changed-file list, review threads, required documentation, test selection and current base/head SHAs. Update status and changelog now, not after a green run.
2. Start one final gate for that candidate and then freeze the PR branch. Do not add cosmetic cleanup, wording changes, formatting-only commits or unrelated improvements while checks are queued or running. Keep non-blocking polish for a separate follow-up.
3. If a real correctness, security, required-documentation or release blocker is discovered, fix it and accept that the previous green result is stale. Run one refreshed gate against the new exact head/base; never bypass required checks to save time.
4. Read the workflow result and all required job states together. A required job is passed only when GitHub reports success; for a verified docs-only change, the scope job must succeed and the four existing required jobs may be skipped by their job-level conditions. Do not repeatedly poll an active run or launch a duplicate run; re-check only after a meaningful wait.
5. Once the exact head/base is still current, all required checks are successful, required approvals are satisfied, no blocking review thread remains, and GitHub reports the PR mergeable, merge in the same session when the owner has explicitly authorized it. Do not add another review loop or routine post-merge test run.
6. After merging, compare the merged `main` tree with the tested candidate tree. When the tree IDs match, keep the existing test evidence and do not rerun solely because squash merge created a new commit SHA. If the trees differ, run only the applicable required checks.

The merge remains owner-authorized: green checks and mergeability do not independently grant permission to merge.

## 5. VPS and owner-effort discipline

Use connected GitHub/operations integrations and existing verified helpers before asking the owner to operate a terminal or manually copy files. Do not ask the owner to repeat setup, installation, diagnostics or checks already verified.

Before any VPS command that can inspect or mutate application state:
- Read the current private operations runbook, helper and workflow.
- Confirm the actual systemd unit's `WorkingDirectory`, `ExecStart` and `EnvironmentFile`; an interactive SSH shell does not inherit systemd's environment automatically.
- Confirm the checkout SHA, interpreter, `APP_ENV`, `DB_PATH`, backup target and service identity. Never print the full environment file or secrets.
- Distinguish GitHub source, deployed source and manual server edits. A hotfix on the VPS is not a source fix or a merge.
- Use read-only diagnostics first. For destructive database/test resets, verify the actual database and prove no real customer/financial activity or live external transaction is present.
- Treat the current application VPS as a testing/Beta-preparation target when the owner has confirmed that state. The checkout and test-only artifacts may be recreated from the exact approved GitHub SHA; this does not authorize public go-live, live payments, production router changes or destructive actions against real activity.

Owner-run commands are a last resort, not the default workflow. Before giving one, validate its source, syntax, target, prerequisites, failure containment and rollback. Prefer one fixed reviewed script or one short command. Never send an unguarded `set -e` sequence into an interactive root shell. Do not put secrets in command arguments, shell history or logs.

### Bounded failure rule

A failed operation starts diagnosis, not another guessed command:
1. Make one bounded attempt with timeout and captured output.
2. Inspect the exact failing step, exit code and sanitized evidence.
3. Verify one root cause against source/config/runtime evidence.
4. Fix it and add a regression test where practical.
5. Retry once with the same intended target and inputs.
6. After two consecutive assistant-caused failures, stop the operational loop, preserve the last known-good state and redesign the approach. Do not send a third improvised command.

## 6. Keep acceptance gates separate

| Gate | Evidence | Does not prove |
|---|---|---|
| Infrastructure | Exact deployment run, target, SHA and service health | Functional correctness |
| Functionality | API contracts, representative flows and focused regressions | Security or visual acceptance |
| Security/scope | Access boundaries, payment state, path/service scope, data-write boundaries | Product correctness |
| Visual/product | Comparison to original references at agreed desktop/mobile sizes and content states | Deployment, migration or Beta readiness |
| Hardware/real-world | Actual target hardware/provider/device evidence | Anything not exercised |

A selector changing, stylesheet loading, HTTP 200, screenshot existing or successful deployment is not visual acceptance. Compare each design with its original reference at the agreed viewports and record concrete mismatches. Simulations and CHR do not prove physical hAP ax³, ISP, phone, payment gateway or printer acceptance.

## 7. Documentation and recovery are part of the work

- Every code, config, schema, API, security, workflow, deployment or user-visible change includes relevant docs in the same PR where practical.
- Update `STATUS.md` and `CHANGELOG.md` when current status, test evidence, security boundaries or release readiness materially changes. Never imply merge means release/deployment.
- For multi-step work, maintain a durable execution log: approved base, branch, SHAs, findings, changed paths, exact tests/runs, outcomes, failures, preserved files and next unfinished action.
- Preserve failure history. Correct stale current status without rewriting earlier attempts.
- For every PR, verify base/head, changed files, branch protection, required checks and exact-head job outcomes before merge. Never bypass branch protection. Never merge preview-only PRs into WiFiYar `main`.

## 8. Communication and handoff

Keep updates concise and useful:
- Say what is actually completed and link to its evidence.
- State what remains pending or blocked and the exact reason.
- Do not narrate tool activity, send filler progress updates, repeat known findings or ask the owner to perform routine work available through connected integrations.
- Do not claim a merge, test, deployment, hardware check or production action without the corresponding verified result.
- End each substantial task with repository, branch/base/final SHA, PR, changed files, exact validation, untouched boundaries and next unfinished step.

The goal is a smooth routine: verify once, record once, do the work in the right place, test the changed behavior, and resume from the last confirmed checkpoint.
