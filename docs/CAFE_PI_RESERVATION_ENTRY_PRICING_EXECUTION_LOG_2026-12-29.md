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
- Candidate branch: `fix/cafe-pi-reservation-entry-pricing-2026-12-29`
- Existing PR #53 and its branch are not modified.
- No merge, deployment, release, production configuration, payment, or database operation is authorized or performed.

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

- Focused Python and Chromium commands: pending.
- Node syntax checks: pending.
- GitHub Actions: pending; only results for the exact final candidate SHA will be reported as evidence.
- Full Python/Chromium suite: not run at this scoped change stage.
- Live VPS, payment gateway, physical router, and production booking: not run.

## Follow-up deliberately not included

- Implementing the seven-day free-cancellation rule from the reservation date.
- Updating only the legal section with the minimum seven-day cancellation/refund notice and a Cafe Pi phone placeholder until the owner supplies the actual number and remaining legal particulars.
- No guessing or replacing missing seller/contact/legal details.
