# Cafe Pi Luxe Design 1 — execution log

## Owner-approved final refinement — 40-ray fire wave — 2026-12-30

**Implementation commit:** `0c8477f247671e8de3c8601abfde2fe3db591633` on `feat/cafe-pi-luxe-design1-animated-shamseh-2026-12-30`. **Base:** `feat/cafe-pi-three-design-switch-baseline-2026-12-30` at `0741b09c6f9999f9ed42ee427dfb89587abb14d4`.

### Approved visual contract

- Exactly **40 π digits and 40 individual rays** at all viewport widths. Angular spacing is 9°; mobile scales the complete sun but never substitutes a lower count.
- π digit value determines beam length: tip radius = 244 + 16.2 × digit. A zero ends at radius 244; a nine ends at radius 389.8, just short of the numeral at radius 408. The synchronized length morph is deliberately small and cannot change digit-length ordering.
- The centre rosette is reduced to a 171-unit outer radius, the centre ring to 154, and the original Cafe Pi logo to a 190×180 SVG image. The logo remains stationary and unchanged.
- Rays alternate initial gold/blue identity and smoothly trade those colors through the opposite color. A 20-second shared CSS keyframe, with phase-staggered negative delays, synchronizes color and subtle scaleY length change into the approved live-fire effect.
- All 40 digits remain upright while the complete ray/digit ring rotates slowly. No connector threads are rendered.
- Performance guardrails: one shared keyframe definition; CSS-only animation (no requestAnimationFrame/setInterval loop); no per-ray SVG gradients, ray filters, animated filter primitives or animated shadows; ray geometry/count are generated once on page initialization. Reduced-motion preference stops orbital rotation; the approved gentle color/length wave remains.
- Responsive acceptance checks exactly 40 digits and 40 rays at 320px, 360px and 1440px, with no document horizontal overflow.

### Implementation and validation checkpoint

- **Final implementation/test commit:** `e8d93e7b73c34f01352724449b1140d59890580c` on `feat/cafe-pi-luxe-design1-animated-shamseh-2026-12-30` (follows the initial implementation, formatting/test-marker fixes, and reduced-motion override fix).
- Updated source/test/workflow files: `design-slots/design-1.js`, `design-slots/design-1.css`, `tests/test_site_content.py`, `tests/test_site_browser.py`, `.github/workflows/alpha9-site-focused.yml`.
- Documentation updated in `README_FA.md`, `STATUS.md`, `CHANGELOG.md` and this execution log.
- **PASS — focused workflow [#52758581686](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52758581686)** on exact source/test commit `e8d93e7b73c34f01352724449b1140d59890580c`: all steps passed. `tests.test_site_content`: 5 tests; public Terms page Chromium regression: 1 test; `test_luxe_design_one_has_a_spinning_pi_sun_with_upright_digits`: 1 test. The browser test verified 40 digits and 40 ray paths at 320px, 360px and 1440px, 20 gold and 20 blue phase classes, 9° placement, fixed smaller logo, upright digits, design switching, no overflow, and reduced-motion behavior (orbit stops; fire wave remains active with 20s duration and -0.25s phase delay).
- Browser screenshot artifact: [18244537106](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52758581686/artifacts/18244537106), uploaded from the passing run.
- Earlier failed focused runs are preserved in Actions history: run `52757704259` exposed a source-marker formatting mismatch; `52758015039` exposed two more formatting-sensitive test markers; run `52758235700` exposed the shared Luxe reduced-motion universal `animation:none!important` rule overriding the ray wave. Those causes were corrected; the final exact commit passed.
- Full Python/Chromium suite and four-job main PR gate were **not run**; this bounded static-site change used the focused workflow only.
- Scope is visual-only: no booking/calendar/chair/table/pricing/account/API/payment logic, local preview, portal app, database, VPS, deployment, merge or production changes.
**Date:** 2026-12-30  
**Repository:** alwaysseezar-dot/WiFiYar  
**Work branch:** `feat/cafe-pi-luxe-design1-animated-shamseh-2026-12-30`  
**Base branch/SHA:** `feat/cafe-pi-three-design-switch-baseline-2026-12-30` / `0741b09c6f9999f9ed42ee427dfb89587abb14d4`  
**Source references:** `ideas-and-inspirations/luxe2.zip`, `ideas-and-inspirations/blue-glaze.html`, `ideas-and-inspirations/کافه پای — خورشید π (4).html`  
**Design assignment:** Design 1 of the three public Cafe Pi site designs.

## Owner-approved direction

- Keep the improved Luxe layout and the near-black / gold aesthetic. Do not carry over the blue, turquoise or lapis palette of the inspiration studies.
- Bring in the π sun concept: the digit ring rotates slowly, all numerals remain upright/readable, and the existing Cafe Pi logo is stationary in its centre.
- Refine typography for a premium Persian look using local Lalezar display text and Vazirmatn body/UI text.
- Preserve all booking, calendar, chair/table, pricing, account, API and payment behavior.
- Populate only Design 1. Keep Design 2 and Design 3 empty for later owner references.

## Implementation

- `design-slots/design-1.css`: the scoped Luxe visual layer, selector styling, responsive presentation, local font faces, and reduced-motion handling.
- `design-slots/design-1.js`: homepage-only SVG Shamseh/π sun. The outer digit ring rotates; per-digit counter-rotation keeps each Persian numeral upright; the current `img/logo.webp` stays fixed inside the central medallion. A MutationObserver removes/recreates the decoration as the owner switches site designs.
- `index.html`: load the design-1 script after the shared design selector.
- `tests/test_site_content.py` and `tests/test_site_browser.py`: assert that only Design 1 is populated, the three-slot selector remains shared, the sun/logo/upright-digit structure is present, changing designs removes/recreates it, reduced-motion works, and mobile/desktop widths do not overflow.
- `README_FA.md`, `STATUS.md`, and `CHANGELOG.md`: document the design assignment and its boundaries.

## Validation

- **Passed:** manual focused public-site workflow [#52723902913](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52723902913), testing exact implementation/workflow head `f4b8578ee6fcf27f782e2823832730deb57f78c0`.

## Owner-requested π digit-density refinement — 2026-12-30

- Initial ring: 100 π numerals/rays at 3.6° intervals. First reduction to 32 at 11.25° passed the browser checks, but screenshot review still showed a crowded appearance on a 360px screen.
- Final adjustment: reduce the ring to **16 π numerals and 16 matching rays**, at 22.5° intervals. The 16 digits remain a continuous prefix of π; every numeral counter-rotates to stay upright and the existing Cafe Pi logo remains fixed in the centre.
- Updated browser regression requires exactly 16 numerals and checks the second digit's -22.5° placement. Content regression checks the 16-digit source sequence. README now documents the final 16-digit arrangement.
- **Passed:** focused public-site workflow [#52725660915](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52725660915), exact code commit `f90e40556980da7c837c3abfc8a3ef9192f5cca4`. All workflow steps succeeded: public-site content tests; public Terms page Chromium at mobile and desktop; Luxe Shamseh Chromium regression (16-digit count, spacing, fixed logo, upright digits, reduced-motion, selector switching, local fonts and responsive widths).
- Updated screenshots: artifact [18229208554](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52725660915/artifacts/18229208554), including Luxe homepage at 360px and 1440px.
- Scope remains visual only. Booking, prices, seating/reservations, accounts, API, payment, local preview, portal app, VPS and production were not changed.

- Passing steps: public-site content tests; public Terms page in Chromium; `test_luxe_design_one_has_a_spinning_pi_sun_with_upright_digits` in Chromium. The test verified the current logo remains outside the rotating ring, digit counter-rotation, active orbit/counter animations, reduced-motion handling, switch away/back behavior, locally loaded fonts on About/Terms, and no horizontal overflow at 320px, 360px and 1440px.
- Browser evidence artifact [18228659125](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52723902913/artifacts/18228659125) includes the Luxe homepage screenshots at 360px and 1440px plus responsive Terms evidence.
- The main PR fast gate only listens to pull requests targeting `main`; this stacked PR is intended to target the baseline feature branch, so the focused site workflow was manually dispatched against this branch. Do not interpret this as the four-job main gate, the complete Python/Chromium suite, or production acceptance.
- Full Python/Chromium suite is not planned for this bounded static-site visual change.

## Explicitly not done

- Design 2 and Design 3 remain empty.
- No changes to `local-preview/`, the separate portal app, booking or payment behavior, backend, database, VPS, live site, production, or release state.
- No merge to the baseline branch or `main`, and no deployment.
