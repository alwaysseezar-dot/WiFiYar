# WiFiYar consolidated integration execution log

**Date:** 2026-12-27  
**Repository:** `alwaysseezar-dot/WiFiYar`  
**Integration branch:** `alpha_8_consolidated_integration_2026-12-27`  
**Base:** protected `main` at `3ef137e95edc1b67caf0ce42cc65affacd469ead`  
**Main status:** unchanged; no merge to `main`, release, tag, or deployment performed.

## Included changes

| Source | Integrated result | Notes |
|---|---|---|
| PR #19 — Alpha 8 operational reliability | Merge commit `11b7d5bd435b1d7927f923c1b6ae5f36de1bea96` | Server/POS/cashier operational and simulated-hardware changes. Original source branch retained. |
| PR #17 — RouterOS CHR integration | Merge commit `b34ae5f07dcb2c5a22772c8a43b431c0645a17fc` | Opt-in disposable MikroTik CHR on QEMU TCG; original source branch retained. |
| PR #32 — reservation-code session scope | Merge commit `84ac6e6ec2b12c5695318e6d5b4629109d834db8` | Session is limited to a single reservation. Original source branch retained. |
| PR #16 — repository working agreement | Selectively copied into `AGENTS.md`, `AI_WORKFLOW_PROTOCOL.md`, and `.github/PULL_REQUEST_TEMPLATE.md` | Current-main documentation policy preserved; old README not copied over the newer one. Source branch retained. |
| PR #14 — Android Alpha 0.3 | Selectively copied to `android/` plus `.github/workflows/android-alpha.yml` | No old backend/auth/installer snapshot imported. Android code and build workflow stay isolated in their own subtree. Source branch retained. |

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
- **Android Alpha workflow — IN PROGRESS at log creation:** run [52101505695](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52101505695), source SHA `225caec4a861aab779b9cecce7f3664212728cdc`; this run covers Android unit tests, lint, and debug APK assembly. Record its final conclusion after inspection.
- **Alpha 8 original branch checks:** historical green results are listed in `STATUS_ALPHA_8_FA.md`; they ran on the original PR #19 head, not on the final consolidated branch. The final draft PR must supply current-head regression evidence.

## Deliberately excluded / preserved

- Historical Alpha 6/7 branches and PRs #11, #13, and #15 were retained as source history; their PRs were closed because they do not add a needed current-line change.
- Dependabot PRs #21–#23 were closed as duplicate action pins already represented by the consolidated changes; artifact-action comments were corrected to v7.0.2.
- Android PRs #10/#12/#14 were closed as superseded by the selective Android 0.3 import. All three source branches remain preserved.
- The old Android PR #10 server-side `ADMIN_ACCESS_MODE=public`, forced-TOTP, authentication and installer changes were not imported. Those files are based on a pre-current account/auth baseline and need a separate port/review if that feature is required. Current server access policy has not been relaxed.
- No source branch was deleted, reset, or force-pushed.

## Remaining gates

1. Inspect the final Android workflow result and any relevant failure logs.
2. Open one draft umbrella PR from this integration branch to `main`; review all workflows on its exact head SHA.
3. Do not merge that PR to `main` without explicit owner approval.
4. Keep physical hAP ax³, phone captive-portal, live payment, VPS, and production acceptance in the future Beta program.
