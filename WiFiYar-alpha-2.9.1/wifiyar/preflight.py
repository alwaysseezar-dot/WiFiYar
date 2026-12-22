"""Pre-flight check of a router: finds the usual setup mistakes BEFORE customers do. Each check -> {id,title,status ok|warn|fail,detail,hint}."""
from urllib.parse import urlparse
from .routeros.api import RouterOSError, RouterOSConnectionError, RouterOSTrap

GATEWAY_HOSTS = {"zarinpal": ["payment.zarinpal.com"]}

def run(adapter, router, cfg):
    """Check that a router is ready for WifiYar (API connection, hotspot, walled garden and more); returns
    checks with id, title, status (ok, warn or fail), detail and hint."""
    out = []
    def add(i, title, status, detail="", hint=""):
        """Append one check result."""
        out.append({"id": i, "title": title, "status": status, "detail": detail, "hint": hint})
    try:
        r = adapter.system_resource()
        add(
            "connect",
            "اتصال به API روتر",
            "ok",
            f"RouterOS {r['version']} · {r['board']} · روشن‌بودن {r['uptime_s'] // 3600} ساعت"
        )
    except RouterOSConnectionError as e:
        add(
            "connect",
            "اتصال به API روتر",
            "fail",
            str(e)[:200],
            "IP/پورت، فایروال، گواهی (اثر انگشت) و آدرس مجاز کاربر API را بررسی کنید (راهنما بخش ۴ و ۹)."
        )
        return out
    except RouterOSTrap as e:
        add("connect", "ورود به API روتر", "fail", e.message, "نام کاربر/رمز API با روتر یکی نیست.")
        return out
    if router["use_tls"]:
        add(
            "tls",
            "ارتباط رمزنگاری‌شده (api-ssl)",
            "ok" if (router["tls_fingerprint"] or router["tls_verify"]) else "warn",
            "" if (router["tls_fingerprint"] or router["tls_verify"]) else "گواهی بررسی نمی‌شود",
            "اثر انگشت گواهی را در تنظیمات روتر وارد کنید."
        )
    else:
        add(
            "tls",
            "ارتباط رمزنگاری‌شده (api-ssl)",
            "warn",
            "API بدون TLS است",
            "فقط روی شبکهٔ خصوصی/VPN قابل قبول است؛ api-ssl را فعال کنید."
        )
    try:
        info = adapter.hotspot_info(router["hotspot_server"])
        if info is None:
            add(
                "hotspot",
                f"هات‌اسپات «{router['hotspot_server']}»",
                "fail",
                "روی روتر پیدا نشد",
                "نام را در پنل با IP ▸ Hotspot ▸ Servers یکی کنید."
            )
        else:
            add(
                "hotspot",
                f"هات‌اسپات «{router['hotspot_server']}»",
                "ok",
                f"پوشهٔ صفحه‌ها: {info['html_directory']} · روش ورود: {info['login_by']}",
                ""
            )
    except RouterOSError as e:
        add("hotspot", "هات‌اسپات", "fail", str(e)[:150], "")
    # write permission: create + delete a throw-away profile and user
    try:
        adapter.ensure_profile("wy_preflight", 1000, 500, 1)
        adapter.upsert_user("wy_preflight_user", "wy_preflight", 60, None, True, password="preflight-x")
        assert adapter.get_user("wy_preflight_user") is not None
        add("rights", "دسترسی ساخت/حذف کاربر هات‌اسپات", "ok", "کاربر آزمایشی ساخته و حذف شد")
    except (RouterOSError, AssertionError) as e:
        add(
            "rights",
            "دسترسی ساخت/حذف کاربر هات‌اسپات",
            "fail",
            str(e)[:150],
            "گروه کاربر API باید read,write,api,test داشته باشد."
        )
    finally:
        try:
            adapter.remove_user("wy_preflight_user")
            adapter.remove_profile("wy_preflight")
        except RouterOSError:
            pass
    try:
        if adapter.api_login_supported():
            add("login", "ورود خودکار دستگاه از طریق API", "ok", "دستور active/login در دسترس است")
        else:
            add(
                "login",
                "ورود خودکار دستگاه از طریق API",
                "warn",
                "این نسخهٔ RouterOS دستور را ندارد",
                "در پنل «ورود: تغییر به فرم» را بزنید."
            )
    except RouterOSError as e:
        add("login", "ورود خودکار دستگاه از طریق API", "warn", str(e)[:120], "")
    try:
        hosts = adapter.walled_garden_hosts()
        portal = urlparse(cfg.PUBLIC_BASE_URL).hostname or ""
        def has(h):
            """True when host `h` is covered by the walled-garden hosts (exact match or '*.' wildcard)."""
            return any(h == x or (x.startswith("*.") and h.endswith(x[1:])) for x in hosts)
        add(
            "walled",
            f"Walled Garden برای پورتال ({portal})",
            "ok" if has(portal) else "fail",
            "" if has(portal) else "ثبت نشده",
            f"/ip hotspot walled-garden ip add action=accept {'dst-address' if portal.replace('.', '').isdigit() else 'dst-host'}={portal}"
        )
        for h in GATEWAY_HOSTS.get(cfg.PAYMENT_GATEWAY, []):
            add(
                "walled_pay",
                f"Walled Garden برای درگاه ({h})",
                "ok" if has(h) else "warn",
                "" if has(h) else "ثبت نشده؛ پرداخت داخل شبکه کار نمی‌کند",
                f"/ip hotspot walled-garden ip add action=accept dst-host={h}"
            )
    except RouterOSError as e:
        add("walled", "Walled Garden", "warn", str(e)[:120], "")
    return out

def verdict(checks):
    """Overall result: 'fail' when any check fails, else 'warn' when any warns, else 'ok'."""
    return "fail" if any(
        c["status"] == "fail" for c in checks
    ) else "warn" if any(c["status"] == "warn" for c in checks) else "ok"
