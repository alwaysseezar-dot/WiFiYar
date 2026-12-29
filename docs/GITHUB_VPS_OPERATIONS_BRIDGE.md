# GitHub-to-VPS Operations Bridge

**Status:** private controller created and accessible; setup PR #1 ready for review; controller validation passed; VPS runner not installed or verified.
**Purpose:** let an approved GitHub Actions workflow run a small, controlled set of commands on the WiFiYar testing VPS, then let the connected GitHub integration retrieve the workflow result for review.
**Scope:** testing/Beta preparation only. This is not production go-live approval and does not authorize payments, customer-data changes, RouterOS changes, migrations, or deployment.

## 1. Chosen architecture

Keep the existing `alwaysseezar-dot/WiFiYar` source repository public. The separate **private** controller repository `alwaysseezar-dot/WiFiYar-ops` now exists, is confirmed private, and is accessible to the connected GitHub integration. Its initial setup is in [private controller PR #1](https://github.com/alwaysseezar-dot/WiFiYar-ops/pull/1).

Install one repository-scoped GitHub Actions self-hosted runner on the VPS. The runner is a small service under a dedicated, unprivileged Linux account. It makes outbound HTTPS connections to GitHub on TCP port 443, polls for jobs, and executes only workflows assigned to it. GitHub documents this communication model in its [self-hosted runner reference](https://docs.github.com/en/actions/reference/runners/self-hosted-runners).

The path is:

```text
ChatGPT / connected GitHub integration
                 |
                 v
       Private WiFiYar-ops repository
                 |
       manual, protected workflow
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

The private controller repository is the trust boundary. It contains only the operational workflows and helper scripts—not the application source of record. Grant write access only to the owner and any explicitly trusted maintainer. The connected ChatGPT GitHub App installation currently reports `repository_selection=all`; before installing the runner, change its repository access to **Only select repositories** and choose `WiFiYar` and `WiFiYar-ops` (plus only other repositories deliberately needed). The connected identity can create reviewed branches and PRs; do not assume its token is technically read-only. The diagnostics workflow itself declares only `contents: read`.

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

- exist on the private controller repository's protected default branch, `main`;
- use `workflow_dispatch` only (manual execution); no `pull_request`, `pull_request_target`, public-repository trigger, unreviewed push trigger, or scheduled command execution;
- explicitly refuse to run unless the dispatch ref is `refs/heads/main`;
- target only the custom runner label assigned to this VPS;
- use read-only repository permissions, a concurrency lock, and a short timeout;
- expose fixed, allow-listed operations such as `health` and `status`, not a user-supplied shell command or arbitrary command-line string;
- check out only the private controller repository's protected `main` branch. Do not execute scripts from an unreviewed PR or from an arbitrary WiFiYar source branch on the VPS.

Protect the controller repository's `main` branch with pull requests and required review/checks. Keep its workflow changes reviewable. The workflow's manual trigger and branch restrictions are defense in depth, not a substitute for repository access control.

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
- [ ] In [GitHub's installed-app settings](https://github.com/settings/installations/194421926), change the ChatGPT Codex Connector from all repositories to **Only select repositories**, selecting `WiFiYar` and `WiFiYar-ops`.
- [ ] Confirm GitHub Actions is enabled in the repository settings.
- [ ] Protect `main` and keep write access limited to the owner and explicitly trusted maintainers. If the current GitHub plan does not expose branch protection for private repositories, keep this controller repository owner-only and retain the workflow's explicit `main` branch guard.
- [ ] Review and merge [WiFiYar-ops PR #1](https://github.com/alwaysseezar-dot/WiFiYar-ops/pull/1), which contains the initial helper, bootstrap and workflows. Its hosted validation passed on exact head `46896935a33a1aeb110b08ba52c22fea1cba24c4` in [run 52623719887](https://github.com/alwaysseezar-dot/WiFiYar-ops/actions/runs/52623719887).

Do not put WiFiYar source secrets, VPS passwords, or real application data into this repository.

### Phase B — prepare the VPS runner account

**Prepared in private controller PR #1; not yet run.** The private repository contains `scripts/bootstrap-runner-account.sh` and `scripts/wifiyar-ops-health`.

The bootstrap script is designed for the verified Ubuntu 24.04 x86_64 host and:

1. creates the dedicated locked-password `wifiyar-actions` account and runner directory;
2. installs the root-owned fixed health helper;
3. grants exactly one no-argument sudo command for that helper;
4. verifies the helper can run as the dedicated account and emits only a sanitized report;
5. rolls back the newly created account/helper/sudoers file if setup fails.

It does not download or register the runner package and does not change WiFiYar services, Nginx, firewall, environment file, or database. The official runner download and checksum are taken from GitHub's current **New self-hosted runner** page during the registration step. Do not improvise a runner version or use an unofficial mirror.

### Phase C — owner registers the runner

1. In the private `WiFiYar-ops` repository, open **Settings → Actions → Runners → New self-hosted runner**.
2. Select **Linux** and **x64**. GitHub will display the current download/configuration instructions and issue a temporary registration token.
3. Run the prepared bootstrap/registration procedure in the VPS terminal under the dedicated runner account. Use the token only in that terminal. Do not paste it into ChatGPT, a source file, a workflow, an issue, or a commit.
4. The registration token expires after one hour. Generate it only when ready to complete registration.
5. Confirm GitHub lists the runner as **Idle/Online**, and confirm its service starts automatically after a VPS reboot.

GitHub's instructions are documented in [Adding self-hosted runners](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners).

### Phase D — install the first read-only workflow

**Prepared in private controller PR #1; not yet merged or run.** The workflow `.github/workflows/vps-diagnostics.yml` is manual-only, runs only from controller `main`, and calls the fixed root-owned health helper. It reports these checks:

- runner connectivity and runner label;
- Ubuntu/kernel identity, uptime, CPU/RAM/disk summary;
- active/inactive status of `wifiyar-web.service`, `wifiyar-worker.service`, and `wifiyar-watchdog.timer`;
- local application health probe after verifying the actual health endpoint and listener;
- deployed repository commit SHA and a safe dirty-state summary;
- confirmation that the helper did not read or print credentials, environment values, database contents, or customer data.

Run it once manually from `main`. Then inspect the run, job, steps and sanitized output through the connected GitHub integration. The first successful run proves only that the runner can execute the approved read-only check—not that deployment, database migration, RouterOS, payment, backup restoration, or Beta acceptance has passed.

### Phase E — add further diagnostic operations

Only after Phase D passes:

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

## 4. What the owner needs to do

The owner does not need to share a VPS password, GitHub password, personal access token, SSH private key, or runner token in chat.

**Completed already:**
- [x] Create the private GitHub repository `WiFiYar-ops`.
- [x] Provide its URL and verify that the connected GitHub integration can read it.

**What is needed from the owner now:**
- [ ] In [installed-app settings](https://github.com/settings/installations/194421926), restrict the ChatGPT Codex Connector to selected repositories: `WiFiYar` and `WiFiYar-ops` only, unless other repos are deliberately needed.
- [ ] Review and merge [WiFiYar-ops PR #1](https://github.com/alwaysseezar-dot/WiFiYar-ops/pull/1).
- [ ] In repository settings, confirm Actions is enabled and keep controller write access restricted. Protect `main` where the account plan supports it.

**One-time VPS action, after PR #1 is merged:**
- [ ] Open the existing VPS terminal as root for the bootstrap portion.
- [ ] In `WiFiYar-ops → Settings → Actions → Runners → New self-hosted runner`, select Linux x64 and generate the temporary registration token only when ready.
- [ ] Run the prepared bootstrap/registration commands on the VPS. Enter the temporary token locally in the terminal; never send it in chat.
- [ ] Confirm the runner appears Online in GitHub.

ChatGPT's work after PR #1 is merged:
- review the exact controller commit and prepare the bootstrap procedure from the merged source;
- help with any workflow validation failures reported by GitHub;
- inspect the exact VPS diagnostic run, job, steps and sanitized output;
- fix workflow/helper issues through reviewed changes;
- only then propose separate, owner-approved deployment capability.

## 5. Acceptance checklist

The bridge is **not configured** until all of these are verified:

- [x] `WiFiYar-ops` exists and is private.
- [x] The connected GitHub integration can read the private controller repository. Actions-run access will be verified after the first workflow run.
- [ ] The ChatGPT GitHub App installation is restricted to selected repositories rather than all repositories on the account.
- [ ] The runner is registered to that repository only and appears Online/Idle.
- [ ] The runner runs under the dedicated unprivileged Linux account.
- [ ] No new inbound firewall port was opened.
- [ ] The runner account has no general sudo, Docker, application DB, environment-file, or credential access.
- [ ] The first manually dispatched workflow ran from controller `main` on the expected runner.
- [ ] The health helper returned only allow-listed, sanitized values.
- [ ] The workflow result was successfully retrieved and reviewed through the GitHub integration.
- [ ] The runbook and execution log record the exact runner name/label, controller commit, run URL, and outcome (never the registration token).

## 6. Official GitHub references

- [Self-hosted runners reference and communication requirements](https://docs.github.com/en/actions/reference/runners/self-hosted-runners)
- [Add a self-hosted runner](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners)
- [Security guidance for self-hosted runners](https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions)
- [Manually run a workflow](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)
- [Workflow run log access](https://docs.github.com/en/actions/how-tos/monitor-workflows/use-workflow-run-logs)
