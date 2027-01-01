# Cafe Pi logo update execution log — 2027-01-02

## Requested change

Install the logo artwork supplied by the owner in the current conversation. The artwork has a black background, metallic-gold Cafe Pi emblem, Persian wordmark and "CAFÉ & CO-WORKING" subtitle.

## Prepared assets

- Full wordmark: WebP, 720×777 pixels, SHA-256 `16e9e9548ba8956b625e789d4a5aef7987399b117c8288a0652f456f2adb9919`.
- Compact emblem: WebP, 512×512 pixels, SHA-256 `3dd5001029ba747f53e3d7fbce98a3488772e7923e02fb71070c2f88226c96f9`.

The compact mark is cropped from the supplied artwork's upper emblem. The full artwork is otherwise kept intact.

## Asset destinations

| Existing path | Replacement |
|---|---|
| `site/pi-cafe-reservation/img/logo.webp` | Full wordmark |
| `site/pi-cafe-reservation/img/mark.webp` | Compact emblem |
| `wifiyar/web/static/logo.webp` | Full wordmark |
| `wifiyar/web/static/mark.webp` | Compact emblem |

Existing asset URLs are retained. The public site and portal each serve their own local copy.

## Security and scope boundaries

- Portal images remain same-origin and continue to satisfy the existing `img-src 'self' data:` Content-Security-Policy.
- No public routes, API contracts, database schema, reservations, payment, RouterOS or staff-panel behavior are changed.
- `site/pi-cafe-reservation/local-preview/` is intentionally untouched.
- No VPS, production filesystem, DNS, TLS, service or deployment action is part of this change.

## Validation

A dedicated two-case Chromium group checks the public booking pages, customer portal, menu-order brand and image loading at mobile/desktop widths. Exact asset paths map to that small browser group plus tooling checks; the bounded runner must confirm the full selection is no more than 100 individual cases before executing it.

**Status:** Pending the exact-head PR workflow.
