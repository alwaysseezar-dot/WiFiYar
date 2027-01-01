# WiFiYar — Repository Working Agreement

**Status:** Mandatory working instructions for AI agents and contributors.
**Scope:** All WiFiYar work in this repository, including the server/web application, Android app, documentation, tests, CI, packaging, and release preparation.
**Detailed companion:** [AI_WORKFLOW_PROTOCOL.md](AI_WORKFLOW_PROTOCOL.md).

This file records the owner's established working preferences so they do not have to be rediscovered in every task.

## 1. Which instructions take priority

1. The owner's latest explicit instruction for the current task.
2. This repository-level working agreement.
3. The detailed safeguards in [AI_WORKFLOW_PROTOCOL.md](AI_WORKFLOW_PROTOCOL.md).
4. The live branch-specific status, changelog, roadmap, and other project documentation.

Use the live GitHub repository and exact branch/commit as the authority for what currently exists. A README, roadmap, old conversation, old CI result, or historical changelog can be stale. Do not silently treat an old statement as current.

If documentation conflicts, do not erase history or guess. Follow the newest owner instruction, identify the conflict, and correct the relevant current documentation as part of a scoped change when appropriate.

### Mandatory fresh-session and resume gate

Before the first repository or VPS action in every new or resumed WiFiYar session:

- Read this file and `AI_WORKFLOW_PROTOCOL.md` from the live target branch, then read the current `STATUS.md`, the current section of `CHANGELOG.md`, the relevant execution/recovery log, and the relevant acceptance tracker.
- Query GitHub for the live `main` SHA, the active work-branch SHA, and all open PRs with their base/head SHAs and latest checks. Do not infer any of these from memory, an old conversation, an embedded README hash, or an earlier tool result.
- Read the first unfinished item in the relevant execution log and compare its recorded head with the live branch head. Resume there; do not recreate or skip work.
- Before a VPS command that can read or mutate application state, identify the actual service working directory, interpreter and `EnvironmentFile` from systemd. An SSH shell does not automatically inherit a systemd `EnvironmentFile`. Explicitly load the intended environment and verify only safe identifiers such as `APP_ENV`, `DB_PATH` and `BACKUP_DIR`; never print the full environment file or secrets.
- Do not run a database-changing CLI command from a temporary checkout or with an unverified default database path. Confirm the exact code checkout and database target first, and record them in the execution log.
- Keep repository state, deployed VPS state, and manually edited working-copy state separate. A local VPS hotfix is not a GitHub fix, merge, or deployment record; create a reviewed PR for the permanent correction and identify any remaining source drift.
- Use `docs/SESSION_STARTUP_CHECKLIST_2026-12-29.md` before operational work and the Cafe Pi tracker before declaring booking acceptance.
- For GitHub-to-VPS operations, read `docs/GITHUB_VPS_OPERATIONS_BRIDGE.md` first. Never register a self-hosted runner to the public WiFiYar source repository; use the private controller and its manual-only workflow boundary.

This gate is a startup requirement, not a replacement for the detailed branch, test, backup, or deployment safeguards below.

## 2. Branch and pull-request discipline

- **Never commit or push directly to `main`.** Work on a separate, task-specific branch.
- Before editing, verify the repository, current branch, exact branch head SHA, intended base branch, and relevant open PRs.
- Create a new branch from the exact intended base SHA. Do not automatically use `main`; continue from the active alpha/integration branch when that is the correct base.
- Keep implementation boundaries and workflows isolated. When the owner explicitly asks for one consolidated repository branch, the Android client may be imported only under `android/` with its own CI workflow; do not carry older backend/config/installer snapshots from an Android source branch into the current server tree. Validate Android against the current server contract.
- Follow the repository's existing naming style: underscore-based names for alpha branches (for example, `alpha_7_2_...`), `android_alpha_...` for Android, and descriptive prefixes such as `fix/`, `docs/`, or `review/` for focused work.
- Do not overwrite, reset, force-push, or repurpose another workstream's branch. Use the latest remote SHA and a non-forced update. If the branch moves during work, stop and rebuild the patch against the new head.
- Open a PR for each coherent workstream once it has a reviewable commit. A meaningful work branch must not be left without a PR when the task is reported complete. This prevents completed work from becoming an untracked branch that nobody can review or merge.
- Point the PR at the **intended integration branch**, not automatically at `main`. Confirm that the displayed base and head are correct. Keep PRs in draft while work is still in progress.
- **Creating a PR is not permission to merge it.** Never merge, close, release, or deploy without the owner's explicit instruction.

## 3. Small, controlled changes

- Inspect the implementation, tests, workflows, documentation, and recent history relevant to the task before editing.
- Define the intended behavior, acceptance criteria, expected files, and focused validation before changing code.
- Make the smallest coherent patch. Do not combine unrelated cleanup, refactoring, dependency upgrades, formatting churn, or version changes.
- Preserve existing APIs, data contracts, security controls, branch isolation, and explicitly protected files unless a separately approved change requires otherwise.
- Before updating a file, fetch its latest contents and blob SHA. Before creating a file, verify that the path does not already exist. Never run conflicting writes to the same path in parallel.
- Keep secrets, live credentials, local databases, caches, virtual environments, generated logs, and unrelated build output out of commits.

## 4. Testing policy — targeted by default

**The default is to test what changed, not to rerun the entire project after every patch or commit.**

**Absolute owner ceiling: no test execution may exceed 100 individual test cases, directly or indirectly.** Resolve the exact count before running. Block unrestricted discovery, any selection above 100, and any selection whose count cannot be established before execution. There is no full-suite, milestone, matrix or parallel-chunk exception. Do not split an oversized run across jobs. Use `tools/run_bounded_tests.py` or the capped `tools/run_tests.py` for Python tests.
For ordinary development, select the owning domain entrypoint under tests/groups/ (for example tests.groups.identity, tests.groups.reservation_payments or tests.groups.site_content) rather than a broad directory. Always run --plan first, then --run with the same explicit group/case specification. The non-overlapping group catalog is enforced by tests.test_group_registry; every discoverable test module must have one owner and every group must remain at or below 100 individual cases.

- For each coherent change, run the focused test(s) that exercise the changed behavior and the directly affected dependencies.
- Add a regression test for a demonstrated bug where practical. Do not weaken, skip, delete, or rewrite a valid test merely to make CI green.
- Do not run the full test suite after every individual commit or small patch. Avoid repeating tests that already passed when neither the tested code nor its relevant dependencies changed.
- Broaden testing when the change crosses shared boundaries, affects security/data integrity, creates meaningful regression risk, or depends on integration behavior. Explain why the wider scope is justified.
- Reserve a full suite or full CI matrix for a meaningful integration milestone, release candidate, final acceptance gate, or an explicit owner request.
- For documentation-only changes, validate the Markdown structure, internal links, and changed references. Do not run product test suites unless the documentation change also alters executable configuration or workflow behavior.
- When a UI changes, use relevant browser coverage and capture before/after screenshots at the project's documented mobile and desktop widths. Do not manufacture screenshot evidence for a commit that was not actually tested.
- Prefer GitHub Actions as the repeatable test environment. Inspect the selected workflow's triggers, branch filters, path filters, job scope, concurrency, and test commands before relying on or triggering it.
- For PRs to `main`, use the PR-only fast gate and changed-path selector documented in `docs/CI_TESTING_POLICY.md`. Unmapped migrations, shared fixtures, global modules and broad changes must be blocked until a focused selection of at most 100 named cases is defined; they must never fall back to full discovery. A migration may use focused coverage only when the selector explicitly maps it to tests that apply its schema and exercise its owning feature.
- Use `docs/BETA_MILESTONES_FA.md` as the ordered execution tracker from the now-available VPS through operational acceptance and controlled go-live. Keep actual VPS/router/payment/printer evidence distinct from simulations.
- Keep PRs to `main` on the four current required checks: static/style/compile/JavaScript, Bandit, locked dependency audit, and bounded changed-path Python regressions (maximum 100 cases). Legacy Alpha workflows run only on their workstream branches or by manual dispatch; do not restore the obsolete Alpha 7.2 guard just because it was historically required.
- A CI result counts only for the exact commit SHA it checked out. A queued, waiting, running, skipped, cancelled, or failed job is not a pass. Do not use an older green run as evidence for a newer commit.
- Before merging to `main`, verify that the latest required checks belong to the current PR head SHA and current `main` base SHA (or the current merge-queue candidate). If either SHA changes after validation, wait for the refreshed required checks; older results are historical only.
- Treat the final PR gate's changed-path selection over the complete current PR diff as the authoritative test scope. Runs from earlier commits or different scopes are not additive evidence for the final candidate.
- After merge, do not rerun the full Python/Chromium suite solely because the merge happened when the final candidate passed and the resulting `main` tree matches the tested merge-candidate tree. If the tree differs, rerun the applicable required gate against the merged tree; use the full suite only when the selector/risk policy requires it or for a milestone, release candidate, or explicit owner request.
- Do not launch overlapping or duplicate full workflows just to create activity. Re-run only the failed or unavailable focused job when appropriate.
- Report exactly what ran. A focused pass is not a full-suite pass; a simulation is not a live-system test.

## 5. GitHub Actions, archives, and external testing

- Use GitHub Actions for repeatable CI and, where practical, for repository ZIP extraction/integration rather than relying on an undocumented local extraction step.
- An extraction workflow must target the exact archive path/name for the task; never assume a ZIP filename from an older task. Inspect the archive and extract defensively: reject absolute paths, traversal, symlinks or special files, duplicate/case-colliding paths, and unreasonable file counts or expanded sizes. Strip a common wrapper directory only when verified to be appropriate.
- Keep extraction, tests, packaging, deployment, and release as separate operations. A request to test does not authorize deployment or release.
- Do not create a ZIP for every patch. Package only when the owner requests it or when a meaningful delivery/release-candidate milestone calls for it. Record the source commit SHA and verify the archive contents before sharing it.
- Distinguish automated tests, simulations, browser screenshots, VPS checks, and physical-device tests. Never claim real MikroTik/RouterOS, router, phone, payment gateway, printer, VPS, or production acceptance unless that exact environment was exercised and the evidence was inspected.
- Never change repository settings, branch protection, permissions, secrets, production systems, live data, or deployment targets without explicit approval.

## 6. Status, changelog, and recovery records

- Keep the changelog for the version/branch being changed accurate. Record meaningful behavior changes and tests that were actually executed; do not write into a different alpha's changelog.
- Update the branch's `STATUS.md` or equivalent when a milestone changes what is complete, blocked, or still awaiting external validation.
- For multi-step remediation or work likely to span interruptions, keep a durable execution/recovery log in the repository. Record the approved base and branch, exact SHAs, issue/findings, changed files, test commands, CI run IDs/results, and next unfinished action.
- On resumption, read the log and compare its last recorded SHA with the live branch head before proceeding. Continue from the first unfinished item; do not recreate or assume missing commits.
- Keep completed, failed, blocked, skipped, and not-run items separate. Preserve older history while making the latest status easy to find.

## 7. Required hand-off report

When reporting a change, include the applicable items:

- Repository, source branch, intended base branch, base SHA, and final commit SHA.
- PR link and its current status.
- Changed files and important files/branches deliberately left untouched.
- The exact focused test commands or CI jobs that ran, the commit SHA tested, and links to the relevant Actions run.
- Any failures, blockers, skipped work, broader tests not run, or external acceptance still pending.
- Archive/release details only when packaging was actually requested and completed.

Use precise labels such as **passed**, **failed**, **blocked**, **skipped**, and **not run**. Never turn a plan, queued run, partial test, historical result, or unverified artifact into a claim of completion.

---

For the detailed step-by-step safeguards, recovery requirements, and evidence rules, follow [AI_WORKFLOW_PROTOCOL.md](AI_WORKFLOW_PROTOCOL.md). For PR hand-offs, use the [pull request template](.github/PULL_REQUEST_TEMPLATE.md).


## 8. Hardware-validation strategy

Use three acceptance levels. Hardware availability must not block software progress when a trustworthy automated or virtual test is possible.

- **Level 1 — software acceptance:** GitHub-hosted CI, unit/regression tests, browser tests, OS/service installation checks, simulations, security checks, and backup/restore tests. This is the default for every meaningful software change.
- **Level 2 — virtual hardware acceptance:** use a dedicated MikroTik CHR instance for real RouterOS API, HotSpot, user/profile, configuration, restart, and network-control integration. Use the existing FakeRouterOS simulator for fast deterministic tests; it does not replace real RouterOS integration.
- **Level 3 — physical acceptance:** reserve physical hAP ax³ / phone / printer / ISP tests for radio behavior, hardware-specific drivers/offload, real cabling/power, actual mobile captive-portal behavior, printer mechanics, and end-to-end live service acceptance.
- Do not require physical hardware for ordinary code changes if Level 1 and applicable Level 2 evidence are sufficient.
- Do not describe CHR as identical to the target device. CHR validates RouterOS software behavior, not hAP ax³ radio, switch-chip, hardware offload, or physical reliability.
- Standard GitHub-hosted runners must not be assumed to support nested virtualization. Do not make mandatory CI depend on nested KVM/QEMU. Use a protected, dedicated self-hosted runner connected to a disposable CHR, or another approved isolated virtualization host.
- A CHR free license is suitable for API/control-plane tests but limits traffic sent from each interface to 1 Mbit/s. Never use free CHR results as throughput/performance evidence.
- CHR integration must be opt-in/manual, use a dedicated disposable test router, verify that the target identifies itself as CHR before making changes, use TLS with a certificate pin or trusted CA, create uniquely named temporary objects, clean them up, and never connect to the café's production router.
- Never expose RouterOS API-SSL publicly to all source addresses for CI. Prefer a private network or local runner-to-CHR network. Never pass router credentials to untrusted pull-request code.
- Report each acceptance level separately. Passing Level 1 or 2 does not equal physical acceptance or production readiness.

## 9. Documentation is part of every change

Treat project documentation as a required part of implementation, not as optional cleanup.

Whenever a change affects application behavior, code, configuration, environment variables, database schema or migrations, APIs, authentication, security, operations, workflows/CI, deployment, release status, or user-facing behavior:

1. Update every document that is materially affected by the change.
2. Keep the relevant README(s), `STATUS.md`, `CHANGELOG.md`, API/portal/site guides, release indexes, architecture notes, operations guides, and security notes consistent with the actual code. Update only the documents relevant to the change; do not make unrelated edits.
3. For an implementation change, include the documentation updates in the same feature branch and pull request whenever practical. If documentation is a separate follow-up, open a dedicated documentation PR and link it to the implementation PR.
4. Update `STATUS.md` and `CHANGELOG.md` when a change materially affects project status, a feature, a security boundary, test evidence, or release readiness.
5. Record exact commit/PR/workflow identifiers only after verifying them. Clearly distinguish proposed, implemented, tested, merged, released, and deployed states.
6. Never claim a test, CI workflow, hardware test, migration, release, or deployment passed unless its result has been checked. Preserve known limitations and unresolved risks in the relevant documentation.
7. Before finishing, review the diff to confirm the documentation matches the final code and no relevant document was left stale.

Documentation updates must not silently change application version numbers, create release claims, or imply production readiness. A merge to `main` is not a release or deployment.

## 11. Strict preview/application separation

- The owner requires the public preview and the main WiFiYar application project to remain strictly separate. The existing private preview/operations repository is already established; do not create a duplicate preview repository or stack.
- Never merge preview-only source, visual designs, assets, configuration, deployment workflows, preview data or infrastructure into WiFiYar `main`. Preview branches/PRs are not approved application work. Keep their source, CI, deployment and acceptance evidence in the existing private preview/operations boundary.
- A preview deployment is not an application deployment or Beta acceptance. The currently documented preview can submit reservations to the shared current WiFiYar database while payments are disabled; do not call it isolated staging or assume its data is disposable.
- Before any preview write/reset, verify the actual target database and data boundary. Never reset shared data without proving no real customer/financial activity or live external transaction is present.
- If a proposed change could cross this boundary, stop and ask the owner before changing files, workflows, data or infrastructure.
- Follow `docs/AI_COLLABORATION_WORKFLOW.md` for the repeatable session, test, operations and handoff routine.
