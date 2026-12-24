# WiFiYar Alpha 3.0.2 Security Hardening — Design

## Intent
Harden the specific low-scope issues identified in the Alpha 3.0.1 CodeQL review without changing the product's normal user flows or dropping support for legacy RouterOS devices.

## Goals
- Secure the review probe's temporary SQLite database using a private, securely created temporary directory.
- Require production RouterOS links to use TLS and authenticate the router certificate by CA validation or a configured fingerprint. Apply the rule when adapters are built as well as when routers are created or updated, so legacy database rows cannot bypass it.
- Replace staff POST redirects that trust `request.referrer` with fixed internal destinations.
- Keep untrusted request path and exception text out of the OverflowError log record.
- Preserve the RouterOS pre-6.43 MD5 challenge-response fallback. It is a protocol compatibility path, not a replaceable password-storage hash.

## Non-goals
- No broad rewrite of authentication, audit hashing, or payment handling.
- No suppression of CodeQL alerts merely to reduce their count.
- No removal of legacy RouterOS protocol support.
- No changes to `main` or deployment configuration.

## Approaches
1. **Production-only transport enforcement at router storage and adapter construction (chosen).** This protects both new settings and old rows while leaving the local fake-router development/test environment available. Certificate verification or a pinned fingerprint is required.
2. Force TLS for every environment. Rejected because the project's local fake-router and development fixtures deliberately use plain TCP, and that would unnecessarily break test/development workflows.
3. Enforce TLS only in the setup UI. Rejected because API callers and already-persisted router rows could bypass it.

## Other hardening
- Use `TemporaryDirectory` for the one-off review database.
- Use internal `url_for` destinations after the two protected staff actions.
- Log only request ID and exception type for overflow errors; omit attacker-controlled path and exception message.

## Verification
Add regression tests before implementation, confirm they fail against the old implementation, then run focused unit tests, the complete project regression workflow, and CodeQL on `alpha-3.0.2`.
