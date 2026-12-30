# Cafe Pi three independent public-site designs — execution log

**Date:** 2026-12-30  
**Repository:** alwaysseezar-dot/WiFiYar  
**Base branch/SHA:** `main` / `fa74324dc0ac70f4ae3c72a60b4c14c7379c29b1`  
**Work branch:** `feat/cafe-pi-three-independent-sites-2026-12-30`  
**Scope:** public Cafe Pi site only; no merge, deployment, VPS, API, database, payment, router or printer operation.

## Source designs and provenance

- **Design 1 — Luxe Shamseh:** final design-one stylesheet and SVG generator from `feat/cafe-pi-luxe-design1-animated-shamseh-2026-12-30`; 40 digits and 40 rays; Cafe Pi logo remains in the centre.
- **Design 2 — Blue Glaze:** CSS, tile asset and hero-art direction from the imported `wifiyar-glaze-site-files.zip`. The supplied canvas script was reviewed; this integration uses a small SVG renderer and CSS styling rather than its continuous canvas animation loop.
- **Design 3 — Pi Sun:** CSS and ray/digit design from the imported `wifiyar-pi-sun.zip`. Its perpetual canvas/water loop was reviewed; this integration keeps sun/ray artwork as SVG and applies a CSS orbit that respects reduced-motion preferences.
- Both original ZIPs, the defensive import workflow and SHA/file-count manifest remain in the task branch for source provenance. Portal CSS/templates from those archives are intentionally not applied to the customer or admin portals.

## Customer-facing behavior

- Only the three supplied visual directions are offered; the former base appearance is not a fourth option.
- Luxe Shamseh is the default. The visitor's choice is stored in browser local storage and shared across Home, About and Terms.
- The selector uses native buttons, `aria-pressed`, keyboard focus styling and a polite live region.
- Exactly one design stylesheet is enabled at a time. Hero SVGs mount/unmount with the active style.
- The shared Luxe base stylesheet had a view-timeline reveal animation that left non-hero sections at partial opacity in full-page captures. Blue Glaze and Pi Sun now disable that inherited reveal and assert computed opacity is `1`; Luxe Shamseh retains its original reveal behavior.
- Reservation availability, server quotes, tariff data, map pins, chair selection, account, booking, payment and order links continue to be driven by existing application scripts and WiFiYar APIs. No prices or sample booking data were added to design files.
- Hero SVGs are decorative and hidden from assistive technology; existing page content and legal wording are preserved.
- `local-preview/` remains a developer simulation and is not active on the live HTTPS website.

## Implementation files

- Public pages: `site/pi-cafe-reservation/index.html`, `about.html`, `terms.html`.
- Design assets: `design-slots/design-1.css`, `design-2.css`, `design-3.css`, `design-switch.css`, `design-1.js`, `design-2.js`, `design-3.js`, and `design-switch.js`.
- Tests: `tests/test_site_content.py`, `tests/test_site_browser.py`.
- Documentation: `site/pi-cafe-reservation/README_FA.md`, `STATUS.md`, `CHANGELOG.md`, this log.

## Validation checklist

- [x] Public-content/accessibility/consistency/API regression modules passed within the 102-test focused run on `4b057723d7b8a0496b4fb717f7a6065b6b405dc3`; two older exact-string assertions were made attribute-order tolerant in `4b057723`.
- [x] Chromium test switched all three looks, checked the active stylesheet/SVG, persistent selection across About and Terms, the 40-digit/40-ray Shamseh contract, floorplan pins and responsive overflow in run `52774046604`.
- [x] The scroll-reveal visual correction was browser-checked in run `52776034608`: opacity assertions passed, and fresh full-page screenshots showed Blue Glaze and Pi Sun sections/cards at full opacity.
- [x] The account-switch renderer race was covered and fixed in `b5011c4`; run `52777384558` passed all 103 selected tests, including the deterministic delayed-availability case.
- [ ] Final browser recheck for the Pi Sun footer contrast correction in `3f3660d` (computed address/link colors) and refreshed screenshots.
- [ ] Browser screenshots cover Home at 320px, 360px and 1440px for all three designs; About and Terms document-width checks cover 320px and 1440px for each design.
- [ ] Existing floorplan pins remain present after a style switch.
- [ ] Final exact-head PR gate passes on the latest footer-contrast head; Chromium browser test is not skipped.
- [ ] Final diff is reviewed for unintended edits to booking/app/API/portal/payment/legal content.
- [ ] PR is marked ready only after exact-head checks pass. Merge remains outside this task's authorization.

## Exact-head evidence

Site integration: `3dc50ca59cf94eccd0fb896722dd19eea8a65078`. Visual correction: `8416d285e9a7d8e589198658f63a9405c18e1f10`. Shared null-renderer guard and deterministic regression: `b5011c4e54b5780f0a0d498f752490566d7a1d74`.  
Draft PR: [#75](https://github.com/alwaysseezar-dot/WiFiYar/pull/75).  
Prior successful focused run: [52774046604](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52774046604), all four gate jobs and 102 tests passed; artifact: [browser evidence](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52774046604/artifacts/18250977448).  
Visual-fix run: [52776034608](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52776034608) — opacity assertion passed, screenshot artifact [18251147828](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52776034608/artifacts/18251147828); the 102-test run exposed a transient day-load renderer null race. Shared-renderer guard: `b5011c4...`.  
Race/visual run: [52777384558](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52777384558) — all four jobs passed, 103 tests passed including delayed-day/sign-in regression; artifact [18250854510](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52777384558/artifacts/18250854510). This run's final screenshot review then found the Pi Sun footer contact-link specificity issue, now corrected in `3f3660d...`; final exact-head browser run pending.

## Explicitly not performed

No merge to `main`, VPS change, deployment, migration, database write, production reservation/payment, RouterOS operation, customer-data access, hardware test or release.
