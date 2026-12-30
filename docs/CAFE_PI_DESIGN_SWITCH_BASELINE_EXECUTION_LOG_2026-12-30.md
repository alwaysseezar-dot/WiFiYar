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
- Final commit SHA: pending.
- PR: pending.

## First PR CI result and narrow corrections — 2026-12-30

- PR [#73](https://github.com/alwaysseezar-dot/WiFiYar/pull/73), initial candidate head `543263125f77f7de08dc3eca76739decb17b7b81`, was checked in workflow [run 52713108644](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52713108644).
- **Passed:** Python style/compile/website JavaScript, Bandit, and locked dependency audit.
- **Browser execution:** Chromium installed and the focused selector/persistence/viewport browser test completed without a reported failure. The selected five modules ran 102 tests total; the job reported three content/accessibility assertion failures.
- **Failures identified:** the existing homepage and Terms accessibility/content checks require the exact original `<html lang="fa" dir="rtl">` root tag, and the new empty-slot test compared the placeholder comment with case-sensitive capitalization.
- **Correction:** preserve the original exact root element and let `design-switch.js` set `data-site-design` at runtime; make the empty-slot check case-insensitive. The design CSS placeholders remain comment-only.
- Revalidation on the corrected head: pending. No full suite, merge, deployment, booking, payment or live-system change was performed.

## Validation

- Browser test: pending. It must cover default slot, selecting each option, storage persistence across index/About/Terms, stylesheet activation, and switch fit at 320px, 360px and 1440px.
- Static content test: pending. It must confirm all three public pages contain the same selector and all three slot files remain free of CSS declarations.
- Required PR CI: pending for the exact candidate head.
- Full project suite: not planned for this bounded UI baseline.

## Explicitly not done

No design reference was supplied or implemented. No legacy theme was assigned to a slot. No booking flow, price, database, API, payment, VPS, domain, or production action was changed.
