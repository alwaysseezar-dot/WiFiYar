"""Captive portal + customer self-service. Flow: MikroTik hotspot redirect -> /portal/r/<router> -> login/token/buy -> connect."""
import json, uuid
from urllib.parse import urlparse
from flask import (
    Blueprint, g, render_template, request, redirect, url_for, flash, abort, make_response, jsonify,
)
from .. import util, security, audit, rbac, settings as settings_mod
from ..db import tx
from ..routeros.api import RouterOSError
from ..services import (
    accounts, credits, network, orders, plans, rsv_internet,
    guest as guest_svc, wallet as wallet_svc, tab as tab_svc, withdrawals,
)
from ..sync import queue
from ..payments import service as pay
from ..payments.base import GatewayRejected, GatewayUnavailable
from .auth import client_ip, set_session, spend_ok
from .helpers import gateway_origin
from . import wy

bp = Blueprint("portal", __name__)

def _ctx_router():
    """The enabled router the visitor came from (its code is kept in the portal session), or None."""
    code = g.portal.get("router")
    return g.conn.execute(
        "SELECT * FROM routers WHERE code=? AND enabled=1", (code,)
    ).fetchone() if code else None

def _limited(key, rate, ident=None, include_ip=True, device_only=False):
    """NAT-safe throttling. Authentication can omit the shared-IP ceiling and use the
    anonymous device cookie when a hotspot MAC is unavailable. Other portal actions retain
    the existing generous per-IP ceiling.
    """
    n, w = rate
    who = g.portal.get("mac") or (g.device if device_only else client_ip())
    checks = [(f"{key}:c:{who}", n, w)]
    if ident:
        checks.append((f"{key}:i:{ident}", n, w))
    if include_ip:
        checks.append((f"{key}:ip:{client_ip()}", n * 30, w))
    return not security.rate_limits(g.conn, checks)

def _login_allow(router):
    """{host or host:port} the hotspot login form of THIS router may be posted to: the router's own host, its configured login origins, and the global list."""
    out = set(wy().cfg.HOTSPOT_LOGIN_HOSTS)
    if router is not None:
        if router["host"]:
            out.add(router["host"].strip().lower())
        for x in (router["login_origins"] if "login_origins" in router.keys() else "").split(","):
            x = x.strip().lower()
            if x:
                out.add(urlparse(x).netloc if "://" in x else x)
    return out

def _hotspot_login_url(u, router):
    """The hotspot login form receives the one-time hotspot password, so its address must be the ROUTER'S, never whatever a crafted link says
    (?link-login-only=https://evil/... or a private address of another device on the guest Wi-Fi). Accepted: http(s) only, a host explicitly belonging to this
    router (its own host, its login origins) or the global HOTSPOT_LOGIN_HOSTS, and a port that is default / allowed / listed together with the host."""
    u = _http_url(u)
    if not u:
        return None
    try:
        pu = urlparse(u)
        host = (pu.hostname or "").lower()
        port = pu.port
    except ValueError:
        return None
    if not host:
        return None
    allow = _login_allow(router)
    if port is not None and f"{host}:{port}" in allow:
        return u
    if host not in allow:
        return None
    return u if port is None or port in wy().cfg.HOTSPOT_LOGIN_PORTS else None

def _http_url(u):
    """Return `u` only when it is a plain http(s) URL without credentials, otherwise None."""
    try:
        p = urlparse(u or "")
    except ValueError:
        return None
    return u if p.scheme in ("http", "https") and p.netloc and "@" not in p.netloc else None

GUEST_COOKIE = "wy_gk"

def _guest_keys():
    """The claim keys this browser was given when it bought internet (see guest.pending_for_device)."""
    return guest_svc.keys_from_cookie(request.cookies.get(GUEST_COOKIE))


def _guest_claim_cookie(response, key, cfg):
    """Restore an existing claim capability after a retried checkout without rotating it."""
    if key and guest_svc.KEY_RE.fullmatch(key):
        keys = [value for value in _guest_keys() if value != key]
        keys = (keys + [key])[-3:]
        response.set_cookie(
            GUEST_COOKIE,
            ",".join(keys),
            max_age=guest_svc.CLAIM_HOURS * 3600,
            httponly=True,
            samesite="Lax",
            secure=cfg.COOKIE_SECURE,
            path="/portal"
        )
    return response


PORTAL_ACCOUNT_LOGIN_METHODS = ("password", "register", "voucher", "token", "guest")
RESERVATION_LIVE = ("confirmed", "checked_in")


def _reservation_for_session():
    """Resolve the one booking explicitly bound to a reservation-code session."""
    data = g.portal or {}
    if data.get("via") != "reservation":
        return None
    reservation_id = data.get("reservation_id")
    public_id = data.get("reservation_public_id")
    if not isinstance(reservation_id, int) or isinstance(reservation_id, bool) or not public_id:
        return None
    return g.conn.execute(
        """SELECT r.id,r.public_id,r.status,r.starts_at,r.ends_at,r.people,
                  x.name AS resource_name,x.branch_id AS resource_branch
           FROM reservations r JOIN resources x ON x.id=r.resource_id
           WHERE r.id=? AND r.public_id=? AND r.account_id=?""",
        (reservation_id, str(public_id), g.customer["id"])
    ).fetchone()


def _reservation_grant(reservation):
    """The internet grant belonging only to this exact reservation, never another account grant."""
    if not reservation or not g.customer:
        return None
    return g.conn.execute(
        """SELECT * FROM credit_grants
           WHERE reservation_id=? AND account_id=?
           ORDER BY id DESC LIMIT 1""",
        (reservation["id"], g.customer["id"])
    ).fetchone()


def _reservation_internet_ready(reservation, router=None):
    """True only while the matching booking's own internet grant is inside its valid window."""
    if (
        not reservation
        or reservation["status"] not in RESERVATION_LIVE
        or util.parse(reservation["ends_at"]) <= util.now()
    ):
        return False
    grant = _reservation_grant(reservation)
    if not grant or grant["status"] != "active":
        return False
    now = util.now()
    if grant["expires_at"] and util.parse(grant["expires_at"]) <= now:
        return False
    if grant["time_deadline"] and util.parse(grant["time_deadline"]) <= now:
        return False
    if grant["valid_from"] and util.parse(grant["valid_from"]) > now:
        return False
    if router and grant["branch_id"] is not None and grant["branch_id"] != router["branch_id"]:
        return False
    return True


def _reservation_connect_or(reservation, fallback="portal.account"):
    """Connect only through the independent RouterOS user and grant belonging to this booking."""
    router = _ctx_router()
    if not (router and g.portal.get("mac") and _reservation_internet_ready(reservation, router)):
        return redirect(url_for(fallback))
    try:
        result = network.connect_reservation_device(
            g.conn, wy().cfg, wy().pool.get(router), router, g.customer, reservation,
            g.portal.get("mac"), g.portal.get("ip")
        )
        return _connected_response(result, router)
    except network.ConnectError as e:
        if e.code == "router_down":
            wy().pool.drop(router)
        flash(e.message, "error")
        return redirect(url_for(fallback))


@bp.get("/portal/r/<code>")
def entry(code):
    """Target of the MikroTik hotspot login redirect (see mikrotik/hotspot/login.html)."""
    r = g.conn.execute("SELECT * FROM routers WHERE code=? AND enabled=1", (code,)).fetchone()
    if not r:
        abort(404)
    mac = util.norm_mac(request.args.get("mac", ""))
    # every hit may write a session row: strict per device, generous per address (a whole café shares one
    # public IP)
    ip = request.args.get("ip", "")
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
                    for key in ("via", "reservation_id", "reservation_public_id"):
                        if key in g.portal:
                            ctx[key] = g.portal[key]
                # A signed-in session keeps ITS device and destination: anyone can craft a portal link
                # (mac / link-orig are just query args), so a later hit must never rebind this browser to
                # another MAC or rewrite where it was headed. Only fill what the session lacks yet.
                previous_context = g.portal or {}
                for key in ("mac", "orig"):
                    # Presence, not truthiness, defines the signed-in session's authority.
                    # An intentionally empty value must not be filled from an untrusted URL.
                    if key in previous_context:
                        ctx[key] = previous_context[key]
                security.update_session(g.conn, g.cust_token, data=ctx)
            else:
                # nobody is signed in yet: this row only carries the hotspot context, so it lives hours, not
                # days
                set_session("customer", None, cfg.PORTAL_ANON_SESSION_HOURS * 3600, ctx)
    if not allowed:
        abort(429)
    g.portal = ctx
    if g.customer:
        via = (g.portal or {}).get("via")
        if via == "reservation":
            reservation = _reservation_for_session()
            if not reservation:
                abort(403)
            return _reservation_connect_or(reservation)
        if via not in PORTAL_ACCOUNT_LOGIN_METHODS:
            abort(403)
        # A normal customer/voucher session may reconnect using its account entitlements.
        if credits.summary(g.conn, g.customer["id"], r["branch_id"])["usable"]:
            return _auto_connect_or(g.customer, "portal.account")
        return redirect(url_for("portal.account"))
    return redirect(url_for("portal.home"))

def _reset_unclassified_portal_session():
    """Rotate an untrusted legacy session into an anonymous portal session while keeping hotspot context."""
    data = dict(g.portal or {})
    for key in ("via", "reservation_id", "reservation_public_id"):
        data.pop(key, None)
    if g.customer:
        audit.log(
            g.conn,
            "customer.session_reauth_required",
            "account",
            g.customer["id"],
            {"reason": "unclassified_or_unscoped_session"}
        )
    set_session(
        "customer",
        None,
        wy().cfg.PORTAL_ANON_SESSION_HOURS * 3600,
        data,
        replace_token=g.cust_token
    )
    g.customer = None
    g.portal = data


@bp.get("/portal/")
def home():
    """Portal home: valid sessions go to their allowed view; stale/unscoped sessions must sign in again."""
    if g.customer:
        via = (g.portal or {}).get("via")
        if via == "reservation":
            if _reservation_for_session():
                return redirect(url_for("portal.account"))
            _reset_unclassified_portal_session()
        elif via in PORTAL_ACCOUNT_LOGIN_METHODS:
            return redirect(url_for("portal.account"))
        else:
            _reset_unclassified_portal_session()
    mac = g.portal.get("mac")
    return render_template(
        "portal/home.html",
        has_ctx=bool(mac),
        guest_on=guest_svc.enabled(g.conn) and wy().gateway is not None,
        guest_pending=guest_svc.pending_for_device(g.conn, mac, _guest_keys())
    )

def _login_ok(acc, kind_label, extra=None, ttl=None):
    """Finish sign-in with a fresh session; reservation sessions carry only their explicit booking scope."""
    cfg = wy().cfg
    data = dict(g.portal or {})
    data.pop("reservation_id", None)
    data.pop("reservation_public_id", None)
    data["via"] = kind_label
    if extra:
        data.update(extra)
    set_session(
        "customer",
        acc["id"],
        ttl if ttl is not None else cfg.CUSTOMER_SESSION_DAYS * 86400,
        data,
        replace_token=g.cust_token
    )
    g.customer = acc
    g.portal = data
    # actor_name: never the raw phone number (see audit._ctx) — the account name, else the
    # keyed HMAC reference support can recompute from a presented number
    actor_name = audit.customer_actor_name(acc["name"], acc["phone"], cfg)
    audit.log(
        g.conn,
        "customer.login",
        "account",
        acc["id"],
        {"via": kind_label},
        actor={"actor_type": "customer", "actor_id": str(acc["id"]), "actor_name": actor_name}
    )

@bp.post("/portal/reservation-login")
def reservation_login():
    """Sign in with the phone number + the reservation code from the ticket (no password needed). Only a CONFIRMED booking that has not ended counts,
    so an unpaid request or an old code never opens an account. The internet itself still depends on the booking's reserved hours."""
    cfg = wy().cfg
    phone = util.norm_phone(request.form.get("phone", ""))
    if _limited("rl", cfg.LOGIN_RATE, include_ip=False, device_only=True):
        abort(429)
    blocked, delay = security.login_throttle(g.conn, cfg, client_ip(), phone, "reservation")
    if blocked:
        abort(429)
    code = util.ascii_digits(request.form.get("code", "")).strip()[:40]
    row = g.conn.execute("""SELECT a.*,r.contact_phone AS reservation_contact_phone,
                                   r.id AS reservation_id,r.public_id AS reservation_public_id,
                                   r.ends_at AS reservation_ends_at
                            FROM reservations r JOIN accounts a ON a.id=r.account_id
                            WHERE r.public_id=? AND a.status='active'
                            AND r.status IN ('confirmed','checked_in') AND r.ends_at>?""",
                         (code, util.iso())).fetchone() if phone and code else None
    if row and util.norm_phone(row["reservation_contact_phone"] or row["phone"] or "") != phone:
        row = None
    if not row:
        security.login_failed(g.conn, cfg, client_ip(), phone, "reservation")
        security.login_delay(delay)
        if security.login_audit_allowed(g.conn, cfg, client_ip(), "reservation"):
            audit.log(
                g.conn,
                "customer.login_failed",
                "account",
                None,
                {"reason": "reservation_code", "identifier_ref": security.login_audit_ref(cfg, phone, "reservation")}
            )
        flash("شماره یا کد رزرو درست نیست، یا رزرو هنوز قطعی نشده/تمام شده است.", "error")
        return redirect(url_for("portal.home"))
    reservation_ttl = max(
        1, int((util.parse(row["reservation_ends_at"]) - util.now()).total_seconds())
    )
    _login_ok(row, "reservation", {
        "reservation_id": row["reservation_id"],
        "reservation_public_id": row["reservation_public_id"]
    }, ttl=reservation_ttl)
    reservation = _reservation_for_session()
    if not reservation:
        abort(403)
    if not _reservation_internet_ready(reservation, _ctx_router()):
        flash("دسترسی این ورود فقط به همین رزرو محدود است؛ اینترنت در بازهٔ رزرو فعال می‌شود.", "success")
        return redirect(url_for("portal.account"))
    return _reservation_connect_or(reservation)

@bp.post("/portal/login")
def login():
    """Username/password sign-in; phone remains a temporary alias for legacy accounts."""
    cfg = wy().cfg
    identifier = str(request.form.get("username") or request.form.get("phone") or "").strip()
    if _limited("cl", cfg.LOGIN_RATE, include_ip=False, device_only=True):
        abort(429)
    blocked, delay = security.login_throttle(g.conn, cfg, client_ip(), identifier, "customer")
    if blocked:
        abort(429)
    st, acc = accounts.customer_login(
        g.conn, cfg, identifier, request.form.get("password", "")
    )
    if st != "ok":
        security.login_failed(g.conn, cfg, client_ip(), identifier, "customer")
        security.login_delay(delay)
        if security.login_audit_allowed(g.conn, cfg, client_ip(), "customer"):
            audit.log(
                g.conn,
                "customer.login_failed",
                "account",
                None,
                {"reason": "invalid_credentials", "identifier_ref": security.login_audit_ref(cfg, identifier, "customer")}
            )
        flash("نام کاربری یا رمز عبور نادرست است.", "error")
        return redirect(url_for("portal.home"))
    _login_ok(acc, "password")
    if acc["pw_reset_pending"]:
        flash(
            "رمز شما موقت است؛ برای خرج کردن اعتبار پولی، از بخش «تغییر رمز» رمز تازه انتخاب کنید.", "success"
        )
    # one tap less: log in = online
    if credits.summary(g.conn, acc["id"], (_ctx_router() or {"branch_id": None})["branch_id"])["usable"]:
        return _auto_connect_or(acc, "portal.account")
    return redirect(url_for("portal.account"))

@bp.post("/portal/token-login")
def token_login():
    """Voucher flow: a cashier-sold token is both the purchase and the credential. First use creates the voucher account."""
    cfg = wy().cfg
    if _limited("tk", cfg.TOKEN_RATE):
        abort(429)
    code = request.form.get("code", "")
    st, acc = accounts.voucher_login(g.conn, cfg, code)
    if st == "ok":
        _login_ok(acc, "voucher")
    elif st == "suspended":
        # An unauthenticated caller learns only "invalid": saying WHICH state a code is in
        # (used / expired / revoked / suspended) is an oracle for probing other people's codes.
        # The precise reason stays in the audit log. A signed-in customer redeeming a code
        # still sees the specific reason for their own attempt.
        flash("حساب شما مسدود است." if g.customer else "توکن نامعتبر است.", "error")
        return redirect(url_for("portal.home"))
    else:
        try:
            aid, _ = orders.redeem_token(g.conn, cfg, code)
        except orders.OrderError as e:
            audit.log(g.conn, "token.redeem_failed", "token", None, {"reason": str(e)})
            # "busy" is global throttle state (true for ANY code right now), not information about
            # this code, so it stays visible; every code-state reason collapses to "invalid" above.
            flash(
                {
                    "busy": "تلاش‌های ناموفق زیاد بوده؛ چند دقیقه بعد دوباره امتحان کنید.",
                    "used": "این توکن قبلاً استفاده شده است.",
                    "expired": "مهلت استفاده از توکن پایان یافته است.",
                    "revoked": "این توکن باطل شده است."
                }.get(str(e), "توکن نامعتبر است.") if g.customer or str(e) == "busy" else "توکن نامعتبر است.",
                "error"
            )
            return redirect(url_for("portal.home"))
        acc = g.conn.execute("SELECT * FROM accounts WHERE id=?", (aid,)).fetchone()
        _login_ok(acc, "token")
    return _auto_connect_or(acc, "portal.account")

@bp.post("/portal/register")
def register():
    """Create a customer account with a customer-chosen username; phone is optional."""
    cfg = wy().cfg
    username = str(request.form.get("username") or "").strip()
    if _limited("rg", cfg.LOGIN_RATE, username[:40].casefold()):
        abort(429)
    try:
        if not username:
            raise accounts.AccountError("نام کاربری الزامی است.")
        r = _ctx_router()
        aid = accounts.register_customer(
            g.conn,
            cfg,
            request.form.get("name"),
            request.form.get("phone"),
            request.form.get("password"),
            r["branch_id"] if r else None,
            username=username
        )
    except accounts.AccountError as e:
        flash(str(e), "error")
        return redirect(url_for("portal.home"))
    acc = g.conn.execute("SELECT * FROM accounts WHERE id=?", (aid,)).fetchone()
    audit.log(
        g.conn,
        "customer.registered",
        "account",
        aid,
        {},
        actor={"actor_type": "customer", "actor_id": str(aid)}
    )
    _login_ok(acc, "register")
    return redirect(url_for("portal.account"))

@bp.post("/portal/username")
def set_username():
    """Set or change the customer's username after password-based authentication."""
    _need_customer()
    if (
        g.customer["kind"] != "registered"
        or g.portal.get("via") not in ("password", "register")
        or not g.customer["password_hash"]
    ):
        abort(403)
    cfg = wy().cfg
    if _limited("un", cfg.LOGIN_RATE, str(g.customer["id"])):
        abort(429)
    try:
        accounts.set_customer_username(
            g.conn, g.customer["id"], request.form.get("username", ""), request.form.get("password", "")
        )
        g.customer = g.conn.execute("SELECT * FROM accounts WHERE id=?", (g.customer["id"],)).fetchone()
        flash("نام کاربری ذخیره شد.", "success")
    except accounts.AccountError as e:
        flash(str(e), "error")
    return redirect(url_for("portal.account"))


@bp.post("/portal/logout")
def logout():
    """Sign the customer out and drop the cookie."""
    if g.cust_token:
        security.destroy_session(g.conn, g.cust_token)
    g.cookies.append(("customer", None, 0))
    return redirect(url_for("portal.home"))

def _need_customer():
    """Require a full portal session; reservation codes and unclassified legacy sessions are insufficient."""
    if not g.customer:
        abort(redirect(url_for("portal.home")))
    if (g.portal or {}).get("via") not in PORTAL_ACCOUNT_LOGIN_METHODS:
        abort(403)

@bp.get("/portal/account")
def account():
    """Show the full account only to a full session; reservation codes see one booking only."""
    if g.customer and (g.portal or {}).get("via") == "reservation":
        reservation = _reservation_for_session()
        if not reservation:
            abort(403)
        grant = _reservation_grant(reservation)
        router = _ctx_router()
        status_labels = {
            "pending": "در انتظار تأیید",
            "confirmed": "قطعی",
            "checked_in": "در حال استفاده",
            "completed": "پایان‌یافته",
            "cancelled": "لغوشده",
            "rejected": "ردشده",
            "no_show": "عدم حضور"
        }
        return render_template(
            "portal/reservation_access.html",
            reservation=reservation,
            grant=grant,
            status_label=status_labels.get(reservation["status"], "نامشخص"),
            internet_ready=_reservation_internet_ready(reservation, router),
            has_context=bool(router and g.portal.get("mac")),
            now_iso=util.iso()
        )
    _need_customer()
    cfg = wy().cfg
    a = g.customer
    r = _ctx_router()
    bid = r["branch_id"] if r else None
    notes = g.conn.execute(
        "SELECT * FROM notifications WHERE account_id=? AND seen_at IS NULL ORDER BY id", (a["id"],)
    ).fetchall()
    if notes:
        g.conn.execute(
            "UPDATE notifications SET seen_at=? WHERE account_id=? AND seen_at IS NULL", (util.iso(), a["id"])
        )
    mac = g.portal.get("mac")
    online = bool(
        mac
        and g.conn.execute(
            "SELECT 1 FROM sessions WHERE account_id=? AND mac=? AND ended_at IS NULL", (a["id"], mac)
        ).fetchone()
    )
    from urllib.parse import urlparse as _up
    _p = _up(cfg.ZARINPAL_STARTPAY_BASE)
    g.csp_form = f"{_p.scheme}://{_p.netloc}" if _p.scheme in ("http", "https") and _p.netloc else g.csp_form
    return render_template("portal/account.html", summ=credits.summary(g.conn, a["id"], bid),
        grants=g.conn.execute("SELECT * FROM credit_grants WHERE account_id=? AND status='active' ORDER BY (expires_at IS NULL),expires_at,id", (a["id"],)).fetchall(),
                           devices=network.account_devices(g.conn, a["id"]), notes=notes,
                           plans=plans.list_sellable(g.conn, "online", bid) if wy().gateway else [],
                           windows=rsv_internet.windows(g.conn, a["id"]), now_iso=util.iso(),
                           guest_code=(
                               guest_svc.code_for_account(g.conn, cfg, a["id"]) if a["kind"] == "voucher" else None
                           ),
                           wallet_on=wallet_svc.enabled(g.conn) and a["kind"] == "registered",
                           can_set_username=bool(
                               a["kind"] == "registered" and g.portal.get("via") in ("password", "register")
                               and a["password_hash"]
                           ),
                           can_spend=spend_ok(), wal=wallet_svc.balance(g.conn, a["id"]),
                           wal_hist=wallet_svc.history(g.conn, a["id"], 8), kind_fa=wallet_svc.KIND_FA,
                           tab_due=tab_svc.balance(g.conn, a["id"]),
                           can_withdraw=withdrawals.withdrawable(g.conn, a["id"]),
                           open_withdrawal=withdrawals.open_request(g.conn, a["id"]),
                           wd_recent=withdrawals.recent(g.conn, a["id"]), wd_fa=withdrawals.STATUS_FA,
                           wal_min=settings_mod.get(g.conn, "wallet_min_topup"),
                           online_enabled=bool(wy().gateway), has_ctx=bool(r and mac), mac=mac,
                           online=online, net=_net_state(), idem=uuid.uuid4().hex,
                           orders=g.conn.execute("SELECT * FROM orders WHERE account_id=? ORDER BY id DESC LIMIT 8", (a["id"],)).fetchall(),
                           balance_due=tab_svc.balance(g.conn, a["id"]),
                           history=g.conn.execute("SELECT * FROM sessions WHERE account_id=? ORDER BY id DESC LIMIT 8", (a["id"],)).fetchall())

def _do_connect(acc, ip=None):
    """Returns ('ok', result) | ('err', ConnectError). Never fakes success: the router must really accept the login."""
    r = _ctx_router()
    if not r:
        return "err", network.ConnectError("host_mismatch", network.MESSAGES["host_mismatch"])
    # check BEFORE the router is touched: no rotated password, no "connected" audit for a login that cannot
    # happen
    if r["login_mode"] == "form" and not g.portal.get("login_url"):
        return "err", network.ConnectError("login_url_invalid", network.MESSAGES["login_url_invalid"])
    try:
        res = network.connect_device(
            g.conn, wy().cfg, wy().pool.get(r), r, acc, g.portal.get("mac"), ip or g.portal.get("ip")
        )
        return "ok", (res, r)
    except network.ConnectError as e:
        wy().pool.drop(r) if e.code in ("router_down",) else None
        return "err", e

def _net_state(try_connect=True):
    """What THIS device's page should say, asked of the router (not guessed):
    connected | waiting (no usable credit: it is connected by itself when credit arrives) | offline (credit, but not connected) | unknown (not on the guest Wi-Fi / router unreachable)."""
    cfg = wy().cfg
    r = _ctx_router()
    mac = (g.portal or {}).get("mac")
    if not (g.customer and r and mac):
        return "unknown"
    try:
        ad = wy().pool.get(r)
        host = ad.find_host(mac=mac)
        if not host:
            return "unknown"
        if host["authorized"]:
            return "connected"
        if not credits.summary(g.conn, g.customer["id"], r["branch_id"])["usable"]:
            network.note_waiting(g.conn, ad, r, g.customer["id"], mac, host["ip"], "no_credit")
            return "waiting"
    except RouterOSError:
        wy().pool.drop(r)
        return "unknown"
    if (
        try_connect
        and r["login_mode"] == "api"
        and network.is_waiting(g.conn, cfg, g.customer["id"], r["id"], mac)
    ):
        st, _ = _do_connect(g.customer, host["ip"])                         # the person was waiting for credit and it is here now
        if st == "ok":
            return "connected"
    return "offline"

@bp.get("/portal/net-state")
def net_state():
    """Small JSON the full account page polls; reservation-only sessions cannot query account-wide state."""
    if not g.customer:
        return jsonify(state="signed_out"), 401
    if (g.portal or {}).get("via") not in PORTAL_ACCOUNT_LOGIN_METHODS:
        return jsonify(state="reservation_scope"), 403
    if _limited("ns", (300, 600)):
        return jsonify(state="unknown"), 429
    resp = jsonify(state=_net_state())
    resp.headers["Cache-Control"] = "no-store"
    return resp

def _auto_connect_or(acc, fallback):
    """Connect this device right away when the router context is known; on failure or without context go to
    `fallback`."""
    if g.portal.get("mac") and _ctx_router():
        st, res = _do_connect(acc)
        if st == "ok":
            return _connected_response(*res)
        flash(res.message, "error")
    return redirect(url_for(fallback))

def _connected_response(res, router):
    """Answer after a successful connect: in form mode the browser posts the hotspot login form (its origin
    is opened in the CSP), a missing login URL goes back to the account page."""
    if res["mode"] == "form" and res.get("password") and not g.portal.get("login_url"):
        flash("آدرس ورود هات‌اسپات معتبر نیست؛ دوباره به وای‌فای وصل شوید یا به صندوق اطلاع دهید.", "error")
        return redirect(url_for("portal.account"))
    if res["mode"] == "form" and res.get("password") and g.portal.get("login_url"):
        p = urlparse(g.portal["login_url"])
        g.csp_form = f"{p.scheme}://{p.netloc}"
        return render_template(
            "portal/connected.html",
            form=True,
            login_url=g.portal["login_url"],
            hs_user=res["hs_user"],
            hs_pass=res["password"],
            orig=g.portal.get("orig")
        )
    return render_template(
        "portal/connected.html", form=False, orig=g.portal.get("orig"), already=res.get("already")
    )

@bp.post("/portal/reservation-connect")
def reservation_connect():
    """Connect using only the internet grant attached to this session's matching reservation."""
    if not g.customer or (g.portal or {}).get("via") != "reservation":
        abort(403)
    reservation = _reservation_for_session()
    if not reservation:
        abort(403)
    return _reservation_connect_or(reservation)


@bp.post("/portal/connect")
def connect():
    """Connect the signed-in customer's current device to the internet; a full device limit is explained in
    the message."""
    _need_customer()
    st, res = _do_connect(g.customer)
    if st == "ok":
        return _connected_response(*res)
    if res.code == "device_limit":
        flash(res.message + " یکی از دستگاه‌های زیر را قطع کنید.", "error")
        return redirect(url_for("portal.account"))
    flash(res.message, "error")
    return redirect(url_for("portal.account"))

@bp.post("/portal/device/<int:did>/kick")
def kick_device(did):
    """Disconnect one of the customer's own devices to free a slot."""
    _need_customer()
    d = g.conn.execute(
        "SELECT * FROM devices WHERE id=? AND account_id=?", (did, g.customer["id"])
    ).fetchone()
    if not d:
        abort(404)
    network.kick(
        g.conn, wy().cfg, wy().pool, g.customer["id"], mac=d["mac"], reason="customer_replaced_device"
    )
    flash("دستگاه قطع شد.", "success")
    return redirect(url_for("portal.account"))

@bp.post("/portal/password")
def change_password():
    """Change the customer's own password; rate-limited."""
    _need_customer()
    if _limited("pw", wy().cfg.LOGIN_RATE, str(g.customer["id"])):
        abort(429)
    try:
        accounts.change_customer_password(
            g.conn, wy().cfg, g.customer["id"], request.form.get("old", ""), request.form.get("new", ""),
            keep_session_token=g.cust_token
        )
        flash("رمز عبور تغییر کرد.", "success")
    except accounts.AccountError as e:
        flash(str(e), "error")
    return redirect(url_for("portal.account"))

@bp.post("/portal/redeem")
def redeem():
    """Add the credit of a token code to the signed-in customer's account; rate-limited."""
    _need_customer()
    cfg = wy().cfg
    if _limited("tk", cfg.TOKEN_RATE):
        abort(429)
    try:
        orders.redeem_token(g.conn, cfg, request.form.get("code", ""), g.customer)
        queue.enqueue_account_sync(g.conn, g.customer["id"])
        flash("توکن با موفقیت به حساب شما اضافه شد.", "success")
    except orders.OrderError as e:
        audit.log(g.conn, "token.redeem_failed", "account", g.customer["id"], {"reason": str(e)})
        flash(
            {
                "busy": "تلاش‌های ناموفق زیاد بوده؛ چند دقیقه بعد دوباره امتحان کنید.",
                "used": "این توکن قبلاً استفاده شده است.",
                "expired": "مهلت استفاده از توکن پایان یافته است.",
                "revoked": "این توکن باطل شده است."
            }.get(str(e), "توکن نامعتبر است."),
            "error"
        )
    return redirect(url_for("portal.account"))

@bp.post("/portal/buy/<int:plan_id>")
def buy(plan_id):
    """Start an online payment for a plan; needs an active gateway and is rate-limited."""
    _need_customer()
    cfg = wy().cfg
    gw = wy().gateway
    if gw is None:
        flash("پرداخت آنلاین در حال حاضر فعال نیست؛ از صندوق خرید کنید.", "error")
        return redirect(url_for("portal.account"))
    if _limited("by", (10, 300)):
        abort(429)
    r = _ctx_router()
    try:
        order, _ = orders.create_order(g.conn, cfg, channel="online", plan_id=plan_id,
            account_id=g.customer["id"], payment_method="gateway",
                                       discount_code=request.form.get("discount") or None,
                                       branch_id=r["branch_id"] if r else None,
                                       idem_scope=f"acct:{g.customer['id']}", idem_key=(request.form.get("idem") or "")[:64] or None)
        url = pay.start(g.conn, cfg, gw, order, g.customer["phone"])
    except (orders.OrderError, pay.PaymentError) as e:
        flash("ثبت سفارش ممکن نشد: " + str(e), "error")
        return redirect(url_for("portal.account"))
    except (GatewayRejected, GatewayUnavailable) as e:
        g.conn.execute(
            "UPDATE orders SET status='failed' WHERE id=? AND status='awaiting_payment'", (order["id"],)
        )
        audit.log(g.conn, "payment.start_failed", "order", order["id"], {"error": str(e)[:200]})
        flash("اتصال به درگاه پرداخت برقرار نشد؛ دوباره تلاش کنید.", "error")
        return redirect(url_for("portal.account"))
    return redirect(url, 303)

@bp.get("/portal/internet")
def internet_page():
    """Buy internet WITHOUT an account: pick a plan, give a mobile number, pay; this device is connected when the payment is verified."""
    cfg = wy().cfg
    on = guest_svc.enabled(g.conn) and wy().gateway is not None
    r = _ctx_router()
    mac = g.portal.get("mac")
    g.csp_form = gateway_origin(wy().cfg) or g.csp_form
    return render_template("portal/internet.html", on=on, has_ctx=bool(r and mac),
        pending=guest_svc.pending_for_device(g.conn, mac, _guest_keys()),
                           plans=plans.list_sellable(g.conn, "online", r["branch_id"] if r else None) if on else [],
                           idem=uuid.uuid4().hex,
                           phone_required=bool(settings_mod.get(g.conn, "guest_phone_required")))

@bp.post("/portal/internet/buy/<int:plan_id>")
def internet_buy(plan_id):
    """Guest purchase of internet from the hotspot window; needs the gateway, the guest feature, the router
    context and the device."""
    cfg = wy().cfg
    gw = wy().gateway
    r = _ctx_router()
    mac = g.portal.get("mac")
    if gw is None or not guest_svc.enabled(g.conn):
        flash("خرید آنلاین اینترنت فعلاً فعال نیست؛ از صندوق خرید کنید.", "error")
        return redirect(url_for("portal.internet_page"))
    if not (r and mac):
        flash("برای خرید اینترنت باید به وای‌فای کافه وصل باشید.", "error")
        return redirect(url_for("portal.internet_page"))
    if _limited("gi", (6, 600)):
        abort(429)
    claim_key = None
    try:
        phone = guest_svc.clean_phone(g.conn, request.form.get("phone"))
        order, created = orders.create_order(g.conn, cfg, channel="online", plan_id=plan_id,
            account_id=None, kind="token", payment_method="gateway", branch_id=r["branch_id"],
                                             idem_scope=f"guest:{mac}",
                                             idem_key=(request.form.get("idem") or "")[:64] or None)
        guest_row = guest_svc.row_for_order(g.conn, order["id"])
        if guest_row is None:
            # A process may have stopped after creating the idempotent order but before
            # recording its device/capability. Repair that incomplete first-attempt state.
            claim_key = guest_svc.new_key()
            guest_svc.record(
                g.conn, cfg, order, mac=mac, ip=g.portal.get("ip"), router_id=r["id"],
                phone=phone, claim_key=claim_key
            )
        else:
            # On a duplicate POST, reuse the original purchase's capability and contact
            # details. Never rotate the claim key or silently strand the original browser.
            claim_key = guest_svc.claim_key_for_cookie(cfg, guest_row)
            phone = guest_row["phone"] or ""
        url = pay.start(g.conn, cfg, gw, order, phone or None)
    except (guest_svc.GuestError, orders.OrderError, pay.PaymentError) as e:
        flash(str(e), "error")
        return _guest_claim_cookie(redirect(url_for("portal.internet_page")), claim_key, cfg)
    except (GatewayRejected, GatewayUnavailable) as e:
        g.conn.execute(
            "UPDATE orders SET status='failed' WHERE id=? AND status='awaiting_payment'", (order["id"],)
        )
        audit.log(g.conn, "payment.start_failed", "order", order["id"], {"error": str(e)[:200]})
        flash("اتصال به درگاه پرداخت برقرار نشد؛ دوباره تلاش کنید.", "error")
        return _guest_claim_cookie(redirect(url_for("portal.internet_page")), claim_key, cfg)
    return _guest_claim_cookie(redirect(url, 303), claim_key, cfg)

@bp.post("/portal/internet/claim")
def internet_claim():
    """Connect with a purchase that is already paid (the browser did not come back from the bank, or the person left the page)."""
    if _limited("gc", (10, 600)):
        abort(429)
    row = guest_svc.pending_for_device(g.conn, g.portal.get("mac"), _guest_keys())
    if not row:
        flash("خرید پرداخت‌شده‌ای برای این دستگاه پیدا نشد.", "error")
        return redirect(url_for("portal.internet_page"))
    if row["phone"] and util.norm_phone(request.form.get("phone", "")) != row["phone"]:        # the MAC address alone is not a proof (it is visible on open Wi-Fi and can be typed into the entry URL)
        audit.log(g.conn, "guest.claim_refused", "order", row["order_id"], {"reason": "phone"})
        flash("برای اتصال، شمارهٔ موبایلی را که هنگام خرید وارد کردید بنویسید.", "error")
        return redirect(url_for("portal.internet_page"))
    try:
        acc = guest_svc.claim(g.conn, wy().cfg, row)
    except guest_svc.GuestError as e:
        flash(str(e), "error")
        return redirect(url_for("portal.internet_page"))
    _login_ok(acc, "guest")
    return _auto_connect_or(acc, "portal.account")

@bp.post("/portal/buy-wallet/<int:plan_id>")
def buy_wallet(plan_id):
    """Buy an online plan with the customer's credit: no bank, the credit is granted at once (and the device connects if it came through the hotspot)."""
    _need_customer()
    a = g.customer
    if not spend_ok():
        flash("برای خرج کردن اعتبار با شماره و رمز عبور وارد شوید.", "error")
        return redirect(url_for("portal.account"))
    if _limited("bw", (10, 300)):
        abort(429)
    try:
        o, delivered, fresh = orders.pay_from_wallet(
            g.conn, wy().cfg, a, plan_id=plan_id, idem_key=(request.form.get("idem") or "")[:64] or None
        )
    except (orders.OrderError, wallet_svc.WalletError) as e:
        flash(str(e), "error")
        return redirect(url_for("portal.account"))
    if not fresh:
        flash("این خرید قبلاً ثبت شده است.", "success")
        return redirect(url_for("portal.account"))
    queue.enqueue_account_sync(g.conn, a["id"])
    flash("بسته از اعتبار خریداری شد ✓", "success")
    return _auto_connect_or(a, "portal.account")

@bp.post("/portal/wallet/topup")
def wallet_topup():
    """Start an online top-up of the customer's credit (registered customers only, needs the gateway)."""
    _need_customer()
    cfg = wy().cfg
    gw = wy().gateway
    if g.customer["kind"] != "registered":
        flash("اعتبار پولی برای حساب مهمان/توکن در دسترس نیست.", "error")
        return redirect(url_for("portal.account"))
    if gw is None:
        flash("پرداخت آنلاین در حال حاضر فعال نیست؛ از صندوق شارژ کنید.", "error")
        return redirect(url_for("portal.account"))
    if _limited("wt", (6, 600)):
        abort(429)
    try:
        amount = int((request.form.get("amount") or "0").replace(",", "").strip() or 0)
        topup = wallet_svc.create_online_topup(g.conn, cfg, g.customer["id"], amount)
        try:
            url = pay.start_wallet(g.conn, cfg, gw, topup, g.customer["phone"])
        # no bank transaction: release the cap at once
        except BaseException:
            wallet_svc.cancel_unstarted_topup(g.conn, topup["id"])
            raise
    except (ValueError, wallet_svc.WalletError, pay.PaymentError) as e:
        flash(
            "شارژ ممکن نشد: " + (
                str(e) if not isinstance(e, ValueError)
                or isinstance(e, wallet_svc.WalletError) else "مبلغ نامعتبر است."
            ),
            "error"
        )
        return redirect(url_for("portal.account"))
    except (GatewayRejected, GatewayUnavailable):
        flash("اتصال به درگاه پرداخت برقرار نشد؛ دوباره تلاش کنید.", "error")
        return redirect(url_for("portal.account"))
    return redirect(url, 303)

@bp.post("/portal/wallet/withdraw")
def wallet_withdraw():
    """Ask for money out of the credit: the amount is held at once and the staff are alerted."""
    _need_customer()
    if not spend_ok():
        flash("برای برداشت با شماره و رمز عبور وارد شوید.", "error")
        return redirect(url_for("portal.account"))
    if _limited("ww", (5, 600)):
        abort(429)
    try:
        amount = int((request.form.get("amount") or "0").replace(",", "").strip() or 0)
        withdrawals.request(g.conn, wy().cfg, g.customer, amount)
        flash("درخواست شما ثبت شد؛ بعد از بررسی صندوقدار مبلغ را واریز می‌کند.", "ok")
    except (ValueError, withdrawals.WithdrawalError) as e:
        flash(str(e) if isinstance(e, withdrawals.WithdrawalError) else "مبلغ نامعتبر است.", "error")
    return redirect(url_for("portal.account"))

@bp.post("/portal/wallet/pay-tab")
def wallet_pay_tab():
    """Settle the café tab (what the customer owes) from their credit."""
    _need_customer()
    a = g.customer
    if not spend_ok():
        flash("برای خرج کردن اعتبار با شماره و رمز عبور وارد شوید.", "error")
        return redirect(url_for("portal.account"))
    if _limited("wp", (10, 300)):
        abort(429)
    owed, have = tab_svc.balance(g.conn, a["id"]), wallet_svc.balance(g.conn, a["id"])
    amount = min(owed, have)
    if amount <= 0:
        flash("بدهی‌ای برای پرداخت نیست یا اعتبار کافی ندارید.", "error")
        return redirect(url_for("portal.account"))
    try:
        r = tab_svc.collect(g.conn, wy().cfg, account_id=a["id"], amount=amount, method="wallet", staff=None)
        flash(f"از اعتبار پرداخت شد ✓ {r['collected']:,} · مانده بدهی: {r['remaining']:,}", "success")
    except tab_svc.TabError as e:
        flash(str(e), "error")
    return redirect(url_for("portal.account"))

@bp.get("/payment/callback/<gateway>")
def callback(gateway):
    """The bank's return URL: verify the payment, fulfil it and show the result for the order, café order
    or top-up."""
    gw = wy().gateway
    if gw is None or gw.name != gateway:
        abort(404)
    state, order, fulfilled = pay.handle_callback(g.conn, wy().cfg, gw, request.args)
    fp = g.conn.execute(
        "SELECT food_order_id, wallet_topup_id FROM payments WHERE gateway=? AND authority=?",
        (gw.name, request.args.get("Authority", ""))
    ).fetchone()
    if fp and fp["wallet_topup_id"] and order is not None:                           # an online CREDIT TOP-UP: back to the account page
        flash(
            "اعتبار شما شارژ شد ✓" if state == "success"
            else "پرداخت انجام نشد؛ اگر مبلغی کسر شده بانک آن را برمی‌گرداند." if state == "failed"
            else "پرداخت در حال بررسی است؛ چند لحظه بعد صفحه را تازه کنید.",
            "success" if state == "success" else "error"
        )
        return redirect(url_for("portal.account"), 303)
    if fp and fp["food_order_id"] and order is not None:                              # a CAFÉ ORDER payment: back to the order page (number + live status)
        return redirect(
            f"/order/{order['public_id']}?r={ {'success': 'ok', 'failed': 'failed'}.get(state, 'wait') }", 303
        )
    if order is not None and "resource_id" in order.keys():                          # a RESERVATION payment: send the customer back to the website
        p = g.conn.execute(
            "SELECT return_url FROM payments WHERE gateway=? AND authority=?",
            (gw.name, request.args.get("Authority", ""))
        ).fetchone()
        back = p["return_url"] if p else None
        if back:
            from urllib.parse import urlencode
            return redirect(
                back + ("&" if "?" in back else "?") + urlencode(
                    {
                        "rsv": order["public_id"],
                        "result": {"success": "success", "failed": "failed"}.get(state, "pending")
                    }
                ),
                303
            )
        return render_template(
            "portal/payment_result.html", state=state, order=None, reservation=order, same_user=False
        )
    # a GUEST internet purchase (no account)
    if (
        order is not None
        and {"kind", "channel"} <= set(order.keys())
        and order["kind"] == "token"
        and order["channel"] == "online"
    ):
        grow = guest_svc.row_for_order(g.conn, order["id"])
        if state == "success" and grow and grow["code_enc"]:
            try:
                acc = guest_svc.claim(g.conn, wy().cfg, grow)
            except guest_svc.GuestError as e:
                flash(str(e), "error")
                return redirect(url_for("portal.internet_page"))
            _login_ok(acc, "guest")
            flash("پرداخت موفق بود ✓", "success")
            return _auto_connect_or(acc, "portal.account")
        flash(
            "پرداخت انجام نشد؛ اگر مبلغی کسر شده بانک آن را برمی‌گرداند." if state == "failed" else "پرداخت در حال بررسی است؛ چند لحظه بعد دکمهٔ اتصال همین‌جا ظاهر می‌شود.",
            "error" if state == "failed" else "success"
        )
        return redirect(url_for("portal.internet_page"), 303)
    full_customer_session = bool(
        g.customer and (g.portal or {}).get("via") in PORTAL_ACCOUNT_LOGIN_METHODS
    )
    same_user = bool(
        order is not None and full_customer_session and g.customer["id"] == order["account_id"]
    )
    if state == "success" and order is not None:
        queue.enqueue_account_sync(g.conn, order["account_id"])
        if same_user and g.portal.get("mac"):
            st, res = _do_connect(g.customer)      # payment verified -> activate internet on this device right away
            if st == "ok":
                return _connected_response(*res)
    # A reservation or unclassified session must not receive an unrelated customer order reference
    # or use a payment callback to reconnect through the full account.
    limited_session = bool(
        g.customer and (g.portal or {}).get("via") not in PORTAL_ACCOUNT_LOGIN_METHODS
    )
    return render_template(
        "portal/payment_result.html",
        state=state,
        order=None if limited_session else order,
        same_user=same_user,
        limited_session=limited_session
    )

@bp.get("/portal/order/<public_id>")
def order_status(public_id):
    """Status page of one of the signed-in customer's own orders."""
    _need_customer()
    o = g.conn.execute(
        "SELECT * FROM orders WHERE public_id=? AND account_id=?", (public_id, g.customer["id"])
    ).fetchone()
    if not o:
        abort(404)
    p = g.conn.execute(
        "SELECT status,transaction_id,card_pan FROM payments WHERE order_id=? ORDER BY id DESC LIMIT 1",
        (o["id"],)
    ).fetchone()
    return render_template(
        "portal/payment_result.html",
        state={"paid": "success", "failed": "failed", "expired": "failed"}.get(o["status"], "pending"),
        order=o,
        payment=p,
        same_user=True
    )
