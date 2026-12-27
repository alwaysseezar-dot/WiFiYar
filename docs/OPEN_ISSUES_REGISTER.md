# WiFiYar Open Issues Register

**Purpose:** Durable working register for unresolved defects, test gaps, owner decisions, and review limitations. Update this file when an item is fixed, rejected, deferred, or superseded. Do not mark an item resolved merely because a branch or PR exists; verify the relevant change and its focused regression evidence first.

**Last reviewed:** 2026-12-28  
**Review source:** `REVIEW_2026-12-27_alpha-7.2.0_Claude(1).md` (owner-provided attachment)  
**Review baseline:** `main` at `f40dc4191c7dcb0350deb3a8f1112583f0cc23fc`  
**Baseline verification:** GitHub's latest-commit listing still reports this exact SHA as the latest `main` commit. The review therefore describes the current `main` baseline at the time this register was created.

## Status at a glance

| ID | Report severity | Register status | Summary |
|---|---|---|---|
| R-01 | High | Open — reproduced in review | Login throttling can be bypassed with equivalent identifier spellings. |
| R-02 | High | Open — reproduced in review; owner decision needed | Signed-in reservation form phone is discarded/not stored. |
| R-03 | High | Open — reproduced in review; owner decision needed | One mid-seat walk-in can block all 13 numbered chairs. |
| R-04 | Medium | Open — test/CI repair needed | Three stale test expectations and inadequate browser-suite CI coverage. |
| R-05 | Medium | Open — reproduced in review; normalization policy needed | Persian/Arabic username equivalents and digit forms are treated as different names. |
| R-06 | Medium | Open — reproduced in review | Empty contact settings erase static address and hours on the website. |
| R-07 | Medium | Open — reproduced in review | Invalid public quote requests can raise an unhandled 500. |
| R-08 | Medium | Open — reproduced in review; migration policy needed | Equivalent Iranian phone formats can create duplicate accounts. |
| R-09 | Medium | Owner decision needed | Sample online and cashier prices for the middle table differ. |
| R-10 | Low | Open — operational policy confirmation needed | Café, food-order, and hard-coded website opening hours differ. |
| R-11 | Low | Open — code-path finding from review | Global manager's floor order may be saved without the session's branch. |
| R-12 | Low | Open — identity/security triage needed | Guest-supplied phone can be attached to an existing account without ownership verification. |
| R-13 | Low | Open — documentation consistency | `STATUS.md` contains stale/conflicting statements about the current `main` SHA and historical CI evidence. |

**No R-01–R-13 fix is recorded as completed in this register.** The active Alpha 9 PRs are separate workstreams and must not be assumed to resolve these findings. At creation time, PRs [#36](https://github.com/alwaysseezar-dot/WiFiYar/pull/36), [#37](https://github.com/alwaysseezar-dot/WiFiYar/pull/37), and [#38](https://github.com/alwaysseezar-dot/WiFiYar/pull/38) were open and unmerged. The reservation phone path and the two stale browser-test expectations were also checked on the heads of PRs #36 and #37 and were still present there. Other findings have not all been independently re-audited on every open PR head.

---

## Findings

### R-01 — High: Customer login throttling can be bypassed

**Evidence in review:** Dynamic reproduction. Thirty failed attempts using one phone number triggered the lock. Sixty attempts using different spacing variants of that same number did not; the correct password was then accepted with HTTP 200. Forty full-width variants of a username also avoided the lock. Each attempt used a fresh device cookie; the report notes that a delay of up to 0.2 seconds still applied.

**Cause described:** The throttle key uses the raw identifier after only `strip()` and `lower()`, while account lookup applies stronger normalization (NFKC for usernames and phone normalization for phone aliases). Equivalent login identifiers can therefore produce separate counters.

**Likely repair:** Generate throttle keys from the same canonical identifier used by account lookup. Preserve the intended pair-scoped hard limit and do not introduce a global hard lock that could let one person block customers sharing a NAT.

**Relevant code:** `wifiyar/security.py`, `wifiyar/web/api_common.py`, `wifiyar/web/portal.py`, `wifiyar/services/accounts.py`.

### R-02 — High: Signed-in reservation phone is discarded

**Evidence in review:** Dynamic reproduction. A customer account without a phone submitted a reservation with `09125550000`. The stored reservation phone was `None`; follow-up with the submitted number returned 404; after confirmation, reservation-code Wi-Fi login using that number failed.

**Cause described:** The authenticated customer reservation route passes the phone from `g.customer["phone"]` into reservation/payment creation instead of preserving the phone submitted in the reservation form. The account phone is optional, and the reservation does not separately persist the form phone.

**Owner decision required before implementation:**
- **Option A:** Store a contact phone on each reservation. This preserves optional account phone but requires a database migration and an explicit policy for existing reservations.
- **Option B:** Require the customer to add/confirm an account phone before making a signed-in reservation. This is simpler but changes the practical meaning of optional phone registration.

Do not silently choose one. Record the owner's decision here before implementing the data/API change.

**Relevant code:** `wifiyar/web/api_reservations.py`, reservation schema/migrations, reservation follow-up and reservation-code login paths.

### R-03 — High: A single mid-seat walk-in can block the whole middle table

**Evidence in review:** Dynamic reproduction. One walk-in was entered using the generic “present guests” page for “middle-table seats (per person)”. A later attempt to reserve chair 5 was rejected as occupied.

**Cause described:** The generic `/admin/seats` flow has no numbered-chair selector. A `mid-seat` walk-in without chair numbers is interpreted by the reservation logic as all 13 chairs. The same generic resource list also exposes the online `s7` reservation resource as a walk-in choice, creating multiple choices for the same table.

**Owner decision required before implementation:**
- **Option A:** Add explicit numbered-chair selection to the generic “present guests” flow.
- **Option B:** Remove the `mid-seat` resource from that generic page and require staff to use the floor map, which already has chair selection.

The chosen path must prevent a one-person walk-in from blocking unrelated chairs and must retain the intended full-table walk-in behavior.

**Relevant code:** `wifiyar/web/seats.py`, `wifiyar/services/seats.py`, `wifiyar/services/reservations.py`, `wifiyar/web/floor.py`, `admin/seats.html`.

### R-04 — Medium: Three stale tests and incomplete browser CI coverage

**Failures reported:**

| Test | Reported mismatch |
|---|---|
| `tests/test_portal_browser.py` | Still fills `input[name=phone]`, while the current login form uses `username`. |
| `tests/test_site_browser.py` | Rejects the substring “نمایشی”; the current “نام نمایشی” label triggers this broad assertion. |
| `tests/test_v5_9_28.py` | Expects `invalid_input`, while the registration path returns `invalid_customer` for the tested invalid-customer case. |

The report says the two browser tests passed in a separate copy after the stale expectations were adjusted, identifying those two failures as test issues rather than proof of a product defect. The test contract for the registration response still needs to be checked against the intended API contract before changing the assertion.

**CI gap reported:** The main branch guard runs only `test_version`; `test_site_browser.py` is compiled, not executed, in `alpha7-selftest.yml`; only selected portal browser tests run in Alpha 8; the full matrix is configured on older branches.

**Required repair:** Correct selectors/assertions without weakening meaningful coverage, then make the relevant browser suites run in a focused CI workflow on the active integration branch. Report actual tests and exact SHA; a compile step is not a browser test.

**Relevant files:** `tests/test_portal_browser.py`, `tests/test_site_browser.py`, `tests/test_v5_9_28.py`, `.github/workflows/`.

### R-05 — Medium: Equivalent Persian/Arabic usernames are treated as different

**Evidence in review:** Dynamic reproduction:
- Both `کیان` (Persian letters) and `كيان` (Arabic kaf/yeh) registered successfully as separate usernames.
- `ali۱` and `ali1` were accepted as separate usernames.
- `علی‌رضا` with a zero-width non-joiner/half-space was rejected.

**Cause described:** Username normalization uses NFKC/casefold but does not unify Arabic/Persian kaf and yeh or Persian/ASCII digit forms, and does not support the tested half-space form.

**Required policy and safeguards:** Decide which character mappings are canonical and whether ZWNJ/half-space is allowed. Before any migration or uniqueness change, audit existing usernames for canonical collisions and define a safe resolution process; do not silently merge or rename accounts.

**Relevant code:** `wifiyar/services/accounts.py`, username validation and migration tests.

### R-06 — Medium: Contact details disappear from the website

**Evidence in review:** Browser reproduction at 390 px width. With default/empty settings, `#contact` becomes empty after page load; the address and opening hours present in the static `index.html` are removed.

**Cause described:** `renderContact()` builds replacement HTML only from configured settings and assigns it to `#contact`, replacing the static fallback even when no configured values exist.

**Likely repair:** Preserve the static fallback when settings are blank; replace only fields for which a configured value exists. Add a regression test for empty settings and configured settings.

**Relevant code:** `site/pi-cafe-reservation/app.js`, `site/pi-cafe-reservation/index.html`.

### R-07 — Medium: Invalid `/public/quote` requests can return HTTP 500

**Evidence in review:** Dynamic reproduction of two cases:
1. A single-chair quote while single-chair sales are disabled.
2. A requested start time earlier than the configured 60-minute notice window.

Both returned HTTP 500 in the report.

**Cause described:** The chair-mode and notice-window checks in `services/reservations.py` are outside the relevant `try` block, allowing a domain `ResError` to escape through the public quote API wrapper.

**Required repair:** Handle these domain validation failures at the service/API boundary and add regression tests for both cases. Preserve the repository's established quote response contract: invalid quotes may intentionally use HTTP 200 with a stable `data.valid=false` and a user-facing reason. Do not switch to HTTP 422 or invent a new response shape without confirming the contract.

**Relevant code:** `wifiyar/services/reservations.py`, `wifiyar/web/api_reservations.py`.

### R-08 — Medium: Equivalent Iranian phone formats can create duplicate accounts

**Evidence in review:** Dynamic reproduction. After registering `09121234567`, registration using `+989121234567` was also accepted.

**Cause described:** `util.norm_phone` removes selected punctuation/spacing and normalizes digits, but does not canonicalize Iran's domestic and international prefix forms into one identity.

**Required policy and safeguards:** Define the canonical Iranian phone representation and behavior for non-Iranian numbers. Audit existing accounts for duplicates before enforcing new uniqueness or running a migration. Avoid attaching an unverified submitted number to another person's account.

**Relevant code:** `wifiyar/util.py`, customer account registration, phone uniqueness checks and migrations.

### R-09 — Medium: Sample middle-table prices differ between website and cashier

**Evidence in review:** Using the sample `seed_pi_cafe` data, a one-hour online reservation for all 13 chairs totals 1,500,000, while the cashier's “middle table (complete)” sample tariff is 250,000 per hour.

**Important limitation:** The source code labels these as sample prices. The review did not establish the owner's approved real-world tariff.

**Owner decision required:** Confirm the intended full-table price and whether online booking and cashier pricing must use the same tariff. Do not change sample/production price configuration until the owner supplies the approved amount and charging unit.

**Relevant code:** `wifiyar/cli.py` seed data, online resource pricing, walk-in/cashier pricing.

### R-10 — Low: Café, food-order, and website opening hours differ

**Evidence from code/configuration review:** Café hours are configured as 10:00–22:30, while online food orders are configured for 08:00–23:00. The report notes that the food-order availability check uses its own window, so orders/payment may be accepted outside café opening hours. Website hours in `index.html` and `about.html` are hard-coded even though operating hours can be changed through settings.

**Owner decision required:** Confirm whether food ordering may operate outside seating/café hours. Then use one authoritative source or clearly separate the service windows, and ensure the website reflects the configured values.

**Relevant code:** `wifiyar/settings.py`, `wifiyar/services/food.py`, `site/pi-cafe-reservation/index.html`, `site/pi-cafe-reservation/about.html`.

### R-11 — Low: Floor order may use the manager's branch instead of the session branch

**Evidence:** Code-path finding in the report; not described as a dynamic reproduction.

**Cause described:** `floor_order` checks the floor session, but food line lookup/insertion uses `g.staff["branch_id"]`. For a global manager whose staff branch is `NULL`, an order for a branch-specific session may be recorded without the session's branch and may not appear in that branch's kitchen queue.

**Likely repair:** Derive the order branch from the validated floor session, while retaining session/branch authorization checks and validating that the menu item belongs to the same branch. Add tests for a global manager ordering on a branch-specific session and for a same-branch staff user.

**Relevant code:** `wifiyar/web/floor.py`, `wifiyar/services/food.py`, floor session and kitchen queue tests.

### R-12 — Low: Guest reservation phone can be attached to an existing account without ownership verification

**Evidence:** Code-path finding in the report; not described as a dynamic reproduction.

**Cause described:** Guest reservation processing calls `upsert_external` with the supplied phone. If the phone matches an existing account, that account ID is returned without OTP or other proof of phone ownership. The report says this can attach a guest reservation to another user's account and can prevent the guest from later registering with the same phone.

**Security note:** Treat this as an identity-boundary/privacy risk requiring investigation, not as proof that the guest obtains full password-based account access. Verify exactly what the reservation-scoped “my reservations” flow exposes and what a booking code plus phone can authorize.

**Likely repair direction:** Keep unverified guest identity separate from registered customer identity until the phone is verified, or add an explicit ownership-verification flow. Preserve guest booking as a supported path.

**Relevant code:** `wifiyar/services/accounts.py` (`upsert_external`), `wifiyar/web/portal.py` reservation login, guest reservation API.

### R-13 — Low: `STATUS.md` has stale/conflicting current-state statements

**Evidence:** The review found two different historical commit SHAs described as current `main` and identified the reviewed `main` SHA as `f40dc4191c7dcb0350deb3a8f1112583f0cc23fc`. On 2026-12-28, the live `STATUS.md` still contains older statements describing `b0f36d8...` and `f5d3bc9...` as the current/main SHA, without an unambiguous current-head statement for `f40dc...`.

The document also contains historical CI evidence that must remain attached to its exact historical commit; older green jobs must not be presented as validation of a newer SHA.

**Version identifier:** The application identifier `alpha-7.2.0` is intentionally retained according to the project status notes. Do not change it as part of this documentation repair without owner approval.

**Likely repair:** Add one clearly dated “current repository state” block with the verified `main` SHA and clearly label previous hashes and CI results as historical snapshots. Preserve the history rather than deleting it.

**Relevant file:** `STATUS.md`.

---

## Review evidence and limits

The supplied review reported the following environment and results:

- Linux, Python 3.12.3, one CPU, Flask 3.1.3, Playwright 1.63.0, Chromium. The reviewer noted CI uses Playwright 1.66.1.
- Non-browser tests: 95 files, 94 passed and 1 failed.
- Browser tests: 2 files, both failed in the review environment (see R-04).
- `pip-audit` against `requirements-lock.txt`: no known dependency vulnerabilities reported.
- `bandit -ll`: no high-severity findings reported.

These results belong to the review's checked-out baseline and environment. They are not a current CI run for a later commit and do not establish that the full suite is green now.

**Areas not deeply audited by the supplied review:** payment and reconciliation (only a brief look), accounting ledger, wallet, Worker, RouterOS synchronization, backups, Telegram, installation scripts, Windows behavior, and Android internals (only README, manifest, and panel routes were reviewed).

**External tests blocked/not performed in that review:** physical router, live payment gateway, VPS, printer, and APK build. Do not describe those systems as tested or accepted based on this report.

This register is a tracking record of the supplied review, not a complete security audit or proof that no additional defects exist.

## Suggested remediation order

1. Address R-01, R-02, and R-03 (high-severity authentication, reservation-contact, and seat-availability behavior). Resolve the owner choices for R-02 and R-03 before schema/UI implementation.
2. Repair R-04 and R-07 with focused regression tests and correct response-contract assertions.
3. Define identity normalization/migration safeguards for R-05 and R-08; review R-12 as part of the same identity-boundary work.
4. Fix R-06 and R-11 with targeted UI/branch-isolation tests.
5. Obtain owner decisions for R-09 and R-10 before changing prices or operating windows.
6. Reconcile R-13 without rewriting historical CI or silently changing the intentional application version identifier.

## Owner decisions still required

- [ ] **R-02:** Store the phone on each reservation (with migration), or require/update the signed-in customer's account phone?
- [ ] **R-03:** Add chair selection to the generic “present guests” page, or remove mid-seat walk-ins there and require the floor map?
- [ ] **R-05:** Which Persian/Arabic letter and digit mappings are canonical? Is ZWNJ/half-space allowed in usernames?
- [ ] **R-08:** Confirm the canonical format for Iranian numbers and how non-Iranian phone numbers are handled.
- [ ] **R-09:** What is the approved one-hour price for a complete middle table, and should online and cashier prices match?
- [ ] **R-10:** May online food orders be accepted outside café opening hours?

## Resolution log

Add a dated entry below for every finding changed. Include the branch/PR, exact commit SHA, focused tests actually run, and the evidence reviewed. Keep unresolved items open until that evidence is verified.

| Date | Finding | Decision/change | Branch / PR / commit | Focused validation | State |
|---|---|---|---|---|---|
| 2026-12-28 | R-01–R-13 | Register created from the owner-provided review; no product fixes made. | `docs/open_issues_register_2026_12_28` (documentation branch) | Documentation content review only; product tests not run. | Tracking file added; findings remain open. |
