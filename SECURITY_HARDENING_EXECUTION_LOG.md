# Security hardening execution ledger — Alpha 6.0.1

- Repository: `alwaysseezar-dot/WiFiYar`
- Target branch: `alpha_6_security_hardening`
- Base branch: `alpha_6_routeros_upgrade_governance`
- Base commit: `d007946a511c22b967d58f69e88de598d312ddd9`
- `main`: not modified
- `wifiyar/selftest.py`: must remain unchanged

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

This ledger is updated again after the source patch commit and CI results. Do not treat prepared files, a patch, or a queued workflow as committed or passed.
