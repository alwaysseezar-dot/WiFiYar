# Cafe Pi reservation cancellation alignment — execution log

**Date:** 2026-12-29  
**Repository:** alwaysseezar-dot/WiFiYar  
**Base:** main at 1a912e3a5f0dfe565c85a3e18002466b3556ee46  
**Work branch:** fix/cafe-pi-reservation-cancellation-window-2026-12-29  
**Scope:** align server enforcement with the owner-approved reservation-age cancellation window, and keep customer wording confined to legal Terms.

## Starting findings

- `wifiyar/services/reservations.py::decide()` calculated late cancellation fees from the time remaining until `starts_at`.
- `wifiyar/settings.py` published `cancel_free_minutes` and `refund_text` in public settings.
- The legal Terms said a paid reservation could be cancelled before its scheduled start with a full refund, while the customer UI had already stopped displaying cancellation/refund details.
- Reservation rows already store `created_at`; no new column or schema migration is necessary.

## Changes

- Use the persisted reservation-creation timestamp as the internal anchor for cancellation-fee eligibility; the scheduled visit time no longer determines that window.
- Remove the obsolete `cancel_free_minutes` and `refund_text` keys from the active Settings contract. Existing database rows with those names are ignored by the SPEC-driven settings loader; no destructive cleanup or migration is run.
- Keep the customer cancellation/refund notice only in `terms.html` and its source markdown. It does not disclose the internal anchor. Booking/review/ticket copy and the public settings API remain free of this notice.
- Add service, payment/refund, wallet, settings visibility, static-content and Chromium regressions.
- Update the acceptance-matrix test description without reproducing customer-facing policy wording.

## Acceptance plan

- Cancel a recently created reservation near its visit time; verify no late fee.
- Cancel an older reservation while its scheduled visit is still ahead; verify the configured fee and ledger/refund amounts.
- Verify obsolete settings are absent from public and active admin/API settings output.
- Verify the legal text contains the minimal reservation notice and phone-contact instruction without the internal anchor; booking and ticket UI remain clear of that notice.
- Run the main PR gate on the exact branch head. This change touches the global settings module, so the conservative selector should run the full Python/Chromium suite.
- Keep real policy/production acceptance separate. No live settings, data, VPS or payment activity is included in this source PR.

## Boundary

No database migration, live setting update, production record, live refund, payment, router, deployment, release or merge was performed.

## Branch refresh after ordered merges — 2026-12-29

- Refreshed this candidate onto protected main after PR #58 CORS evidence (18fe95766210bc7523c59bf4a1b31f652c870818), PR #59 owner findings (9b610a212c98e7f0f3f619c7a0a2745301f407d9) and PR #61 mobile UX (91d41b50d19d52874acf60d7836924946112928c) were merged.
- Preserved the Table 7 _availability_need behavior in wifiyar/services/reservations.py while applying the creation-date cancellation-fee condition. Preserved the Table 7 first-run chair-mode preview note while removing obsolete public cancellation settings. Preserved both previously merged browser regressions and added Terms-only policy assertions.
- This synchronized candidate requires a fresh exact-head PR gate. No live database, VPS, payment, router, deployment, release or production refund was changed.
