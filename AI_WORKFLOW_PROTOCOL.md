# WiFiYar AI Change, Workflow & Test Protocol

This document is mandatory for every repository change, test run, benchmark, package, or delivery performed by an AI agent.

The governing rule is: **verify the exact repository state first, perform only the authorized work, and report only what the platform and logs actually confirm.**

## 1. Confirm the repository, branch, and exact commit

- Confirm the repository owner/name, task scope, current remote branch heads, and latest commit before acting.
- Use the branch explicitly authorized for the current task. Never assume that a branch used in an older task is still the target.
- If the owner requests a new branch, create it from the exact base branch or commit specified by the owner. Record both the base SHA and the new branch's starting SHA.
- Never write to `main`, a release branch, the base branch, or another task's branch unless the owner explicitly authorizes it.
- Do not silently substitute a different branch when the requested branch is missing, protected, or inaccessible. Report the blocker.
- Before every write, re-check the target branch head and fetch the latest SHA of each existing file being updated. Avoid overwriting changes made after the last inspection.
- Keep a record of the exact commit SHA tested and delivered. A branch name alone is not sufficient because its head can move.
- Keep separate projects, repositories, branches, test results, and protocols isolated. In particular, never mix WiFiYar work with the owner's separate game project.

### Mandatory fresh-session and resume preflight

Complete this preflight before source edits, test runs that depend on branch state, or VPS commands:

1. Fetch the live GitHub repository metadata, exact `main` ref, active branch ref, all open PRs, and relevant workflow/check states. Record the base/head SHA for the selected PR. Never rely on a README's embedded SHA or a conversation summary as current evidence.
2. Read live `AGENTS.md`, this protocol, `STATUS.md`, the current `CHANGELOG.md` section, the relevant execution log, and the acceptance document for the requested subsystem.
3. Compare the execution log's last confirmed branch SHA with the live branch ref. If they differ, inspect intervening commits and PR state before doing anything else. Resume from the first unfinished item.
4. For a VPS task, establish the process actually serving traffic before selecting a shell command: inspect the systemd unit's `WorkingDirectory`, `ExecStart`, and `EnvironmentFile`. An interactive SSH shell does not automatically inherit a systemd `EnvironmentFile`. Load the exact service environment explicitly when needed, but print only non-secret target identifiers (for example `APP_ENV`, `DB_PATH`, and `BACKUP_DIR`). Never print the whole file.
5. Confirm `pwd`, repository root, checkout SHA, dirty state, Python interpreter, `APP_ENV`, and `DB_PATH` before any command that can create or mutate application data. Stop if the target does not match the intended environment. Never assume a temporary checkout uses production settings.
6. Keep the GitHub source SHA, deployed source SHA, and any local/manual VPS patch distinct in the record. A manual server edit must be treated as source drift and upstreamed through a reviewed branch/PR; do not silently call it merged or deployed.
7. For module CLI defects, test the actual supported invocation (for example `python -m package.module command`) in a subprocess against a fresh temporary database. Importing the module and calling `main()` alone does not test top-level module execution order. Keep all command handlers and constants defined before the `if __name__ == "__main__"` dispatch block.

Do not continue when any identity check is unresolved. Record the blocker rather than guessing.

## 2. Inspect before editing

- Read the relevant source files, tests, configuration, workflows, documentation, and recent history before changing anything.
- Write down the intended behavior, acceptance criteria, files expected to change, and tests that can prove the change.
- Prefer the smallest coherent change that fixes the demonstrated cause. Do not perform unrelated cleanup or broad refactoring without authorization.
- Identify compatibility obligations before moving code: imports, public names, routes, endpoint names, CLI commands, database behavior, monkeypatch/test hooks, and platform-specific paths.
- Do not weaken, delete, skip, quarantine, or relax a test merely to make CI green. Any owner-approved test change must have a documented reason and must preserve meaningful coverage.
- For files explicitly required to remain untouched, record their blob SHA before work and compare it after the changes. Do not rely only on filenames, diffs, or visual inspection.

## 3. Change and commit safely

- Make changes only on the confirmed target branch.
- Keep unrelated files, branches, tags, release assets, secrets, deployment configuration, and production environments untouched.
- Fetch the latest contents and SHA immediately before updating an existing file. For new files, first verify that the path does not already exist.
- Do not run conflicting writes to the same file in parallel. Use the latest returned blob SHA for each sequential update.
- After committing, verify the remote branch head, commit SHA, changed-file list, and comparison against the intended base.
- Confirm that protected branches and required untouched files still have their original SHAs.
- Do not claim a change was committed until GitHub confirms the resulting commit.

## 4. Select and run the correct workflow

**Absolute owner rule: 100 individual test cases maximum per test execution, including tests invoked indirectly by helpers, workflow jobs or matrices.** This applies without exception. Resolve the exact count before execution. Block unrestricted discovery, unknown counts and selections above 100 before any test begins. Never split one oversized selection into parallel chunks. Use `tools/run_bounded_tests.py` for explicit selections and the capped `tools/run_tests.py` for legacy per-file execution.

Before triggering any workflow:

- Inspect the workflow definition and confirm its trigger, branch filters, path filters, job matrix, dependencies, permissions, concurrency group, cancellation policy, timeouts, runner types, and artifact behavior.
- Match the workflow to the request. A test request is not permission to run packaging, deployment, release, migration, or unrelated benchmark workflows.
- Run only the requested targeted tests when the owner asks for a targeted run. Use broader regression coverage when the code change requires it or the owner requests it.
- Before every CI run, inspect changed paths and the selector's exact domain groups and expanded concrete module list; report selected and excluded groups/modules and the exact case count. Select by changed behavior, not broad module adjacency. Use the non-overlapping tests/groups/ entrypoints for normal development and always preflight them with tools/run_bounded_tests.py --plan before execution. Keep the existing concrete tests.test_*.py import paths stable for shared fixtures and historical workflows. Static Cafe Pi presentation-only changes select browser/content/consistency/accessibility coverage and do not select reservation public-API tests unless API source or API tests changed. Verify selector regression tests before treating this policy as implemented.
- Do not assume that a workflow's name, green badge, or successful YAML parse proves that the intended test ran.
- Confirm that the workflow checked out the exact commit SHA under review. If the run tested another SHA, it is not evidence for the current commit.
- Check path filters carefully. A documentation-only change may not trigger CI; state clearly when no CI run was triggered and why.
- PRs to `main` use the PR-only fast gate: static/style/compile/JavaScript checks plus changed-path test selection. Broad or unmapped changes are blocked until a focused selection of at most 100 named cases is supplied; they never trigger full discovery. Preflight exact case count before installing browser dependencies or running tests.
- `main-full-regression.yml` is now a bounded manual-selection workflow, not a full-suite workflow. Unrestricted Python/Chromium discovery is disabled. The PR validation workflow has no `push` trigger, so an ordinary merge does not repeat the full suite.
- The final PR gate must be green for the latest head/base pair. Its changed-path selector evaluates the complete diff from the current `main` base to the PR candidate; earlier runs on older commits or partial scopes do not accumulate into a final pass.
- Finalize a pull request in one pass: complete the substantive diff review, review-thread triage, documentation/status/changelog updates, and exact test-scope decision before starting the final gate. Once that gate starts, freeze the PR head and base; do not add cosmetic cleanup, copy edits, or unrelated commits while checks are queued or running. Defer non-blocking polish to a separate follow-up.
- If a genuine correctness, security, required-documentation, or release blocker is found after the gate starts, fix it on the PR branch and treat every earlier result as historical; wait for one refreshed gate on the new exact head/base. Never rely on stale green checks or bypass required checks.
- When the latest exact-head gate is complete and successful, the required reviews are satisfied, there are no blocking unresolved review threads, the PR remains mergeable against the same base, and the owner has authorized the merge, merge it in the same session. Do not insert another cosmetic review pass, launch duplicate workflows, or rerun tests without a concrete blocker.
- The main PR workflow's documentation-only fast path is job-level, not workflow-level: only a complete, count-verified changed-file list containing Markdown at the repository root or known documentation assets under `docs/` may skip the expensive required job bodies. The scope job must verify the event head/base pair still matches the live PR before classification. Scope/API/diff-check failures must fail the required checks closed; mixed, unknown, incomplete, or truncated file lists run the normal gate. Keep the four required check names unchanged and preserve tooling-group regression coverage for the classifier.
- Do not rerun the full suite solely because a normal merge completed. After merge, compare the resulting `main` tree with the tested PR merge-candidate tree. A new commit SHA caused by squash merging is not, by itself, a reason to retest when the trees match. If the tree differs, run the applicable required checks against the merged tree; escalate to the full suite only when the selector/risk policy, a milestone or release candidate, or an explicit owner request requires it.
- The obsolete `Alpha 7.2 branch guard` is not a PR-to-`main` requirement. Current required checks are the main PR static/style/compile/JavaScript job, Bandit, locked dependency audit, and changed-path Python regression job. Legacy Alpha workflows remain on their owning workstream branches or manual dispatch.
- Use `docs/BETA_MILESTONES_FA.md` to sequence real VPS, router, payment, backup/restore, printer and pilot acceptance. CI simulations are not proof of those real-environment gates.
- Treat packaging and deployment as separate operations from testing. Never trigger them as incidental steps.

## 5. Queue, runner, retry, and cancellation discipline

- Distinguish the platform states `queued`, `waiting`, `in_progress`, `completed`, `cancelled`, and `skipped`. A queued, waiting, cancelled, or skipped job has not passed its tests.
- A workflow being accepted is not proof that its jobs started or completed.
- When the owner requests an independent run, do not place it behind an unrelated concurrency group or reuse a run that does not test the requested commit. Use a genuinely independent, narrowly scoped run when supported.
- Do not create duplicate runs merely to make progress appear faster. First inspect whether the existing run is active, blocked, queued, or cancelled.
- Do not cancel a run unless the owner requests cancellation or a clearly documented safety issue requires it.
- If a runner is unavailable or a job remains queued, report it as blocked/not run. Do not claim that a runner was activated, a queue was bypassed, or a test executed unless the platform confirms it.
- Retry only the failed or unavailable job when that is supported and consistent with the owner's instruction. Do not rerun successful jobs unnecessarily.
- Never silently broaden a targeted run into a full workflow or launch a second workflow with different scope.

## 6. Read actual test and job results

- Inspect the workflow run, every relevant job, and the important test/report steps. Do not rely only on the overall workflow conclusion.
- Record the actual test command, operating system, runtime version, test count, files/suites executed, duration when available, and result.
- Distinguish test failures from setup failures, dependency failures, runner allocation failures, timeouts, cancellations, and skips.
- Preserve and investigate failing logs. Do not hide errors using `continue-on-error`, exclusions, or misleading job names.
- A passing smoke suite is not a passing full regression suite. A passing static checker is not a security audit. A passing benchmark job does not mean every measured metric improved.
- Report benchmark values and comparisons faithfully, including regressions or mixed results. Do not describe a value below baseline as an improvement.
- For security-sensitive changes, identify what was and was not checked. CI success does not prove the absence of vulnerabilities or replace an independent security review.
- Do not claim live RouterOS, MikroTik hardware, real payment-gateway, VPS, production, or network testing unless that exact environment was actually exercised and its evidence was inspected.

## 7. Changelog and documentation accuracy

- Update the changelog belonging to the version/branch being changed; do not write into a different version's log.
- Record meaningful source changes, tests actually executed, exact CI run/commit references when available, and known limitations.
- Keep historical results intact, but label historical baseline results separately from current-branch results.
- If later testing supersedes an earlier statement such as "not run", update the status without erasing the historical context.
- Never say "all tests passed" if only targeted tests, smoke tests, or selected jobs ran.
- Clearly separate completed, failed, blocked, skipped, and not-tested items.
- Keep protocol and setup documentation aligned with the actual repository behavior. Remove stale instructions that point to an obsolete branch or outdated workflow.

## 8. Build and verify deliverables

- Build a release/source ZIP from the exact commit intended for delivery. Prefer the repository's documented packaging workflow or a locally generated archive whose source SHA is recorded.
- Distinguish a GitHub-generated source archive from a project-built release/package artifact. Do not label one as the other.
- Before sharing a ZIP, verify that the exact file exists and can be opened as an archive. Inspect its entries and confirm that expected source files, documentation, changelog, and required scripts are present.
- Verify that explicitly preserved files (including `wifiyar/selftest.py`, when required) have the expected content/SHA in the archive and in Git.
- Check that secrets, real `.env` files, credentials, local databases, caches, virtual environments, temporary logs, and unrelated generated files are not included.
- A link to a GitHub archive is not proof that a separately built package was generated, downloaded, opened, or tested. Describe exactly what was verified.
- Do not invent a sandbox path or provide a download link to a file that has not been created or verified in the current environment.

## 9. Final verification checklist

Before declaring work complete, verify:

1. Correct repository, authorized branch, base SHA, and final commit SHA.
2. Expected changed-file list and no unauthorized file/branch modifications.
3. Required untouched-file SHAs still match.
4. Actual workflow run corresponds to the final code commit, or the absence of a run is explicitly explained.
5. Relevant job and step results, including failures, skips, cancellations, and blockers.
6. Changelog matches the actual work and test evidence.
7. Delivered archive exists, opens, contains the expected files, and excludes secrets, if an archive is being delivered.

## 10. Required final report

For every change/test/delivery request, report only the applicable facts:

- Repository and target branch.
- Base commit and final commit SHA.
- Changed files and important preserved files.
- Tests requested and the exact tests actually run.
- Workflow run URL, commit SHA tested, and job/step statuses.
- Failures, regressions, blockers, skipped jobs, and tests not run.
- Package/archive type, source commit, and what was actually verified.
- Remaining work or external validation still required.

Use explicit labels such as **passed**, **failed**, **blocked**, **skipped**, and **not run**. Do not blur them together.

Do not claim a change, test, package, or deployment is complete until the corresponding result has been confirmed. Accuracy, traceability, and preservation of the owner's repository state take priority over speed or optimistic reporting.

## 11. No unapproved operational changes

- Do not modify production configuration, secrets, branch protection, repository permissions, deployment targets, live services, databases, or unrelated branches without explicit approval.
- Do not merge changes into `main` unless explicitly instructed.
- Do not deploy, migrate a production database, publish a release, or rotate credentials as an incidental part of development or testing.
- If the available tools cannot safely perform an action or verify its result, state the limitation plainly and do not imply otherwise.


## 12. Recovery ledger and tool boundaries

For every remediation task that spans multiple files or risks losing progress:

- Keep a durable execution log inside the repository, alongside the source documentation. Record the approved branch, exact base SHA, last confirmed head SHA, issue IDs, file paths and their before/after blob SHAs, commit SHAs, test commands, workflow run IDs, outcomes, and the next unfinished action.
- Update the log after each coherent patch group and after every test/CI result. The log must distinguish prepared, committed, passed, failed, blocked, skipped, and not run.
- Before resuming after an interruption, read the execution log and compare the live branch head with the last recorded SHA. Continue from the first unfinished item; never recreate already committed changes or assume unreferenced Git objects are part of the branch.
- If a patch fails or source matching is uncertain, stop writes, inspect the exact current file and diff, then resume only after the mismatch is understood. Do not layer further edits over an uncertain patch.
- Use only the repository, branch, CI workflow, and execution environment selected for the task. Do not switch to unrelated deployment platforms or remote-desktop access without the owner's explicit approval.
- Keep a single source-of-truth manifest for each patch group. Never treat creation of a blob, an uploaded file, a staged deployment, or a proposed patch as a committed or tested change.


 
## Addendum — safeguards learned from Alpha 2.8 CI remediation (2026-12-21)

These rules are mandatory for future changes and test triage:

1. **Qualify joined SQL columns.** Whenever a query joins two or more tables, qualify columns that commonly repeat (`id`, `status`, timestamps, branch IDs) in WHERE, ORDER BY, and pagination predicates. Add tests for both unfiltered and filtered list requests; a no-filter GET does not validate status/date pagination.
2. **Preserve domain response contracts.** Do not add controller-level validation that bypasses a service's established response model. For quote/preview endpoints, invalid input may intentionally be represented as HTTP 200 with a stable `data.valid=false` and a user-facing reason. Route wrappers should delegate to the domain service unless the API contract explicitly defines a distinct HTTP error.
3. **Test what the UI displays.** HTML tests must assert rendered display fields (for example, plan `name`) rather than hidden identifiers (for example, plan `code`). Use distinct fixture names and verify both presence of the caller's row and absence of another branch's row.
4. **Read the complete CI failure before patching.** Map each failure to the precise job, test file, assertion, source line and checked-out SHA. Distinguish an incorrect test expectation from a product bug. Never change product behavior just to satisfy an incorrect assertion.
5. **Do not infer results across commits.** Record the full SHA on every CI row. A success on one commit does not validate a later code commit; queued, in-progress, skipped or cancelled jobs are not passed.
6. **Patch with concurrency protection.** Fetch the branch ref before preparing a patch, then use an expected-old-SHA update. If the branch moves, discard the stale patch and rebase/reconstruct against the newly fetched head; never force-push.
7. **Recovery log first, not memory.** After a fix and its CI result, update the execution log with issue, exact files, commit SHA, CI run/job IDs, conclusions and remaining work. Preserve older entries as history; place the newest checkpoint above them.
8. **Scope guard consistency.** For ID-addressed HTML and API mutations, return the same not-found behavior for foreign/shared records when the property being changed is global. Service-layer rejection alone may prevent mutation but can still disclose a foreign record's existence through a different error response.
9. **Protected boundaries remain unchanged.** Do not use Railway or Remote Desktop for this process. Do not modify the base branch, main, production, secrets, or `wifiyar/selftest.py` without a separately approved reason and a dedicated test plan.


 
## Addendum — branch-isolation HTML routes and final regression gates (2026-12-21)

1. **Guard before side effects:** For HTML handlers that create dependent records (for example, walk-in customer upsert followed by reservation creation), validate the referenced branch-owned resource before creating/upserting the account.
2. **Preserve shared-account policy:** Shared `branch_id=NULL` accounts are readable and may participate in branch-local tab/credit workflows only where the service contract explicitly permits it. Do not accidentally deny valid shared-customer flows by using strict branch equality everywhere.
3. **Global customer properties stay global:** Customer suspension/reactivation and password reset require an account owned by the operator's branch. A branch operator cannot mutate a shared customer's global status or password.
4. **Reservation ownership is two-dimensional:** For decisions and payouts, check both the resource branch and account branch. Allow shared resources/accounts only where the domain service already permits them; do not infer ownership solely from one relation.
5. **Financial HTML actions must not reveal foreign IDs:** Direct-ID operations such as withdrawal reject, order-refund payout, token revoke, charge void, reservation-refund payout, and shift review/force-close must perform the same branch not-found check before calling the service. Service-level protection remains required as a second boundary.
6. **Test both directions:** Each branch guard test should assert (a) foreign/shared forbidden requests return the intended not-found response and do not mutate any row or ledger, and (b) the corresponding same-branch action still succeeds. This prevents a false fix that simply disables the feature.
7. **Final CI evidence is SHA-specific:** Run #110 has 11 completed successful jobs, including 69/69 full test files on Linux Python 3.11/3.12/3.13. macOS/Python 3.12 is still queued; do not mark complete until it concludes or record explicitly as unverified when a runner is unavailable.
8. **Release artifact gate:** Create the ZIP only after all required CI jobs are successful or all outstanding exclusions are explicitly documented. Verify archive contents, ensure `selftest.py` is unchanged, and publish the archive SHA256 in both the execution log and changelog.



## 13. Owner-specific collaboration defaults (current)

This section records the owner's standing workflow preferences and clarifies how to apply the general safeguards above:

1. **Isolated branch first:** All work takes place on a task-specific branch, never by direct commit/push to `main`. Verify the live repository state and exact base SHA before creating or changing a branch. Keep Android and server/web code, tests, and workflows in their own directories; when one integration branch is explicitly requested, selectively import only the Android subtree and its own CI, not older backend/config/installer changes from Android history.
2. **PR for every coherent workstream:** Open a draft or reviewable PR once the branch contains a coherent committed unit. Target the intended integration/alpha branch, not automatically `main`. Do not leave a meaningful completed branch without a PR. PR creation does not authorize merging; owner approval is required before merge.
3. **Targeted tests are the default:** Test only the changed behavior and directly affected dependencies for each coherent patch. Do not run a full suite after every commit or small change. Broader regression coverage is appropriate when risk or cross-cutting impact justifies it. Reserve the full suite/matrix for a meaningful integration milestone, release candidate, final acceptance, or explicit owner request. A documentation-only patch normally needs documentation/link validation, not product tests.
4. **Avoid redundant CI:** Inspect the workflow before using it. Prefer one focused workflow that tests the exact branch head. Do not start overlapping or duplicate workflows; do not repeat already-passed tests when the relevant code has not changed. Record the exact SHA and actual run/job state.
5. **Archives are milestone deliverables:** Do not build a ZIP for every patch. Package only on request or at a meaningful delivery/release-candidate milestone. For importing a source ZIP into the repository, prefer a GitHub Actions workflow that explicitly targets the correct archive and validates its entries against path traversal, absolute paths, symlinks/special files, duplicate or case-colliding paths, and size/file-count limits.
6. **No implied live acceptance:** Automated tests and simulations do not prove physical MikroTik/RouterOS, VPS, payment, printer, production, or real-network acceptance. State each external test as passed, blocked, or not run based on inspected evidence.
7. **Current instructions beat historical notes:** When an older roadmap, README, test gate, or changelog conflicts with the owner's latest instructions or this current collaboration policy, do not silently follow the stale instruction. Preserve historical records, use the current policy, and update stale current-facing documentation in a scoped change.



## Addendum — layered virtual and physical acceptance

Apply this acceptance model to all future WiFiYar work:

1. **Level 1 — software acceptance (default):** use GitHub-hosted CI for focused tests, regression tests, browser coverage, static analysis, dependency checks, installation/service checks, fault simulations, and backup/restore. This is the normal gate for changes that do not require a router-specific integration.
2. **Level 2 — virtual hardware acceptance:** use a dedicated MikroTik CHR running the pinned RouterOS Stable baseline to test the real RouterOS API and supported RouterOS control-plane behavior. Keep the existing FakeRouterOS server for fast deterministic protocol, failure, and domain tests. The fake server and CHR prove different things; neither replaces the other.
3. **Level 3 — physical acceptance:** only reserve actual hAP ax³ and peripheral tests for Wi-Fi/radio behavior, device-specific switch/driver/offload behavior, power/cabling, real phone captive-portal behavior, printer mechanics, and final live-network acceptance.
4. **Do not block software progress on physical hardware** when Level 1 and applicable Level 2 checks can provide meaningful evidence. Mark physical-only checks blocked/not run until the equipment or environment is available.
5. **Runner constraint:** GitHub-hosted runners are suitable for ordinary CI but nested virtualization is not an officially supported foundation. Do not rely on KVM being exposed or make mandatory CI depend on a CHR VM booted inside a hosted runner. Use a protected dedicated self-hosted runner or approved isolated virtualization host for CHR.
6. **CHR limitations:** the free CHR license is perpetual but limits sent traffic to 1 Mbit/s per interface. It is valid for API/configuration/control-plane testing, not throughput benchmarks. CHR is x86_64 virtual RouterOS, not a physical hAP ax³ and does not validate its radio or hardware-specific behavior.
7. **Security:** CHR integration is manual/opt-in and restricted to a dedicated disposable test instance. Verify the target identifies as CHR before any mutation; use API-SSL with a trusted certificate or pinned fingerprint; keep API reachability private; use unique test object names and guaranteed cleanup. Never use production router credentials or expose API-SSL to the public internet for CI. Do not provide secrets to untrusted pull-request workflows.
8. **Version baseline:** at the time this addendum was written (2026-12-26), MikroTik's Stable release listing showed RouterOS 7.25.3. Pin the version used by each CI run; review the official Stable channel and changelog before changing the baseline. Do not silently follow Testing/Development.
9. **Reporting:** report Level 1, Level 2, and Level 3 results separately. An automated or virtual pass is not physical acceptance, a benchmark, or production readiness.

Official references:
- CHR installation and image formats: https://manual.mikrotik.com/docs/getting-started/installation-and-upgrade/install/chr-installation/
- CHR licensing and limits: https://manual.mikrotik.com/docs/getting-started/routeros-licensing/chr/chr-licensing/
- GitHub-hosted runner virtualization constraints: https://docs.github.com/en/actions/concepts/runners/github-hosted-runners

## 13. Repeatable collaboration and preview boundary

- Follow `docs/AI_COLLABORATION_WORKFLOW.md` as the session-to-session operating routine: live-state preflight, first-unfinished-item resume, bounded changes, focused tests, exact-SHA evidence, owner-effort discipline and concise handoff.
- The existing private preview/operations repository is already established. Do not create another preview repository, duplicate its deployment stack, or move preview-only work into WiFiYar `main`.
- Keep preview-only source, design assets, configuration, data, infrastructure, deployment workflows and acceptance evidence outside the main application integration path. If a change risks crossing the boundary, stop and obtain explicit owner direction.
- Verify preview data effects before writes: a preview can be operationally separate while still writing reservations to a shared application database. Payments being disabled does not make shared data disposable.
- Before CI dispatch, inspect the diff and report selected/excluded tests and counts. Do not run obsolete branch workflows or broad suites for unrelated changes. Never bypass required checks or infer a pass from a workflow run whose exact required check status is absent.
- Do not ask the owner to repeat routine setup or run commands that connected integrations can perform. Validate owner-facing commands and failure containment first; after two assistant-caused failures, stop and redesign.
