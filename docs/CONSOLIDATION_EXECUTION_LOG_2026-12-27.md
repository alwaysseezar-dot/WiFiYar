# WiFiYar consolidated integration execution log

**Date:** 2026-12-27  
**Repository:** `alwaysseezar-dot/WiFiYar`  
**Integration branch:** `alpha_8_consolidated_integration_2026-12-27`  
**Base before integration:** protected `main` at `3ef137e95edc1b67caf0ce42cc65affacd469ead`  
**Merge:** PR [#33](https://github.com/alwaysseezar-dot/WiFiYar/pull/33), squash-merged into protected `main` on 2026-12-27.  
**Resulting main SHA:** `5f6d07f37aea41363d29b06b33c51a6771513da8`  
**Reviewed PR head:** `2ab488f084bf27230952a88f360d0bc568161141`  
**Merge scope:** 84 files changed; 3,819 additions; 277 deletions.  
**Release/deployment:** none; application version identifier remains `alpha-7.2.0`.

## Merge execution and method

- The PR was confirmed open, non-draft, and `mergeable_state=clean`; the expected PR head SHA was pinned to `2ab488f084bf27230952a88f360d0bc568161141`.
- GitHub rejected the merge-commit method (HTTP 405: merge commits not allowed) and the rebase method (HTTP 405: branch cannot be rebased). The successful operation was a **squash merge**.
- GitHub confirmed PR #33 merged and closed, with merge SHA `5f6d07f37aea41363d29b06b33c51a6771513da8`. `main` now points to that exact SHA and remains protected with `Alpha 7.2 branch guard` as a required check.
- The integration branch and original source branches remain present; no branch was deleted, reset, or force-pushed.

## Included changes

| Source | Integrated result | Notes |
|---|---|---|
| PR #19 — Alpha 8 operational reliability | Merge commit `11b7d5bd435b1d7927f923c1b6ae5f36de1bea96` | Server/POS/cashier operational and simulated-hardware changes. Original source branch retained. |
| PR #17 — RouterOS CHR integration | Merge commit `b34ae5f07dcb2c5a22772c8a43b431c0645a17fc` | Opt-in disposable MikroTik CHR on QEMU TCG; original source branch retained. |
| PR #32 — reservation-code session scope | Merge commit `84ac6e6ec2b12c5695318e6d5b4629109d834db8` | Session is limited to a single reservation. Original source branch retained. |
| PR #16 — repository working agreement | Selectively copied into `AGENTS.md`, `AI_WORKFLOW_PROTOCOL.md`, and `.github/PULL_REQUEST_TEMPLATE.md` | Current-main documentation policy preserved; old README not copied over the newer one. Source branch retained. |
| PR #14 — Android Alpha 0.3 | Selectively copied to `android/` plus `.github/workflows/android-alpha.yml` | No old backend/auth/installer snapshot imported. Android code and build workflow stay isolated in their own subtree. Source branch retained. |
| PR #33 — consolidated integration | Squash-merged to protected `main` at `5f6d07f37aea41363d29b06b33c51a6771513da8` | Brought the consolidated Alpha 8, reservation-security, CHR/QEMU, repository-guidance and selective Android client changes into `main`. |

## Security/test corrections

The reservation-session focused workflow originally failed due stale test expectations, not a product-code regression:
- Two test queries ordered `web_sessions` by a nonexistent `id` column. The table uses `id_hash`; tests now use SQLite `rowid` for ordering.
- One test expected an old Persian page heading; it now asserts the current template heading.

Corrected source head: `32246abf49c14e7e5bbb7eea16a4111686d05cfd`.

## Verified CI evidence

- **Reservation focused self-test — PASS:** run [52100347020](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52100347020), exact head `32246abf49c14e7e5bbb7eea16a4111686d05cfd`.
- **Reservation branch guard — PASS:** run [52100347065](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52100347065), same exact head.
- **RouterOS CHR / QEMU TCG — PASS:** run [52100697023](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52100697023), exact candidate code head `e61bf0d7eb7840f09b688a0fac755a43b13c8e06`. Disposable CHR 7.25.3 booted, `tests.chr_integration.test_chr_adapter` passed, and the VM was stopped and removed. This is Level 2 virtual control-plane evidence only; it is not physical hAP ax³, Wi-Fi/radio, throughput, payment, or production acceptance.
- **Subsequent CHR workflow reruns — PASS:** runs [52101001975](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52101001975) and [52101144907](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52101144907), on documentation-only descendants `579f41a3330fada38f93136b78d12829a9d5a035` and `deace9eb3d0f4193874870da00d5aea0476c9dfc`.
- **Android Alpha workflow — PASS:** run [52101505695](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52101505695), exact source SHA `225caec4a861aab779b9cecce7f3664212728cdc`; unit tests, Android lint, and debug APK assembly all completed successfully.
- **Final consolidated PR #33 exact-head checks — ALL PASS on `2ab488f084bf27230952a88f360d0bc568161141`:**
  - [Alpha 8 operational checks — run 52102271877](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52102271877): focused POS/browser/load regressions PASS.
  - [Alpha simulated-hardware acceptance — run 52102271837](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52102271837): RouterOS API/hotspot simulator, Zarinpal v4 gateway simulator, infrastructure fault/backup-recovery, Chromium label-print simulation, and acceptance-boundary record all PASS.
  - [Alpha 7.x focused self-test/recovery — run 52102271805](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52102271805): PASS.
  - [Android Alpha — run 52102271823](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52102271823): unit tests, lint, and debug APK assembly/upload PASS.
  - [Alpha 7.2 branch guard — run 52102271821](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52102271821): PASS.
- These are CI/simulation results, not physical hAP ax³, real phone captive-portal, live payment, VPS, printer-mechanics, or production acceptance.

## Post-merge CI on the exact main commit

Target commit: `5f6d07f37aea41363d29b06b33c51a6771513da8`.

- **PASS:** Alpha 8 focused regressions / Python 3.12 — run [52105914420](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52105914420).
- **PASS:** Focused self-test and fail-safe recovery / Python 3.12 — run [52105914424](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52105914424).
- **PASS:** Alpha 7.2 branch guard (required check on protected `main`) — run [52105914438](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52105914438).
- **PASS:** Infrastructure fault models / backup recovery, Chromium label printing simulation, Zarinpal v4 HTTP gateway simulator, and RouterOS API / hotspot simulator — jobs in run [52105914461](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52105914461). All five jobs in that run completed successfully.
- Android Alpha unit tests/lint/debug APK assembly passed on the exact PR head in run `52102271823`; a separate post-merge Android run was not identified in this check snapshot.

## Deliberately excluded / preserved

## Final hand-off status

- PR [#33](https://github.com/alwaysseezar-dot/WiFiYar/pull/33) is merged and closed. The exact PR head was `2ab488f084bf27230952a88f360d0bc568161141`; resulting protected `main` SHA is `5f6d07f37aea41363d29b06b33c51a6771513da8`.
- All nine PR-head check runs passed on the exact PR head SHA. Post-merge checks on the exact `main` SHA are tracked below.
- The source integration branch remains preserved and is no longer an outstanding merge candidate. No release tag, GitHub Release, deployment, or live-system acceptance was created.
- Keep physical hAP ax³, phone captive-portal, live payment, VPS, printer-mechanics, remote restore, and production acceptance in the future Beta program.
