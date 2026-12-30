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
- Reservation availability, server quotes, tariff data, map pins, chair selection, account, booking, payment and order links continue to be driven by existing application scripts and WiFiYar APIs. No prices or sample booking data were added to design files.
- Hero SVGs are decorative and hidden from assistive technology; existing page content and legal wording are preserved.
- `local-preview/` remains a developer simulation and is not active on the live HTTPS website.

## Implementation files

- Public pages: `site/pi-cafe-reservation/index.html`, `about.html`, `terms.html`.
- Design assets: `design-slots/design-1.css`, `design-2.css`, `design-3.css`, `design-switch.css`, `design-1.js`, `design-2.js`, `design-3.js`, and `design-switch.js`.
- Tests: `tests/test_site_content.py`, `tests/test_site_browser.py`.
- Documentation: `site/pi-cafe-reservation/README_FA.md`, `STATUS.md`, `CHANGELOG.md`, this log.

## Validation checklist

- [ ] Public-content regression tests pass (initial run exposed two exact-string checks that assumed no extra `<html>` attributes; corrected in the follow-up commit).
- [ ] Chromium test switches all three looks, checks only the chosen stylesheet is enabled, verifies SVG switching, and confirms persistence on About and Terms.
- [ ] Browser screenshots cover Home at 320px, 360px and 1440px for all three designs; About and Terms document-width checks cover 320px and 1440px for each design.
- [ ] Existing floorplan pins remain present after a style switch.
- [ ] Required PR checks pass on the exact final PR head; Chromium browser test is not skipped.
- [ ] Final diff is reviewed for unintended edits to booking/app/API/portal/payment/legal content.
- [ ] PR is marked ready only after exact-head checks pass. Merge remains outside this task's authorization.

## Exact-head evidence

Implementation commit: `3dc50ca59cf94eccd0fb896722dd19eea8a65078` (site integration), followed by test/CI corrections.  
Draft PR: [#75](https://github.com/alwaysseezar-dot/WiFiYar/pull/75).  
First focused run: [52773190162](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52773190162) — audit/security/static checks passed; regression gate found two pre-existing strict HTML assertions, now corrected; final exact-head run pending.

## Explicitly not performed

No merge to `main`, VPS change, deployment, migration, database write, production reservation/payment, RouterOS operation, customer-data access, hardware test or release.
