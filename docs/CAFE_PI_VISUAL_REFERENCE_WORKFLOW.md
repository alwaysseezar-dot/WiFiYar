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

1. **Inspect before designing.** Read the current homepage, About and Terms markup, shared CSS, design-slot files, page-specific scripts, local fonts, and relevant browser tests. Confirm the active branch and exact source commit.
2. **Define the scope.** Record whether the concept is a new design slot or a revision of an existing design. A name such as **Luxe 2** means a second visual iteration of Design 1; it does not mean Design 2.
3. **Build a separate HTML reference.** Put the prototype in a clearly named reference location or provide it as a standalone HTML artifact. Do not edit production templates, production stylesheets, API configuration, booking code, payment code, or the design selector while exploring.
4. **Match the real site structure.** Keep the actual customer information architecture and user journey: header/navigation, booking-first homepage, date selection, room/table choice, Table 7 chair choice, time selection, booking summary, services, and footer. About and Terms previews must retain their own real information hierarchy and content.
5. **Use the real brand system.** Preserve Persian right-to-left layout, the existing Cafe Pi identity, the repository's Lalezar and Vazirmatn fonts, and known copy/business details. Prefer existing assets from the repository. Use HTML, CSS, and inline SVG for decorative geometry where useful. Do not generate an image unless the owner explicitly requests one; do not add stock imagery as a substitute for actual brand assets.
6. **Make the preview reviewable.** Include desktop and mobile review states, responsive layout, visible type hierarchy, real labels and accessible controls. Any demo interactions must be clearly labelled as visual-only. Never imply that a prototype submits a real booking, checks live availability, calculates a real price, authenticates a customer, or takes payment.
7. **Review and revise.** Deliver the HTML reference to the owner. Incorporate feedback in the reference itself. Do not begin production implementation until the owner explicitly approves the visual direction.
8. **Implement only the approved direction.** Port approved visuals into the correct design slot, scoped under `html[data-site-design="design-N"]`. Keep shared booking, seat, date, quote, account, API and payment logic unchanged unless the owner separately requests a functional change.
9. **Validate the implementation.** Run the relevant content and browser tests on the exact candidate commit. Compare desktop and mobile browser captures against the approved reference, check keyboard/focus behavior and reduced-motion preferences, and test switching away from and back to the selected design.
10. **Record evidence.** Update the execution log, STATUS and CHANGELOG with the reference file, approval state, implementation commit, exact test run and validation boundaries. A prototype or a passing focused test is not production acceptance.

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
