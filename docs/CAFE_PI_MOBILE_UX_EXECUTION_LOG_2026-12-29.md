# Cafe Pi mobile first-screen usability — execution log

**Date:** 2026-12-29  
**Repository:** alwaysseezar-dot/WiFiYar  
**Base branch/SHA:** main / 1a912e3a5f0dfe565c85a3e18002466b3556ee46  
**Work branch:** fix/cafe-pi-mobile-first-screen-2026-12-29  
**Scope:** Issue #52, mobile booking usability; no production behavior or price/legal decisions.

## Verified starting condition

The customer homepage had mobile CSS rules that hid the welcome explanation, both hero actions (booking and menu), and the date-selection section heading at widths up to 640px. The same rules assigned the alternate-date control order 9, moving it below the map/time section on the flex layout. The header remained a single flex row while its navigation was horizontally clipped/scrolled alongside the brand and account controls.

## Intended behavior

- On narrow screens, retain the short welcome explanation and both existing links: «شروع رزرو» and «مشاهدهٔ منو و سفارش».
- Put the header navigation on its own horizontally scrollable row below the brand/account controls.
- Show the date-selection heading and keep «تاریخ دیگر» after the date chips and before the map/time picker.
- Avoid introducing new business claims, tariffs, contact details, payment promises, or legal wording.

## Changes

- `site/pi-cafe-reservation/luxe.css`: add the mobile header grid/scroll row and restore the welcome/booking/menu/date elements.
- `tests/test_site_browser.py`: test the first screen at 320px and 360px, alternate-date ordering, nav overflow mode and no document-level horizontal overflow.
- `site/pi-cafe-reservation/README_FA.md`: document the mobile layout contract.
- `STATUS.md` and `CHANGELOG.md`: record candidate behavior and validation boundary.

## Validation plan

- Main PR required checks: formatting/style, complete Python compile, website JavaScript syntax, Bandit, locked dependency audit and selected Python/Chromium regressions.
- The changed browser module must run with Chromium. The added test exercises 320px and 360px. Existing `test_visual_acceptance_screenshots_for_mobile_and_desktop` captures 360px and 1440px evidence when CI provides `WIFIYAR_BROWSER_ARTIFACTS`.
- The PR must be reviewed against its exact tested head. Real Android/iOS device acceptance remains a separate Beta item.

## Boundary

No real-device test, production website change, VPS operation, database write, payment, router change, release, merge or deployment was performed by this source change.


## Exact-head validation — 2026-12-29

- **PASS:** PR [#61](https://github.com/alwaysseezar-dot/WiFiYar/pull/61), exact candidate head `e72f88aa3dd893e8567236b5c0f4e3cb8b528ba3`, workflow [52570953061](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52570953061).
- All four required jobs passed: Python/style/compile/website JavaScript, Bandit static security, locked dependency audit, and focused Python/Chromium regressions.
- The focused selector ran five affected modules; Chromium ran **95 tests, 0 failures**. The complete suite was skipped by design for this focused site change.
- Browser evidence artifact: [18166950776](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52570953061/artifacts/18166950776).
- The first attempt failed only because the new test waited for visible current-day slots before selecting tomorrow; the corrected test selects the future date before querying the grid.
- This is CI/browser acceptance, not real Android/iOS device acceptance or production-site deployment.
