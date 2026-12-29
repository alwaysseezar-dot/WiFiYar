# Same-host staging listener — execution log

**Date:** 2026-12-30  
**Issue:** [#63 — Make the web listener configurable for isolated same-host staging](https://github.com/alwaysseezar-dot/WiFiYar/issues/63)  
**Base:** `main` at `f299e49275ddbdbdda658b06405947dc0498d005` (PR #60 merge)  
**Work branch:** `fix/staging-web-bind-2026-12-30`  
**Final validated PR head:** `be72c757732e49e628d9ffafcc45b0b134a2b3bc`  
**Pull request:** [#64](https://github.com/alwaysseezar-dot/WiFiYar/pull/64), merged to `main` at `3dd7a49e8861e5557cc59427af9a3277b19689ff`.  
**Status:** source implementation merged; operational staging is not provisioned or accepted.

## Confirmed source finding

Before this change, `wifiyar.web_supervisor.gunicorn_command()` hard-coded Gunicorn to `127.0.0.1:8000`, while its liveness probe defaulted to `http://127.0.0.1:8000/live`. The independent watchdog also probed that fixed URL. A second same-host web service would therefore collide or probe the production listener.

## Implementation

- Added optional `WIFIYAR_WEB_BIND`; an absent or empty value preserves the production default `127.0.0.1:8000`.
- Validate the configured bind as a loopback IP literal and port. IPv4 and bracketed IPv6 loopback are supported; non-loopback, malformed, path-bearing and invalid-port values fail closed.
- Pass the same validated bind to Gunicorn and derive the supervisor's `/live` probe from it.
- Make the watchdog derive its probe URL from the shared helper and the same environment setting.
- Preserve production Nginx's current proxy target and existing production service definitions.
- Add regressions for default/empty fallback, a custom staging port, IPv6 loopback formatting, invalid binds, supervisor bind/probe consistency and watchdog probe consistency.
- Document a separate same-host staging checkout, service account, environment/key set, synthetic database, backup path, worker lock, web/worker units and optional watchdog/timer in `docs/STAGING_SAME_HOST_FA.md`.

## Changed files

- `wifiyar/web_supervisor.py`
- `wifiyar/watchdog.py`
- `tests/test_web_supervisor.py`
- `tests/test_watchdog.py`
- `deploy/.env.example`
- `docs/STAGING_SAME_HOST_FA.md`
- `docs/SERVER_INSTALL_FA.md`
- `docs/BETA_MILESTONES_FA.md`
- `docs/OPEN_ISSUES_REGISTER.md`
- `STATUS.md`
- `CHANGELOG.md`

No dependency, database schema, migration, production Nginx, production systemd, RouterOS or payment configuration is changed.

## Validation

- GitHub compare confirms the branch is based directly on the latest main commit and is **0 commits behind**.
- Manual local test execution: **not run**; repository validation was performed by GitHub Actions.
- **PASS — final exact-head PR gate run 52612335221** on `be72c757732e49e628d9ffafcc45b0b134a2b3bc`: all four required jobs passed (static/style/compile/JavaScript, Bandit, dependency audit, focused Python regression).
- The changed-path selector ran 12 modules, including `tests.test_web_supervisor`, `tests.test_watchdog`, installer, VPS self-test, systemd, backup, and worker infrastructure regressions. Result: **69 tests, 0 failures**.
- Chromium installation and the full Python/Chromium suite were skipped by the workflow selector; this is a focused regression pass, not a full-suite pass.
- The exact tested code SHA remains the validated source candidate; subsequent documentation-only status updates do not change application code.
- No claim of VPS, browser, staging, physical router, payment or production acceptance is made.

## Operational safety boundary

No VPS command was executed. No production or staging service, environment file, Nginx configuration, database, backup, payment account, RouterOS device, customer record or live booking was changed.

A merge only makes the configuration capability available in source. It does not provision staging and does not deploy to production. Before any server-side action, independently inspect the real systemd `WorkingDirectory`, `ExecStart`, `EnvironmentFile`, deployed SHA, `APP_ENV`, `DB_PATH`, `BACKUP_DIR`, service state and current backup condition. Do not use the production database or credentials for staging.

## Next actions

1. Perform a read-only VPS inventory before provisioning a separate synthetic staging instance; then record actual staging health, isolation and worker-lock evidence.
2. Keep Beta B0/B1 and issue #63 operational acceptance open until the VPS evidence exists.
