# Alpha 6.0.1 security hardening — implementation notes

Branch: `alpha_6_security_hardening`  
Base branch: `alpha_6_routeros_upgrade_governance`  
Scope: security remediation and regression coverage only. No production deployment, router hardware acceptance, payment-provider test, tag, release, or merge is part of this work.

## Compatibility rules retained

- One central SQLite database, one Flask/API application and the existing Worker remain the system of record and integration boundary.
- Login hard limits are scoped to `(source IP, submitted identifier)` pairs. A shared-IP/identifier or global identifier history can add only a bounded delay; there is no cross-IP account lock and no café-wide login hard block. Existing per-device limits remain in place. A single pair can still throttle that same device/IP/identifier combination, by design.
- Customer and staff login use the same existence-independent failure policy. TOTP failures do not create an account-wide `locked_until` lock.
- The public registration response is uniform for duplicate and invalid input. Phone ownership is not proven until a future OTP feature; successful registration therefore remains distinguishable from rejection.
- Token brute-force action remains `warn` by default. It now degrades health, produces a deduplicated alert on threshold crossing, and announces recovery. Global redemption blocking remains an explicit opt-in.
- Private accounting webhooks remain supported through an explicit hostname/IP/CIDR allowlist. Public endpoints require HTTPS. HTTP is allowed only for allowlisted private destinations. Existing `WEBHOOK_ALLOW_PRIVATE=1` is a migration hint, not a bypass.
- Webhook redirects remain disabled. DNS is revalidated at creation and each delivery. Outbox delivery errors persist only a generic error class/message, never the Requests exception text. Connecting to the already-validated IP while preserving SNI/Host is a documented follow-up because the HTTP client currently performs its own resolution.
- Audit records remain append-only and indefinitely retained by default. The `app_meta` checkpoint is an optimization cursor only. Periodic full-chain verification and offsite backup sidecars carry the evidence; no pruning or delete trigger relaxation is introduced.
- Current scrypt parameters (`N=2^14,r=8,p=1`, `maxmem=64 MiB`) are unchanged until the supplied benchmark is run on the actual VPS under representative concurrency. Existing hashes remain self-describing and upgrade on successful login when the selected parameters change later.
- RouterOS hardware testing remains deferred to the future hardware Alpha. Software tests use the protocol/socket harness only.

## Implemented remediation groups

### Browser CI preflight

The browser suite freezes backend time and Playwright's browser `Date` to the same fixed future instant. This removes wall-clock drift from the slot-selection regression while leaving browser timers available to exercise polling and asynchronous UI behavior. It does not add a production clock override.

### A1 — configuration, CI and audit redaction

- Production startup rejects explicit `COOKIE_SECURE=0`; the guest claim cookie now uses the central secure-cookie setting.
- The Nginx sample explicitly allows TLS 1.2 and TLS 1.3.
- Alpha 5 integration actions and the Android app workflow are pinned to full commit SHAs; Dependabot checks GitHub Actions weekly. The obsolete `extract-source.yml` ZIP-overwrites-source workflow was removed from both branches because Git-tracked source is the single source of truth.
- Webhook creation audit entries store endpoint ID/name, hostname and events only. URL/path/query credentials are not stored in audit details or owner-facing listings.

### A2 — protocol and password hashing

- RouterOS word lengths validate uint32 bounds. Receive and send paths enforce word, sentence, command byte/word/sentence limits. Only `0xF0` is accepted as the five-byte length marker; `0xF1–0xFF` are rejected. An absolute deadline spans each command and trap drain.
- `tools/benchmark_scrypt.py` measures current/candidate/stronger profiles at 1/4/8 workers and reports the OpenSSL build and estimated working-set demand. No parameter increase is made until a target-VPS run demonstrates acceptable CPU and RAM headroom.

### B — authentication

- Staff, customer-password and reservation-code authentication use HMAC-obscured pair counters and bounded, uniform shared-IP/identifier delay. Counter rows are periodically aged out and capped; audit events avoid raw usernames/phone numbers and are sampled under sustained attack.
- All outward credential failures use generic invalid-credential behavior; the account-wide lockout decision is removed from password and TOTP checks.
- Registration returns the same status/error/message for duplicate and invalid customer details, retains existing NAT-safe rate limits and records a low-volume velocity audit without logging the phone number.

### C — operational policy and webhooks

- Token guessing moves the health state to degraded at threshold and sends a deduplicated first-crossing alert; a recovery event is emitted when the window clears.
- Incremental audit verification is a performance cursor. Full verification and checkpoint update run under one SQLite write transaction. Backup sidecars are generated from the exact backup snapshot and include the DB digest, audit row count, first/last IDs and boundary/head hashes. Sidecars are copied offsite alongside their backup; default audit retention stays forever.
- Webhook URLs are encrypted at rest. Legacy plaintext URLs are encrypted and committed before delivery. Owner views mask path/query. Destination validation distinguishes public HTTPS from explicitly allowlisted private accounting targets; redirects remain disabled.

## Residual risks / external gates

- A caller can still throttle the same `(IP, identifier)` pair; shared-NAT thresholds must be monitored and tuned without reintroducing account-wide or site-wide hard locks.
- Registration cannot fully prevent phone-existence discovery until phone ownership is verified with OTP.
- DNS rebinding remains a residual risk between per-delivery validation and the HTTP client's subsequent hostname resolution. Validated-IP connection with correct TLS SNI/Host handling is follow-up work.
- URLs previously written in historical audit records cannot be removed without violating the append-only guarantee. Operators should rotate any credentials that may have appeared there.
- The scrypt candidate is not approved for deployment until benchmarked on the target VPS. No real VPS, MikroTik hAP ax³, live Zarinpal, printer or production LAN accounting service is exercised by CI.
- A backup sidecar is an external dated hash anchor only when its offsite destination is independently controlled and preserved. A local sidecar stored next to the DB is not an independent trust anchor.
