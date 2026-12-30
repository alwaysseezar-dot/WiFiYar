# Cafe Pi three independent public-site designs — execution log

**Date:** 2026-12-30  
**Repository:** alwaysseezar-dot/WiFiYar  
**Base branch/SHA:** `main` / `fa74324dc0ac70f4ae3c72a60b4c14c7379c29b1`  
**Work branch:** `feat/cafe-pi-three-independent-sites-2026-12-30`  
**Scope:** public Cafe Pi site only; no merge, deployment, VPS, API, database, payment, router or printer operation.


## Public preview deployment plan — documented only

- Owner direction: make the site version of this branch available for hands-on comparison at `https://preview.cafe-pi.ir`; the preview should be publicly accessible with HTTPS and no visitor password, VPN or tunnel.
- Architecture selected for the visual-comparison goal: a dedicated Nginx static document root at `/var/www/cafe-pi-preview`, deployed from a pinned commit of this branch. Its copied `config.js` targets the existing `https://portal.cafe-pi.ir/api/v1` API. Add the preview origin to the existing `SITE_ORIGINS` allow-list and serve the files from a separate Nginx virtual host/certificate.
- This deliberately does not create another Python web service, worker, database or watchdog. The owner approved the preview as fully functional and accepted that customer sign-in and reservation submissions use the existing API and write to the current WiFiYar database. Use synthetic/test contact details for test records. Payments remain disabled and must be confirmed off before publication.
- The detailed ordered procedure, exact paths/source pin, DNS/CORS/TLS/Nginx checks, validation and removal procedure are in [`docs/CAFE_PI_PREVIEW_DEPLOYMENT_RUNBOOK_2026-12-30.md`](CAFE_PI_PREVIEW_DEPLOYMENT_RUNBOOK_2026-12-30.md).
- The private `WiFiYar-ops` runner currently has read-only capabilities only. Actual deployment requires a separately reviewed fixed-purpose deployment helper/workflow (or a separately authorized operator); do not grant arbitrary shell access or widen the diagnostics helper.
- **Owner approval:** full customer workflow is enabled; public visitors can create accounts and submit reservations. The owner also approved an A record `preview.cafe-pi.ir → 185.128.166.36`. The ArvanCloud DNS account is not connected to available tools, so DNS creation remains pending owner action; no DNS record has been changed.
- **State:** implementation plan only. No preview document root, Nginx configuration, certificate, `SITE_ORIGINS`, systemd service, database, booking, or payment was changed. PR #75 remains open and unmerged; the live `cafe-pi.ir` and `portal.cafe-pi.ir` sites were not modified.


## Source designs and provenance

- **Design 1 — Luxe Shamseh:** final design-one stylesheet and SVG generator from `feat/cafe-pi-luxe-design1-animated-shamseh-2026-12-30`; 40 digits and 40 rays; Cafe Pi logo remains in the centre.
- **Design 2 — Blue Glaze:** CSS, tile asset and hero-art direction from the imported `wifiyar-glaze-site-files.zip`. The first integration incorrectly replaced the supplied canvas renderer; the correction restores its mosaic canvas, 32-ray π sun, live Tehran-time sky transitions, 12 selectable hour controls and explanatory note.
- **Design 3 — Pi Sun:** CSS and ray/digit design from the imported `wifiyar-pi-sun.zip`. The first integration incorrectly removed the supplied pool-water canvas, animated sky, stars and pointer ripples. The correction restores those original effects alongside the SVG π ring, pauses the animation when the design is inactive or the hero is off-screen, and respects reduced-motion preferences.
- Both original ZIPs, the defensive import workflow and SHA/file-count manifest remain in the task branch for source provenance. Portal CSS/templates from those archives are intentionally not applied to the customer or admin portals.

## Pi Sun stacking correction — 2026-12-30

The second focused candidate passed the static/style/JavaScript job, locked dependency audit and Bandit. Its Chromium run [#52831153346](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52831153346) ran 104 selected tests and reached the restored Pi Sun layer. It found that the pre-existing selector `html[data-site-design="design-3"] body main .hero>*` applied `position:relative` to every direct hero child, overriding the original `position:absolute` on the new `.stars` and `.pool-water` layers. The stars container therefore had a zero-height box and Playwright correctly reported it hidden.

The CSS now excludes `.stars` and `.pool-water` from that stacking selector. Browser and static regressions assert that both layers retain absolute positioning, the water canvas has a non-zero drawing surface, and the seven star annotations exist. The failed run uploaded artifact [18274306175](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52831153346/artifacts/18274306175); it contains the completed Shamseh and Blue Glaze desktop/mobile captures but no Pi Sun capture because the test stopped at the hidden-stars assertion. This correction still requires a fresh exact-head browser run and visual inspection.


The first CI attempt after restoring the source hero systems was [run #52830135556](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52830135556) against PR merge commit `6ef2221348d6228fc933e39ab9451354083dbdd7` (branch head `399f47e1195c765765595c4b4e7bf0c4d5fd1fe6)).

- Dependency audit and Bandit passed.
- The static/style job stopped at `tools/reflow.py --check` because two new browser-test assertions exceeded the repository's 110-character line limit; JavaScript syntax checks were therefore skipped in that run.
- Chromium ran 104 selected tests and found one test-assertion defect: the old assertion counted all SVGs, including the intentionally hidden, inactive Pi Sun layer while Luxe Shamseh was selected. It expected one total SVG rather than one visible SVG. The failure was in the test selector, not booking behavior.
- The browser run uploaded artifact [18273223370](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52830135556/artifacts/18273223370) with four screenshots captured before that assertion stopped the design-switch sequence.
- Follow-up: wrap the two long assertions to satisfy the reflow rule, count only visible active-design SVGs, and use the original Pi Sun prime-ray color for the water highlights. Rerun the focused gates on the resulting exact head; no visual acceptance or deployment is claimed from the failed run.

## Visual-fidelity correction — restore the supplied Blue Glaze and Pi Sun artwork

The first integration had preserved much of the source CSS but substituted simplified static SVG artwork for two supplied canvas-based hero systems. That was not faithful to the supplied sources and the selector-only browser assertions did not catch the loss.

- Blue Glaze now restores the source mosaic canvas, 32-ray π sun, live Tehran-hour sky palette, 12 selectable hour controls and explanatory note. The mobile stylesheet no longer hides the welcome copy or note.
- Pi Sun now restores the source sky interpolation, night stars, animated pool-water canvas and pointer ripple response alongside its SVG π ring.
- Both scripts tag their decorative nodes by design and pause animation when their design is inactive. The shared reservation/API shell is unchanged.
- Browser coverage now asserts the actual canvas layers, selectable-hour controls, star nodes and ray artwork rather than accepting a stylesheet toggle as sufficient evidence.
- This correction is not yet visually accepted or deployed. The new exact-head browser evidence must be inspected before any preview deployment.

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
- [x] Final browser check for Pi Sun footer contrast: computed address/link colors match the cream/gold palette; exact-head test passed in run `52778693136`.
- [x] Browser screenshots cover Home at 320px, 360px and 1440px for all three designs; About and Terms document-width checks cover 320px and 1440px for each design. Final artifact includes 13 desktop/mobile captures (`18253695311`).
- [x] Existing seven floorplan pins remain present after each design switch.
- [x] Final exact-head PR gate passed on `09ed2b54a95e5d22fe553e87ebdeac690975d018`: four of four jobs passed; Chromium browser test ran (not skipped), 103 tests passed.
- [x] Final diff reviewed: reservation/API/payment/legal content and portal templates/styles remain unchanged, aside from the shared `app.js` null-state renderer guard; no pricing or booking data was introduced into design assets.
- [x] PR #75 marked ready for review after exact-head checks passed. Merge remains outside this task's authorization.

## Exact-head evidence

Site integration: `3dc50ca59cf94eccd0fb896722dd19eea8a65078`. Visual correction: `8416d285e9a7d8e589198658f63a9405c18e1f10`. Shared null-renderer guard and deterministic regression: `b5011c4e54b5780f0a0d498f752490566d7a1d74`.  
PR: [#75](https://github.com/alwaysseezar-dot/WiFiYar/pull/75), ready for review; unmerged.  
Final implementation head: `09ed2b54a95e5d22fe553e87ebdeac690975d018`. Final gate: [52778693136](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52778693136) — all four jobs green, all 103 selected tests passed; includes the null-state availability guard and Pi Sun footer-color assertions.  
Final browser evidence: [13 desktop/mobile screenshots](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52778693136/artifacts/18253695311).

## Explicitly not performed

No merge to `main`, VPS change, deployment, migration, database write, production reservation/payment, RouterOS operation, customer-data access, hardware test or release.


The first CI attempt after restoring the source hero systems was [run #52830135556](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52830135556) against PR merge commit `6ef2221348d6228fc933e39ab9451354083dbdd7` (branch head `399f47e1195c765765595c4b4e7bf0c4d5fd1fe6)).

- Dependency audit and Bandit passed.
- The static/style job stopped at `tools/reflow.py --check` because two new browser-test assertions exceeded the repository's 110-character line limit; JavaScript syntax checks were therefore skipped in that run.
- Chromium ran 104 selected tests and found one test-assertion defect: the old assertion counted all SVGs, including the intentionally hidden, inactive Pi Sun layer while Luxe Shamseh was selected. It expected one total SVG rather than one visible SVG. The failure was in the test selector, not booking behavior.
- The browser run uploaded artifact [18273223370](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52830135556/artifacts/18273223370) with four screenshots captured before that assertion stopped the design-switch sequence.
- Follow-up: wrap the two long assertions to satisfy the reflow rule, count only visible active-design SVGs, and use the original Pi Sun prime-ray color for the water highlights. Rerun the focused gates on the resulting exact head; no visual acceptance or deployment is claimed from the failed run.

## Visual-fidelity correction — restore the supplied Blue Glaze and Pi Sun artwork

The first integration had preserved much of the source CSS but substituted simplified static SVG artwork for two supplied canvas-based hero systems. That was not faithful to the supplied sources and the selector-only browser assertions did not catch the loss.

- Blue Glaze now restores the source mosaic canvas, 32-ray π sun, live Tehran-hour sky palette, 12 selectable hour controls and explanatory note. The mobile stylesheet no longer hides the welcome copy or note.
- Pi Sun now restores the source sky interpolation, night stars, animated pool-water canvas and pointer ripple response alongside its SVG π ring.
- Both scripts tag their decorative nodes by design and pause animation when their design is inactive. The shared reservation/API shell is unchanged.
- Browser coverage now asserts the actual canvas layers, selectable-hour controls, star nodes and ray artwork rather than accepting a stylesheet toggle as sufficient evidence.
- This correction is not yet visually accepted or deployed. The new exact-head browser evidence must be inspected before any preview deployment.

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
- [x] Final browser check for Pi Sun footer contrast: computed address/link colors match the cream/gold palette; exact-head test passed in run `52778693136`.
- [x] Browser screenshots cover Home at 320px, 360px and 1440px for all three designs; About and Terms document-width checks cover 320px and 1440px for each design. Final artifact includes 13 desktop/mobile captures (`18253695311`).
- [x] Existing seven floorplan pins remain present after each design switch.
- [x] Final exact-head PR gate passed on `09ed2b54a95e5d22fe553e87ebdeac690975d018`: four of four jobs passed; Chromium browser test ran (not skipped), 103 tests passed.
- [x] Final diff reviewed: reservation/API/payment/legal content and portal templates/styles remain unchanged, aside from the shared `app.js` null-state renderer guard; no pricing or booking data was introduced into design assets.
- [x] PR #75 marked ready for review after exact-head checks passed. Merge remains outside this task's authorization.

## Exact-head evidence

Site integration: `3dc50ca59cf94eccd0fb896722dd19eea8a65078`. Visual correction: `8416d285e9a7d8e589198658f63a9405c18e1f10`. Shared null-renderer guard and deterministic regression: `b5011c4e54b5780f0a0d498f752490566d7a1d74`.  
PR: [#75](https://github.com/alwaysseezar-dot/WiFiYar/pull/75), ready for review; unmerged.  
Final implementation head: `09ed2b54a95e5d22fe553e87ebdeac690975d018`. Final gate: [52778693136](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52778693136) — all four jobs green, all 103 selected tests passed; includes the null-state availability guard and Pi Sun footer-color assertions.  
Final browser evidence: [13 desktop/mobile screenshots](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52778693136/artifacts/18253695311).

## Explicitly not performed

No merge to `main`, VPS change, deployment, migration, database write, production reservation/payment, RouterOS operation, customer-data access, hardware test or release.


## Follow-up: Pi Sun canvas activation race — 2026-12-30

- Exact failing run: [#52832174351](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52832174351), tested head `63f68dd75f9bf793a66ec4554d8586621e6bbe04`. Static/style/compile/JavaScript, dependency audit and Bandit jobs passed; the focused regression job ran 104 tests and failed only `test_three_public_designs_switch_persist_and_keep_booking_live` at the immediate Pi Sun canvas backing-width assertion.
- Cause: Pi Sun decorative canvases are deliberately hidden while another design is active. The initial sizing pass can therefore observe a zero-sized canvas before the design switch makes it visible. The canvas now observes its transition back into layout and recalculates its backing dimensions/drawing when active. The browser test waits up to five seconds for nonzero backing dimensions before asserting them; this preserves the real behavior requirement rather than weakening it.
- Validation for this correction is pending on the next exact-head focused CI run. No preview deployment, production change, merge, booking, or payment was performed.


## Follow-up: Luxe Shamseh full-page readability — 2026-12-31

- Visual inspection of exact-head browser artifact [18274488189](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52833568380/artifacts/18274488189) found Luxe Shamseh lower sections rendered at the inherited `rise` animation's starting opacity (0.2). The browser assertion checked full opacity only for Blue Glaze and Pi Sun, so this defect passed CI.
- The Luxe design now disables that scroll-reveal animation for non-hero sections and explicitly preserves full opacity/normal position. The browser regression asserts full opacity for all three designs.
- The changed-path selector previously mapped every `site/` path to all five site modules, including 41 unrelated reservation public-API tests. Static public-site work now selects browser, content, consistency and accessibility modules; the API module remains selected for API source/test changes.
- Expected next regression selection: five modules — `tests.test_accessibility_audit`, `tests.test_ci_test_selection`, `tests.test_site_browser`, `tests.test_site_consistency`, and `tests.test_site_content`. The 41-test `tests.test_site_public_api` module is excluded.
- No preview/VPS update, production change, merge, booking or payment is performed by this correction.
