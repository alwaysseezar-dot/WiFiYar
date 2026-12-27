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
    """Staff login: pair-scoped hard limit and NAT-safe, existence-independent delays."""
    cfg = wy().cfg
    b = body()
    name = str(b.get("username", ""))
    ip = client_ip()
    blocked, delay = security.login_throttle(g.conn, cfg, ip, name, "staff")
    if blocked:
        return err(429, "rate_limited", "Too many attempts")
    st, row = accounts.staff_login(
        g.conn, cfg, name, str(b.get("password", "")), str(b.get("totp", ""))
    )
    if st != "ok":
        security.login_failed(g.conn, cfg, ip, name, "staff")
        security.login_delay(delay)
        if security.login_audit_allowed(g.conn, cfg, ip, "staff"):
            audit.log(
                g.conn,
                "staff.login_failed",
                "staff",
                None,
                {"identifier_ref": security.login_audit_ref(cfg, name, "staff"),
                 "reason": "invalid_credentials"}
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
    """Create a new customer account from a customer-selected username and password."""
    cfg = wy().cfg
    b = body()
    if b.get("website"):
        return err(422, "invalid", "درخواست نامعتبر است.")
    if nat_limited("rg", (10, 3600)):
        return err(429, "rate_limited", "Too many attempts")
    # a wrongly typed field is refused before anything else: `phone: 0` or `false` must not become "no phone"
    if any(
        b.get(k) is not None and not isinstance(b[k], str) for k in ("username", "name", "phone", "password")
    ):
        return err(422, "invalid_input", "A field has the wrong type")
    if not b.get("username"):
        return err(422, "invalid_customer", "نام کاربری، نام و رمز عبور لازم است.")
    try:
        aid = accounts.register_customer(
            g.conn, cfg, b.get("name"), b.get("phone"), b.get("password"), username=b.get("username")
        )
    except accounts.AccountError as e:
        # Existing phone, malformed phone, and other validation failures deliberately share one public shape.
        # This reduces (but cannot eliminate before OTP) phone-existence probing.
        ip_ref = security._login_counter_key(cfg, "register-ip", client_ip())
        failures = security.increment_rate_limit(g.conn, ip_ref, 3600)
        if failures == 25:
            audit.log(
                g.conn, "customer.registration_velocity", "registration", None,
                {"source": "public", "ip_ref": ip_ref, "failed_attempts_per_hour": failures}
            )
        return err(422, "invalid_customer",
                   "اطلاعات ثبت‌نام معتبر نیست یا نام کاربری قابل استفاده نیست. برای ورود یا بازیابی رمز از راهنمای پشتیبانی استفاده کنید.")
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
            "customer": {
                "id": acc["id"], "name": acc["name"],
                "username": acc["username"], "phone": acc["phone"]
            }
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
    if getattr(g, "bearer_customer", False):
        security.destroy_session(g.conn, request.headers.get("Authorization", "")[7:].strip())
    else:
        security.destroy_session(g.conn, g.cust_token)
        g.cookies.append(("customer", None, 0))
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
        plan_id = int(body().get("plan_id", 0))
    except (TypeError, ValueError):
        return err(422, "invalid_input", "plan_id must be a whole number")
    try:
        o, _ = orders.create_order(g.conn, wy().cfg, channel="online",
            plan_id=plan_id, account_id=g.customer["id"], payment_method="gateway",
                                   discount_code=body().get("discount_code"), idem_scope=f"acct:{g.customer['id']}", idem_key=key[:64])
        url = pay.start(g.conn, wy().cfg, gw, o, g.customer["phone"])
    except orders.IdempotencyConflict as e:
        return err(409, "idempotency_conflict", str(e))
    except (orders.OrderError, pay.PaymentError) as e:
        return err(422, "order_failed", str(e))
    except (GatewayRejected, GatewayUnavailable):
        return err(502, "gateway_error", "Payment gateway unavailable")
    return ok({"order": order_dict(o), "payment_url": url}, 201)
