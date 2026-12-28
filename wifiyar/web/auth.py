"""Authorization decorators. Every protected view declares its permission; the RBAC test enumerates them."""
import re, sqlite3
from functools import wraps
from flask import g, redirect, url_for, request, abort, render_template, jsonify, current_app
from flask import has_request_context
from .. import rbac, audit, security, util
from . import wy

def _deny(kind, detail):
    """Write an access.denied audit entry for the current route and abort with 403."""
    audit.log(g.conn, "access.denied", "route", request.endpoint, {"path": request.path, "reason": detail})
    abort(403)

def staff_page(perm):
    """HTML pages for staff. 302 to login when anonymous, 403 when the role lacks `perm`."""
    def deco(fn):
        """Wrap a view so it needs a signed-in staff member with the permission."""
        @wraps(fn)
        def inner(*a, **kw):
            """Send anonymous visitors to login, force a password change or 2FA setup when required, 403
            when the role lacks the permission."""
            if not g.staff:
                return redirect(
                    url_for("admin.login", next=request.path if request.method == "GET" else None)
                )
            if g.staff["must_change_password"] and request.endpoint not in ("admin.password", "admin.logout"):
                return redirect(url_for("admin.password"))
            from . import wy
            if (
                g.staff["role"] in wy().cfg.REQUIRE_2FA_ROLES
                and not g.staff["totp_enabled"]
                and request.endpoint not in ("admin.password", "admin.logout", "admin.twofa")
            ):
                return redirect(url_for("admin.twofa"))
            if perm and not rbac.can(g.staff["role"], perm):
                _deny("page", f"role {g.staff['role']} lacks {perm}")
            return fn(*a, **kw)
        inner._perm = perm
        inner._kind = "staff_page"
        return inner
    return deco

_TYPE_ERROR = re.compile(
    r"^'(int|float|bool|list|dict|str)' object has no attribute|argument must be .* not '(int|float|bool|list|dict|str)'|"
    r"not supported between instances of|unsupported operand type|must be str, not|object is not (iterable|subscriptable)|object cannot be interpreted"
)

# JSON fields that hold one piece of text. An object or a list there is never meant: without this check it
# either crashes (a slice, a dict lookup) or str() silently stores "{'a': 1}" as a name or a password.
_TEXT_FIELDS = (
    "name", "username", "identifier", "phone", "password", "totp", "role", "note", "reason", "description",
    "code", "category", "kind", "method", "payment_method", "discount_code", "status", "mac", "system", "ref",
    "ext_ref", "url", "host", "secret_ref", "tls_fingerprint", "hotspot_server", "login_mode", "channel",
    "return_url", "pay_with", "events", "expires_at", "mode", "time_mode", "start_mode",
)

def _container_in_text_field():
    """True when the JSON body puts an object or a list where one piece of text belongs."""
    d = request.get_json(silent=True) if has_request_context() else None
    return isinstance(d, dict) and any(isinstance(d.get(k), (dict, list)) for k in _TEXT_FIELDS)

def _guard(fn):
    """A JSON field of the wrong TYPE (a number or a boolean where text is expected, an object where a number is) is the caller's mistake: 422, not a 500.
    Only errors that are plainly about a builtin value's type are turned into 422 (and logged with the traceback); any other exception still surfaces as a real server error."""
    @wraps(fn)
    def inner(*a, **kw):
        """Run the view; a plain type error caused by a wrongly typed JSON field becomes a 422 answer, any
        other exception is re-raised."""
        if _container_in_text_field():
            return current_app.json_err(422, "invalid_input", "A field has the wrong type")
        try:
            return fn(*a, **kw)
        except (AttributeError, TypeError, sqlite3.ProgrammingError, sqlite3.InterfaceError) as e:
            msg = str(e)
            if isinstance(e, (sqlite3.ProgrammingError, sqlite3.InterfaceError)):
                if "binding parameter" not in msg:
                    raise
            elif not _TYPE_ERROR.search(msg):
                raise
            current_app.logger.warning(
                "wrong field type request_id=%s %s %s: %s",
                g.get("request_id"),
                request.method,
                request.path,
                msg,
                exc_info=True
            )
            return current_app.json_err(422, "invalid_input", "A field has the wrong type")
    return inner

def api(perm=None, scope=None, customer=False, public=False):
    """JSON API. Staff session needs `perm`; API key needs `scope`; customer bearer needs customer=True."""
    def deco(fn):
        """Wrap a JSON view with the staff, API-key and customer-bearer checks of `api` and tag it for the
        RBAC test."""
        fn = _guard(fn)
        @wraps(fn)
        def inner(*a, **kw):
            """Decide who may call: staff role, API-key scope or customer bearer; 401/403 JSON otherwise,
            public views skip the checks."""
            if public:
                return fn(*a, **kw)
            if g.staff:
                if g.staff["must_change_password"]:
                    return current_app.json_err(403, "password_change_required", "Change your password first")
                # the HTML pages send such a role to the 2FA setup page; the JSON API has no such page, so it
                # refuses until 2FA is on
                # (otherwise POST /api/v1/auth/login would give a full session to a role that is required to
                # use 2FA)
                if g.staff["role"] in wy().cfg.REQUIRE_2FA_ROLES and not g.staff["totp_enabled"]:
                    return current_app.json_err(
                        403, "two_factor_required", "Turn on two-step sign-in in the admin panel first"
                    )
                if perm and rbac.can(g.staff["role"], perm):
                    return fn(*a, **kw)
                audit.log(
                    g.conn,
                    "access.denied",
                    "route",
                    request.endpoint,
                    {"path": request.path, "reason": f"role {g.staff['role']} lacks {perm}"}
                )
                return current_app.json_err(403, "forbidden", "Your role does not allow this action")
            if g.api_key:
                import json
                if scope and scope in json.loads(g.api_key["scopes"]):
                    return fn(*a, **kw)
                audit.log(
                    g.conn,
                    "access.denied",
                    "route",
                    request.endpoint,
                    {"path": request.path, "reason": f"api key lacks {scope}"}
                )
                return current_app.json_err(403, "forbidden", "API key scope does not allow this action")
            if g.customer and customer:
                # A password-authenticated portal session or customer Bearer token is a full
                # customer credential. Reservation-code and unclassified legacy sessions are not.
                if (
                    getattr(g, "bearer_customer", False)
                    or (g.portal or {}).get("via") in ("password", "register")
                ):
                    return fn(*a, **kw)
                audit.log(
                    g.conn,
                    "access.denied",
                    "route",
                    request.endpoint,
                    {"path": request.path, "reason": "limited_customer_session"}
                )
                return current_app.json_err(
                    403,
                    "reservation_scope",
                    "This sign-in is limited to its reservation; sign in with your password for customer account access"
                )
            if g.customer:
                return current_app.json_err(
                    403, "forbidden", "Customer credentials cannot access this resource"
                )
            return current_app.json_err(401, "unauthorized", "Authentication required")
        inner._perm, inner._scope, inner._customer, inner._public, inner._kind = (
            perm, scope, customer, public, "api"
        )
        return inner
    return deco

def client_ip():
    """Remote address of the request, empty when unknown."""
    return request.remote_addr or ""

def set_session(kind, subject_id, ttl, data=None, replace_token=None):
    """Create a fresh server-side session (rotating any previous one) and queue its cookie."""
    from . import wy
    if replace_token:
        security.destroy_session(g.conn, replace_token)
    tok = security.create_session(g.conn, kind, subject_id, client_ip(), request.user_agent.string, ttl, data)
    g.cookies.append(("staff" if kind == "staff" else "customer", tok, None if kind == "staff" else ttl))
    if kind == "staff":
        g.staff_token = tok
    else:
        g.cust_token = tok
    return tok

STRONG_LOGINS = ("password", "register")           # signed in with a secret only the customer should know

def spend_ok():
    """May this visitor SPEND customer credit? Only a registered customer who signed in with their password (or just created the account). A reservation code, a paper token or a
    guest purchase code are bearer secrets that get photographed, forwarded and printed - they open the internet they belong to, never the wallet."""
    return bool(g.customer) and g.customer["kind"] == "registered" and (
        g.portal or {}
    ).get("via") in STRONG_LOGINS

def public_page(fn):
    """Mark a view as deliberately public (no permission) so the RBAC test knows it was reviewed."""
    fn._perm = None
    fn._kind = "public"
    return fn
