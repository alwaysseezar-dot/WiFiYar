# Cafe Pi visual-reference workflow

**Status:** approved working procedure; first Luxe 2 reference is a review draft.  
**Date:** 2026-12-30

## Purpose

All substantial Cafe Pi visual redesigns begin with a browser-renderable HTML/CSS reference. The owner reviews that reference before any corresponding production styling or behavior is changed. The default deliverable is an editable HTML file, not a generated image.

## Source-of-truth hierarchy

Use the current production files on the active implementation branch as the structural source of truth:

- `site/pi-cafe-reservation/index.html`: customer homepage and booking-first flow.
- `site/pi-cafe-reservation/about.html`: About page structure and tab interaction.
- `site/pi-cafe-reservation/terms.html`: legal page structure and required legal copy.
- `site/pi-cafe-reservation/theme.css`, `luxe.css`, and `design-switch.css`: shared/base styling and selector behavior.
- `site/pi-cafe-reservation/design-slots/design-N.css` and any page-specific design JavaScript: the implementation boundary for an approved design.
- `site/pi-cafe-reservation/fonts/` and `img/`: existing local brand assets and fonts.

The `local-preview/` pages are useful for understanding the offline customer journey and demo states, but they are bundled copies. They are not the canonical source for production markup or application logic.

## Standard procedure

The workflow has two distinct phases. **Fast preview iteration is the default until the owner approves a direction.** Production engineering starts only after approval.

### Phase A — fast visual iteration (default)

1. **Start from the request and existing context.** Use the already-known Cafe Pi structure and owner preferences. Do not re-read the repository or perform broad code archaeology for each visual iteration.
2. **Build one immediately viewable HTML file.** Keep it lightweight and self-contained: inline CSS, inline SVG for simple geometry, and only the sections needed to judge the design. Use existing, known brand copy and a small number of real local assets where they materially help.
3. **Show the visual promptly.** Include a desktop/mobile switch only when it helps review. Controls may adjust visual properties such as spacing, colors, density, or animation. Any booking or data UI is static or clearly simulated.
4. **Wait for visual feedback, then revise the same preview.** Make the requested changes directly in the existing HTML. Do not restart the project, create a new elaborate implementation, or make a new GitHub commit for each iteration.
5. **Do not add engineering overhead to preview turns.** Unless explicitly requested, do not update STATUS/CHANGELOG, create branches or commits, run CI/tests, build production JavaScript, recreate booking functionality, or validate API/payment behavior during visual iteration.
6. **Never generate images unless the owner explicitly asks.** HTML, CSS, typography, gradients, borders, and inline SVG are the default preview tools. Do not substitute generated images for an editable browser mockup.

A preview means a quick visual mockup that the owner can open and critique immediately. It is not a miniature production website, a feature-complete prototype, or a release candidate. Optimise for a short feedback loop, not production completeness.

### Phase B — implementation (only after approval)

1. **Inspect the exact production sources.** Once the owner approves the visual, read the current homepage/About/Terms markup, shared CSS, the relevant design slot, page-specific scripts, local assets and affected tests. Confirm the active implementation branch and source commit.
2. **Confirm the implementation scope.** A name such as **Luxe 2** means a second visual iteration of Design 1 unless the owner explicitly assigns it elsewhere. It does not automatically mean Design 2.
3. **Implement only the approved visual.** Port approved styling into the correct slot, scoped under `html[data-site-design="design-N"]`. Keep booking, date, chair/table, quote, account, API and payment logic unchanged unless separately requested.
4. **Preserve real website structure and content.** Keep Persian right-to-left layout, existing brand identity, local Lalezar/Vazirmatn fonts, actual navigation, booking-first homepage hierarchy, About content and legal text.
5. **Validate after implementation.** Run relevant content and browser tests on the exact candidate commit. Compare desktop and mobile captures against the approved preview; check keyboard/focus behavior, reduced-motion preferences, and switching away from and back to the selected design.
6. **Document once at the implementation milestone.** Update the execution log, STATUS and CHANGELOG with approval state, implementation commit, exact test run and validation boundaries. A prototype or focused test pass is not production acceptance.

## Preview contract

Every reference should state:

- Its name, design slot/iteration, date, and that it is not production.
- Which details are faithful to the real site and which interactions/data are illustrative.
- Desktop and mobile review modes.
- Whether assets are local, embedded, or fetched from the repository.
- The parts that are deliberately not connected to live services.

A preview must be separate from the production site and must not silently modify or replace production behavior.

## Current Cafe Pi design boundaries

- Design 1 currently contains the Luxe Shamseh treatment and the animated π sun.
- Design 2 and Design 3 remain empty placeholders until the owner provides those references.
- **Luxe 2 is an exploratory refinement of the Luxe visual direction for Design 1, not a fill for Design 2.**
- The first Luxe 2 reference uses a larger π digit ring independent from the sun rays. Its starting proposal is 64 digits and 24 rays, with controls for 48/64/80 digits and 16/24/32 rays. These are review settings, not approved production values.
- The current standalone prototype shows sample date, room, seat and time choices only. It is not connected to WiFiYar and cannot make bookings or payments.
- No production implementation, merge, deployment, or VPS change is implied by creation or review of a reference file.


## First reference: Luxe 2 — 2026-12-30

- Repository path: `site/pi-cafe-reservation/design-references/luxe-2-preview.html`.
- This is a visual revision of Design 1, not the reserved Design 2 slot.
- Initial settings: 64 π digits and 24 separate rays. The reference allows 48/64/80 digit choices and 16/24/32 ray choices so the owner can compare visual density.
- It reproduces the homepage's booking-first content hierarchy and provides desktop/mobile preview modes.
- Date, room, Table 7 seat and time controls are simulated for visual review only; no live API or booking/payment action is called.
- The reference uses CSS and inline SVG for its ornamental geometry. It does not contain generated raster artwork.
