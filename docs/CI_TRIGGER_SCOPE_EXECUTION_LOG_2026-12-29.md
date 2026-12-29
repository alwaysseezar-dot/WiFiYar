# Alpha workflow trigger-scope consolidation — execution log

**Date:** 2026-12-29  
**Repository:** `alwaysseezar-dot/WiFiYar`  
**Original PR:** [#47](https://github.com/alwaysseezar-dot/WiFiYar/pull/47)  
**Consolidated branch:** `integration/cafe-pi-ci-consolidation-2026-12-29`  
**Original base:** `main` at `b4fe2fdf0f16d3cbaacd134b67cf78391af50626`  
**Merged via:** [PR #55](https://github.com/alwaysseezar-dot/WiFiYar/pull/55)  
**Main merge SHA:** `36291f2becc90baa7504d019e5e1efc54aababc9`

## Finding and scope

PR #47 was based on `ccbe31e31bf84dc5a50fcf176f753d0148271ca9`, three commits behind the current main base, and its head was reported non-mergeable/dirty. Its workflow edits were therefore reviewed individually rather than merging its stale branch history.

## Safe changes included

- Alpha 8 operational workflow: narrow the broad `wifiyar/web/**` path to relevant web modules; add the watchdog/liveness tests used by the job to its push path list; retain the currently exercised RBAC test path; remove its self-trigger path.
- Alpha 8 simulated-hardware workflow: replace broad `tests/**` and `wifiyar/web/**` push path filters with the explicit test/module paths exercised by that workflow; remove the self-trigger path.
- These are path-filter refinements only. The existing `push` branch remains the Alpha 8 workstream branch, and `workflow_dispatch` remains available.

## Explicitly not imported from PR #47

- Alpha 7.2 branch-guard and Alpha 7.x self-test files were already identical to current main, so no change was needed.
- PR #47's Alpha 8 `main` push / `pull_request` triggers were not copied. Current main intentionally limits these jobs to their Alpha 8 branch push and manual dispatch.
- PR #47's Alpha 9 `pull_request` trigger was not copied. Current main intentionally retains Alpha 9 as manual-dispatch-only.
- No changes were made to branch protection, required checks, secrets, or repository settings.

## Validation boundary

- PR #47's historical checks passed its original head, but do not validate this selected subset on the new base.
- The consolidated PR's required checks validate the combined workflows. No Alpha 7/8/9 supplemental workflow was manually dispatched.
- No production configuration, VPS, database, router, payment, release, or deployment operation was performed.


## Merge checkpoint

- The safe Alpha 8 path-filter subset described above was merged through PR #55 at main commit `36291f2becc90baa7504d019e5e1efc54aababc9`.
- Combined candidate `692e17669fbfbf177db7d22fa44fb55f68a28d55` passed [run 52523821529](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52523821529): all four required jobs passed, including the full Python/Chromium suite (1,199 tests, 2 skipped, 0 failures).
- Original PR #47 is closed as superseded. The PR's conflicting main/PR trigger additions were not imported; Alpha 7/8 branch boundaries and Alpha 9 manual-dispatch-only behavior remain intact.
- This is a workflow-source merge, not a dispatch or live-system validation.
