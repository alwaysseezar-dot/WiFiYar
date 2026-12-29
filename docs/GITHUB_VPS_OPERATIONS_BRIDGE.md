# GitHub-to-VPS Operations Bridge

**Status:** planned; not installed or verified.
**Purpose:** let an approved GitHub Actions workflow run a small, controlled set of commands on the WiFiYar testing VPS, then let the connected GitHub integration retrieve the workflow result for review.
**Scope:** testing/Beta preparation only. This is not production go-live approval and does not authorize payments, customer-data changes, RouterOS changes, migrations, or deployment.

## 1. Chosen architecture

Keep the existing `alwaysseezar-dot/WiFiYar` source repository public and create a separate **private** controller repository named `WiFiYar-ops`.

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

The private controller repository is the trust boundary. It contains only the operational workflows and helper scripts—not the application source of record. Grant write access only to the owner and any explicitly trusted maintainer. Keep the ChatGPT GitHub connection read-only for inspecting the controller repository and its Actions results.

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

### Phase A — owner creates the private controller repository

1. Create a new GitHub repository named `WiFiYar-ops`.
2. Set visibility to **Private**. Initialize its default branch as `main`.
3. Ensure GitHub Actions is enabled.
4. Keep repository write/admin access limited to the owner and explicitly trusted maintainers.
5. Add the private repository to the repository access granted to the GitHub app connected to ChatGPT. The connection needs read access to the repository, workflow runs, job steps, and logs so results can be inspected. Do not grant it VPS/root access or repository administration merely for log reading.

Do not put WiFiYar source secrets, VPS passwords, or real application data into this repository.

### Phase B — prepare the VPS runner account

After the private repository exists, prepare one reviewed bootstrap script for Ubuntu 24.04 that:

1. creates the dedicated locked-down `wifiyar-actions` account and runner directory;
2. downloads the official Linux x64 GitHub Actions runner release and verifies its published checksum;
3. configures the runner against **the private repository only**, with a distinct custom label such as `wifiyar-test`;
4. installs the runner as a systemd service under the dedicated account;
5. applies only the minimum file/service permissions needed for the health helper;
6. leaves existing WiFiYar web/worker services, Nginx, firewall, environment file, and database unchanged.

Do not improvise a runner version or use an unofficial download mirror. Use the official version and commands displayed by GitHub when adding the runner.

### Phase C — owner registers the runner

1. In the private `WiFiYar-ops` repository, open **Settings → Actions → Runners → New self-hosted runner**.
2. Select **Linux** and **x64**. GitHub will display the current download/configuration instructions and issue a temporary registration token.
3. Run the prepared bootstrap/registration procedure in the VPS terminal under the dedicated runner account. Use the token only in that terminal. Do not paste it into ChatGPT, a source file, a workflow, an issue, or a commit.
4. The registration token expires after one hour. Generate it only when ready to complete registration.
5. Confirm GitHub lists the runner as **Idle/Online**, and confirm its service starts automatically after a VPS reboot.

GitHub's instructions are documented in [Adding self-hosted runners](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners).

### Phase D — install the first read-only workflow

Add a reviewed `vps-diagnostics.yml` workflow to the private controller repository. It must be manual-only and call the fixed root-owned health helper. Start with these checks:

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

**First action required now:**
- [ ] Create the private GitHub repository `WiFiYar-ops`.
- [ ] Add that private repository to the repository access granted to the GitHub app connected to ChatGPT.
- [ ] Send the new private repository URL in this conversation.

**One-time VPS action, after the controller is ready:**
- [ ] Open the existing VPS terminal as root for the bootstrap portion.
- [ ] In `WiFiYar-ops → Settings → Actions → Runners → New self-hosted runner`, select Linux x64 and generate the temporary registration token only when ready.
- [ ] Run the prepared bootstrap/registration commands on the VPS. Enter the temporary token locally in the terminal; never send it in chat.
- [ ] Confirm the runner appears Online in GitHub.

ChatGPT's work after the repository is available:
- prepare the private controller's branch, workflow, health helper, security checks and documentation;
- provide one bounded bootstrap procedure rather than a long sequence of exploratory terminal commands;
- inspect the exact workflow run and its output;
- fix workflow/helper issues through reviewed changes;
- only then propose separate, owner-approved deployment capability.

## 5. Acceptance checklist

The bridge is **not configured** until all of these are verified:

- [ ] `WiFiYar-ops` exists and is private.
- [ ] The connected GitHub integration can read the private controller repository and Actions results.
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
