# Alpha 9 Owner Findings Fixes — Execution Log

## Acceptance update — 2026-12-28

- Source branch head: `alpha_9_owner_findings_fixes_2026_12_28` at `8871ba24fe85e4196ec6e8568e780157737b2fe6`.
- PR #43 workflow [52331481211](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52331481211) checked out the synthetic PR merge commit `d78809db6da3035d3a9ec26160b0ad1947296d45`, merging that source head into PR #42 base `051a0913b1f040eeef2c35ab6c14b3e9c8df0d2e`.
- **PASS:** 48 focused application/migration/browser tests in 54.667 seconds. Logs confirm migration 0038 legacy-row preservation and migration 0039 reservation-contact backfill; relevant portal/site browser flows and numbered-chair, pricing and food-order behavior were included.
- **PASS:** changed-Python compilation; deterministic formatter; `tools/reflow.py --check`; `tools/check_code.py`; website JavaScript `node --check`; mobile/desktop browser screenshot artifact [18064772822](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52331481211).
- **Not run by this focused workflow:** complete repository test discovery, live customer credential/phone audit, production database migration, VPS deployment, physical hAP ax³ and live payment acceptance.
- R-02/R-03/R-05/R-08/R-09/R-10 are implemented and the focused regressions passed. The target database audit for legacy username/phone records remains a pre-rollout task; migration 0039 has not been applied to a live database.
- The PR stack remains `#43 → #42 → #41 → main`; all three PRs are still open Drafts at this checkpoint. The final full gate must run on the final integrated PR #41 head after both lower PRs are integrated. No release or deployment is included.


**Repository:** `alwaysseezar-dot/WiFiYar`  
**Working branch:** `alpha_9_owner_findings_fixes_2026_12_28`  
**Base branch:** `alpha_9_r12_github_acceptance_2026_12_28`  
**Base SHA:** `051a0913b1f040eeef2c35ab6c14b3e9c8df0d2e`  
**Implementation checkpoint before documentation updates:** `564e05d85db57c51d431bf37a05a2f36620fdd75`  
**Latest implementation/documentation checkpoint before this log:** `347be6af3cd4b9095df5dfdd89366ee8e7d81ed1`  
**Date:** 2026-12-28

## Scope and protected boundaries

Implement the six remaining owner findings R-02, R-03, R-05, R-08, R-09 and R-10 as a reviewable candidate branch stacked on PR #42's R-12 acceptance branch.

- `main` was not modified.
- PR #41's integration branch was not modified.
- PR #42's source branch was not modified.
- No production database, router, VPS, live gateway or printer was accessed.
- No merge, release, migration to an operational database or deployment was performed.
- Legacy duplicate customer accounts are not automatically merged or renamed.

## Implementation record

| Finding | Candidate implementation | Focused evidence added | Current status |
|---|---|---|---|
| R-02 | Migration 0039 adds reservation contact phone and backfills existing reservations from account phone. Public lookup, signed-in booking, payment retry, reservation-code login, customer history and staff views use the booking contact. | Migration 0039 acceptance; signed-in API flow; reservation-code flow; browser booking/history flow. | Implemented; focused acceptance PASS in [52331481211](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52331481211) on tested PR merge commit `d78809db6da3035d3a9ec26160b0ad1947296d45`. |
| R-03 | Staff `mid-seat` entry requires distinct numbered chairs, one per person. `mid-table` reserves all 13 chairs. Public `s7` is excluded from generic walk-in choices. Cashier access does not depend on public single-chair sales being enabled. | Staff walk-in regression and existing chair safety/concurrency regressions. | Implemented; focused acceptance PASS in [52331481211](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52331481211) on tested PR merge commit `d78809db6da3035d3a9ec26160b0ad1947296d45`. |
| R-05 | New customer usernames and new/reset passwords require printable ASCII/Latin input. Legacy non-Latin usernames and existing Unicode password hashes remain usable for authentication. | New policy, legacy login, and Unicode password compatibility tests. | Implemented; focused acceptance PASS in [52331481211](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52331481211) on tested PR merge commit `d78809db6da3035d3a9ec26160b0ad1947296d45`. |
| R-08 | Iranian mobile formats are canonicalized. Registration, cashier creation and external upsert perform canonical duplicate lookup and insertion in a serialized SQLite transaction. Ambiguous legacy collisions fail closed. | Format equivalence, legacy collision, and privacy-safe audit tests. | Implemented; focused acceptance PASS in [52331481211](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52331481211); target-data audit remains pending before rollout. |
| R-09 | Public resource `s7` is the canonical editable whole-table tariff. Cashier `mid-table` billing uses the same base price and hourly rules. Legacy `mid-table` pricing rules are retained but no longer independently applied. | Website/cashier price parity and legacy pricing-rule rejection tests. | Implemented; focused acceptance PASS in [52331481211](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52331481211) on tested PR merge commit `d78809db6da3035d3a9ec26160b0ad1947296d45`. |
| R-10 | Food-ordering window is derived from café hours: open 30 minutes before café opening and close 30 minutes before café closing. Derived settings are read-only; date-aware handling covers midnight and 24-hour operation. | Boundary, derived settings, rejection of independent food times, and 24-hour tests. | Implemented; focused acceptance PASS in [52331481211](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52331481211) on tested PR merge commit `d78809db6da3035d3a9ec26160b0ad1947296d45`. |

## Important rollout detail

Before deploying R-05/R-08, run:

```bash
python -m wifiyar.cli audit-customer-credentials
```

The report contains counts only: registered accounts, legacy non-ASCII usernames, invalid/non-Iranian phone records, and canonical phone collision groups/accounts. Review those counts and create an owner-approved compatibility plan for any collisions. Do not merge accounts, rename users or apply a database uniqueness migration automatically.

Migration `0039_reservation_contact_phone.sql` has only been added to the repository. It has **not** been applied to a live/operational database. Existing booking phone backfill is tested only by disposable-database acceptance when the workflow passes.

## Validation plan

Dedicated workflow: `.github/workflows/alpha9-owner-findings-fixes.yml`.

It targets Python 3.12 and runs:
- Compilation of changed Python modules.
- Focused customer credential/phone, reservation-code, disposable migration 0038/0039, staff walk-in/chair safety, online/cashier pricing and food-order-window regressions.
- Relevant portal/site Chromium coverage and mobile/desktop screenshot evidence.
- Project reflow/style/code checks and website JavaScript syntax validation.

**Acceptance result:** the workflow passed on the exact PR merge commit recorded above. It was focused candidate acceptance, not a full-suite pass; virtual CHR and software tests are not physical hAP ax³, live payment or production acceptance.

## Historical next actions (superseded by the acceptance update above)

1. Open a draft PR from this branch to `alpha_9_r12_github_acceptance_2026_12_28`.
2. Inspect the Actions run triggered by that PR and verify the exact checked-out SHA and every job/step result.
3. Fix any failures on this branch and re-run only the affected focused checks.
4. Update this log and the status/register documents with verified exact-head evidence.
5. Keep the six findings in candidate/awaiting acceptance status until focused CI passes.
6. After review and acceptance, request explicit owner authorization before integrating or deploying anything.


## Current next actions

1. Integrate PR #43 into PR #42 after confirming the current head and focused evidence; keep the source branch.
2. Verify a fresh RouterOS CHR and migration acceptance run on the resulting PR #42 head.
3. Integrate PR #42 into PR #41 in the existing stack order; keep the PR #42 source branch.
4. Run the final full gate on the exact updated PR #41 head, covering full Python/Chromium discovery, static/style/JavaScript checks, dependency audit, Bandit and relevant integration workflows.
5. Verify the resulting PR #41 checks and `main` branch policy, then merge PR #41 to `main` under the owner's authorization.
6. Keep live migration, credential-data audit, VPS deployment, physical router, payment and printer acceptance separate; none is part of this source merge.
