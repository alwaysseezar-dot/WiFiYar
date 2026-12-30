# Cafe Pi design and preview handoff

**Updated:** 2026-12-31  
**Design candidate:** [PR #75](https://github.com/alwaysseezar-dot/WiFiYar/pull/75)  
**Candidate branch:** `feat/cafe-pi-three-independent-sites-2026-12-30`  
**Candidate SHA recorded at handoff:** `8b2c36a64bb639e1ec186c6a59979f37cd77a65f`

## Design scope

The candidate contains three selectable visual systems:

1. **Luxe Shamseh** — default, black lacquer and antique gold/champagne.
2. **Blue Glaze** — Tabriz blue/turquoise tile treatment, mosaic canvas and Tehran-hour sky controls.
3. **Pi Sun** — cream/navy/coral/gold, animated sky, stars and pool-water canvas.

The candidate keeps the WiFiYar reservation/API shell shared. It does not create three independent backends. Server availability, quotes/prices, chair selection, accounts, reservations, payment configuration and order links remain application-owned.

## Source provenance and import safety

PR #75 retains the supplied Blue Glaze and Pi Sun ZIP archives, extracted source trees and a SHA-256/file manifest. Treat those archives as source evidence, not as permission to copy their portal CSS/templates into the current portal.

The archive extraction workflow is intentionally branch-specific. It pins a feature branch and grants write permission to the workflow token. Do not generalize or enable it on `main` without redesigning its trigger, permissions, source pinning, collision handling and review boundary.

## Review and release gates

- PR #75 is a draft/open candidate; its exact head and checks must be re-read before relying on them.
- The branch reports focused desktop/mobile browser evidence and 75 focused tests passing on SHA `8b2c36a64bb639e1ec186c6a59979f37cd77a65f`. This is software evidence, not owner visual acceptance.
- Compare all three designs against the supplied originals at desktop and narrow/mobile widths. Confirm readable lower-page content, keyboard/assistive selector behavior, reduced-motion behavior and no horizontal overflow.
- Preview deployment is a separate operation. Confirm the current private `WiFiYar-ops` workflow/helper contract and pin the accepted exact source SHA before deploying.
- Keep production `cafe-pi.ir`, portal `portal.cafe-pi.ir`, live database, payment settings and customer records untouched during preview review unless a separately approved operational task explicitly requires otherwise.

## CI selection rule

Static public-site asset changes run browser/content/consistency/accessibility coverage. They do not run the reservation public-API module unless API implementation or API tests changed. Changes to shared runtime, dependencies, schema/migrations, fixtures or unclassified product source retain the full-suite fallback. The main PR gate syntax-checks both root public-site JavaScript and `design-slots/*.js`.

## Related records

- [PR #75 implementation and evidence](https://github.com/alwaysseezar-dot/WiFiYar/pull/75)
- [CI testing policy](CI_TESTING_POLICY.md)
- [AI workflow protocol](../AI_WORKFLOW_PROTOCOL.md)
- [Beta milestones and operational acceptance](BETA_MILESTONES_FA.md)
