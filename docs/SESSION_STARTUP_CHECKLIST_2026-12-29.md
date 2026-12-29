# WiFiYar — session startup and recovery checklist

**Status:** mandatory for every new or resumed AI-assisted project session.
**Purpose:** ensure work starts from the live repository and verified runtime state, not from stale conversation context or assumed server configuration.

## Before the first action

- [ ] Confirm the exact repository owner/name and default branch from GitHub.
- [ ] Fetch the current `main` SHA, selected work-branch SHA, and every relevant open PR's base/head SHA.
- [ ] Inspect each relevant PR's current state and required workflow checks. A queued or historical green run does not validate the current head.
- [ ] Read `AGENTS.md` and `AI_WORKFLOW_PROTOCOL.md` from the live target branch.
- [ ] Read the current section of `STATUS.md`, `CHANGELOG.md`, the relevant execution/recovery log, `docs/BETA_MILESTONES_FA.md`, and the subsystem acceptance tracker.
- [ ] Identify the first unfinished item in the execution log. Compare its recorded SHA with the live branch head before resuming.
- [ ] Treat conversation memory, older chat summaries, README commit hashes, and historical test reports as pointers only—not proof of current branch, deployment, or test state.

## GitHub-to-VPS operations bridge

The bridge is already installed and verified. Do not repeat one-time installation steps unless the runner is actually offline/unregistered.

Before using it in a resumed session:

- [ ] Read the private controller's `docs/REUSABLE_CONNECTION_RUNBOOK.md` in `WiFiYar-ops`; it records the exact successful method and troubleshooting.
- [ ] Verify `WiFiYar-ops` is private and the connected GitHub App installation is restricted to exactly `WiFiYar` and `WiFiYar-ops`.
- [ ] Confirm the VPS runner `wifiyar-test-vps` is Online/Idle under the private controller repository. Its dedicated account is `wifiyar-actions`, label `wifiyar-test`.
- [ ] Confirm the `VPS diagnostics` workflow exists on controller `main`, has manual-only `workflow_dispatch`, and targets the dedicated runner label.
- [ ] Use the authenticated GitHub browser session to open **WiFiYar-ops → Actions → VPS diagnostics**, select branch `main`, and dispatch exactly one run.
- [ ] Capture the GitHub run URL/number, then retrieve run metadata, jobs, steps and sanitized job logs through the connected GitHub integration.
- [ ] Verify the job ran on `wifiyar-test-vps`; do not rely only on the green conclusion.
- [ ] Keep diagnostic output sanitized. Never emit environment files, tokens, credentials, database rows, customer details or unrestricted service logs.
- [ ] Record the controller SHA, run URL, deployed application SHA, result and findings in the durable project log.

Connection design: the VPS runner initiates outbound HTTPS/443 to GitHub; no inbound runner port is needed. The assistant uses connected GitHub access to inspect repository/Actions data and an authenticated GitHub browser session to press the manual Run workflow control. The assistant does not use a direct SSH connection to the VPS.

The owner reports GitHub branch protection is unavailable for the private controller. Keep it private and write/admin access owner-only; manually review its changes. Do not ask the owner to protect the private controller branch or claim it is protected. The public `WiFiYar` source repository remains protected with its required checks, which must not be bypassed.

The runner is not an unrestricted remote shell. The current workflow runs only the fixed read-only health helper and metadata-only checkout classification. Deployment, migration, database reset, payments, router actions and other mutations require separate reviewed helpers/workflows and explicit approval.

## Establish repository state

Run read-only checks in the selected checkout:

```bash
pwd
git rev-parse --show-toplevel
git status --short
git rev-parse HEAD
git branch --show-current
```

Record the exact repository root, branch, SHA, and whether the working tree is clean. Do not switch branches, discard changes, reset, or overwrite a branch until the owner-approved target and current worktree state are understood.

## Establish the live VPS target before CLI or database work

First inspect the actual service unit and derive paths from it; do not assume that a previous deployment still uses the same checkout:

```bash
systemctl cat wifiyar-web
systemctl show wifiyar-web -p WorkingDirectory -p ExecStart
```

Identify the configured `EnvironmentFile` from the unit. An interactive SSH shell does **not** automatically inherit variables from systemd. When an approved CLI task requires the service environment, explicitly load the exact file and display only safe identifiers:

```bash
set -a
. /etc/wifiyar/wifiyar.env
set +a
printf 'APP_ENV=%s\nDB_PATH=%s\nBACKUP_DIR=%s\n' "$APP_ENV" "$DB_PATH" "$BACKUP_DIR"
```

Use the actual `EnvironmentFile` path shown by systemd if it differs. Never print the full environment file, secrets, tokens, passwords, private keys, or connection strings. Confirm all of the following before a state-changing command:

- [ ] Current directory is the service's actual `WorkingDirectory`, not a temporary checkout.
- [ ] Interpreter path matches the service's actual `ExecStart`.
- [ ] `APP_ENV` is the intended environment.
- [ ] `DB_PATH` points to the intended database—not an implicit development default.
- [ ] The code SHA/deployed source and local dirty state are understood.
- [ ] The exact command and its effect are approved; the operation is not a payment, deployment, migration, restore, or other separately controlled action.

A command that fails before its handler runs may still have opened, created, or migrated its configured database. Record the exact target and determine what it touched; do not equate "handler failed" with "nothing happened."

## Repository and deployed-code separation

- GitHub `main`, an active feature branch, the production deployment, and any manual server patch are four distinct facts.
- A PR merge does not deploy code. A service restart does not prove which commit is running.
- A manual VPS edit is source drift. Record the exact file and local validation, then upstream the permanent correction in a reviewable PR. Do not claim it exists on `main` until the PR is merged.
- Before a deployment, compare the approved merge SHA with the actual VPS checkout/artifact and record deployment evidence separately.
- Never edit a production database merely because an interactive shell happens to be connected to the VPS. Confirm the requested target and operation first.

## CLI and test execution

- Exercise executable entry points using the actual supported invocation, such as `python -m wifiyar.cli <command>`, in a subprocess with an isolated temporary database.
- A test that imports a module and calls `main()` does not cover top-level module execution order.
- Define constants and command handlers before the `if __name__ == "__main__"` dispatch block.
- For each coherent source patch, run only the focused tests that cover the changed files/behavior and directly affected dependencies. Do not repeat the full suite after every patch; reserve it for a meaningful integration milestone or release candidate.
- Inspect the selected workflow and confirm the exact SHA it tested. Record passed, failed, blocked, skipped, and not-run cases separately.

## Resume and handoff

- Resume from the durable execution log, not from the last visible chat message.
- After each coherent patch, record branch/base/head SHA, changed files, focused command, exact test result, CI run IDs, and the next unfinished action.
- Before reporting completion, compare the execution log and `STATUS.md` with live GitHub and VPS state.
- Never turn a plan, UI preview, quote, simulation, or local compile into evidence of a completed live transaction or physical acceptance.

Related records: `docs/BETA_MILESTONES_FA.md`, `docs/CAFE_PI_ACCEPTANCE_EXECUTION_LOG_2026-12-29.md`, and `docs/DEVELOPER_ROLE_EXECUTION_LOG_2026-12-29.md`.
