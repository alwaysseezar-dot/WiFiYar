#!/usr/bin/env python3
"""Apply narrowly-scoped performance changes to an extracted Alpha 2.7.1 source tree."""
from pathlib import Path


def replace_once(source, old, new, label):
    """Replace one known source block, or accept it when the patch is already applied."""
    count = source.count(old)
    if count == 1:
        return source.replace(old, new, 1)
    if count == 0 and new in source:
        return source
    raise RuntimeError(f"{label}: expected exactly one original block, found {count}")


def main():
    """Batch portal rate-limit writes into one SQLite transaction per request."""
    root = Path(__file__).resolve().parents[1]
    security_path = root / "wifiyar" / "security.py"
    portal_path = root / "wifiyar" / "web" / "portal.py"

    security = security_path.read_text(encoding="utf-8")
    marker = "def rate_blocked(conn, key, limit, window_s):\n"
    function = '''def rate_limits(conn, checks):
    """Count several fixed-window limits under one write lock; stop at the first rejection."""
    now = int(util.now().timestamp())
    with tx(conn):
        for key, limit, window_s in checks:
            ws = now // window_s * window_s
            conn.execute(
                "INSERT INTO rate_limits(key,window_start,count) VALUES(?,?,1) "
                "ON CONFLICT(key,window_start) DO UPDATE SET count=count+1",
                (key, ws)
            )
            count = conn.execute(
                "SELECT count FROM rate_limits WHERE key=? AND window_start=?", (key, ws)
            ).fetchone()["count"]
            if count > limit:
                return False
    return True


'''
    if "def rate_limits(conn, checks):" not in security:
        if security.count(marker) != 1:
            raise RuntimeError("security.py: rate_blocked insertion point is missing or ambiguous")
        security = security.replace(marker, function + marker, 1)
        security_path.write_text(security, encoding="utf-8")

    portal = portal_path.read_text(encoding="utf-8")
    old_limited = '''    if not security.rate_limit(g.conn, f"{key}:c:{who}", n, w):
        return True
    if ident and not security.rate_limit(g.conn, f"{key}:i:{ident}", n, w):
        return True
    return not security.rate_limit(g.conn, f"{key}:ip:{client_ip()}", n * 30, w)
'''
    new_limited = '''    checks = [(f"{key}:c:{who}", n, w)]
    if ident:
        checks.append((f"{key}:i:{ident}", n, w))
    checks.append((f"{key}:ip:{client_ip()}", n * 30, w))
    return not security.rate_limits(g.conn, checks)
'''
    portal = replace_once(portal, old_limited, new_limited, "portal._limited")

    old_entry = '''    if (
        not security.rate_limit(g.conn, f"en:m:{mac or client_ip()}", 60, 600)
        or not security.rate_limit(g.conn, f"en:ip:{client_ip()}", 1800, 600)
    ):
        abort(429)
    ip = request.args.get("ip", "")
    ctx = {"router": code, "mac": mac, "ip": ip if len(ip) < 46 else "",
        "login_url": _hotspot_login_url(request.args.get("link-login-only"), r),
           "orig": _http_url(request.args.get("link-orig")), "at": util.iso()}
    cfg = wy().cfg
    if g.portal_sess and g.cust_token:
        # the hotspot redirects the browser again: still the same sign-in
        if g.customer and (g.portal or {}).get("via"):
            ctx["via"] = g.portal["via"]
        security.update_session(g.conn, g.cust_token, data=ctx)
    else:
        # nobody is signed in yet: this row only carries the hotspot context, so it lives hours, not days
        set_session("customer", None, cfg.PORTAL_ANON_SESSION_HOURS * 3600, ctx)
    g.portal = ctx
'''
    new_entry = '''    ip = request.args.get("ip", "")
    ctx = {"router": code, "mac": mac, "ip": ip if len(ip) < 46 else "",
        "login_url": _hotspot_login_url(request.args.get("link-login-only"), r),
           "orig": _http_url(request.args.get("link-orig")), "at": util.iso()}
    cfg = wy().cfg
    with tx(g.conn):
        allowed = security.rate_limits(
            g.conn,
            (
                (f"en:m:{mac or client_ip()}", 60, 600),
                (f"en:ip:{client_ip()}", 1800, 600),
            ),
        )
        if allowed:
            if g.portal_sess and g.cust_token:
                # the hotspot redirects the browser again: still the same sign-in
                if g.customer and (g.portal or {}).get("via"):
                    ctx["via"] = g.portal["via"]
                security.update_session(g.conn, g.cust_token, data=ctx)
            else:
                # nobody is signed in yet: this row only carries the hotspot context, so it lives hours, not days
                set_session("customer", None, cfg.PORTAL_ANON_SESSION_HOURS * 3600, ctx)
    if not allowed:
        abort(429)
    g.portal = ctx
'''
    portal = replace_once(portal, old_entry, new_entry, "portal.entry")
    portal_path.write_text(portal, encoding="utf-8")
    print("Applied batched rate-limit transaction patch.")


if __name__ == "__main__":
    main()
