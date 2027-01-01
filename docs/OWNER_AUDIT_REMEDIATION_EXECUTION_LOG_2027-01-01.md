## Final PR #91 acceptance and merge — 2027-01-01

- **PR:** [#91 — security: remediate owner audit findings](https://github.com/alwaysseezar-dot/WiFiYar/pull/91).
- **Final PR head/base:** head `88aa2be8cd440352cc32f8bf48646783712e19ad`; base `bce32205d43ae016a8aa12fd7fcd83e6dba6e644`.
- **Final required checks:** [Actions run #53148312170](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53148312170) completed successfully. Static/style/compile/website JavaScript, Bandit, locked dependency audit and bounded regression checks all passed.
- **Exact regression scope:** 24 explicit test specifications, expanded and preflighted at **71 individual cases / 100 maximum**. The runner then executed **71 tests in 12.594 seconds, 0 failures**. Chromium was not required; unrestricted full-suite discovery was disabled.
- **Merge:** GitHub reports PR #91 merged into protected `main` at `3ae46febc9296653eea3f0c1276966bc4165cb2c`.
- **Still deferred:** passwordless external customer account claiming requires proof of phone possession and an approved recovery/abuse-control design. Shared-browser localStorage booking-history visibility remains Low/conditional.
- **Operational boundary:** no production migration, VPS deployment, live router/payment/printer action, customer-data operation or release was performed by this source merge.

The earlier failed/cancelled runs and pre-merge candidate dispositions below are preserved as diagnostic history only. They are superseded by this final exact-head result and must not be reported as the current PR #91 state.

---

## Historical owner-audit bounded repair checkpoint — before final validation (2027-01-01)

- PR #91 base remains `bce32205d43ae016a8aa12fd7fcd83e6dba6e644`. The previous run [#53143005318](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53143005318) ran 1,256 tests under the old global-database full-suite fallback and found two test mistakes.
- Corrected the reservation connection test to expect HTTP 200 because API-mode success renders the connected page. Corrected the phone-throttle fixture to cancel each successfully asserted request before the next submission, preserving the separate three-pending-request ceiling while the hourly normalized-phone count still includes saved requests.
- Added `tools/run_bounded_tests.py`, a shared preflight-and-run helper with an immutable 100-case ceiling. Added cap regressions and applied the guard to legacy `tools/run_tests.py`.
- Automatic main PR CI blocks broad selections before execution, preflights exact case count, and uses explicit named owner-audit regression cases. Manual regression is also bounded. Legacy Python workflow commands use the guard. Android CI's unbounded Gradle unit-test invocation is disabled until it can be preflighted.
- **No test command in this repair session has executed more than 100 cases.** The next validation is the bounded exact-head PR gate; it may execute only after the no-execution preflight reports 100 or fewer.
- No merge, production migration, VPS deployment, live router/payment/printer action or release is included in this checkpoint.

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


## Initial PR gate failure and repair checkpoint — 2027-01-01

**PR:** [#91](https://github.com/alwaysseezar-dot/WiFiYar/pull/91)  
**Initial candidate head:** `ed5cb47d056adb48fdc4d654c806f908cc4758e6`  
**Base:** `bce32205d43ae016a8aa12fd7fcd83e6dba6e644`  
**Actions:** [run #53138548830](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53138548830)  
**Regression environment:** Ubuntu 24.04, Python 3.12.16, Chromium installed.

### Exact result

- Locked dependency audit: **passed**.
- Bandit static security scan: **passed**.
- Python/style/website-JavaScript job: **failed** at `python tools/reflow.py --check`. The malformed reservation test raised `TokenError: EOF in multi-line string`; the checker also identified deterministic reflow changes in the ledger and Telegram files. Compile and website-JavaScript steps were skipped after the first command failed.
- Python/Chromium regression job: **failed**. The selector explicitly chose the full suite because `wifiyar/db.py` is a global runtime connection module; full discovery ran **1,239 tests**, with **4 failures, 13 errors, 2 skipped**, in 1,262.942 seconds. Full suite and Chromium were enabled; 27 browser screenshots were uploaded as artifact [18401757706](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53138548830/artifacts/18401757706).

### Root causes and repairs committed

| Failure cause | Repair | Commit |
|---|---|---|
| Backup verification opened a second SQLite connection without the deterministic UDF required by migration 0042 expression indexes. | Added shared `db.register_functions(conn)`; application connections and read-only backup verification now register the same schema function. | `19db2c9c0be4d90df62ac081a908465c41dfa332`, `97ae44b51e1a6e17bc47d6aaeab3a1468095fd1c` |
| Backup verification did not have a direct regression for databases using the phone-normalization expression index. | Added a backup/verify regression that inspects the index definition, creates a backup, and verifies the result. | `b5c914110675c2122296bc14d5190e8060f8317f` |
| `tests/test_reservation_internet.py` was truncated, leaving a fragment of its module docstring and making the module unimportable. | Restored the complete original test module from the protected base and reinserted the RouterOS-outside-write-transaction test with its required `mock` import. | `dbf16a33bb1304add82ba9e7926ec54c57515df4` |
| Cashier test closed a POS-only shift with a fictitious non-zero cash count. | Corrected the fixture to count zero cash; the test still verifies a closed-shift correction is rejected and the sale remains paid. | `799fd9a7fb5fe2e546bef5414737ec7115fb60b9` |
| Phone-throttle test hit the separate per-account active-reservation cap before reaching the phone-rate-limit assertion. | Disabled only the distinct active-booking cap in that test fixture so the indexed normalized-phone limit is exercised independently. | `aa44cb824a7fbc7f0aa1d6f454736029b73b9154` |
| Router adapter pool test passed only `{"id": 1}`, while the pool now fingerprints persisted connection fields. | Supplied a complete synthetic router row with host, port, username, secret reference, TLS settings and hotspot server; assertion still checks a single adapter under concurrent access. | `4e3e680117a7f537774b88a87662d73f9e3afb14` |
| Project reflow reported changes in ledger and Telegram code. | Applied the deterministic line wrapping in both files; no product logic changed. | `381d4e44848bb4b6758a20ccfc475b798db4aac0`, `37617b73a50e848b5097955ca26c4eaa2929d291` |

## Second candidate gate attempt and final formatting follow-up — 2027-01-01

**Run:** [#53142665108](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53142665108)  
**Tested PR head:** `2f71a68098ba607f017be4ea8bd9e0dad16366ff`  
**Base:** `bce32205d43ae016a8aa12fd7fcd83e6dba6e644`

- Dependency audit: **passed**.
- Bandit static security scan: **passed**.
- Formatting/static job: **failed only because** `python tools/reflow.py --check` still reported `wifiyar/telegram.py` would change from 805 to 813 lines. The four long staff-denial `audit.log(...)` calls were still on single lines.
- The regression job was **cancelled** when the branch advanced; it produced no final test result and is not acceptance evidence.
- Applied the formatter-equivalent multiline layout to the four audit-log calls in `wifiyar/telegram.py` as commit `b01e61436fb0c3aed4bbbc82afee27e119c82cca`. No behavior, audit detail or authorization condition was changed.
- The latest final gate is expected to run on the new head after status/changelog/issue-register/execution-log synchronization. Its four required results remain pending until GitHub reports completion.

### Historical pre-merge disposition (superseded by the final acceptance above)

- Latest code repair checkpoint before documentation synchronization: `b01e61436fb0c3aed4bbbc82afee27e119c82cca`.
- Status and changelog now record the initial failed run and the repairs. This execution log and the open-issues register are being synchronized in the same PR branch.
- **No repaired test result is claimed yet.** The final four-check PR gate must run against the final documentation-synced head and current base. Earlier and cancelled runs are diagnostic only.
- No finding is marked resolved, and no merge, release, production migration, VPS operation, live router/payment/printer action or deployment was performed.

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