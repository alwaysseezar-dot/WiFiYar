# Owner audit remediation — execution log

**Repository:** `alwaysseezar-dot/WiFiYar`  
**Candidate branch:** `fix/owner-audit-remediation-2027-01-01`  
**Protected main baseline:** `bce32205d43ae016a8aa12fd7fcd83e6dba6e644`  
**Source and test review checkpoint before documentation:** `db376ba826edf4147ae9a0821ebf25a9752c6c7e`  
**Date:** 2027-01-01

## Boundaries

- This work is isolated on a feature branch; protected `main` is not modified directly.
- No merge, release, production database migration, VPS operation, live router command, payment action or printer acceptance is included.
- No finding is marked fully resolved until the relevant exact-head CI evidence exists.
- The separate older Cafe Pi and Alpha 9 remediation records remain historical and are not rewritten as evidence for this audit.

## Source-review findings and candidate changes

| # | Finding | Candidate treatment | Review notes |
|---|---|---|---|
| 1 | Telegram staff commands and callbacks bypassed password-change / required-TOTP gates | Added a single staff gate for private messages, private callbacks and group reservation approvals; migration 0044 stores short-lived replay-protected Telegram TOTP sessions. | Additional review found that staff who enabled TOTP voluntarily must also be challenged even when their role is not in `REQUIRE_2FA_ROLES`. The candidate helper now matches web-login behavior and a regression covers this case. |
| 2 | Cashiers could correct their old sale outside a current shift | Cashier correction now requires an open drawer shift, the same cashier and a sale paid after that shift opened. | Owner/manager/developer permissions remain unchanged. Wallet refunds do not remove the correction gate. |
| 3 | Passwordless external customer accounts could not be claimed | **Deferred, not patched.** | Current public registration rejects an existing phone, while password login rejects records with no password hash. Enabling a name/phone-only takeover would let an unauthenticated caller claim an existing reservation/customer identity. A verified phone-possession (or other owner-approved proof) flow is required first. |
| 4 | Windows autostart bound the Flask development server to the LAN by default | Default changed to loopback; LAN binding requires an explicit `-Lan` switch. | `-Lan` is only for a trusted isolated test LAN. The Flask development server must not be exposed to the public Internet. |
| 5 | Obsolete Alpha5 workflow could replace an archived tree and push directly to the selected ref | Deleted `.github/workflows/alpha5-alpha4-integration.yml` from the candidate. | Its workflow could attempt to push to `main` when manually dispatched on `main`; the static evidence does not establish a successful branch-protection bypass. |
| 6 | Reservation device connect held `BEGIN IMMEDIATE` during RouterOS network I/O | Added migration 0043 lease table; short transactional validation/lease acquisition, RouterOS calls outside the DB write transaction, post-action eligibility recheck and compensation. | Worker `poll_router` and queued `full_sync` call `reconcile_reservation` without an outer write transaction. SQL writes in the revised path use their own short transactions. Adapter `kick` accepts a MAC for compensation. |
| 7 | Public reservation throttling scanned large reservation/account datasets | Replaced Python-side dataset scans with normalized-phone SQL count predicates and indexes in migration 0042. | `wifiyar_norm_phone` is registered deterministically on the application DB connection before migration application. |
| 8 | Router connection changes did not invalidate cached adapters | Adapter pool compares host, port, username, secret reference, TLS flags/fingerprint and hotspot server; changed settings close and replace the old adapter. | Router adapter exposes safe close and MAC/user session kick methods. |
| 9 | API-key tab events were misattributed to a global owner / could record drawer collections | Audit context records the API key as actor; no human `staff_id` is fabricated. API-key cash/POS/transfer collection is refused; wallet method remains available. | Audit actor resolution was traced through the active Flask request context. |
| 10 | Invalid discount plan id could escape as an FK error | Discount service validates a positive existing plan id; API defensively translates integrity failures. | Existing plan/branch access checks remain in place. |
| 11 | Corrupt persisted health JSON / unknown ledger account code broke reports | Malformed health detail becomes a degraded component; unknown ledger code receives a bounded fallback label. | This is fail-safe rendering, not automatic repair of corrupt data. |
| 12 | Receivables aggregation was repeated and total silently capped with the page limit | Added a single aggregate query returning bounded debtor rows and the exact aggregate total. | Legacy list-only `receivables()` interface is preserved for existing callers. |
| 13 | Backup manifest was written non-atomically and without explicit restrictive permissions | Write a mode-0600 temporary sidecar, flush/fsync, atomically replace, fsync parent directory; backup directory is mode 0700 on POSIX. | If manifest publication fails, the valid DB backup may remain as an unindexed/orphaned file; the regression checks that no partial manifest or temp sidecar is published. |
| 14 | Customer phone lookup canonicalized every stored account in Python | Registered deterministic `wifiyar_norm_phone` SQLite function, added expression index in migration 0042, and use indexed SQL lookup with collision fail-closed behavior. | Existing canonical-phone collision detection is retained. |

## Other review disposition

- Browser-localStorage booking-history visibility was downgraded to **Low / conditional**: the exposure requires a shared browser profile and access to that profile. No code change is included.
- Existing passwordless external-account claim remains open until an approved phone-possession challenge exists; no attempt is made to weaken identity verification.
- Removing the Alpha5 workflow does not prove its direct-push attempt ever bypassed branch protection.

## Selector and validation policy

The branch updates `tools/ci_select_tests.py` and `tests/test_ci_test_selection.py` to map the owner-audit service/API areas and test global database fallback. Explicit isolated additive migration mappings are:
- `0042_owner_audit_indexes.sql` → `tests.test_customer_username_auth`, `tests.test_site_public_api`
- `0043_reservation_connect_leases.sql` → `tests.test_reservation_internet`
- `0044_telegram_totp_sessions.sql` → `tests.test_telegram_staff_bot`

Because `wifiyar/db.py` is a global runtime connection module, the full-suite fallback remains active for this candidate. The current documented inventory is **85 discoverable test modules**; the PR gate will install Chromium and run full unittest discovery, not a focused-only selection. The complete changed-path selector output and executed test count must be recorded from the exact PR run.

## Validation record

| Gate | State at source/test review checkpoint |
|---|---|
| Independent source review of higher-risk Telegram / reservation / adapter / API-key paths | Completed; one additional enabled-TOTP gap found and corrected |
| Changed-path selector mappings and selector regressions | Updated; pending execution by PR CI |
| Unit / integration tests | Not run |
| Static/style/compile/JavaScript checks | Not run |
| Bandit | Not run |
| Locked dependency audit | Not run |
| Draft PR | Not yet opened at this checkpoint |
| Merge / deployment / live acceptance | Not performed |

**Current disposition:** candidate work in progress; **not merge-ready**. See `STATUS.md`, `CHANGELOG.md` and `docs/OPEN_ISSUES_REGISTER.md` for current status.