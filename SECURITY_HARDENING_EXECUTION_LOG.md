# Security hardening execution ledger — Alpha 6.0.1

- Repository: `alwaysseezar-dot/WiFiYar`
- Target branch: `alpha_6_security_hardening`
- Base branch: `alpha_6_routeros_upgrade_governance`
- Base commit: `d007946a511c22b967d58f69e88de598d312ddd9`
- `main`: not modified
- `wifiyar/selftest.py`: unchanged (verified against the base snapshot)
- Application remediation commit: `39e526631eb99b15cf0623cd30e47dd917695f2c`
- CI/workflow updates: `d34ac412e6768824805f78bde520557c4dcf5f95` (Alpha 6 validation and branch trigger), `b08bbfee93dfe193fd98ae70db7f61dfc0eeb16d` (Alpha 5 pins), `92fde1230dfc967d72bfdce361a45687cfd12933` (source-extraction pin)
- Current branch HEAD before this ledger update: `92fde1230dfc967d72bfdce361a45687cfd12933`

## Issue ledger

| Finding | Planned remediation | State before final CI |
|---|---|---|
| #1 browser timing | Fixed backend/browser time in browser regression; verify three consecutive browser runs | Prepared; CI pending |
| #2 scrypt | Add target-host benchmark; keep existing parameters until VPS capacity is measured | Benchmark tool added; target VPS run pending |
| #3 worker polling | No reproducible material defect found | No code change required |
| #4 branch isolation | Existing scope check and regression coverage retained | No code change required |
| #5 API-key writes | Existing transaction and hashed-secret behavior retained | No code change required |
| #6/#14 login lockout/enumeration | Pair-scoped hard limit, bounded uniform delays, no global username lock; staff/customer/TOTP coverage | Prepared; CI pending |
| #7 environment parsing | Existing parser behavior and tests retained | No code change required |
| #8 workflow action pins | Pin Alpha5/source export actions; Dependabot; separate Android pin branch | Prepared; CI pending |
| #9 Nginx TLS | Add TLS 1.2/1.3 to sample config | Prepared; nginx executable validation pending |
| #10 RouterOS bounds | Bound ingress/egress, prefixes, sentence and command work, absolute deadline | Prepared; CI pending; hardware deferred |
| #11 audit retention | Incremental cursor + full verification + exact-snapshot offsite manifest; keep append-only and forever retention | Prepared; CI pending |
| #12 Secure cookie | Reject explicit production opt-out and secure guest cookie | Prepared; CI pending |
| #13 token brake | Health degradation, threshold alert/recovery; default remains warn | Prepared; CI pending |
| #15 registration | Uniform invalid/duplicate response and velocity auditing; OTP remains future | Prepared; CI pending |
| #16 webhook | URL encryption, safe audit and UI, legacy migration, HTTPS/private allowlist, redirects off | Prepared; CI pending; validated-IP connection follow-up |

## External validation not represented by software CI

- No production VPS access was used; scrypt tuning is explicitly blocked on that benchmark.
- No real MikroTik/router hardware test, live gateway transaction, printer, or production accounting endpoint was performed.
- DNS-rebinding mitigation by connecting directly to the validated IP remains follow-up work.

## Commit and workflow evidence

- Verified payload staging by GitHub Actions artifact checks: all seven patch chunks matched the locally generated payload byte-for-byte (41,920 characters).
- The exact-source patch passed `git apply --check` on GitHub Actions and the application commit was pushed to this isolated branch.
- Workflow files were updated separately through the GitHub repository connection because the temporary Actions token intentionally had no permission to push workflow-file changes.
- The overlapping CI run on the Alpha 6 branch was cancelled by the workflow's concurrency policy while successive workflow-file updates were being made. Treat it as neither a pass nor a test failure.
- A fresh full CI run must be evaluated against the final branch HEAD after this ledger update. No earlier run is accepted as evidence for this final HEAD.
- The Android pins branch `android_alpha_0_2_security_pins` passed its Android Alpha workflow on commit `b3807976fb9a0eb27f69b05b81a91eb430c1af8b` (run `51787976120`).

Do not treat a queued or cancelled workflow as passed. Do not treat the scrypt parameters, target-VPS benchmark, or any physical hardware acceptance as completed.
