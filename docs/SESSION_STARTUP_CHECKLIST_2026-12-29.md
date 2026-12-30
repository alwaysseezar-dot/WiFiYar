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

The connection and unprivileged read-only diagnostics are installed and live-verified. Do not ask the owner to repeat runner setup, WinSCP, token generation, terminal commands or routine workflow dispatch.

Before VPS work in a resumed session:

- [ ] Read the private controller's reusable runbook: https://github.com/alwaysseezar-dot/WiFiYar-ops/blob/main/docs/REUSABLE_CONNECTION_RUNBOOK.md.
- [ ] Read its chronological execution evidence: https://github.com/alwaysseezar-dot/WiFiYar-ops/blob/main/docs/VPS_OPERATIONS_EXECUTION_LOG_2026-12-30.md and next-steps plan: https://github.com/alwaysseezar-dot/WiFiYar-ops/blob/main/docs/TEST_VPS_NEXT_STEPS.md.
- [ ] Check the private controller main SHA, runner Online/Idle state and latest successful run before assuming connectivity.
- [ ] Use the authenticated GitHub browser session to dispatch the required manual workflow from controller main, then retrieve its run, jobs, steps and sanitized logs through connected GitHub access.
- [ ] The current installed capabilities are health diagnostics and unprivileged deployment preflight. Their latest accepted runs are health run #8 and unprivileged preflight run #2, linked in the execution log.
- [ ] The root-owned preflight helper/installer/workflow are merged and CI-validated, and Environment vps-test exists with exact main-only deployment restriction. **The root helper is not yet installed on the VPS.** The runner still has sudo only for the original no-argument health helper.
- [ ] Do not dispatch VPS privileged read-only preflight until the new root-owned helper and exact no-argument sudoers rule have been installed and verified.
- [ ] The one-time installation requires root authorization from a trusted root-owned WiFiYar-ops main checkout/archive. It installs only read-only configuration inspection; it does not provide deployment or mutation permissions.
- [ ] Keep the private controller private and owner-write-only because its branch protection is unavailable. The public WiFiYar source repository's required checks remain mandatory and must never be bypassed.
- [ ] Keep diagnostic output allow-listed. Never emit environment secrets, DB rows, backups, customer details or unrestricted logs.

Connection design: the VPS runner initiates outbound HTTPS/443 to GitHub. The assistant uses connected GitHub access to inspect repo/Actions data and an authenticated GitHub browser session to dispatch the manual workflow. The assistant has no direct SSH connection to the VPS.

The user's standing instruction is a hands-off workflow. Do not ask the owner to perform routine setup/dispatch/inspection. Escalate only for a genuine one-time root privilege boundary or a decision involving an external/live system. After the root preflight install, any mutating capabilities must be separately implemented as fixed allow-listed operations; never give the runner arbitrary root shell access.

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
