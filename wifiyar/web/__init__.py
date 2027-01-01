"""Application factory: builds the Flask app with its request lifecycle (sessions, CSRF, security headers),
template filters and error handlers, and registers the blueprints."""
import json, logging, secrets, time, uuid
from types import SimpleNamespace
from flask import Flask, g, request, jsonify, render_template, session as _unused, abort, make_response
from markupsafe import Markup
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.routing import IntegerConverter, ValidationError
from .. import db, security, util, rbac, audit
from ..config import Config
from ..routers import AdapterPool
from ..payments.zarinpal import Zarinpal
from .helpers import url_netloc

UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}

def build_gateway(cfg):
    """Create the payment gateway named in the config; None when online payments are off, an error for an
    unknown name (there is deliberately no demo gateway)."""
    if cfg.PAYMENT_GATEWAY == "zarinpal":
        return Zarinpal(
            cfg.ZARINPAL_MERCHANT_ID,
            cfg.ZARINPAL_API_BASE,
            cfg.ZARINPAL_STARTPAY_BASE,
            cfg.CURRENCY,
            cfg.GATEWAY_TIMEOUT
        )
    if cfg.PAYMENT_GATEWAY:
        raise RuntimeError(f"unknown PAYMENT_GATEWAY {cfg.PAYMENT_GATEWAY!r}")
    return None   # online payments disabled; there is deliberately NO demo/mock gateway in the product

class SafeIntConverter(IntegerConverter):
    """`<int:x>` in a URL: a number above SQLite's 64-bit INTEGER can never be an id, so it is "not found" (404), not an OverflowError (500)."""
    def to_python(self, value):
        """Reject URL ids above the signed 64-bit limit so SQLite never receives an overflowing number."""
        n = super().to_python(value)
        if n > 2**63 - 1:
            raise ValidationError()
        return n

def create_app(overrides=None, adapter_factory=None, gateway=None, env=None):
    """Build the app: config, router adapter pool and gateway, database migration (with an automatic pre-
    migration backup), hooks, filters, error handlers and blueprints; the arguments let tests inject
    settings, an adapter factory, a gateway and an env."""
    cfg = Config(env=env, **(overrides or {}))
    app = Flask(__name__)
    app.url_map.converters["int"] = SafeIntConverter      # must be set before any route is registered
    app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024
    # Flask's signed cookie is used ONLY for one-shot flash messages (non-sensitive). Auth/CSRF state is
    # server-side.
    app.secret_key = cfg.SECRET_KEY
    app.config.update(
        SESSION_COOKIE_NAME="wy_flash",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SECURE=cfg.COOKIE_SECURE,
        SESSION_COOKIE_SAMESITE="Lax"
    )
    app.jinja_env.auto_reload = False
    app.extensions["wy"] = SimpleNamespace(
        cfg=cfg, pool=AdapterPool(cfg, adapter_factory), gateway=gateway or build_gateway(cfg)
    )
    c = db.connect(cfg.DB_PATH)
    try:
        db.migrate(
            c, before_apply=lambda: __import__("wifiyar.backup", fromlist=["x"]).create(cfg, "pre-migration")
        )
    finally:
        c.close()
    if cfg.TRUSTED_PROXY_HOPS:
        # x_host deliberately NOT trusted: X-Forwarded-Host is whatever the client sent unless the
        # proxy overwrites it (ours now does), and nothing here needs it — request.host comes from
        # the Host header the proxy sets, and absolute links use PUBLIC_BASE_URL. Trusting a
        # client-controlled host would poison request.host (CSRF origin checks compare against it).
        app.wsgi_app = ProxyFix(
            app.wsgi_app,
            x_for=cfg.TRUSTED_PROXY_HOPS,
            x_proto=cfg.TRUSTED_PROXY_HOPS
        )
    logging.getLogger("wifiyar").setLevel(logging.INFO)

    pfx = "__Host-" if cfg.COOKIE_SECURE else ""
    names = {"staff": pfx + "wy_staff", "customer": pfx + "wy_cust", "anon": pfx + "wy_csrf"}
    app.config["COOKIE_NAMES"] = names

    @app.before_request
    def _begin():
        """Per-request setup: open the DB, give the browser an anonymous id, identify the caller (API key
        or customer bearer token, else the staff and customer cookie sessions), then apply the Origin
        check for the public API and CSRF for unsafe methods."""
        g.request_id = uuid.uuid4().hex[:12]
        g.conn = db.connect(cfg.DB_PATH, ensure_wal=False)
        g.cookies = []
        g.csp_form = ""
        g.staff = g.customer = g.api_key = g.portal_sess = None
        g.portal = {}
        g.staff_token = g.cust_token = None
        # Every browser gets a random id cookie. The CSRF token of a visitor who is not signed in (login
        # forms, guest purchases) needs something to bind to; after sign-in the token also binds to the
        # session token.
        g.anon = request.cookies.get(names["anon"]) or ""
        g.device = None
        if not (16 <= len(g.anon) <= 64):
            g.anon = secrets.token_urlsafe(16)
            g.cookies.append(("anon", g.anon, 86400 * 30))
            # A website on ANOTHER origin never sends this cookie, so every one of its requests would look
            # like a new
            # device. It sends its own stable random id in a header instead; that id (never the cookie, never
            # for
            # CSRF) is what the per-device rate limit counts. A caller can always mint new ids, exactly as it
            # can
            # drop the cookie: the per-IP ceiling is what stops that.
            sent = request.headers.get("X-Wifiyar-Device", "")
            if 16 <= len(sent) <= 64 and all(c.isalnum() or c in "-_" for c in sent):
                g.device = "h:" + sent
        g.device = g.device or g.anon
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            tok = auth[7:].strip()
            key = security.authenticate_api_key(g.conn, tok)
            if key:
                g.api_key = key
                if not security.rate_limit(g.conn, f"apikey:{key['id']}", key["per_minute"], 60):
                    abort(429)
                g.conn.execute("UPDATE api_keys SET last_used_at=? WHERE id=?", (util.iso(), key["id"]))
            else:
                s = security.load_session(g.conn, tok, "customer_api")
                if s and s["subject_id"]:
                    a = g.conn.execute(
                        "SELECT * FROM accounts WHERE id=? AND status='active'", (s["subject_id"],)
                    ).fetchone()
                    g.customer = a
                    g.bearer_customer = True
            if not (g.api_key or g.customer):
                return _json_err(401, "unauthorized", "Invalid credentials")
            return
        g.staff_token = request.cookies.get(names["staff"])
        s = security.load_session(g.conn, g.staff_token, "staff", cfg.STAFF_IDLE_MIN * 60)
        if s:
            st = g.conn.execute("SELECT * FROM staff WHERE id=? AND active=1", (s["subject_id"],)).fetchone()
            if st:
                g.staff = st
        g.cust_token = request.cookies.get(names["customer"])
        s = security.load_session(g.conn, g.cust_token, "customer")
        if s:
            g.portal_sess = s
            g.portal = json.loads(s["data"] or "{}")
            if s["subject_id"]:
                a = g.conn.execute(
                    "SELECT * FROM accounts WHERE id=? AND status='active'", (s["subject_id"],)
                ).fetchone()
                g.customer = a
        # The public API is called from the café website (another origin), so a form token cannot be used
        # there. The defence is the Origin header: a browser always names the site that sent a POST, so a
        # request from a foreign site is refused. A request without Origin comes from a program, which has no
        # browser cookies to abuse.
        if request.path.startswith("/api/v1/public/"):
            o = (request.headers.get("Origin") or "").rstrip("/")
            if (
                request.method == "POST"
                and o
                and o not in cfg.SITE_ORIGINS
                and url_netloc(o) != request.host
            ):
                return _json_err(403, "origin_not_allowed", "Origin is not allowed")
        elif request.method in UNSAFE and not _csrf_ok(cfg):
            return _csrf_fail()

    def _csrf_ok(cfg):
        """True when Origin/Referer (if sent) match this host and the submitted CSRF token is valid for
        this session."""
        # Origin/Referer are checked when the browser sends them (a cross-site POST names the other site). The
        # HMAC token is checked as well, so a missing header never skips the check by itself.
        host = request.host
        for h in ("Origin", "Referer"):
            v = request.headers.get(h)
            if v and url_netloc(v) != host:
                return False
        tok = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token") or ""
        return security.csrf_ok(cfg.SECRET_KEY, g.anon, g.staff_token or g.cust_token, tok)
    def _csrf_fail():
        """The 403 answer for a failed CSRF check: JSON under /api/, the error page elsewhere."""
        if request.path.startswith("/api/"):
            return _json_err(403, "csrf", "CSRF token missing or invalid")
        return render_template(
            "error.html", code=403, message="درخواست نامعتبر است (CSRF). صفحه را دوباره بارگذاری کنید."
        ), 403

    @app.context_processor
    def _inject():
        """Template helpers: csrf_field, can(permission), the config, the signed-in staff and customer, and
        the role labels."""
        def csrf_field():
            """Hidden form input carrying the CSRF token of this browser and session."""
            return Markup(
                f'<input type="hidden" name="csrf_token" value="{security.csrf_token(cfg.SECRET_KEY, g.anon, g.staff_token or g.cust_token)}">'
            )
        def can(p):
            """True when the signed-in staff member's role has permission `p`."""
            return bool(g.staff and rbac.can(g.staff["role"], p))
        return dict(csrf_field=csrf_field, can=can, cfg=cfg, staff=g.get("staff"), customer=g.get("customer"),
                    csrf_value=lambda: security.csrf_token(
                        cfg.SECRET_KEY, g.anon, g.staff_token or g.cust_token
                    ),
                    role_labels=rbac.ROLE_LABELS)

    @app.template_filter("money")
    def _money(v):
        """Template filter: an integer with thousands separators."""
        return f"{int(v or 0):,}"
    @app.template_filter("dur")
    def _dur(s):
        """Template filter: seconds as H:MM."""
        s = int(s or 0)
        h, r = divmod(s, 3600)
        m, _ = divmod(r, 60)
        return f"{h}:{m:02d}"
    @app.template_filter("mb")
    def _mb(b):
        """Template filter: bytes as GB (from 1 GB up) or MB."""
        b = int(b or 0)
        return f"{b / 1024 ** 3:.2f} GB" if b >= 1024 ** 3 else f"{b / 1024 ** 2:.1f} MB"
    @app.template_filter("jdt")
    def _jdt(s):
        """Template filter: ISO UTC time as Jalali date plus local time in the configured timezone; '-'
        when empty."""
        if not s:
            return "-"
        from zoneinfo import ZoneInfo
        d = util.parse(s).astimezone(ZoneInfo(cfg.TIMEZONE))
        return f"{util.jdate(d)} {d:%H:%M}"

    @app.template_filter("jtime")
    def _jtime(s):
        """Template filter: ISO UTC time as local HH:MM in the configured timezone; '-' when empty."""
        if not s:
            return "-"
        from zoneinfo import ZoneInfo
        return f"{util.parse(s).astimezone(ZoneInfo(cfg.TIMEZONE)):%H:%M}"

    @app.after_request
    def _after(resp):
        """Queue the cookies, add CORS headers for the configured website origins on the public and
        customer API, and set the security headers (CSP, framing, HSTS on HTTPS) and no-store on private
        areas."""
        for kind, val, age in g.get("cookies", []):
            if val is None:
                resp.delete_cookie(names[kind], path="/")
            else:
                resp.set_cookie(
                    names[kind],
                    val,
                    max_age=age,
                    httponly=True,
                    secure=cfg.COOKIE_SECURE,
                    samesite="Lax",
                    path="/"
                )
        o = (request.headers.get("Origin") or "").rstrip("/")
        if request.path.startswith(("/api/v1/public/",
            "/api/v1/customer/")) and o and o in cfg.SITE_ORIGINS:      # public API + bearer-token customer API (no cookies involved): configured website origins only
            resp.headers["Access-Control-Allow-Origin"] = o
            resp.headers["Vary"] = "Origin"
            resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            resp.headers[
                "Access-Control-Allow-Headers"
            ] = "Content-Type, Idempotency-Key, If-None-Match, Authorization, X-Wifiyar-Device"
            resp.headers["Access-Control-Expose-Headers"] = "ETag"
            resp.headers["Access-Control-Max-Age"] = "600"
        # No inline script or style is allowed, so injected markup cannot run code. The only extra form target
        # is g.csp_form, set by the few pages that must post to the bank or to the router's hotspot login.
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        resp.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        resp.headers.setdefault(
            "Content-Security-Policy",
            f"default-src 'self'; img-src 'self' data:; script-src 'self'; style-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self' {g.get('csp_form', '')}"
        )
        if request.is_secure:
            resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        # Pages with money, accounts or session state must never be served from a browser or proxy cache.
        if request.path.startswith(("/admin", "/api", "/portal", "/payment", "/order")):
            resp.headers["Cache-Control"] = "no-store"
        resp.headers["X-Request-Id"] = g.get("request_id", "")
        return resp

    @app.teardown_request
    def _end(exc):
        """Close the request's database connection."""
        c = g.pop("conn", None)
        if c is not None:
            c.close()

    def _json_err(code, ecode, msg): 
        """JSON error body {error: {code, message}} with the given HTTP status."""
        r = jsonify({"error": {"code": ecode, "message": msg}})
        r.status_code = code
        return r
    app.json_err = _json_err
    for code, msg in (
        (403, "دسترسی به این بخش مجاز نیست."),
        (404, "صفحه پیدا نشد."),
        (405, "روش درخواست مجاز نیست."),
        (429, "تعداد درخواست‌ها زیاد است؛ کمی بعد تلاش کنید."),
        (413, "حجم درخواست زیاد است.")
    ):
        def h(e, code=code, msg=msg):
            """Error handler for one status code: JSON under /api/, the Persian error page elsewhere."""
            if request.path.startswith("/api/"):
                return _json_err(
                    code,
                    {
                        403: "forbidden",
                        404: "not_found",
                        405: "method_not_allowed",
                        429: "rate_limited",
                        413: "too_large"
                    }[code],
                    msg
                )
            return render_template("error.html", code=code, message=msg), code
        app.register_error_handler(code, h)
    @app.errorhandler(500)
    def _e500(e):
        """Log the exception with the request id and answer with a generic error that shows only that id."""
        app.logger.exception("unhandled error request_id=%s", g.get("request_id"))
        if request.path.startswith("/api/"):
            return _json_err(500, "internal_error", f"Internal error (request {g.get('request_id')})")
        return render_template(
            "error.html", code=500, message=f"خطای داخلی رخ داد. شناسه: {g.get('request_id')}"
        ), 500

    @app.errorhandler(OverflowError)
    def _overflow(e):
        """A number in the request is too large to store (e.g. 10**30 as an amount or an id): a bad request, not a server error."""
        app.logger.warning(
            "number out of range request_id=%s error_type=%s",
            g.get("request_id"),
            type(e).__name__
        )
        if request.path.startswith("/api/"):
            return _json_err(422, "invalid_input", "A number is out of the allowed range")
        return render_template(
            "error.html", code=400, message="یکی از عددهای واردشده خارج از محدودهٔ مجاز است."
        ), 400

    from .portal import bp as portal_bp
    from .admin import bp as admin_bp
    from .api import bp as api_bp
    from .system import bp as system_bp
    from .order import bp as order_bp
    from .kitchen import bp as kitchen_bp
    from .seats import bp as seats_bp
    from . import floor  # noqa: F401  (adds /admin/floor to the seats blueprint)
    for b in (portal_bp, admin_bp, api_bp, system_bp, order_bp, kitchen_bp, seats_bp):
        app.register_blueprint(b)
    return app

def wy(): 
    """The running app's shared objects: config (cfg), router adapter pool (pool) and payment gateway
    (gateway)."""
    from flask import current_app
    return current_app.extensions["wy"]
