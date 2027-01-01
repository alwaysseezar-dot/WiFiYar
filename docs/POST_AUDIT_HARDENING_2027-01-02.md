# Post-audit hardening — implementation and residual-risk record

**Working branch:** fix/post-audit-remediation-2027-01-02  
**Base:** main at f2a6954901dd1dd7c722cd190a9859b1f00941f6  
**Source reviewed:** PR #96 / arena/8d55dcfe-wifiyar (unmerged, not modified)  
**State:** Code/test candidate validated at `75b33ba5601018a511a393f11522b817a8365c4b`: exact-head run [#53206578621](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53206578621) passed 96/100 focused tests and all five required CI jobs. PR #99 remains draft/unmerged; external platform and production acceptance remains outstanding.

## Disposition of the agent's changes

| Area | Decision and implementation |
|---|---|
| TOTP replay | Retain the compare-and-swap claim for each accepted time step. Keep the consumed step when TOTP is disabled so a concurrent disable cannot reuse the same code. |
| TOTP secret failures | Missing TOTP secret references are explicitly audited and rejected at the authentication boundary; malformed or undecryptable encrypted references return a controlled SecretError. Authentication fails closed. |
| Fernet configuration | Preserve space-hash content inside SECRET_KEY / MASTER_KEY, trim outer whitespace, validate 32 decoded bytes, and store canonical padded URL-safe base64. A config-only acceptance test is insufficient; the regression performs an encrypt/decrypt round-trip. |
| Login throttling and registration | Retain pair-scoped throttling and remove unused account-wide lockout writes/constants, but keep legacy database columns. Do duplicate lookups before scrypt to avoid needless CPU work and repeat them inside the SQLite writer transaction to preserve race safety. Public duplicate phone/username responses share one message; unrelated integrity errors remain visible rather than being mislabeled. |
| Payment callback | Limit browser-triggered gateway verification calls to three per payment per 60-second fixed window. Worker reconciliation is separate. A throttled expired review payment still gets the DB-only schedule repair needed by the worker. |
| Duplicate gateway transaction | Use a dedicated exception raised only when the exact gateway/transaction_id pair is already owned by another payment. Restore the payment to verify_pending and flag it for review in one compare-and-set transaction. Unrelated SQLite integrity errors are not reclassified. |
| Guest purchase claim | Preserve the established contract: when a phone is recorded, reclaim is by the same phone (no OTP ownership check); when no phone is recorded, reclaim requires the buying browser's claim key. New no-phone rows store a one-way SHA-256 lookup fingerprint plus a Fernet-encrypted recovery copy, not the raw bearer key. Legacy plaintext-key and NULL-key rows remain compatible. Idempotent retries restore the same key and never rotate it. |
| Portal session | Existing signed-in mac and orig values are preserved by key presence, including empty values; crafted query parameters cannot fill or overwrite them. |
| Audit privacy | Redact phone-like keys recursively and avoid using raw phone values as customer actor names, including walk-in and formatted/embedded-number names. Customer references use the existing keyed HMAC function. |
| Branch ledger | Branch journal and trial balance include entries with branch_id IS NULL, consistent with the existing function contracts. A shared entry appears in every branch view; branch reports must not be summed as if they were disjoint. |
| Expired token | Commit the expired state before raising the user-facing expiry result, so the error cannot roll back the status change. |
| Telegram sale | Commit the sale, token hashes and encrypted raw-code recovery stash within the same outer SQLite transaction. If stashing fails, the sale rolls back. If delivery fails after commit, retain the update offset and retry the same idempotent sale. Stash cleanup after an accepted send is best-effort and cannot turn a successful sale into a misleading failure. |
| Release package | Exclude .env.* except .env.example, common key/certificate extensions and sensitive directories case-insensitively. Do not follow symlink source files/directories and reject symlink entries in existing archives. |
| Reverse proxy | Disable ProxyFix host rewriting; the supplied Nginx config explicitly sets X-Forwarded-Host to $host rather than forwarding the client value. |
| Self-test wording | Describe pair-based throttling, not an account-wide lockout. |

## Explicit product and operational limits

### Guest purchase recovery

A no-phone guest purchase is protected by the buying browser's claim cookie. The documented legacy product behavior is deliberately retained for purchases that record a phone number: the buyer can reclaim them from another browser by providing the same number (there is no OTP ownership check). If a no-phone purchase loses both its cookie and the original idempotent form, the application has no self-service recovery route. Do not tell customers that a staff recovery button exists. Keep the payment receipt and contact the café for manual investigation; a dedicated audited recovery workflow is future work.

### Telegram delivery

Telegram is an at-least-once transport. If Telegram accepted a message but the client did not receive the acknowledgement, replay can send the same confirmation and token code again. The sale remains idempotent and the token remains single-use, but the message itself may be duplicated in the private staff chat. Unsent codes remain Fernet-encrypted in kv_state for retry/manual handling and are not automatically deleted; restrict DB backups and master-key access accordingly.

### Platform acceptance

The PowerShell environment loader is updated in parallel with Python parsing, but its runtime behavior requires an actual Windows/PowerShell execution. Static checks do not establish that. Unit/regression tests and local Nginx syntax checks do not establish live payment-gateway, Telegram, deployed Nginx/TLS, MikroTik RouterOS or physical-router acceptance.

## Regression evidence required

The named post-audit test selection is defined in tools/ci_select_tests.py. It includes selector self-tests and focused cases for secret round-trip, TOTP concurrency/disable, callback limiting and duplicate transaction review, guest-cookie retry/claim, portal session preservation, audit redaction, shared ledger entries, expired tokens, Telegram atomic rollback/replay, and release archive symlinks and sensitive directory components. The selection must be preflighted by tools/run_bounded_tests.py --plan and executed with the identical explicit specs; the hard limit is 100 individual test cases per execution. No full discovery is permitted.

Final acceptance is the four required PR checks on the exact candidate head/base pair. Test output, static/security scans, docs-only checks, Windows runtime and real external-system checks must be reported separately.