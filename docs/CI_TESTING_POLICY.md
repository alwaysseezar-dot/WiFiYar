# WiFiYar CI and regression-testing policy

## Routine pull requests to `main`

The automatic main PR gate is `.github/workflows/main-pr-full-gate.yml`. Its filename is retained for workflow identity; its behavior is the fast PR gate. It runs project formatting/style checks, Python compilation, website JavaScript syntax, changed-path Python regressions, the locked dependency audit, and Bandit against the protected `main` baseline.

The selector is `tools/ci_select_tests.py`; its own tests are in `tests/test_ci_test_selection.py`. Directly changed test modules are run. Known application areas select their related tests. Chromium is installed only when a selected module requires browser coverage.

The selector deliberately chooses the full Python/Chromium suite for dependency-lock changes, schema/database/migration changes, shared test-support changes, global runtime modules, and unclassified product-source changes. An uncertain change must not receive a green check merely because no test was selected.

Static Cafe Pi presentation changes under `site/pi-cafe-reservation/` select browser, content, consistency and accessibility tests. They do not select `tests.test_site_public_api` unless reservation/API implementation or API tests changed. This keeps front-end-only changes from spending time on an unrelated API module while retaining site and accessibility coverage. JavaScript syntax checks include both root-level files and one-level design-slot files.

Documentation-only and workflow-only changes do not run the Python product suite. Android-only changes remain covered by the dedicated Gradle workflow.

## Merging into `main`

The PR validation workflow is triggered by `pull_request` only. It has no `push` trigger for `main` or integration branches. Its regression job checks out GitHub's PR merge candidate, fetches the base history, and records the tested candidate SHA and base SHA in the workflow summary.

The four current main PR gate jobs are the required status checks: static/style/compile/JavaScript, Bandit, locked dependency audit, and changed-path Python regression selection. The final gate must be successful for the **current PR head SHA and current `main` base SHA** (or the current merge-queue candidate, if one is used). If either side advances after the checks complete, the old result is historical; wait for the refreshed candidate's required checks before merging.

The selector in that final run evaluates the complete diff from the current base to the PR candidate. Do not add together test scopes from earlier commits or separate runs and treat them as one final pass. Earlier runs remain useful diagnostic history, but only the final candidate's complete selected scope is the merge evidence.

A routine merge does **not** require a second full Python/Chromium run. After merging, compare the resulting `main` tree with the tree of the tested PR merge candidate. A different commit SHA alone (for example, from squash merging) does not require retesting when the trees are identical. If the resulting tree differs, run the applicable required checks against the merged tree; run the full suite only when the selector/risk policy calls for it, for a meaningful integration milestone or release candidate, or on explicit owner request.

A merge is not a release or deployment. VPS, router, payment, printer, pilot and go-live validation remain separate acceptance gates.
## Milestones and release candidates

Run `.github/workflows/main-full-regression.yml` manually from the Actions tab with the intended milestone branch/ref selected. It runs:

```bash
python -m unittest discover -v -s tests -t . -p "test_*.py"
```

Record the exact tested commit SHA. Use this gate for meaningful integration milestones, release candidates, or an explicit owner request—not for every small fix or commit.

For real operational testing, use `docs/BETA_MILESTONES_FA.md` and the detailed physical acceptance matrix `docs/HARDWARE_ACCEPTANCE_FA.md`. Simulations do not constitute live VPS, physical RouterOS, payment settlement, printer, or production acceptance.

## Extending the selector

1. Add a conservative mapping in `tools/ci_select_tests.py`.
2. Add focused selector regression tests in `tests/test_ci_test_selection.py`.
3. If the mapping cannot confidently identify affected tests, retain the full-suite fallback.
4. Update this document and contributor instructions when the CI contract changes.
