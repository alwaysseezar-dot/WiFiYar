# GitHub-to-VPS Operations Bridge

**Status (verified 2026-12-30):** installed and working. Private controller and both workflows are active; the GitHub App installation is restricted to exactly `WiFiYar` and `WiFiYar-ops`; runner `wifiyar-test-vps` is online as a system service and has completed read-only diagnostics successfully in [run #7](https://github.com/alwaysseezar-dot/WiFiYar-ops/actions/runs/52632967963).
**Purpose:** let an approved GitHub Actions workflow run a small, controlled set of commands on the WiFiYar testing VPS, then let the connected GitHub integration retrieve the workflow result for review.
**Scope:** testing/Beta preparation only. This is not production go-live approval and does not authorize payments, customer-data changes, RouterOS changes, migrations, or deployment.

## 1. Chosen architecture

The reusable, exact connection procedure is recorded in the private controller's [REUSABLE_CONNECTION_RUNBOOK.md](https://github.com/alwaysseezar-dot/WiFiYar-ops/blob/main/docs/REUSABLE_CONNECTION_RUNBOOK.md). It records the successful runner installation, Linux x64 package/extraction recovery, hidden token prompt, service registration, manual workflow dispatch, and Actions job/log inspection. Routine future sessions do not need WinSCP or a new runner token while the service remains online.

For the assistant connection, use two cooperating paths: connected GitHub access reads repository files and Actions run/job/log data; an already-authenticated GitHub browser session opens **WiFiYar-ops → Actions → VPS diagnostics**, selects `main`, and dispatches the workflow. The VPS runner polls GitHub over outbound HTTPS/443. The assistant does not use a direct SSH connection to the VPS.

Keep the existing `alwaysseezar-dot/WiFiYar` source repository public. The separate **private** controller repository `alwaysseezar-dot/WiFiYar-ops` now exists, is confirmed private, and is accessible to the connected GitHub integration. Its initial setup was merged through [private controller PR #1](https://github.com/alwaysseezar-dot/WiFiYar-ops/pull/1) at `74fe20e99eb7c51c706185161e394c2972dd1b7f`.

Install one repository-scoped GitHub Actions self-hosted runner on the VPS. The runner is a small service under a dedicated, unprivileged Linux account. It makes outbound HTTPS connections to GitHub on TCP port 443, polls for jobs, and executes only workflows assigned to it. GitHub documents this communication model in its [self-hosted runner reference](https://docs.github.com/en/actions/reference/runners/self-hosted-runners).

The path is:

```text
ChatGPT / connected GitHub integration
                 |
                 v
       Private WiFiYar-ops repository
                 |
       manual, main-ref-gated workflow
                 |
                 v
     Self-hosted runner on the VPS
                 |
       approved local helper scripts
                 |
                 v
     WiFiYar services / host health
                 |
                 v
     Private Actions result and logs
                 |
                 v
       ChatGPT retrieves the result
```

### Why a separate private repository

The WiFiYar source repository is public. A self-hosted runner must not be registered to that public repository: GitHub warns that forks of a public repository can submit pull requests that cause workflows to execute dangerous code on a self-hosted runner. See [Adding self-hosted runners](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners).

The private controller repository is the trust boundary. It contains only the operational workflows and helper scripts—not the application source of record. Grant write access only to the owner and any explicitly trusted maintainer. The connected ChatGPT GitHub App installation has been verified as `repository_selection=selected`, with exactly `WiFiYar` and `WiFiYar-ops` accessible. Do not broaden it to all repositories. The connected identity can create reviewed branches and PRs; do not assume its token is technically read-only. The diagnostics workflow itself declares only `contents: read`.

A separate private controller also keeps VPS diagnostic output out of the public WiFiYar repository. Workflow logs and artifacts are accessible to people who have read access to the repository; never treat GitHub masking as a substitute for redaction. See [workflow run logs](https://docs.github.com/en/actions/how-tos/monitor-workflows/use-workflow-run-logs) and [workflow artifacts](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/download-workflow-artifacts).

## 2. Security model

### Runner identity and isolation

- Register the runner to the **private `WiFiYar-ops` repository only**, not to the public WiFiYar repository, the whole GitHub account, or an organization-wide runner group.
- Use a dedicated Linux account such as `wifiyar-actions`. Do not run the runner as `root`, as the `wifiyar` application service account, or as the owner's personal account.
- The runner account must not be a member of `sudo`, `docker`, or the `wifiyar` group. Do not grant it direct read access to the application database, WAL files, `/etc/wifiyar/wifiyar.env`, private keys, payment credentials, or router credentials.
- Keep the runner installation and work directory owned by the runner account and inaccessible to the application service account.
- Do not expose the runner listener or add an inbound firewall port. The runner initiates its connection to GitHub over outbound HTTPS/443. Do not add the broad, changing GitHub-hosted-runner IP ranges to the VPS firewall for this design.
- Use one runner and one operational job at a time. Operational workflows must be short and bounded; do not use this 1-vCPU testing VPS as the normal CI or browser-test runner.

### Workflow restrictions

The initial controller workflow must:

- be defined on the private controller repository's `main` branch and refuse any dispatch ref other than `refs/heads/main` (the owner reports GitHub branch protection is unavailable for this private repository);
- use `workflow_dispatch` only (manual execution); no `pull_request`, `pull_request_target`, public-repository trigger, unreviewed push trigger, or scheduled command execution;
- explicitly refuse to run unless the dispatch ref is `refs/heads/main`;
- target only the custom runner label assigned to this VPS;
- use read-only repository permissions, a concurrency lock, and a short timeout;
- expose fixed, allow-listed operations such as `health` and `status`, not a user-supplied shell command or arbitrary command-line string;
- run only from the private controller's `main` ref. The current diagnostics workflow does not check out or execute application-source branches. Never execute scripts from an unreviewed PR or an arbitrary WiFiYar source branch on the VPS.

The owner reports branch protection is unavailable for the private controller. Keep the repository private and write/admin access owner-only; manually inspect every change before merging. The public WiFiYar source repository remains protected and its required checks must never be bypassed. The workflow's manual trigger and main-ref restriction are defense in depth, not a substitute for repository access control.

### Privilege boundary

The runner initially receives **no general sudo access**. For the first read-only diagnostic, install a small root-owned helper script that returns a deliberately limited health report. If a privileged check is necessary, grant permission only to that exact root-owned helper with no arbitrary arguments. The helper must not print environment files or secrets.

Do not give the runner a general shell as root, unrestricted `sudo`, Docker socket access, or permission to edit its own privileged helper. Any future privileged action must have its own reviewed helper and explicit approval gate.

### Output and data handling

- Initial output is a structured summary: runner online state, OS identity, uptime, disk/memory headroom, selected systemd unit states, application health result (after confirming the supported endpoint), deployed Git SHA, and whether the checkout is dirty.
- Do not emit full `journalctl` output, `.env` contents, process environments, database rows/dumps, personal data, reservation details, payment data, API keys, tokens, passwords, or router credentials.
- Detailed logs must be explicitly requested, bounded, redacted, and retained only in the private controller repository with access limited to trusted readers.
- No logs or diagnostic artifacts containing operational or customer information may be uploaded to the public WiFiYar repository.
- Record workflow run URL, exact controller commit, operation, target, and result. Do not record credentials or sensitive payloads.

## 3. Implementation sequence

### Phase A — private controller repository (complete)

- [x] `WiFiYar-ops` exists under `alwaysseezar-dot` and GitHub confirms its visibility is **Private**.
- [x] The connected GitHub integration can read the repository. The URL was supplied by the owner and repository access was verified.
- [x] In [GitHub's installed-app settings](https://github.com/settings/installations/194421926), verified the ChatGPT Codex Connector is restricted to **Only select repositories**, with exactly `WiFiYar` and `WiFiYar-ops` selected.
- [x] Verified the `VPS diagnostics` and `Operations controller validation` workflows are present and `active`.
- [x] Owner confirms GitHub branch protection is unavailable for this private repository; private visibility and owner-only write/admin access are the compensating controls. Do not claim branch protection is enabled.
- [x] Reviewed and merged [WiFiYar-ops PR #1](https://github.com/alwaysseezar-dot/WiFiYar-ops/pull/1). Final reviewed head `ad759751670063708cea68efd6c0cd4043b4dcd2` passed validation in [run 52624022063](https://github.com/alwaysseezar-dot/WiFiYar-ops/actions/runs/52624022063); merge commit: `74fe20e99eb7c51c706185161e394c2972dd1b7f`.

Do not put WiFiYar source secrets, VPS passwords, or real application data into this repository.

### Phase B — prepare the VPS runner account

**Complete — verified 2026-12-30.** The owner uploaded the private controller ZIP to `/root/` with WinSCP and ran the bootstrap as root. It created the restricted runner account and fixed read-only helper. The bootstrap completed successfully and reported application web/worker, watchdog, Nginx and HTTP liveness healthy. The private repository contains `scripts/bootstrap-runner-account.sh` and `scripts/wifiyar-ops-health`.

The bootstrap script is designed for the verified Ubuntu 24.04 x86_64 host and:

1. creates the dedicated locked-password `wifiyar-actions` account and runner directory;
2. installs the root-owned fixed health helper;
3. grants exactly one no-argument sudo command for that helper;
4. verifies the helper can run as the dedicated account and emits only a sanitized report;
5. rolls back the newly created account/helper/sudoers file if setup fails.

It does not download or register the runner package and does not change WiFiYar services, Nginx, firewall, environment file, or database. The official runner download and checksum are taken from GitHub's current **New self-hosted runner** page during the registration step. Do not improvise a runner version or use an unofficial mirror.

### Phase C — register the runner

**Complete — verified 2026-12-30.** GitHub's Linux x64 runner package was downloaded directly onto the VPS, SHA-256 verified, fully extracted and registered as `wifiyar-test-vps` with label `wifiyar-test`. Its systemd service is enabled and running under `wifiyar-actions`; the runner connected to GitHub and reported that it was listening for jobs.

The first extraction was incomplete even though the archive checksum passed; registration then failed because `bin/Runner.Listener` and runtime libraries were missing. Re-extracting the verified archive into a temporary directory, checking the required files, copying the full extraction and correcting ownership fixed the issue. Pasting the token into a hidden `read -rsp` prompt was valid and was not the cause. The exact recovery procedure is in the private reusable connection runbook.

Do not repeat registration while this runner remains online. GitHub's generic instructions remain available at [Adding self-hosted runners](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners).

### Phase D — run the read-only workflow

**Complete — latest successful run [#7](https://github.com/alwaysseezar-dot/WiFiYar-ops/actions/runs/52632967963), 2026-12-30.** The workflow `.github/workflows/vps-diagnostics.yml` is manual-only, runs only from controller `main`, and calls the fixed root-owned health helper. It reports these checks:

- runner connectivity and runner label;
- Ubuntu/kernel identity, uptime, CPU/RAM/disk summary;
- active/inactive status of `wifiyar-web.service`, `wifiyar-worker.service`, and `wifiyar-watchdog.timer`;
- local application health probe after verifying the actual health endpoint and listener;
- deployed repository commit SHA and a safe dirty-state summary;
- confirmation that the helper did not read or print credentials, environment values, database contents, or customer data.

The workflow has been manually dispatched from `main` through an authenticated GitHub browser session; the connected GitHub integration retrieved its run, job, steps and sanitized logs. Run #7 passed on `wifiyar-test-vps`. It confirmed `overall=ok`, active web/worker/Nginx, and HTTP 200 liveness. The working-tree classifier explained 116 deleted tracked test files as the production-excluded `tests/` tree; 3 tracked modifications and 4 untracked unknown entries remain preserved. A successful diagnostic proves only that the restricted read-only check ran—not that deployment, database migration, RouterOS, payment, backup restoration, or Beta acceptance has passed.

### Phase E — extend diagnostics carefully

The existing diagnostic now also reports metadata-only working-tree status counts, production-excluded test deletions, tracked file paths, line counts/hunk locations, boolean change categories and coarse untracked artifact classes. It does not print diffs, untracked names, configuration values or file contents. Keep any further diagnostic changes narrowly allow-listed.

Only after the current read-only diagnostic passes:

1. add one fixed operation at a time (for example, a short redacted service-log extract);
2. inspect the helper and its output allow-list before enabling it;
3. test with synthetic data and verify that no secret or customer information enters Actions logs;
4. keep every operation read-only unless separately approved.

The runner is not an unrestricted interactive terminal. For an operation outside the allow-list, create and review a specific helper rather than accepting arbitrary shell input.

### Phase F — controlled test deployment (later, separate approval)

Do not include deployment in the first runner installation or first workflow. When the owner separately authorizes deployment, prepare a dedicated deploy helper and a separate manual workflow using a protected GitHub Actions environment (for example, `vps-test`) with required owner approval.

That deployment must:

1. name and validate the exact approved WiFiYar source commit SHA from public `main`;
2. confirm the target checkout, service units, Python interpreter, `APP_ENV`, and `DB_PATH` without printing secrets;
3. preserve the current environment file and database unless the owner explicitly approves a test-data reset;
4. use the project's locked dependencies and documented migration process;
5. create and verify an appropriate backup before any database migration or reset;
6. restart only the intended services and verify health afterward;
7. record the deployed SHA and provide a rollback path.

Do **not** blindly rerun `deploy/install-server.sh`: it also handles package setup, environment modes, migrations, site patching, systemd, Nginx, TLS and firewall behavior. It is not a simple code updater. A PR merge is not a deployment, and a successful deployment is not Beta acceptance.

Automatic deployment after every merge to source `main` is deliberately out of scope until manual deployment has been tested and approved.

## 4. Reuse the existing connection in future sessions

No further one-time owner setup is required while the runner remains online.

1. Read the private [reusable connection runbook](https://github.com/alwaysseezar-dot/WiFiYar-ops/blob/main/docs/REUSABLE_CONNECTION_RUNBOOK.md).
2. Confirm **Settings → Actions → Runners** lists `wifiyar-test-vps` as Online/Idle.
3. Use the authenticated GitHub browser session to open **Actions → VPS diagnostics**, select `main`, and dispatch one run.
4. Use connected GitHub access to inspect the exact run, job, steps and sanitized logs.
5. Re-register only if the runner is actually unregistered; do not regenerate tokens for ordinary diagnostics.

The owner never needs to send a VPS password, GitHub password, runner registration token, SSH private key, environment file, or raw database/log dump in chat. If the GitHub browser session expires, authenticate in the browser session itself; do not share credentials in chat.

The current runner is not an unrestricted interactive terminal. Any deployment, migration, data reset, payment, RouterOS operation or other privileged task needs a separate narrowly scoped workflow/helper and the appropriate owner approval.

## 5. Acceptance checklist

The bridge is **installed and read-only diagnostics are accepted**. The following verified items are complete; this does not mean Beta or deployment is accepted:

- [x] `WiFiYar-ops` exists and is private.
- [x] Private controller PR #1 is merged and both controller Actions workflows are active.
- [x] The connected GitHub integration can read the private controller repository. Actions-run access will be verified after the first workflow run.
- [x] The ChatGPT GitHub App installation is restricted to selected repositories; verified access is exactly `WiFiYar` and `WiFiYar-ops`.
- [x] Runner `wifiyar-test-vps` is registered to the private repository only and is Online/Idle.
- [x] The runner runs under the locked-password, unprivileged `wifiyar-actions` Linux account.
- [x] No inbound runner port was opened; the runner connects outbound over HTTPS/443.
- [x] The runner has no general sudo or Docker access; its only sudo permission is the fixed no-argument health helper.
- [x] The manual workflow ran from controller `main` on `wifiyar-test-vps`.
- [x] The helper returned allow-listed, sanitized values; no environment, DB or customer contents were read.
- [x] Run #7, its job, steps and logs were retrieved and reviewed through connected GitHub access.
- [x] The private reusable runbook records the runner name/label, exact dispatch/log-review method and successful run URL; it never records the registration token.

## 6. Official GitHub references

- [Self-hosted runners reference and communication requirements](https://docs.github.com/en/actions/reference/runners/self-hosted-runners)
- [Add a self-hosted runner](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners)
- [Security guidance for self-hosted runners](https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions)
- [Manually run a workflow](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)
- [Workflow run log access](https://docs.github.com/en/actions/how-tos/monitor-workflows/use-workflow-run-logs)
