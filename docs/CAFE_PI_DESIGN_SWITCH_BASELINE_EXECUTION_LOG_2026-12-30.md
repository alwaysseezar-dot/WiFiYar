# Cafe Pi three-design switch baseline — execution log

**Date:** 2026-12-30  
**Repository:** alwaysseezar-dot/WiFiYar  
**Base:** `main` / `fa74324dc0ac70f4ae3c72a60b4c14c7379c29b1`  
**Work branch:** `feat/cafe-pi-three-design-switch-baseline-2026-12-30`  
**Purpose:** prepare the public-site design selector before the owner supplies three visual references.

## Scope and acceptance

- Add one shared three-choice selector to the public static `index.html`, `about.html` and `terms.html` pages.
- Persist the selected slot across navigation between those same-origin pages using a namespaced localStorage key; gracefully fall back to Design 1 when storage is unavailable or contains an invalid value.
- Keep the three stylesheet slots independent and intentionally empty. No theme variables, visual rules, assets, or copied declarations are allowed in these slot files until the owner supplies the matching references.
- Provide accessible group/button labels, pressed state, keyboard-focus styling, and a visible selected state for the selector itself.
- Do not alter the existing booking, quote, account, API, payment, or reservation behavior.
- Do not treat the legacy site styles as one of the three designs. They remain a temporary fallback solely to keep pages readable before the supplied designs are implemented.
- Local standalone previews and the separate portal ordering application are not modified by this baseline.

## Files planned

- `site/pi-cafe-reservation/index.html`
- `site/pi-cafe-reservation/about.html`
- `site/pi-cafe-reservation/terms.html`
- `site/pi-cafe-reservation/design-switch.css`
- `site/pi-cafe-reservation/design-switch.js`
- `site/pi-cafe-reservation/design-slots/design-1.css`
- `site/pi-cafe-reservation/design-slots/design-2.css`
- `site/pi-cafe-reservation/design-slots/design-3.css`
- `site/pi-cafe-reservation/README_FA.md`
- `tests/test_site_browser.py`
- `tests/test_site_content.py`
- `STATUS.md`
- `CHANGELOG.md`

## Implementation record

- Baseline prepared on the clean branch from main; no code from the superseded Table 7 draft PR was carried over.
- Three CSS slot files contain comments only. Their visual design is not guessed or filled.
- The selector's temporary UI uses a neutral control style independent of the legacy site styling.
- Validated implementation commit SHA: `8c16b1344b924cb1e9372710c76b1114eb5053ee`.
- Draft PR: [#73](https://github.com/alwaysseezar-dot/WiFiYar/pull/73), based on `main` SHA `fa74324dc0ac70f4ae3c72a60b4c14c7379c29b1`.

## First PR CI result and narrow corrections — 2026-12-30

- PR [#73](https://github.com/alwaysseezar-dot/WiFiYar/pull/73), initial candidate head `543263125f77f7de08dc3eca76739decb17b7b81`, was checked in workflow [run 52713108644](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52713108644).
- **Passed:** Python style/compile/website JavaScript, Bandit, and locked dependency audit.
- **Browser execution:** Chromium installed and the focused selector/persistence/viewport browser test completed without a reported failure. The selected five modules ran 102 tests total; the job reported three content/accessibility assertion failures.
- **Failures identified:** the existing homepage and Terms accessibility/content checks require the exact original `<html lang="fa" dir="rtl">` root tag, and the new empty-slot test compared the placeholder comment with case-sensitive capitalization.
- **Correction:** preserve the original exact root element and let `design-switch.js` set `data-site-design` at runtime; make the empty-slot check case-insensitive. The design CSS placeholders remain comment-only.
- Correction verified on source head `8c16b1344b924cb1e9372710c76b1114eb5053ee`.

## Validation

- Corrected source head `8c16b1344b924cb1e9372710c76b1114eb5053ee` passed all four required PR jobs in [run 52713771926](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52713771926): static/style/compile/JavaScript, Bandit, dependency audit, and focused Chromium regressions.
- Five selected modules ran **102 tests, 0 failures**; the full suite was skipped in accordance with the focused PR policy. Browser screenshots: [artifact 18224059294](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52713771926/artifacts/18224059294).

- Browser regression `test_three_design_switch_persists_across_public_pages_and_fits_mobile`: passed as part of the focused run.
- Static content and existing accessibility/Terms checks: passed. The three slot files remain comment-only.
- Full project suite: skipped; this is a bounded site-UI baseline, and the changed-path selector chose the five relevant site modules.

## Explicitly not done

No design reference was supplied or implemented. No legacy theme was assigned to a slot. No booking flow, price, database, API, payment, VPS, domain, or production action was changed.
