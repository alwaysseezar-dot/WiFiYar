# Cafe Pi public preview deployment runbook

**Status:** documented plan only. No DNS, VPS, Nginx, certificate, environment, service or database changes have been made.  
**Date:** 2026-12-30  
**Repository:** `alwaysseezar-dot/WiFiYar`  
**Source branch:** `feat/cafe-pi-three-independent-sites-2026-12-30`  
**Previously deployed preview source:** `b4a8eda4e810161694af23209a224798f5b7023b`  
**Current visual-correction candidate:** `bc151e3076654c2b6e751c9daf6e8b4d4b75fb5e` (PR #75 draft; validation pending; not approved for deployment)  
**Related implementation:** [PR #75](https://github.com/alwaysseezar-dot/WiFiYar/pull/75)

## Visual-fidelity hold — 2026-12-30

The earlier preview deployment proved static hosting and API connectivity, but the owner rejected the rendered designs as not faithful to the supplied originals. The earlier implementation had replaced Blue Glaze's supplied mosaic/time-of-day canvas and Pi Sun's supplied sky/stars/pool-water animation with simplified artwork. PR #75 is being corrected from the archived sources.

- The currently deployed preview still serves source SHA `b4a8eda4e810161694af23209a224798f5b7023b`; it does not contain the restored effects.
- The current candidate is PR #75 draft head `bc151e3076654c2b6e751c9daf6e8b4d4b75fb5e`. Its exact-head CI is pending.
- **Do not deploy this candidate yet.** First require all exact-head checks to pass, inspect the new desktop/mobile browser screenshots against the original source references, and record visual acceptance. Only then replace the source pin below with the accepted exact SHA and schedule a preview-only deployment.
- The production `cafe-pi.ir` root and portal must remain untouched.

## 1. Goal and public access

Publish the three-design Cafe Pi public website at:

**https://preview.cafe-pi.ir**

This preview is intentionally public:
- No HTTP password.
- No VPN or visitor tunnel.
- HTTPS is still required.
- `noindex` discourages indexing but is not access control. Anyone who knows or discovers the address can open it.

Existing addresses remain:

| Address | Purpose |
|---|---|
| `https://cafe-pi.ir` | Current public Cafe Pi site; leave it unchanged. |
| `https://portal.cafe-pi.ir` | Existing WiFiYar API and portal; keep its application service and staff access policy unchanged. |
| `https://preview.cafe-pi.ir` | Public static preview of the three designs from PR #75. |

## 2. Architecture: static site, shared API

Use the smallest arrangement that meets the visual-comparison goal. This is a static-site preview, **not** a second WiFiYar installation.

```text
Visitor browser
    |
    | HTTPS
    v
preview.cafe-pi.ir
    |
    | Nginx serves static files only
    v
/var/www/cafe-pi-preview
    |
    | Browser API requests to API_BASE
    v
portal.cafe-pi.ir/api/v1
    |
    v
Existing wifiyar-web service and current WiFiYar database
```

- Copy only `site/pi-cafe-reservation/` from the approved source commit to `/var/www/cafe-pi-preview`.
- Keep this directory separate from the current site root under `/opt/wifiyar/site/pi-cafe-reservation`.
- In the copied preview's `config.js` only, set `API_BASE` to `https://portal.cafe-pi.ir/api/v1`. Do not commit a VPS-specific hostname into the source branch.
- Add `https://preview.cafe-pi.ir` to the existing comma-separated `SITE_ORIGINS` allow-list. Preserve every currently allowed origin.
- The existing portal API serves the preview. Do not create another Python web service, worker, database, watchdog, systemd unit or loopback listener.
- Add a separate Nginx virtual host and a certificate for the preview hostname. Do not edit the existing Cafe Pi/portal virtual host or replace the live site root.
- The preview hostname serves static files only. Do not proxy `/admin` or `/api/v1` from it; those remain on the portal hostname.

### Public, fully functional booking flow — owner approved

The preview is intentionally public and fully functional. Customer account creation/sign-in, availability, quotes, seat selection, reservation submission, reservation history and the other existing customer-site API behavior remain enabled.

The preview uses the existing portal API, so a successful reservation submitted from `preview.cafe-pi.ir` writes to the **current WiFiYar database** and appears in the same system/portal as bookings from `cafe-pi.ir`. This is an intentional testing-phase decision by the owner; there is no separate preview database.

Because the hostname has no password, VPN or tunnel, anyone who knows or discovers it can use the reservation flow. `noindex` is only a search-engine hint, not access control. The site must not be linked from the live homepage unless separately requested.

- Use synthetic/test contact details for deliberately created test accounts and reservations; do not impersonate customers.
- Reservation submissions are allowed and expected to reach the current database.
- Before publication, verify the existing portal config still reports `payments_enabled=false`. Do not enable a payment merchant or perform a real charge as part of this preview.
- Do not configure or invoke a real router, live webhook, Telegram destination or other external customer-facing integration for preview testing.
- Any test reservation can be reviewed and handled through the existing portal. It is not isolated data and must not be described as a sandbox record.

If the owner later wants preview bookings isolated from the current WiFiYar database, that requires a separate preview API/backend and synthetic database; it is not part of this approved static-preview design.

## 3. Deployment sequence

### Step 1 — pin and verify the source commit

The earlier source candidate `fa4fb42fca9d9612cb46917b674b5de122bf674a` is superseded. The currently deployed preview source is `b4a8eda4e810161694af23209a224798f5b7023b`. The current visual-correction candidate is `bc151e3076654c2b6e751c9daf6e8b4d4b75fb5e`; its validation and visual acceptance are pending. Do not use the previous green run as evidence for this correction.

Immediately before deployment:
1. Re-read PR #75 and the live feature-branch head.
2. Record the full 40-character source SHA approved for preview.
3. If the branch has moved since `fa4fb42fca9d9612cb46917b674b5de122bf674a`, inspect the additional commits and ensure the public-site files are still the intended version.
4. Deploy the pinned SHA, not a floating branch name or current `main`.

Example source-export procedure (run only after the final SHA is confirmed):

```bash
set -euo pipefail
SOURCE_BRANCH='feat/cafe-pi-three-independent-sites-2026-12-30'
SOURCE_SHA='fa4fb42fca9d9612cb46917b674b5de122bf674a'
WORKDIR="$(mktemp -d)"

git clone --no-checkout https://github.com/alwaysseezar-dot/WiFiYar.git "$WORKDIR/repo"
git -C "$WORKDIR/repo" fetch --no-tags origin "$SOURCE_BRANCH"
git -C "$WORKDIR/repo" cat-file -e "${SOURCE_SHA}^{commit}"
git -C "$WORKDIR/repo" checkout --detach "$SOURCE_SHA"
test "$(git -C "$WORKDIR/repo" rev-parse HEAD)" = "$SOURCE_SHA"

mkdir "$WORKDIR/export"
git -C "$WORKDIR/repo" archive --format=tar "$SOURCE_SHA" site/pi-cafe-reservation |
  tar -xf - -C "$WORKDIR/export"

test -f "$WORKDIR/export/site/pi-cafe-reservation/index.html"
test -f "$WORKDIR/export/site/pi-cafe-reservation/config.js"
```

### Step 2 — add the preview DNS record

In ArvanCloud DNS, add:

| Field | Value |
|---|---|
| Type | `A` |
| Name | `preview` |
| IPv4 | `185.128.166.36` |
| TTL | Default/automatic |

Do not change the existing root or portal records. Do not create an AAAA record unless IPv6 is intentionally configured on the VPS.

Verify that `preview.cafe-pi.ir` resolves to the VPS before requesting the certificate. The HTTP-01 challenge also needs public port 80 to reach the VPS.

### Step 3 — perform a read-only server preflight

Before writing anything, use the installed private-controller read-only VPS preflight and inspect the live configuration. Confirm:
- `wifiyar-web` systemd `WorkingDirectory`, `ExecStart` and `EnvironmentFile`;
- current Nginx server names, enabled site files, current Cafe Pi document root and ACME challenge webroot;
- current certificate names/expiry;
- portal API health;
- payment gateway remains disabled.

The source installer defaults its ACME webroot to `/var/www/letsencrypt`, but verify the **live** Nginx configuration rather than assuming that path.

**Do not run `deploy/install-server.sh` for this task.** It is a whole-application installer/updater that can change packages, application files, environment handling, database initialization, systemd services, Nginx, certificates and firewall settings. It is not a static-preview deployment tool.

### Step 4 — export and install the static preview

After confirming the dedicated target path is not an existing symlink or a path used by another site, create the preview root and copy only the exported public-site files:

```bash
sudo install -d -o root -g root -m 0755 /var/www/cafe-pi-preview

sudo rsync -a --delete --exclude='local-preview/' \
  "$WORKDIR/export/site/pi-cafe-reservation/" \
  /var/www/cafe-pi-preview/

sudo chown -R root:root /var/www/cafe-pi-preview
sudo find /var/www/cafe-pi-preview -type d -exec chmod 0755 {} +
sudo find /var/www/cafe-pi-preview -type f -exec chmod 0644 {} +
```

The `rsync --delete` destination must be exactly the dedicated preview directory—not `/opt/wifiyar`, the current Cafe Pi document root, or a parent directory.

The source `config.js` points to the example host `portal.example.com`. Update only the copied preview file:

```bash
grep -F 'https://portal.example.com/api/v1' /var/www/cafe-pi-preview/config.js
sudo sed -i 's#https://portal.example.com/api/v1#https://portal.cafe-pi.ir/api/v1#' \
  /var/www/cafe-pi-preview/config.js
grep -F 'https://portal.cafe-pi.ir/api/v1' /var/www/cafe-pi-preview/config.js
```

Do not put `local-preview/` into the public web root. It is a developer simulation, not the live API-backed site.

### Step 5 — allow the preview origin in the existing API

The source `deploy/.env.example` defines `SITE_ORIGINS` as a comma-separated list. The public/customer API uses this list for browser-origin checks and CORS.

Inspect the current `SITE_ORIGINS` value without printing the complete environment file. Edit only that setting in the actual `EnvironmentFile` identified in Step 3:
- preserve all currently configured origins;
- append exactly `https://preview.cafe-pi.ir`;
- do not change `SECRET_KEY`, `MASTER_KEY`, `DB_PATH`, `BACKUP_DIR`, `ADMIN_ACCESS_MODE`, payment settings or other integrations.

Illustrative resulting line (preserve any additional existing origins):

```dotenv
SITE_ORIGINS=https://cafe-pi.ir,https://preview.cafe-pi.ir
```

Restart **only** `wifiyar-web` to reload this environment setting, then verify the existing portal API remains healthy. Do not restart the worker or run database migrations for a static-site preview.

### Step 6 — add a separate Nginx site and HTTPS certificate

Create a new file such as `/etc/nginx/sites-available/cafe-pi-preview`. Do not rewrite the existing `wifiyar` Nginx file.

1. Initially configure an HTTP server for `preview.cafe-pi.ir` that serves the verified ACME challenge path and returns 404 for other paths.
2. Request a certificate for **only** `preview.cafe-pi.ir` using the verified webroot. Do not replace or expand the existing portal/Cafe Pi certificate.
3. Configure the final preview HTTPS server to serve `root /var/www/cafe-pi-preview;` with `index index.html;`.
4. Redirect ordinary HTTP requests to HTTPS but continue serving the ACME challenge.
5. Use `try_files $uri $uri/ =404;`; deny hidden-file paths.
6. Set `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and `X-Robots-Tag: noindex, nofollow`.
7. Use `access_log off` for this static preview vhost. The public site must not create a new log containing visitor query strings.
8. Do not add `proxy_pass` or application locations for `/admin` or `/api/v1`.

Run `nginx -t` before each Nginx reload. Reload Nginx only after the config test succeeds. Do not change UFW, the VPS provider firewall or listening ports; HTTP/HTTPS are already used by the existing site.

Example vhost layout (replace the ACME webroot only if Step 3 found a different live path):

```nginx
server {
    listen 80;
    server_name preview.cafe-pi.ir;

    location ^~ /.well-known/acme-challenge/ {
        root /var/www/letsencrypt;
        default_type text/plain;
        try_files $uri =404;
    }

    location / { return 404; }
}
```

After enabling this HTTP-only vhost and confirming the challenge path is reachable, issue a certificate for this hostname alone:

```bash
sudo certbot certonly --webroot \
  -w /var/www/letsencrypt \
  -d preview.cafe-pi.ir \
  --non-interactive --agree-tos -m <CERT_EMAIL>
```

Then replace the HTTP-only server with the redirect/challenge server and add the HTTPS static server:

```nginx
server {
    listen 80;
    server_name preview.cafe-pi.ir;

    location ^~ /.well-known/acme-challenge/ {
        root /var/www/letsencrypt;
        default_type text/plain;
        try_files $uri =404;
    }

    location / { return 301 https://$host$request_uri; }
}

server {
    listen 443 ssl;
    server_name preview.cafe-pi.ir;

    ssl_certificate     /etc/letsencrypt/live/preview.cafe-pi.ir/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/preview.cafe-pi.ir/privkey.pem;
    include /etc/letsencrypt/options-ssl-nginx.conf;
    ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;

    root /var/www/cafe-pi-preview;
    index index.html;
    access_log off;

    add_header X-Content-Type-Options nosniff always;
    add_header Referrer-Policy no-referrer always;
    add_header X-Robots-Tag "noindex, nofollow" always;

    location ~ /\. { deny all; }
    location / { try_files $uri $uri/ =404; }
}
```

The sample deliberately contains no upstream proxy. Confirm that the Certbot include files exist on this VPS before enabling those include lines; use the current host's standard TLS include paths if they differ. Keep the ACME challenge available on port 80 for renewals.

### Step 7 — verify the preview and the unchanged existing sites

- `http://preview.cafe-pi.ir` redirects to HTTPS.
- `https://preview.cafe-pi.ir` presents a valid certificate for the preview hostname.
- Home, About and Terms load; local fonts, images, design stylesheets, scripts and SVG artwork return successfully.
- Preview `config.js` points to `https://portal.cafe-pi.ir/api/v1`.
- A browser request from the preview origin to `/api/v1/public/config` returns the exact CORS allow-origin value `https://preview.cafe-pi.ir`.
- Availability, tariff data and the floor-plan pins load without CORS or JavaScript errors.
- All three design choices switch correctly and persist across Home, About and Terms.
- Verify at 320px, 360px and desktop widths.
- `/admin` and `/api/v1` on the preview hostname return 404; they are not proxied there.
- `cafe-pi.ir` still serves its existing site and `portal.cafe-pi.ir` still serves the existing API/portal.
- The portal public configuration still reports payments disabled.

Reservation submission is intentionally enabled. For an end-to-end check, create one clearly identifiable test booking using synthetic contact details, then verify that it appears in the existing portal/current database and handle or cancel it there. This verifies the shared API path; do not claim the test record is isolated. Payments must remain disabled, and no real payment or external integration may be invoked.

### Step 8 — update or remove the preview

To update, repeat Step 1 with a newly reviewed, pinned source SHA and Step 4 to replace only the dedicated static preview files. An ordinary static-site update requires no Python service restart.

To remove the preview:
1. Remove the preview Nginx symlink/config and run `nginx -t`; reload Nginx only when valid.
2. Remove `/var/www/cafe-pi-preview`.
3. Remove only `https://preview.cafe-pi.ir` from `SITE_ORIGINS`, preserving every other origin; restart only `wifiyar-web`.
4. Remove the preview DNS A record.
5. Remove the preview-only certificate only after verifying that it contains no other hostnames.

The existing root site, portal virtual host, app services, worker, database and other certificates are not part of preview cleanup. Any test bookings already submitted remain in the shared database and must be handled separately.

## 4. Deployment automation boundary

The private `WiFiYar-ops` runner currently provides read-only health and preflight operations only. It has no deployment helper/workflow and no general shell, Docker or arbitrary sudo permission.

For the normal hands-off deployment path, first add a separate manual-only action in private `WiFiYar-ops`. It must:
- run only from the private controller's `main` and the existing `vps-test` environment;
- accept a full 40-character source SHA and verify it is reachable from the approved WiFiYar PR branch;
- write only to the fixed preview document root and fixed preview Nginx file;
- add/remove only the exact preview origin in `SITE_ORIGINS`;
- validate Nginx before reload and restart only `wifiyar-web` when the CORS environment changes;
- never accept shell text, arbitrary paths, service names, database commands or user-supplied commands;
- use its own reviewed, root-owned fixed-purpose helper and tests. Do not widen the existing diagnostics helper into an arbitrary command runner.

DNS configuration in ArvanCloud is a separate step. Visitors do not need a password, VPN or tunnel.

## 5. Explicitly out of scope

- Merge PR #75 into `main`.
- Replace the production site at `cafe-pi.ir` or files under `/opt/wifiyar`.
- Install a second WiFiYar backend, worker, database or watchdog.
- Copy, migrate, reset or restore the current database.
- Enable live payments or connect real merchant, router, Telegram, webhook or customer systems.
- Add a firewall port, WireGuard requirement, visitor password or tunnel.
- Change the existing portal/admin access policy.

Related documents:
- [GitHub-to-VPS operations bridge](GITHUB_VPS_OPERATIONS_BRIDGE.md)
- [Isolated same-host staging design](STAGING_SAME_HOST_FA.md) — a different approach for a separate API/database, not needed for this static preview.
- [Cafe Pi public-site guide](../site/pi-cafe-reservation/README_FA.md)
