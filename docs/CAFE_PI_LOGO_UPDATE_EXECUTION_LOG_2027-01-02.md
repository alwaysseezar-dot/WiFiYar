# Cafe Pi logo update execution log — 2027-01-02

## Requested change

Install the logo artwork supplied by the owner in the current conversation. The artwork has a black background, metallic-gold Cafe Pi emblem, Persian wordmark and "CAFÉ & CO-WORKING" subtitle.

## Prepared assets

- Full wordmark: WebP, 320×345 pixels (6,620 bytes), SHA-256 `33473088aad59f6c53094155bccd86d136830e188cd77bd7fbb4703861b1800a`.
- Compact emblem: WebP, 192×192 pixels (3,576 bytes), SHA-256 `9a3343c22f7b087a7ef17c1d262867e9ed5a55c7cdc1bc864d03a0885ea6ff21`.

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

- Portal images remain same-origin and continue to satisfy the existing `img-src 'self' data:` Content-Security-Policy. The portal Pi Sun script preserves the supplied full wordmark instead of replacing it with the former Pi-only SVG; the public hero displays the full wordmark without circular cropping.
- No public routes, API contracts, database schema, reservations, payment, RouterOS or staff-panel behavior are changed.
- `site/pi-cafe-reservation/local-preview/` is intentionally untouched.
- No VPS, production filesystem, DNS, TLS, service or deployment action is part of this change.

## Validation

A dedicated two-case Chromium group checks the public booking pages, customer portal, menu-order brand and image loading at mobile/desktop widths. Exact asset paths map to the branding browser group plus tooling checks.

**Validation: PASS** on code/test head `5853c9e55108cff1192a9a2f36842241a83d7472` in [workflow run #53212186970](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/53212186970). Bounded preflight approved **96 / 100 cases** and all 96 passed. All five required CI jobs succeeded. Chromium evidence is available as workflow artifact `18430187727`.

The application files are validated but not deployed. PR #100 remains open/draft and awaits owner approval; no production/VPS operations were performed.
