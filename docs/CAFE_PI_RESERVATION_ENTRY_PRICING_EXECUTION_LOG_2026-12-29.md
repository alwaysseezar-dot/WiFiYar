# Cafe Pi reservation entry and pricing execution log — 2026-12-29

## Scope and owner decisions

- Separate Table 7 customer entry paths: chair reservation and whole-table reservation.
- Show the corresponding server-calculated prices for the selected time and duration.
- Display the live count of chairs selected.
- The final chair-reservation price must not exceed the full-table price.
- Cancellation details and refund instructions are shown only in the legal section; booking/ticket screens must not repeat them.
- Claude owns the visual redesign. This change is limited to booking interaction and text behavior; redesign styling is not modified.

## Repository baseline

- Repository: `alwaysseezar-dot/WiFiYar`
- Base branch: `main`
- Exact base SHA: `b4fe2fdf0f16d3cbaacd134b67cf78391af50626`
- Original component branch: `fix/cafe-pi-reservation-entry-pricing-2026-12-29`; consolidated branch: `integration/cafe-pi-ci-consolidation-2026-12-29`
- PR #54 was consolidated into PR #55; both PR #53 and PR #54 are now closed as superseded. Original component branches are preserved.
- PR #55 merged this source work into `main` at `36291f2becc90baa7504d019e5e1efc54aababc9`. No deployment, release, production configuration, payment, or database operation was performed.

## Findings

- `wifiyar/services/reservations.py::price()` already uses the lesser of the selected-chair sum and the full-table price. The implementation is preserved; a regression test now deliberately raises the chair tariff above the table tariff and checks both read-only quote and persisted booking amount.
- The prior Table 7 UI exposed the whole-table choice inside the chair-selection step, rather than presenting two distinct price-labelled entry paths.
- `rulesText()` and the cancellation confirmation repeated cancellation/refund details outside the legal section. These were removed from booking and ticket text.

## Candidate changes

- `site/pi-cafe-reservation/app.js`: separate Table 7 paths, live selected-chair count, server-side quote display, removal of non-legal cancellation/refund notices.
- `site/pi-cafe-reservation/preview-data.js`: local sample-only quote parity for the two Table 7 paths.
- `tests/test_site_public_api.py`: server quote and booking cap regression.
- `tests/test_site_browser.py`: browser coverage for price paths, selected-chair count, and absence of cancellation/refund wording outside legal text.
- `site/pi-cafe-reservation/README_FA.md`, `STATUS.md`, `CHANGELOG.md`: user-flow and candidate-state documentation.

## Validation

- **Component PR validation — PASS on exact original head** `e1c6c9afc91a166dc3c2acf24c3ce0932e0b0e81`: [Actions run 52520075794](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52520075794) passed all four required jobs. The focused selector ran five modules: accessibility audit, site browser, site consistency, site content, and public API. **93 tests passed** in 112.341 seconds; both new Table 7 browser/API regressions passed. Static/style/compile/JavaScript, Bandit and locked dependency audit passed. Full-suite fallback was skipped by design. A non-failing ResourceWarning reported an unclosed Playwright artifact file at `tests/test_site_browser.py:352`.
- **Combined integration candidate:** validation is pending on `integration/cafe-pi-ci-consolidation-2026-12-29`; the component result above is not a substitute for testing the combined tree.
- Full Python/Chromium suite: not run for the individual #54 change. The consolidated change includes `wifiyar/settings.py`, which is a global runtime module and should cause the main PR selector to choose the full suite.
- Live VPS, payment gateway, physical router, and production booking: not run.

## Follow-up deliberately not included

- Implementing the seven-day free-cancellation rule from the reservation date.
- Updating only the legal section with the minimum seven-day cancellation/refund notice and a Cafe Pi phone placeholder until the owner supplies the actual number and remaining legal particulars.
- No guessing or replacing missing seller/contact/legal details.
