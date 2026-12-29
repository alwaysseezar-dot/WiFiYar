# Same-host isolated staging for WiFiYar

**Status:** source implementation merged to protected `main` in PR #64 at `3dd7a49e8861e5557cc59427af9a3277b19689ff`; not yet deployed or provisioned on the VPS.  
**Purpose:** run a second, isolated WiFiYar instance on the VPS without colliding with the production web listener or routing staging health checks to production.

## Owner testing-phase decision

The owner confirmed on 2026-12-30 that WiFiYar is still in testing/Beta preparation and the existing VPS deployment is disposable test state. This parallel-instance design is an option when keeping the existing test instance running is useful; it is not a requirement to preserve the current checkout or run two copies. For a straightforward test refresh, the existing test deployment may instead be replaced from a clean checkout at the exact approved GitHub commit. Its local modifications, caches, omitted test files and test-only artifacts do not need to be retained. Test-only records may be reset when needed after confirming no real customer/financial activity or live external transaction is present. APP_ENV=production is not itself evidence of public go-live. All public-access, secret-isolation and real-payment/router acceptance boundaries below still apply.

## Listener configuration

The production default is unchanged:

- `WIFIYAR_WEB_BIND` absent or empty: `127.0.0.1:8000`.
- The supervisor starts Gunicorn on the validated bind.
- The supervisor derives its `/live` probe URL from that same bind.
- The watchdog uses the same helper and therefore probes the selected instance too.
- Only loopback IP literals are accepted: IPv4 loopback such as `127.0.0.1:8001`, or bracketed IPv6 loopback such as `[::1]:8001`. Public, LAN, malformed, path-bearing, and port-zero values are rejected.

Keep `WIFIYAR_WEB_BIND` identical in the web and watchdog environment for each instance. Do not configure a separate health URL: the probe is derived from the listener.

The production Nginx installer and `deploy/nginx.conf` continue to route production traffic to `127.0.0.1:8000`. The staging instance below is not added to the public Nginx virtual host; its listener remains loopback-only.

## Staging isolation requirements

Use a dedicated checkout/virtual environment and service account. Example paths:

| Purpose | Production | Staging |
|---|---|---|
| Checkout | `/opt/wifiyar` | `/opt/wifiyar-staging` |
| Environment file | `/etc/wifiyar/wifiyar.env` | `/etc/wifiyar-staging/wifiyar.env` |
| Database | `/var/lib/wifiyar/wifiyar.db` | `/var/lib/wifiyar-staging/wifiyar.db` |
| Backups | `/var/lib/wifiyar/backups` | `/var/lib/wifiyar-staging/backups` |
| Web bind | `127.0.0.1:8000` | `127.0.0.1:8001` |
| Service account | `wifiyar` | `wifiyar-staging` |

The staging environment file must contain newly generated staging-only `SECRET_KEY` and `MASTER_KEY` values. Never copy production keys or the production database into staging.

Example non-secret settings (replace paths/hostnames only after reviewing the actual VPS layout):

```dotenv
APP_ENV=production
DB_PATH=/var/lib/wifiyar-staging/wifiyar.db
BACKUP_DIR=/var/lib/wifiyar-staging/backups
WIFIYAR_WEB_BIND=127.0.0.1:8001
PUBLIC_BASE_URL=https://staging.example.invalid
COOKIE_SECURE=1
PAYMENT_GATEWAY=
ZARINPAL_MERCHANT_ID=
TELEGRAM_TOKEN=
ALERT_TELEGRAM_TOKEN=
TELEGRAM_CHAT_IDS=
ALERT_TELEGRAM_CHAT_ID=
ALERT_WEBHOOK_URL=
```

Add fresh staging-only values for `SECRET_KEY` and `MASTER_KEY` outside the repository. Leave all production RouterOS credentials, webhook destinations, payment credentials, and Telegram destinations absent. Start with a fresh synthetic database, not a copy of customer or operational data. Do not register a production router or send notifications to real staff.

Create the staging data directory with ownership limited to the staging service account. Keep the environment file root-owned and readable only by root and the staging service group. Do not print it in logs or include it in Git.

## Staging systemd units

Create separate units; do not edit or replace the production units. The examples below intentionally use a separate checkout, environment file, service account, database/backup directory and loopback port.

### `/etc/systemd/system/wifiyar-staging-web.service`

```ini
[Unit]
Description=WifiYar staging web/API with liveness supervision
After=network.target
StartLimitIntervalSec=15min
StartLimitBurst=5

[Service]
Type=notify
NotifyAccess=main
WatchdogSec=60s
TimeoutStartSec=180s
TimeoutStopSec=30s
User=wifiyar-staging
WorkingDirectory=/opt/wifiyar-staging
EnvironmentFile=/etc/wifiyar-staging/wifiyar.env
ExecStart=/opt/wifiyar-staging/venv/bin/python -m wifiyar.web_supervisor
Restart=always
RestartSec=5
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths=/var/lib/wifiyar-staging
PrivateTmp=true
PrivateDevices=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectKernelLogs=true
ProtectControlGroups=true
ProtectClock=true
RestrictSUIDSGID=true
RestrictNamespaces=true
LockPersonality=true
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
CapabilityBoundingSet=
SystemCallArchitectures=native

[Install]
WantedBy=multi-user.target
```

### `/etc/systemd/system/wifiyar-staging-worker.service`

```ini
[Unit]
Description=WifiYar staging worker - exactly one instance for the staging database
After=network.target
StartLimitIntervalSec=15min
StartLimitBurst=5

[Service]
Type=notify
NotifyAccess=main
WatchdogSec=660s
TimeoutStartSec=180s
TimeoutStopSec=30s
User=wifiyar-staging
WorkingDirectory=/opt/wifiyar-staging
EnvironmentFile=/etc/wifiyar-staging/wifiyar.env
ExecStart=/opt/wifiyar-staging/venv/bin/python -m wifiyar.cli worker
Restart=always
RestartSec=5
RestartPreventExitStatus=3 4
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths=/var/lib/wifiyar-staging
PrivateTmp=true
PrivateDevices=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectKernelLogs=true
ProtectControlGroups=true
ProtectClock=true
RestrictSUIDSGID=true
RestrictNamespaces=true
LockPersonality=true
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
CapabilityBoundingSet=
SystemCallArchitectures=native

[Install]
WantedBy=multi-user.target
```

### Optional watchdog service and timer

Use these only when the independent staging watchdog is wanted. Both must read the staging environment file, and the service must be able to write only to the staging data directory.

`/etc/systemd/system/wifiyar-staging-watchdog.service`:

```ini
[Unit]
Description=WifiYar staging watchdog
After=network.target

[Service]
Type=oneshot
User=wifiyar-staging
WorkingDirectory=/opt/wifiyar-staging
EnvironmentFile=/etc/wifiyar-staging/wifiyar.env
ExecStart=/opt/wifiyar-staging/venv/bin/python -m wifiyar.cli watchdog
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths=/var/lib/wifiyar-staging
PrivateTmp=true
PrivateDevices=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectKernelLogs=true
ProtectControlGroups=true
ProtectClock=true
RestrictSUIDSGID=true
RestrictNamespaces=true
LockPersonality=true
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
CapabilityBoundingSet=
SystemCallArchitectures=native
```

`/etc/systemd/system/wifiyar-staging-watchdog.timer`:

```ini
[Unit]
Description=Check staging web and worker once a minute

[Timer]
OnBootSec=3min
OnUnitActiveSec=1min
AccuracySec=10s
Unit=wifiyar-staging-watchdog.service

[Install]
WantedBy=timers.target
```

After the staging checkout, virtual environment, data directory and environment file have been independently verified, reload systemd and start only the staging units. Do not run the production installer against the staging paths: it installs/restarts the production service names and public Nginx site.

## Acceptance checks

Run these only after the staging instance has been deliberately provisioned and its exact paths/units reviewed:

1. Confirm `systemctl cat` shows staging paths and `/etc/wifiyar-staging/wifiyar.env` for all staging units.
2. Confirm `WIFIYAR_WEB_BIND=127.0.0.1:8001` is present in the staging environment only; production remains absent/default or explicitly `127.0.0.1:8000`.
3. Confirm exactly one staging worker is active and its `DB_PATH` differs from production. The Worker lock is derived from the resolved database path, so the distinct database path gives it a distinct lock.
4. From the VPS, verify `http://127.0.0.1:8001/live` returns HTTP 200 and the staging watchdog probes that same URL.
5. Confirm `http://127.0.0.1:8000/live` still reaches production and production Nginx continues to proxy to port 8000.
6. Confirm neither staging nor production admin/API is exposed on a public staging port. Use a restricted SSH tunnel or private VPN path; keep TLS and secure cookies enabled for browser acceptance.
7. Verify the staging database is synthetic, payment gateway settings are blank, and no production router, merchant, webhook or notification destination is configured.

Do not mark issue #63 or Beta B0/B1 complete from code/CI alone. A merge makes the capability available; actual staging provisioning and the checks above require separate, observed VPS evidence. No VPS, production service, Nginx, database, payment, router or customer data is modified by this source change.
