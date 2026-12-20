"""API routes: auth domain."""
from .api import bp
from .api_common import *

# ------------------------------------------------------------------ auth
@bp.get("/csrf")
@api(public=True)
def csrf():
    """The CSRF token for this browser and session, for front ends that cannot read the form field."""
    return ok({"csrf_token": security.csrf_token(wy().cfg.SECRET_KEY, g.anon, g.staff_token or g.cust_token)})

@bp.post("/auth/login")
@api(public=True)
def login():
    """Staff login: rate-limited per IP and per username; a wrong password is audited, success returns the staff session."""
    cfg = wy().cfg
    b = body()
    name = str(b.get("username", ""))
    if security.login_blocked(g.conn, cfg, client_ip(), name):
        return err(429, "rate_limited", "Too many attempts")
    flooded = security.login_flooded(g.conn, cfg, client_ip(), name)
    if flooded:
        security.flooded_login_delay()              # a flood of made-up names: no hashing, same answer and timing
        st, row = "bad", None
    else:
        st, row = accounts.staff_login(
            g.conn, cfg, str(b.get("username", "")), str(b.get("password", "")), str(b.get("totp", ""))
        )
    if st != "ok":
        security.login_failed(g.conn, cfg, client_ip(), name)
        if not flooded:                              # a flood must not also fill the audit log
            audit.log(
                g.conn,
                "staff.login_failed",
                "staff",
                None,
                {"username": str(b.get("username", ""))[:40], "reason": st}
            )
        return err(401, "invalid_credentials", "Invalid username or password")
    set_session("staff", row["id"], cfg.STAFF_ABSOLUTE_H * 3600, replace_token=g.staff_token)
    audit.log(
        g.conn,
        "staff.login",
        "staff",
        row["id"],
        {},
        actor={"actor_type": "staff", "actor_id": str(row["id"]), "actor_name": row["username"]}
    )
    return ok({"id": row["id"], "username": row["username"], "role": row["role"],
        "must_change_password": bool(row["must_change_password"]),
               "csrf_token": security.csrf_token(cfg.SECRET_KEY, g.anon, g.staff_token)})

@bp.post("/auth/logout")
@api(public=True)
def logout():
    """End the staff session."""
    if g.staff:
        audit.log(g.conn, "staff.logout", "staff", g.staff["id"])
    security.destroy_session(g.conn, g.staff_token)
    g.cookies.append(("staff", None, 0))
    return ok({"logged_out": True})

@bp.get("/me")
@api(perm="dashboard.view", scope="health:read", customer=True)
def me():
    """Identify the caller: staff member, API key or customer."""
    if g.staff:
        return ok(
            {
                "type": "staff",
                "id": g.staff["id"],
                "username": g.staff["username"],
                "role": g.staff["role"],
                "permissions": sorted(rbac.ROLES[g.staff["role"]])
            }
        )
    if g.api_key:
        return ok({"type": "api_key", "name": g.api_key["name"], "scopes": json.loads(g.api_key["scopes"])})
    return ok({"type": "customer", "id": g.customer["id"], "name": g.customer["name"]})

# ------------------------------------------------------------------ plans

@bp.post("/customer/login")
@api(public=True)
def c_login():
    """Customer login; returns a bearer token."""
    return _do_customer_login()

@bp.post("/public/login")
@api(public=True)
# same thing under /public: CSRF-exempt + CORS for a static website
def public_login():
    """Customer login for the public website; same handler as /customer/login."""
    return _do_customer_login()

@bp.post("/public/register")
@api(public=True)
def public_register():
    """Self-registration from the website. Only NEW phone numbers: an existing account (e.g. created by the cashier or an earlier guest booking) can never be claimed this way."""
    cfg = wy().cfg
    b = body()
    if b.get("website"):
        return err(422, "invalid", "درخواست نامعتبر است.")
    if nat_limited("rg", (10, 3600)):
        return err(429, "rate_limited", "Too many attempts")
    try:
        aid = accounts.register_customer(g.conn, cfg, b.get("name"), b.get("phone"), b.get("password"))
    except accounts.AccountError as e:
        return err(
            409 if "قبلاً" in str(e) else 422,
            "exists" if "قبلاً" in str(e) else "invalid_customer",
            str(e) + (
                " اگر قبلاً رزرو داده‌اید و رمز ندارید، از کافه بخواهید رمز موقت بدهند." if "قبلاً" in str(
                    e
                ) else ""
            )
        )
    audit.log(
        g.conn,
        "customer.registered",
        "account",
        aid,
        {"via": "site"},
        actor={"actor_type": "customer", "actor_id": str(aid)}
    )
    g.conn.execute("UPDATE accounts SET source='site' WHERE id=?", (aid,))
    acc = g.conn.execute("SELECT * FROM accounts WHERE id=?", (aid,)).fetchone()
    return ok(
        {
            "access_token": _customer_token(acc),
            "token_type": "Bearer",
            "customer": {"id": acc["id"], "name": acc["name"], "phone": acc["phone"]}
        },
        201
    )

@bp.get("/customer/credit")
@api(customer=True)
def c_credit():
    """The signed-in customer's credit summary."""
    if not g.customer:
        return err(403, "forbidden", "customer token required")
    return ok(customer_dict(g.customer, True))

@bp.post("/customer/logout")
@api(customer=True)
def c_logout():
    """Sign this website session out on the server (the site's sign-out button). Other devices stay signed in."""
    if not g.customer:
        return err(403, "forbidden", "customer token required")
    security.destroy_session(g.conn, request.headers.get("Authorization", "")[7:].strip())
    return ok({"logged_out": True})

@bp.post("/customer/redeem")
@api(customer=True)
def c_redeem():
    """Redeem a token code for the signed-in customer; rate-limited per customer."""
    if not g.customer:
        return err(403, "forbidden", "customer token required")
    if nat_limited("tk", wy().cfg.TOKEN_RATE, f"a{g.customer['id']}"):
        return err(429, "rate_limited", "Too many attempts")
    try:
        orders.redeem_token(g.conn, wy().cfg, str(body().get("code", "")), g.customer)
    except orders.OrderError as e:
        return err(429 if str(e) == "busy" else 422, "token_" + str(e), "token cannot be redeemed")
    queue.enqueue_account_sync(g.conn, g.customer["id"])
    return ok({"redeemed": True})

@bp.post("/customer/orders")
@api(customer=True)
def c_order():
    """Start an ONLINE purchase. Returns the gateway URL the app/website must open; completion arrives via the gateway callback."""
    if not g.customer:
        return err(403, "forbidden", "customer token required")
    gw = wy().gateway
    if gw is None:
        return err(503, "payments_unavailable", "Online payment is not configured")
    key = request.headers.get("Idempotency-Key", "").strip()
    if not key:
        return err(400, "idempotency_key_required", "Send an Idempotency-Key header")
    try:
        o, _ = orders.create_order(g.conn, wy().cfg, channel="online",
            plan_id=int(body().get("plan_id", 0)), account_id=g.customer["id"], payment_method="gateway",
                                   discount_code=body().get("discount_code"), idem_scope=f"acct:{g.customer['id']}", idem_key=key[:64])
        url = pay.start(g.conn, wy().cfg, gw, o, g.customer["phone"])
    except orders.IdempotencyConflict as e:
        return err(409, "idempotency_conflict", str(e))
    except (orders.OrderError, pay.PaymentError) as e:
        return err(422, "order_failed", str(e))
    except (GatewayRejected, GatewayUnavailable):
        return err(502, "gateway_error", "Payment gateway unavailable")
    return ok({"order": order_dict(o), "payment_url": url}, 201)

# ================================================================== v5: website integration, tab,
# reservations, policies, accounting links
from .. import settings as settings_mod, telegram as tg
from ..services import reservations as resv, tab as tab_svc, wallet as wallet_svc
import hashlib as _hl

__all__ = [name for name in globals() if not name.startswith('__')]
