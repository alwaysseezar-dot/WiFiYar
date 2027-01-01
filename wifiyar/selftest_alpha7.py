"""Read-only Alpha 7 application, website and operations diagnostics.

This module deliberately avoids creating bookings, sales, payments or changing router
configuration. It is called by the guided self-test as an unattended diagnostic section.
"""
import glob
import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse

from . import audit, backup, health, util

SITE_DIR = Path(__file__).resolve().parents[1] / "site" / "pi-cafe-reservation"
SECTION = "5. Alpha 7 website, public API and operations"
REQUIRED_SITE_FILES = (
    "index.html",
    "config.js",
    "app.js",
    "pie.js",
    "about.js",
    "preview-data.js",
    "jdate.js",
    "nav.js",
    "nav.css",
    "pimode.js",
    "pisun.js",
    "pisun-sky.js",
    "pisun.css",
    "cafe-pi-additions.css",
    "ripple.svg",
    "ripple-night.svg",
    "theme.css",
    "luxe.css",
    "about.html",
    "terms.html",
    "local-preview/menu-preview.html",
)


def _origin(value, allow_api_path=False):
    """Return a normalized HTTP origin, or None for a malformed URL."""
    try:
        parsed = urlparse(value)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return None
        if parsed.username or parsed.password:
            return None
        path = parsed.path.rstrip("/")
        allowed = ("", "/api/v1") if allow_api_path else ("",)
        if path not in allowed or parsed.query or parsed.fragment:
            return None
        port = parsed.port
        default = 443 if parsed.scheme == "https" else 80
        return parsed.scheme, parsed.hostname.lower(), port or default
    except (TypeError, ValueError):
        return None


def _site_references(root):
    """Return missing or unsafe local resources referenced by HTML and CSS files."""
    missing = []
    patterns = (
        re.compile(r"""(?i)(?:src|href)\s*=\s*["']([^"']+)["']"""),
        re.compile(r"""(?i)url\(\s*["']?([^)"']+)["']?\s*\)"""),
    )
    files = sorted(root.glob("*.html")) + sorted(root.glob("*.css"))
    for file in files:
        try:
            content = file.read_text(encoding="utf-8")
        except OSError:
            continue
        pattern = patterns[0] if file.suffix.lower() == ".html" else patterns[1]
        for match in pattern.finditer(content):
            reference = match.group(1).strip()
            parsed = urlparse(reference)
            if (
                not reference
                or reference.startswith(("#", "/", "//"))
                or parsed.scheme
                or parsed.netloc
            ):
                continue
            path = unquote(parsed.path)
            if not path:
                continue
            target = (file.parent / path).resolve()
            try:
                target.relative_to(root.resolve())
            except ValueError:
                missing.append(f"{file.name}: resource escapes site folder")
                continue
            if not target.is_file():
                missing.append(f"{file.name}: {path}")
    return sorted(set(missing))


def _api_base(root):
    """Read the customer's configured API_BASE without evaluating JavaScript."""
    try:
        content = (root / "config.js").read_text(encoding="utf-8")
    except OSError:
        return None
    match = re.search(r"""API_BASE\s*:\s*["']([^"']+)["']""", content)
    return match.group(1).strip().rstrip("/") if match else None


def _json_get(ctx, url):
    """Return an HTTP status and whether a GET endpoint returned a JSON object."""
    try:
        status, final_url, body = ctx.http_get(url, timeout=8)
    except Exception as exc:
        return None, False, type(exc).__name__
    if status != 200:
        return status, False, f"HTTP {status}"
    try:
        payload = json.loads(body)
    except (TypeError, ValueError):
        return status, False, "response is not valid JSON"
    return status, isinstance(payload, dict), f"HTTP {status}; JSON object received"


def _site_checks(ctx):
    """Check the shipped customer website, local references and its API configuration."""
    root = SITE_DIR
    missing_required = [name for name in REQUIRED_SITE_FILES if not (root / name).is_file()]
    ctx.rep.add(
        "a7_site_files",
        "Customer website files are packaged",
        "fail" if missing_required else "ok",
        ", ".join(missing_required)
        if missing_required else f"{len(REQUIRED_SITE_FILES)} required files present",
        "Restore the missing files under site/pi-cafe-reservation and rebuild the release package.",
        SECTION,
    )
    if not (root / "index.html").is_file():
        ctx.rep.add(
            "a7_site_assets",
            "Customer website local assets",
            "skip",
            "index.html is missing; asset references cannot be inspected",
            section=SECTION,
        )
    else:
        missing = _site_references(root)
        ctx.rep.add(
            "a7_site_assets",
            "Customer website local assets",
            "fail" if missing else "ok",
            "; ".join(missing[:20]) if missing else "all referenced local HTML/CSS assets exist",
            "Restore missing images, pages, scripts or stylesheets before deployment.",
            SECTION,
        )

    api_base = _api_base(root)
    parsed = urlparse(api_base or "")
    api_origin = _origin(api_base, allow_api_path=True)
    valid_api = bool(api_origin and parsed.path.rstrip("/") == "/api/v1")
    placeholder = not api_origin or "example.com" in api_origin[1]
    if not api_base or not valid_api:
        status, detail = "fail", api_base or "API_BASE is missing or invalid"
        hint = "Set CAFE_CONFIG.API_BASE to the backend origin followed by /api/v1."
    elif placeholder and ctx.cfg.PRODUCTION:
        status, detail = "fail", "API_BASE still uses an example domain"
        hint = "Set the real HTTPS backend URL in site/pi-cafe-reservation/config.js."
    elif ctx.cfg.PRODUCTION and parsed.scheme != "https":
        status, detail = "fail", "API_BASE is not HTTPS"
        hint = "Use an HTTPS backend URL; never send customer credentials over plain HTTP."
    else:
        status = "warn" if placeholder else "ok"
        detail = api_base
        hint = "Replace the example API domain before real customer use." if placeholder else ""
    if valid_api and api_origin != _origin(ctx.cfg.PUBLIC_BASE_URL):
        if ctx.cfg.PRODUCTION:
            status = "fail"
            detail += "; does not match PUBLIC_BASE_URL"
            hint = "Point the customer website to this deployment's PUBLIC_BASE_URL/API origin."
        elif status == "ok":
            status = "warn"
            detail += "; differs from the current development PUBLIC_BASE_URL"
            hint = "Confirm that this is intentional for the current environment."
    ctx.rep.add("a7_site_api_base", "Customer website API_BASE", status, detail, hint, SECTION)

    origins = list(getattr(ctx.cfg, "SITE_ORIGINS", []) or [])
    invalid = [value for value in origins if _origin(value) is None]
    insecure = [value for value in origins if urlparse(value).scheme != "https"]
    if invalid:
        origin_status = "fail"
        origin_detail = "invalid origins: " + ", ".join(invalid)
        origin_hint = "Use complete HTTP(S) origins without paths, credentials, query strings or fragments."
    elif ctx.cfg.PRODUCTION and insecure:
        origin_status = "fail"
        origin_detail = "non-HTTPS origins: " + ", ".join(insecure)
        origin_hint = "Use HTTPS for every public customer website origin."
    elif origins:
        origin_status = "ok"
        origin_detail = ", ".join(origins)
        origin_hint = ""
    else:
        origin_status = "info"
        origin_detail = "SITE_ORIGINS is empty; same-origin requests only"
        origin_hint = ""
    ctx.rep.add(
        "a7_site_origins",
        "Customer website CORS origins",
        origin_status,
        origin_detail,
        origin_hint,
        SECTION,
    )


def _public_api_checks(ctx):
    """Probe only read-only reservation endpoints on this configured WiFiYar server."""
    base = ctx.cfg.PUBLIC_BASE_URL.rstrip("/") + "/api/v1"
    try:
        from zoneinfo import ZoneInfo
        today = util.now().astimezone(ZoneInfo(ctx.cfg.TIMEZONE)).date().isoformat()
    except Exception:
        today = datetime.now(timezone.utc).date().isoformat()
    probes = (
        ("a7_public_config", "/public/config", "Public reservation configuration API"),
        ("a7_public_day", "/public/day?date=" + today, "Public reservation availability API"),
    )
    for sid, path, title in probes:
        status, valid, detail = _json_get(ctx, base + path)
        ctx.rep.add(
            sid,
            title,
            "ok" if valid else "fail",
            detail,
            "Check the web service and public API route. This diagnostic uses GET only.",
            SECTION,
        )


def _database_checks(ctx):
    """Run SQLite integrity and audit-chain checks without changing the database."""
    try:
        integrity = ctx.conn.execute("PRAGMA integrity_check").fetchone()[0]
        foreign = list(ctx.conn.execute("PRAGMA foreign_key_check"))
        db_ok = integrity == "ok" and not foreign
        db_detail = f"integrity_check={integrity}; foreign_key_violations={len(foreign)}"
    except Exception as exc:
        db_ok, db_detail = False, type(exc).__name__
    ctx.rep.add(
        "a7_db_integrity",
        "SQLite integrity and foreign keys",
        "ok" if db_ok else "fail",
        db_detail,
        "Stop the services and investigate the database before making or restoring a backup.",
        SECTION,
    )
    try:
        chain_ok, info = audit.verify_chain(ctx.conn)
        chain_detail = f"{info} audit row(s) verified" if chain_ok else f"first invalid audit row: {info}"
    except Exception as exc:
        chain_ok, chain_detail = False, type(exc).__name__
    ctx.rep.add(
        "a7_audit_chain",
        "Tamper-evident audit chain",
        "ok" if chain_ok else "fail",
        chain_detail,
        "Preserve the database and investigate the audit log; do not reset or rewrite the chain.",
        SECTION,
    )


def _operations_checks(ctx):
    """Check worker freshness, local backup integrity and production security settings."""
    cfg = ctx.cfg
    row = ctx.conn.execute(
        "SELECT status FROM health_state WHERE component='worker'"
    ).fetchone()
    progress_at = health.worker_progress_at(ctx.conn, cfg)
    if not row or not progress_at:
        worker_status = "warn" if cfg.PRODUCTION else "info"
        worker_detail = "no worker heartbeat/progress marker has been recorded"
    else:
        try:
            age = (util.now() - progress_at).total_seconds()
            stale_after = health.worker_stale_after(cfg)
            healthy = row["status"] == "ok" and 0 <= age <= stale_after
            worker_status = "ok" if healthy else "warn"
            worker_detail = f"state={row['status']}; progress age={age:.0f}s"
        except Exception:
            worker_status, worker_detail = "warn", "worker progress timestamp is invalid"
    ctx.rep.add(
        "a7_worker",
        "Background worker heartbeat",
        worker_status,
        worker_detail,
        "Check systemctl status wifiyar-worker and journalctl -u wifiyar-worker.",
        SECTION,
    )

    files = []
    if os.path.isdir(cfg.BACKUP_DIR):
        files = sorted(
            glob.glob(os.path.join(cfg.BACKUP_DIR, "wifiyar-*.db")),
            key=os.path.getmtime,
            reverse=True,
        )
    if not files:
        status = "warn" if cfg.PRODUCTION else "info"
        detail = "no local WiFiYar database backup found"
    else:
        valid, reason = backup.verify(files[0])
        last = backup.last_backup_at(cfg)
        age_hours = (util.now() - last).total_seconds() / 3600 if last else None
        grace = max(48, int(cfg.BACKUP_INTERVAL_HOURS) * 2)
        fresh = age_hours is not None and 0 <= age_hours <= grace
        status = "ok" if valid and fresh else "warn"
        if age_hours is None:
            detail = f"latest={os.path.basename(files[0])}; verified={valid}; backup time unavailable"
        else:
            detail = (
                f"latest={os.path.basename(files[0])}; verified={valid}; "
                f"age_hours={age_hours:.1f}"
            )
        if not valid:
            detail += f"; {reason}"
        elif not fresh:
            detail += f"; older than {grace}h or clock is inconsistent"
    ctx.rep.add(
        "a7_backup",
        "Latest local database backup is present and verifiable",
        status,
        detail,
        "Run a backup, verify it, and perform an off-host restore drill before production use.",
        SECTION,
    )
    offsite = bool(cfg.BACKUP_COPY_DIR or cfg.BACKUP_COPY_CMD)
    ctx.rep.add(
        "a7_offsite_backup",
        "Off-server backup copy is configured",
        "ok" if offsite else "warn" if cfg.PRODUCTION else "info",
        "configured" if offsite else "not configured",
        "Configure BACKUP_COPY_DIR or BACKUP_COPY_CMD and confirm a restore from the remote copy.",
        SECTION,
    )

    public_url = urlparse(cfg.PUBLIC_BASE_URL)
    secure = bool(cfg.COOKIE_SECURE and public_url.scheme == "https")
    proxy_ok = int(cfg.TRUSTED_PROXY_HOPS) > 0
    if cfg.PRODUCTION:
        security_status = "ok" if secure else "fail"
        security_detail = (
            f"https={public_url.scheme == 'https'}; secure_cookie={cfg.COOKIE_SECURE}; "
            f"trusted_proxy_hops={cfg.TRUSTED_PROXY_HOPS}"
        )
        security_hint = (
            "Use HTTPS and COOKIE_SECURE=1; confirm proxy trust matches the actual "
            "reverse-proxy topology."
        )
        if not proxy_ok and security_status == "ok":
            security_status = "warn"
            security_detail += "; no trusted proxy hops configured"
    else:
        security_status = "info"
        security_detail = (
            f"production={cfg.PRODUCTION}; https={public_url.scheme == 'https'}; "
            f"secure_cookie={cfg.COOKIE_SECURE}; trusted_proxy_hops={cfg.TRUSTED_PROXY_HOPS}"
        )
        security_hint = ""
    ctx.rep.add(
        "a7_prod_transport",
        "Production HTTPS and secure-cookie settings",
        security_status,
        security_detail,
        security_hint,
        SECTION,
    )

    gateway = str(cfg.PAYMENT_GATEWAY or "").strip().lower()
    if not gateway:
        payment_status, payment_detail = "info", "online payments are intentionally disabled"
    elif gateway == "zarinpal":
        api = urlparse(cfg.ZARINPAL_API_BASE)
        start = urlparse(cfg.ZARINPAL_STARTPAY_BASE)
        ready = bool(
            cfg.ZARINPAL_MERCHANT_ID
            and api.scheme == "https"
            and api.hostname
            and start.scheme == "https"
            and start.hostname
        )
        payment_status = "ok" if ready else "fail"
        payment_detail = (
            "Zarinpal configuration present; no transaction attempted"
            if ready else "merchant ID or HTTPS gateway URL is missing/invalid"
        )
    else:
        payment_status, payment_detail = "fail", f"unsupported gateway name: {gateway}"
    ctx.rep.add(
        "a7_payment_config",
        "Online payment configuration (no transaction attempted)",
        payment_status,
        payment_detail,
        "Configure the supported Zarinpal gateway with a merchant ID and HTTPS URLs, "
        "or leave payments disabled.",
        SECTION,
    )


def _javascript_checks(ctx):
    """Run Node syntax checks when Node.js is installed; never execute customer scripts."""
    node = shutil.which("node")
    if not node:
        return ctx.rep.add(
            "a7_javascript",
            "Customer JavaScript syntax",
            "skip",
            "Node.js is not installed; no JavaScript was executed",
            "Install Node.js to enable this optional static syntax check.",
            SECTION,
        )
    files = [SITE_DIR / name for name in (
        "config.js", "app.js", "pie.js", "about.js", "preview-data.js", "jdate.js",
        "nav.js", "pimode.js", "pisun.js", "pisun-sky.js"
    )]
    missing = [path.name for path in files if not path.is_file()]
    errors = []
    for path in files:
        if not path.is_file():
            continue
        try:
            result = subprocess.run(
                [node, "--check", str(path)],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            errors.append(f"{path.name}: {type(exc).__name__}")
            continue
        if result.returncode:
            errors.append(f"{path.name}: {(result.stderr or result.stdout).strip()[:180]}")
    if missing:
        errors.extend(f"missing {name}" for name in missing)
    ctx.rep.add(
        "a7_javascript",
        "Customer JavaScript syntax",
        "fail" if errors else "ok",
        "; ".join(errors) if errors else f"{len(files)} scripts passed node --check",
        "Fix the reported syntax errors before deployment.",
        SECTION,
    )


def run(ctx):
    """Run all read-only Alpha 7 checks and append results to the shared self-test report."""
    _site_checks(ctx)
    _public_api_checks(ctx)
    _database_checks(ctx)
    _operations_checks(ctx)
    _javascript_checks(ctx)
