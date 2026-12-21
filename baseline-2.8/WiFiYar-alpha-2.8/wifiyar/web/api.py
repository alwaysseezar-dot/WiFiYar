"""Central JSON API v1 - the single backend for the admin UI, website, mobile app and accounting software.
Auth: staff session cookie (+X-CSRF-Token), API key (Authorization: Bearer wyk_...), or customer bearer token."""
import json, re
from flask import Blueprint, g, jsonify, request, current_app
from .. import util, security, audit, rbac, backup, health, webhooks, routers as routers_mod
from ..db import tx
from ..services import accounts, credits, ledger, network, orders, plans, reports, shifts
from ..payments import service as pay
from ..payments.base import GatewayRejected, GatewayUnavailable
from ..sync import queue, reconcile
from .auth import api, client_ip, set_session
from . import wy

bp = Blueprint("api", __name__, url_prefix="/api/v1")

def ok(data=None, status=200, **extra):
    """JSON success envelope {data, ...} with the given HTTP status."""
    r = jsonify({"data": data, **extra})
    r.status_code = status
    return r
def err(code, ecode, msg, **extra):
    """JSON error answer: HTTP status `code`, machine-readable `ecode` and a human message."""
    return current_app.json_err(code, ecode, msg)
def body():
    """The JSON request body as a dict; invalid JSON or a non-object gives an empty dict."""
    d = request.get_json(silent=True)
    return d if isinstance(d, dict) else {}
_TRUE, _FALSE = {"true", "1", "yes", "on"}, {"false", "0", "no", "off", ""}
class BadFlag(ValueError):
    pass
def flag(b, key, default=False):
    """Strict boolean from a JSON body. A missing key gives the default; an explicit null is rejected. Accepts true/false, 0/1 and the strings true/false/1/0/yes/no/on/off; anything else is rejected (bool("false") would be True)."""
    if key not in b:
        return default
    v = b[key]
    if isinstance(v, bool):
        return v
    if isinstance(v, int) and v in (0, 1):
        return bool(v)
    if isinstance(v, str):
        t = v.strip().lower()
        if t in _TRUE:
            return True
        if t in _FALSE:
            return False
    raise BadFlag(f"'{key}' must be true or false")
def nat_limited(key, rate, ident=None):
    """True when this request is over budget. NAT-safe: in a cafe every customer reaches the API through the SAME public IP, so the strict budget is per device
    (anonymous cookie) and per identifier (phone / customer id); the per-IP budget is only a generous flood ceiling (30x). Same idea as portal._limited."""
    n, w = rate
    if not security.rate_limit(g.conn, f"{key}:d:{g.anon}", n, w):
        return True
    if ident and not security.rate_limit(g.conn, f"{key}:i:{ident}", n, w):
        return True
    return not security.rate_limit(g.conn, f"{key}:ip:{client_ip()}", n * 30, w)
def branch_scope():
    """Branch id of the signed-in staff member; None for all branches and for non-staff callers."""
    return g.staff["branch_id"] if g.staff else None
def page_args(default=100):
    """Read after_id and limit (1 to 500) from the query string for cursor paging; unreadable numbers give
    the defaults."""
    try:
        return max(0, int(request.args.get("after_id", 0))), max(
            1, min(500, int(request.args.get("limit", default)))
        )
    except ValueError:
        return 0, default

def order_dict(o):
    """JSON shape of an order together with its payments."""
    pays = g.conn.execute(
        "SELECT gateway,authority,status,transaction_id,card_pan FROM payments WHERE order_id=? ORDER BY id",
        (o["id"],)
    ).fetchall()
    return {"id": o["id"], "public_id": o["public_id"], "account_id": o["account_id"],
        "channel": o["channel"], "kind": o["kind"], "status": o["status"],
            "plan": json.loads(o["plan_snapshot"])["name"], "plan_id": o["plan_id"],
            "quantity": o["quantity"], "list_amount": o["list_amount"],
            "discount_amount": o["discount_amount"],
            "amount": o["amount"], "refunded_amount": o["refunded_amount"], "currency": o["currency"],
            "payment_method": o["payment_method"], "staff_id": o["staff_id"],
            "branch_id": o["branch_id"], "created_at": o["created_at"], "paid_at": o["paid_at"],
            "payments": [dict(p) for p in pays]}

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
def plan_dict(p):
    """A plan row as a plain dict."""
    return {k: p[k] for k in p.keys()}
@bp.get("/public/plans")
@api(public=True)
def public_plans():
    """Public price list: the plans a customer may buy, with limits and price (no internal fields)."""
    return ok(
        [
            {
                k: p[k] for k in (
                    "id",
                    "code",
                    "name",
                    "description",
                    "price",
                    "time_seconds",
                    "data_bytes",
                    "validity_seconds",
                    "down_kbps",
                    "up_kbps",
                    "devices"
                )
            } for p in plans.list_sellable(g.conn, "online")
        ],
        currency=wy().cfg.CURRENCY
    )
@bp.get("/plans")
@api(perm="plans.view", scope="plans:read")
def plans_list():
    """All plans in display order."""
    return ok([plan_dict(p) for p in g.conn.execute("SELECT * FROM plans ORDER BY sort_order,id")])
@bp.post("/plans")
@api(perm="plans.manage", scope="plans:write")
def plans_create():
    """Create a plan (audited); invalid data gives 422."""
    try:
        with tx(g.conn):
            pid = plans.create(g.conn, body())
            audit.log(g.conn, "plan.created", "plan", pid, body())
    except plans.PlanError as e:
        return err(422, "invalid_plan", str(e))
    return ok({"id": pid}, 201)
@bp.patch("/plans/<int:pid>")
@api(perm="plans.manage", scope="plans:write")
def plans_update(pid):
    """Update a plan (audited); invalid data gives 422."""
    try:
        with tx(g.conn):
            plans.update(g.conn, pid, body())
            audit.log(g.conn, "plan.updated", "plan", pid, body())
    except plans.PlanError as e:
        return err(422, "invalid_plan", str(e))
    return ok({"id": pid})
@bp.post("/discounts")
@api(perm="discounts.manage", scope="plans:write")
def discounts_create():
    """Create a discount (audited); invalid data gives 422."""
    try:
        with tx(g.conn):
            did = plans.create_discount(g.conn, body())
            audit.log(g.conn, "discount.created", "discount", did, body())
    except (plans.PlanError, KeyError, ValueError) as e:
        return err(422, "invalid_discount", str(e))
    return ok({"id": did}, 201)

# ------------------------------------------------------------------ customers / sessions / devices
def customer_dict(a, detail=False):
    """A customer as the API shows it, with credit and open balance; detail=True adds grants, devices, sessions and orders."""
    d = {
        "id": a["id"],
        "kind": a["kind"],
        "name": a["name"],
        "phone": a["phone"],
        "status": a["status"],
        "branch_id": a["branch_id"],
        "created_at": a["created_at"],
        "ext_ref": a["ext_ref"]
    }
    d["credit"] = credits.summary(g.conn, a["id"])
    d["balance_due"] = g.conn.execute(
        "SELECT COALESCE(SUM(amount-paid_amount),0) b FROM charges WHERE account_id=? AND status='open'",
        (a["id"],)
    ).fetchone()["b"]
    if detail:
        d["grants"] = [
            dict(x) for x in g.conn.execute(
                "SELECT * FROM credit_grants WHERE account_id=? ORDER BY id DESC LIMIT 50", (a["id"],)
            )
        ]
        d["devices"] = [dict(x) for x in network.account_devices(g.conn, a["id"])]
        d["sessions"] = [
            dict(x) for x in g.conn.execute(
                "SELECT * FROM sessions WHERE account_id=? ORDER BY id DESC LIMIT 30", (a["id"],)
            )
        ]
        d["orders"] = [
            order_dict(o) for o in g.conn.execute(
                "SELECT * FROM orders WHERE account_id=? ORDER BY id DESC LIMIT 30", (a["id"],)
            )
        ]
    return d
@bp.get("/customers")
@api(perm="customers.view", scope="customers:read")
def customers_list():
    """Customers searchable by phone or name, limited to the caller's branch."""
    q = request.args.get("q", "").strip()
    bs = branch_scope()
    sql = "SELECT * FROM accounts WHERE 1=1"
    p = []
    if q:
        sql += " AND (phone LIKE ? OR name LIKE ?)"
        p += [f"%{q}%", f"%{q}%"]
    if bs is not None:
        sql += " AND (branch_id IS NULL OR branch_id=?)"
        p.append(bs)
    return ok([customer_dict(a) for a in g.conn.execute(sql + " ORDER BY id DESC LIMIT 100", p)])
@bp.post("/customers")
@api(perm="customers.manage", scope="customers:write")
def customers_create():
    """Create a walk-in customer from a name and a phone number."""
    b = body()
    try:
        with tx(g.conn):
            aid, new = accounts.create_walkin(g.conn, b.get("name"), b.get("phone"), branch_scope())
            if new:
                audit.log(g.conn, "customer.created", "account", aid, {"phone": b.get("phone")})
    except accounts.AccountError as e:
        return err(422, "invalid_customer", str(e))
    return ok({"id": aid, "created": new}, 201 if new else 200)
@bp.get("/customers/<int:aid>")
@api(perm="customers.view", scope="customers:read")
def customers_get(aid):
    """One customer with details, or 404."""
    a = g.conn.execute("SELECT * FROM accounts WHERE id=?", (aid,)).fetchone()
    return ok(customer_dict(a, True)) if a else err(404, "not_found", "customer not found")
@bp.post("/customers/<int:aid>/status")
@api(perm="customers.manage", scope="customers:write")
def customers_status(aid):
    """Change a customer's status and queue the router sync; suspending also disconnects them."""
    try:
        accounts.set_customer_status(g.conn, aid, body().get("status"))
    except accounts.AccountError as e:
        return err(422, "invalid", str(e))
    queue.enqueue_account_sync(g.conn, aid)
    if body().get("status") == "suspended":
        network.kick(g.conn, wy().cfg, wy().pool, aid, reason="suspended")
    return ok({"id": aid, "status": body().get("status")})
@bp.post("/customers/<int:aid>/password")
@api(perm="customers.reset_password")
def customers_password(aid):
    """Set a temporary password for a customer (needs customers.reset_password)."""
    try:
        accounts.reset_customer_password(g.conn, wy().cfg, aid, str(body().get("password", "")))
    except accounts.AccountError as e:
        return err(422, "invalid", str(e))
    return ok({"id": aid, "reset": True})
@bp.post("/customers/<int:aid>/credit")
@api(perm="credit.adjust")
def customers_credit(aid):
    """Give a customer a plan's credit by hand; plan_id and note are required."""
    b = body()
    p = g.conn.execute("SELECT * FROM plans WHERE id=?", (b.get("plan_id"),)).fetchone()
    if not p or not (b.get("note") or "").strip():
        return err(422, "invalid", "plan_id and note are required")
    gid = accounts.adjust_credit(g.conn, aid, plans.snapshot(p), b["note"], g.staff["id"])
    queue.enqueue_account_sync(g.conn, aid)
    return ok({"grant_id": gid}, 201)
@bp.get("/sessions")
@api(perm="sessions.view", scope="sessions:read")
def sessions_list():
    """The newest 200 sessions; only online ones unless active=0."""
    sql = "SELECT s.*,a.name,a.phone,r.code router FROM sessions s JOIN accounts a ON a.id=s.account_id JOIN routers r ON r.id=s.router_id WHERE 1=1"
    if request.args.get("active", "1") == "1":
        sql += " AND s.ended_at IS NULL"
    return ok([dict(s) for s in g.conn.execute(sql + " ORDER BY s.id DESC LIMIT 200")])
@bp.post("/customers/<int:aid>/kick")
@api(perm="sessions.kick")
def customers_kick(aid):
    """Disconnect a customer's sessions, or only one device when `mac` is given."""
    network.kick(
        g.conn,
        wy().cfg,
        wy().pool,
        aid,
        mac=util.norm_mac(body().get("mac", "")) or None,
        reason="staff_kick"
    )
    return ok({"kicked": True})
@bp.post("/devices/<int:did>/block")
@api(perm="devices.manage")
def device_block(did):
    """Block or unblock a device; 404 for an unknown device, 422 for a bad flag."""
    d = g.conn.execute("SELECT * FROM devices WHERE id=?", (did,)).fetchone()
    if not d:
        return err(404, "not_found", "device not found")
    try:
        blocked = flag(body(), "blocked", True)
    except BadFlag as e:
        return err(422, "invalid", str(e))
    g.conn.execute("UPDATE devices SET blocked=? WHERE id=?", (int(blocked), did))
    audit.log(g.conn, "device.blocked" if blocked else "device.unblocked", "device", did, {"mac": d["mac"]})
    if blocked:
        network.kick(g.conn, wy().cfg, wy().pool, d["account_id"], mac=d["mac"], reason="device_blocked")
    return ok({"id": did, "blocked": blocked})

# ------------------------------------------------------------------ sales / orders / tokens / refunds
@bp.post("/sales")
@api(perm="sales.create", scope="orders:write")
def sales_create():
    """Cashier / back-office sale of time/data (credit to a customer) or of tokens. Idempotency-Key header is REQUIRED."""
    key = request.headers.get("Idempotency-Key", "").strip()
    if not key or len(key) > 64:
        return err(400, "idempotency_key_required", "Send an Idempotency-Key header (<=64 chars)")
    b = body()
    staff = g.staff
    if staff is None:
        staff = g.conn.execute(
            "SELECT * FROM staff WHERE role='owner' AND active=1 ORDER BY id LIMIT 1"
        ).fetchone()
    kind = b.get("kind", "credit")
    aid = b.get("account_id")
    try:
        if kind == "credit" and not aid and b.get("phone"):
            aid, _ = accounts.create_walkin(g.conn, b.get("name"), b.get("phone"), staff["branch_id"])
        o, delivered, created = orders.sell_at_cashier(g.conn, wy().cfg, staff,
            plan_id=int(b.get("plan_id", 0)), payment_method=b.get("payment_method", "cash"), kind=kind,
                                                       account_id=aid, quantity=int(b.get("quantity", 1)),
                                                       discount_code=b.get("discount_code"),
                                                       redeem_days=(
                                                           int(b["redeem_days"])
                                                           if b.get("redeem_days") not in (None, "") else None
                                                       ),
                                                       idem_key=(f"api:{g.api_key['id']}:" if g.api_key else "") + key,
                                                       note=b.get("note"))
    except orders.IdempotencyConflict as e:
        return err(409, "idempotency_conflict", str(e))
    except (orders.OrderError, ValueError) as e:
        return err(422, "invalid_sale", str(e))
    if aid and kind == "credit":
        queue.enqueue_account_sync(g.conn, aid)
    out = order_dict(o)
    out["replayed"] = not created
    # raw codes: returned ONCE, never stored or re-shown
    if delivered["tokens"]:
        out["tokens"] = delivered["tokens"]
    return ok(out, 201 if created else 200)
@bp.get("/orders")
@api(perm="sales.view", scope="orders:read")
def orders_list():
    """Orders after `after_id`, filterable by status, channel and kind."""
    after, limit = page_args()
    sql = "SELECT * FROM orders WHERE id>?"
    p = [after]
    for col in ("status", "channel", "kind"):
        if request.args.get(col):
            sql += f" AND {col}=?"
            p.append(request.args[col])
    bs = branch_scope()
    if bs is not None:
        sql += " AND branch_id=?"
        p.append(bs)
    # cashiers see only their own sales
    if g.staff and not rbac.can(g.staff["role"], "sales.view_all"):
        sql += " AND staff_id=?"
        p.append(g.staff["id"])
    rows = g.conn.execute(sql + " ORDER BY id LIMIT ?", (*p, limit)).fetchall()
    return ok([order_dict(o) for o in rows], next_after_id=rows[-1]["id"] if rows else after)
@bp.get("/orders/<int:oid>")
@api(perm="sales.view", scope="orders:read")
def orders_get(oid):
    """One order; staff without sales.view_all see only their own, anything else is a 404."""
    o = g.conn.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
    if (
        not o
        or (g.staff and not rbac.can(g.staff["role"], "sales.view_all") and o["staff_id"] != g.staff["id"])
    ):
        return err(404, "not_found", "order not found")
    return ok(order_dict(o))
@bp.post("/orders/<int:oid>/correct")
@api(perm="sales.correct")
def orders_correct(oid):
    """Correct a completely unused sale (reason, optional new_plan_id for a pass without an account); 422 when refused."""
    b = body()
    new_plan = b.get("new_plan_id")
    if new_plan is not None:
        if (
            isinstance(new_plan, bool)
            or not (isinstance(new_plan, int) or (isinstance(new_plan, str) and new_plan.strip().isdigit()))
        ):
            return err(422, "invalid", "new_plan_id must be a whole number")
        new_plan = int(new_plan)
    try:
        out = orders.correct_sale(g.conn, wy().cfg, oid, b.get("reason", ""), g.staff, new_plan)
    except orders.OrderError as e:
        return err(422, "correct_failed", str(e))
    for a in out["accounts"]:
        queue.enqueue_account_sync(g.conn, a)
        network.kick(g.conn, wy().cfg, wy().pool, a, reason="refund")
    return ok(
        {"accounts_affected": out["accounts"], "new_order_id": out["order"]["id"] if out["order"] else None},
        201
    )

@bp.get("/tokens")
@api(perm="tokens.view", scope="tokens:read")
def tokens_list():
    """The latest 300 tokens; never the code or its hash."""
    rows = g.conn.execute(
        "SELECT id,public_no,plan_id,status,redeem_by,account_id,redeemed_at,order_id,batch_id,created_at FROM tokens ORDER BY id DESC LIMIT 300"
    ).fetchall()
    return ok([dict(r) for r in rows])      # never includes code or code_hash
@bp.post("/tokens/<int:tid>/revoke")
@api(perm="tokens.revoke")
def tokens_revoke(tid):
    """Revoke a token with a reason."""
    try:
        orders.revoke_token(g.conn, tid, body().get("reason", ""), g.staff)
    except orders.OrderError as e:
        return err(422, "invalid", str(e))
    return ok({"id": tid, "status": "revoked"})

@bp.get("/shift/current")
@api(perm="shifts.close")
def shift_current():
    """The caller's open cash shift; a cashier gets it without the expected cash (blind count)."""
    sh = shifts.get_open(g.conn, shifts.drawer_of(g.staff))
    if not sh:
        return ok({"open": False})
    sm = shifts.summary(g.conn, sh)
    sm.pop("movements")
    return ok(sm if rbac.can(g.staff["role"], "shifts.view_all") else shifts.blind(sm))        # a cashier never sees the expected cash before counting
@bp.post("/shift/open")
@api(perm="shifts.close")
def shift_open():
    """Open a cash shift with the opening cash."""
    try:
        s = shifts.open_shift(g.conn, wy().cfg, g.staff, body().get("opening_cash"), body().get("note", ""))
    except shifts.ShiftError as e:
        return err(422, "shift_failed", str(e))
    return ok({"id": s["id"], "opened_at": s["opened_at"], "opening_cash": s["opening_cash"]}, 201)
@bp.post("/shift/cash")
@api(perm="shifts.close")
def shift_cash():
    """Record a cash movement in the open shift (kind, amount, reason)."""
    try:
        mid = shifts.cash_move(
            g.conn, g.staff, body().get("kind"), body().get("amount"), body().get("reason")
        )
    except shifts.ShiftError as e:
        return err(422, "shift_failed", str(e))
    return ok({"id": mid}, 201)
@bp.post("/shift/close")
@api(perm="shifts.close")
def shift_close():
    """Close the caller's shift with the counted cash and a note."""
    try:
        s = shifts.close(
            g.conn,
            wy().cfg,
            g.staff,
            body().get("counted_cash"),
            body().get("note", ""),
            body().get("counted_pos"),
            body().get("counted_transfer")
        )
    except (shifts.ShiftError, ValueError, TypeError) as e:
        return err(422, "shift_failed", str(e))
    return ok(
        {k: s[k] for k in s.keys() if k not in ("last_order_id", "last_refund_id", "last_collection_id")}
    )
@bp.post("/shifts/<int:sid>/force-close")
@api(perm="shifts.manage")
def shift_force_close(sid):
    """A manager closes a shift by id with the counted cash and a note."""
    try:
        s = shifts.close(
            g.conn,
            wy().cfg,
            g.staff,
            body().get("counted_cash"),
            body().get("note", ""),
            None,
            None,
            forced=True,
            shift_id=sid
        )
    except (shifts.ShiftError, ValueError, TypeError) as e:
        return err(422, "shift_failed", str(e))
    return ok({"id": s["id"], "difference": s["difference"], "forced": True})
@bp.get("/shifts")
@api(perm="shifts.view_all")
def shifts_list():
    """Cash shifts of the caller's branch (needs shifts.view_all)."""
    return ok([dict(s) for s in shifts.list_shifts(g.conn, None, branch_scope())])

# ------------------------------------------------------------------ reports / accounting
def _rep(fn):
    """Run a report function for the start/end query range; a bad range is a 422."""
    try:
        return ok(fn(g.conn, wy().cfg, request.args.get("start"), request.args.get("end"), branch_scope()))
    except ValueError as e:
        return err(422, "invalid_range", str(e))
@bp.get("/reports/sales")
@api(perm="reports.view", scope="reports:read")
def rep_sales():
    """Sales report."""
    return _rep(reports.sales)
@bp.get("/reports/usage")
@api(perm="reports.view", scope="reports:read")
def rep_usage():
    """Usage report for the start/end range."""
    return _rep(reports.usage)
@bp.get("/reports/peak-hours")
@api(perm="reports.view", scope="reports:read")
def rep_peak():
    """Peak-hours report for the start/end range."""
    return _rep(reports.peak_hours)
@bp.get("/reports/liability")
@api(perm="reports.view", scope="reports:read")
def rep_liab():
    """Liability report for the caller's branch."""
    return ok(reports.liability(g.conn, wy().cfg, branch_scope()))
@bp.get("/accounting/chart")
@api(perm="accounting.view", scope="accounting:read")
def acc_chart():
    """The chart of accounts (code, name, type)."""
    return ok([{"code": k, "name": v[0], "type": v[1]} for k, v in ledger.CHART.items()])
@bp.get("/accounting/journal")
@api(perm="accounting.view", scope="accounting:read")
def acc_journal():
    """Ledger journal after `after_id`; poll with next_after_id for a lossless incremental export."""
    after, limit = page_args(500)
    rows = ledger.journal(g.conn, after, limit)
    return ok(rows, next_after_id=rows[-1]["id"] if rows else after)   # poll with after_id=<next_after_id>: lossless incremental sync
@bp.get("/accounting/trial-balance")
@api(perm="accounting.view", scope="accounting:read")
def acc_tb():
    """Trial balance for the start/end range; a bad range is a 422."""
    try:
        lo, hi, s, e = reports.day_range(wy().cfg, request.args.get("start"), request.args.get("end"))
    except ValueError as ex:
        return err(422, "invalid_range", str(ex))
    return ok(ledger.trial_balance(g.conn, lo, hi), start=s, end=e)
@bp.post("/webhooks")
@api(perm="webhooks.manage")
def wh_create():
    """Create a webhook endpoint; invalid input gives 422."""
    b = body()
    try:
        with tx(g.conn):
            wid, secret = webhooks.create_endpoint(
                g.conn, wy().cfg, b.get("name", "endpoint"), b.get("url", ""), b.get("events", "*")
            )
    except ValueError as e:
        return err(422, "invalid", str(e))
    return ok({"id": wid, "signing_secret": secret}, 201)
@bp.get("/webhooks")
@api(perm="webhooks.manage")
def wh_list():
    """Webhook endpoints without their secrets."""
    return ok(
        [
            {
                k: w[k] for k in ("id", "name", "url", "events", "active")
            } for w in g.conn.execute("SELECT * FROM webhook_endpoints")
        ]
    )

# ------------------------------------------------------------------ routers / health / audit / ops
@bp.get("/routers")
@api(perm="routers.view")
def routers_list():
    """Routers in their public view (no secrets)."""
    return ok([routers_mod.public_view(r) for r in g.conn.execute("SELECT * FROM routers ORDER BY id")])
@bp.post("/routers")
@api(perm="routers.manage")
def routers_create():
    """Register a router. The password is stored encrypted and never echoed; env:/file: secret references are refused here."""
    b = body()
    sref = b.get("secret_ref")
    # env:/file: references make the SERVER read its own environment or any file: only the command line may
    # set those
    if sref and not str(sref).startswith("enc:"):
        return err(
            422,
            "invalid_router",
            "secret_ref other than an encrypted value can only be set from the command line"
        )
    try:
        with tx(g.conn):
            rid = routers_mod.create_router(g.conn, wy().cfg, branch_id=int(b["branch_id"]), code=b["code"],
                name=b["name"], host=b["host"], username=b["username"], password=b.get("password"),
                secret_ref=b.get("secret_ref"), port=int(b.get("port", 8729)),
                use_tls=flag(b, "use_tls", True), tls_verify=flag(b, "tls_verify", True),
                tls_fingerprint=b.get("tls_fingerprint"),
                hotspot_server=b.get("hotspot_server", "hotspot1"), login_mode=b.get("login_mode", "api"))
    except (KeyError, ValueError, TypeError) as e:
        return err(422, "invalid_router", f"invalid router definition: {e}")
    except Exception as e:
        if "UNIQUE" in str(e):
            return err(409, "duplicate", "router code already exists")
        raise
    return ok({"id": rid}, 201)     # the password is never echoed
@bp.post("/routers/<int:rid>/test")
@api(perm="routers.manage")
def routers_test(rid):
    """Check that the router answers: version, board, uptime and whether its hotspot server exists. Never raises."""
    r = g.conn.execute("SELECT * FROM routers WHERE id=?", (rid,)).fetchone()
    if not r:
        return err(404, "not_found", "router not found")
    try:
        a = wy().pool.get(r)
        res = a.system_resource()
        servers = a.hotspot_servers()
        return ok(
            {
                "reachable": True,
                "version": res["version"],
                "board": res["board"],
                "uptime_s": res["uptime_s"],
                "hotspot_servers": servers,
                "hotspot_server_found": r["hotspot_server"] in servers
            }
        )
    except Exception as e:
        wy().pool.drop(r)
        return ok({"reachable": False, "error": str(e)[:200]})
@bp.post("/routers/<int:rid>/sync")
@api(perm="routers.manage")
def routers_sync(rid):
    """Queue a full sync of one router; 404 for an unknown router."""
    if not g.conn.execute("SELECT 1 FROM routers WHERE id=?", (rid,)).fetchone():
        return err(404, "not_found", "router not found")
    queue.enqueue(g.conn, rid, "full_sync")
    audit.log(g.conn, "router.sync_requested", "router", rid)
    return ok({"queued": True}, 202)
@bp.get("/health")
@api(perm="health.view", scope="health:read")
def health_detail():
    """Overall health status and every component."""
    st, comps = health.overall(g.conn, wy().cfg)
    return ok({"status": st, "components": comps})
@bp.get("/audit")
@api(perm="audit.view")
def audit_list():
    """Audit rows after `after_id`, optionally for one action."""
    after, limit = page_args()
    sql = "SELECT * FROM audit_log WHERE id>?"
    p = [after]
    if request.args.get("action"):
        sql += " AND action=?"
        p.append(request.args["action"])
    rows = g.conn.execute(sql + " ORDER BY id LIMIT ?", (*p, limit)).fetchall()
    return ok(
        [{**dict(r), "detail": json.loads(r["detail"])} for r in rows],
        next_after_id=rows[-1]["id"] if rows else after
    )
@bp.get("/audit/verify")
@api(perm="audit.view")
def audit_verify():
    """Check the audit hash chain: {intact, rows}, or {intact, first_bad_id} when it is broken."""
    good, info = audit.verify_chain(g.conn)
    return ok({"intact": good, "rows" if good else "first_bad_id": info})
@bp.post("/api-keys")
@api(perm="api_keys.manage")
def keys_create():
    """Create an API key with a non-empty set of scopes; the key itself is shown once."""
    b = body()
    sc = set(b.get("scopes", []))
    if not sc or not sc <= rbac.SCOPES:
        return err(422, "invalid_scopes", f"scopes must be a non-empty subset of {sorted(rbac.SCOPES)}")
    with tx(g.conn):
        k = security.create_api_key(
            g.conn,
            b.get("name", "key")[:60],
            sc,
            g.staff["id"],
            int(b.get("per_minute", 120)),
            b.get("expires_at")
        )
        audit.log(
            g.conn,
            "api_key.created",
            "api_key",
            k.split(".")[0],
            {"name": b.get("name"), "scopes": sorted(sc)}
        )
    return ok({"api_key": k, "note": "shown once"}, 201)
@bp.get("/api-keys")
@api(perm="api_keys.manage")
def keys_list():
    """API keys without their secrets."""
    return ok(
        [
            {
                k: r[k] for k in (
                    "id", "name", "key_id", "scopes", "created_at", "last_used_at", "revoked_at"
                )
            } for r in g.conn.execute("SELECT * FROM api_keys ORDER BY id DESC")
        ]
    )
@bp.delete("/api-keys/<int:kid>")
@api(perm="api_keys.manage")
def keys_revoke(kid):
    """Revoke an API key (audited)."""
    g.conn.execute("UPDATE api_keys SET revoked_at=? WHERE id=? AND revoked_at IS NULL", (util.iso(), kid))
    audit.log(g.conn, "api_key.revoked", "api_key", kid)
    return ok({"revoked": True})
@bp.get("/staff")
@api(perm="staff.manage")
def staff_list():
    """Staff accounts."""
    return ok(
        [
            {
                k: r[k] for k in ("id", "username", "name", "role", "active", "branch_id", "last_login_at")
            } for r in g.conn.execute("SELECT * FROM staff ORDER BY id")
        ]
    )
@bp.post("/staff")
@api(perm="staff.manage")
def staff_create():
    """Create a staff account (audited); invalid input is rejected."""
    b = body()
    try:
        with tx(g.conn):
            sid = accounts.create_staff(
                g.conn,
                wy().cfg,
                b.get("username", ""),
                b.get("name", ""),
                b.get("role", ""),
                b.get("password", ""),
                b.get("branch_id")
            )
            audit.log(
                g.conn, "staff.created", "staff", sid, {"role": b.get("role"), "username": b.get("username")}
            )
    except accounts.AccountError as e:
        return err(422, "invalid_staff", str(e))
    return ok({"id": sid}, 201)
@bp.post("/staff/<int:sid>/active")
@api(perm="staff.manage")
def staff_active(sid):
    """Activate or deactivate a staff account; nobody can deactivate themselves."""
    if sid == g.staff["id"]:
        return err(422, "invalid", "You cannot deactivate yourself")
    try:
        active = flag(body(), "active", False)
    except BadFlag as e:
        return err(422, "invalid", str(e))
    accounts.set_staff_active(g.conn, sid, active)
    return ok({"id": sid})
@bp.post("/backups")
@api(perm="backup.manage")
def backups_create():
    """Make a manual backup (audited)."""
    info = backup.create(wy().cfg, "manual", g.conn)
    audit.log(g.conn, "backup.created", "backup", info["filename"], {"size": info["size"]})
    return ok(info, 201)
@bp.get("/backups")
@api(perm="backup.manage")
def backups_list():
    """List the backups."""
    return ok(backup.list_backups(wy().cfg))

# ------------------------------------------------------------------ customer API (mobile app / website)
def _customer_token(acc):
    """Create a bearer-token session of kind customer_api for a customer and return the token."""
    cfg = wy().cfg
    return security.create_session(
        g.conn,
        "customer_api",
        acc["id"],
        client_ip(),
        request.user_agent.string,
        cfg.CUSTOMER_SESSION_DAYS * 86400
    )
def _do_customer_login():
    """Customer login by phone and password, rate-limited per IP and per phone; returns a Bearer token."""
    cfg = wy().cfg
    b = body()
    if nat_limited("cl", cfg.LOGIN_RATE, util.norm_phone(str(b.get("phone", "")))[:20]):
        return err(429, "rate_limited", "Too many attempts")
    st, acc = accounts.customer_login(g.conn, cfg, str(b.get("phone", "")), str(b.get("password", "")))
    if st != "ok":
        return err(401, "invalid_credentials", "شماره یا رمز عبور نادرست است.")
    return ok(
        {
            "access_token": _customer_token(acc),
            "token_type": "Bearer",
            "expires_in": cfg.CUSTOMER_SESSION_DAYS * 86400,
            "customer": {"id": acc["id"], "name": acc["name"], "phone": acc["phone"]}
        }
    )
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

def _staff_or_owner():
    """The signed-in staff member, or the first active owner when the call comes from an API key or a
    customer."""
    return g.staff or g.conn.execute(
        "SELECT * FROM staff WHERE role='owner' AND active=1 ORDER BY id LIMIT 1"
    ).fetchone()
def _idem(scope_prefix=""):
    """The request's Idempotency-Key scoped to the caller: (scope, key), or (None, None) without a key."""
    k = request.headers.get("Idempotency-Key", "").strip()[:64]
    return (
        f"{scope_prefix}{g.api_key['id'] if g.api_key else 's' + str(g.staff['id']) if g.staff else 'c' + str(g.customer['id'])}",
        k
    ) if k else (None, None)
def charge_dict(c):
    """A tab charge as a plain dict with its public fields."""
    return {
        k: c[k] for k in (
            "id",
            "public_id",
            "account_id",
            "kind",
            "description",
            "amount",
            "paid_amount",
            "status",
            "created_at"
        )
    } | {"items": json.loads(c["items"])}
def res_dict(r):
    """A reservation as JSON, with its payment state and the amount still unpaid."""
    p = resv._payload(g.conn, wy().cfg, r)
    p.update({"ends_at": r["ends_at"], "note": r["note"], "decided_via": r["decided_via"],
        "decided_at": r["decided_at"], "created_at": r["created_at"],
              "paid_amount": r["paid_amount"], "awaiting_payment": bool(r["awaiting_payment"]),
              "pay_by": r["pay_by"], "unpaid_amount": max(0, r["amount"] - r["paid_amount"]),
              "paid_from": r["paid_from"]})
    return p

# ---- public, read-only (for the website): rules + prices + availability. ETag = config version, so caches
# stay consistent
@bp.get("/public/config")
@api(public=True)
def public_config():
    """Public site configuration with an ETag (304 when unchanged); per-device limit, generous per-address flood ceiling."""
    if nat_limited("pc", (120, 60)):
        return err(429, "rate_limited", "Too many requests")
    cfgd = settings_mod.public_config(g.conn, wy().cfg)
    cfgd["payments_enabled"] = wy().gateway is not None
    etag = f'"{cfgd["version"]}"'
    if request.headers.get("If-None-Match") == etag:
        r = current_app.response_class(status=304)
        r.headers["ETag"] = etag
        return r
    r = ok(cfgd)
    r.headers["ETag"] = etag
    r.headers["Cache-Control"] = "public, max-age=30"
    return r
@bp.get("/public/availability")
@api(public=True)
def public_availability():
    """Room and table availability for the public booking calendar; per-device limit, generous per-address flood ceiling."""
    if nat_limited("pa", (120, 60)):
        return err(429, "rate_limited", "Too many requests")
    try:
        return ok(
            resv.availability(
                g.conn,
                wy().cfg,
                request.args.get("resource") or request.args.get("resource_id") or "",
                request.args.get("date", "")
            )
        )
    except resv.ResError as e:
        return err(422, "invalid", str(e))
@bp.get("/public/availability/summary")
@api(public=True)
def public_availability_summary():
    """One call for the whole floor plan: per space free/partial/full for a date (colours the map pins)."""
    if nat_limited("pa", (120, 60)):
        return err(429, "rate_limited", "Too many requests")
    try:
        return ok(resv.day_summary(g.conn, wy().cfg, request.args.get("date", "")))
    except resv.ResError as e:
        return err(422, "invalid", str(e))
@bp.get("/public/day")
@api(public=True)
def public_day():
    """The cinema-style screen in one call: a date -> every space with each slot's state (free/taken/past) and price."""
    if nat_limited("pa", (120, 60)):
        return err(429, "rate_limited", "Too many requests")
    try:
        return ok(resv.day_grid(g.conn, wy().cfg, request.args.get("date", "")))
    except resv.ResError as e:
        return err(422, "invalid", str(e))
@bp.get("/public/quote")
@api(public=True)
def public_quote():
    """The price the customer will pay, computed by the server (peak-aware) - the website never re-implements pricing."""
    if nat_limited("pq", (240, 60)):
        return err(429, "rate_limited", "Too many requests")
    a = request.args
    return ok(
        resv.quote(
            g.conn,
            wy().cfg,
            a.get("resource") or a.get("resource_id"),
            a.get("start"),
            minutes=a.get("minutes", type=int),
            hours=a.get("hours", type=float),
            people=a.get("people", 1, type=int)
        )
    )
from ..services import prepay
from ..payments.base import GatewayRejected, GatewayUnavailable
def _return_url(u):
    """Only send the customer back to OUR website (an origin listed in SITE_ORIGINS) - never to an arbitrary address."""
    u = str(u or "").strip()
    return u if u and any(
        u == o or u.startswith(o + "/") for o in wy().cfg.SITE_ORIGINS + [wy().cfg.PUBLIC_BASE_URL]
    ) else None
def _create_with_payment(
    account_id, b, source, scope, key, staff=None, force_pending=False, mobile=None, skip_gateway=False
):
    """Create a reservation and, when online payment applies, the gateway transaction. Returns (row, created, payment_dict|None)."""
    cfg, gw = wy().cfg, wy().gateway
    res = b.get("resource") or b.get("resource_id")
    q = resv.quote(
        g.conn,
        cfg,
        res,
        b.get("start"),
        minutes=b.get("minutes"),
        hours=b.get("hours"),
        people=b.get("people", 1)
    )
    plan = prepay.plan(g.conn, cfg, gw, q["amount"]) if q.get("valid") else {
        "mode": 0, "required": False, "due": 0
    }
    row, created = resv.create(g.conn, cfg, account_id=account_id, resource_id=res, start=b.get("start"),
        minutes=b.get("minutes"), hours=b.get("hours"), people=b.get("people", 1), source=source,
        staff=staff,
                               note=str(b.get("note", ""))[:300], idem_scope=scope, idem_key=key,
                               force_pending=force_pending, awaiting_payment=plan["required"],
                               required_amount=plan["due"] if plan["required"] else 0)
    pay = None
    ret = _return_url(b.get("return_url"))
    if plan["mode"] and (created or row["awaiting_payment"]) and row["status"] in prepay.ACTIVE:
        due = prepay.remaining_due(g.conn, cfg, gw, row)        # from the amount the booking owed when it was made, not from today's percentage
        if due and plan["required"] and row["awaiting_payment"] and not skip_gateway:                # skip_gateway: the customer pays from their credit in the next call
            # `due` becomes the amount of the transaction the customer is really sent to
            try:
                url, due = prepay.start_ex(g.conn, cfg, gw, row, due, ret, mobile)
            except prepay.PrepayBusy:
                raise resv.ResError("پرداخت در حال آغاز است؛ چند لحظه بعد دوباره امتحان کنید.")
            except (GatewayRejected, GatewayUnavailable, prepay.PrepayError):
                if created:
                    resv.decide(
                        g.conn,
                        cfg,
                        row["id"],
                        "cancel",
                        via="system",
                        actor_name="سیستم (درگاه پرداخت در دسترس نبود)",
                        note="gateway_error"
                    )
                raise resv.ResError("درگاه پرداخت در حال حاضر در دسترس نیست؛ کمی بعد تلاش کنید.")
            pay = {"required": True, "url": url, "amount": due, "pay_by": row["pay_by"]}
        elif due:
            pay = {"required": False, "available": True, "amount": due}
    return g.conn.execute("SELECT * FROM reservations WHERE id=?", (row["id"],)).fetchone(), created, pay
def _pay_link(r, b, mobile=None):
    """Start (or continue) an online payment for a reservation and return the bank URL; 422 when nothing is
    due."""
    cfg, gw = wy().cfg, wy().gateway
    due = prepay.remaining_due(g.conn, cfg, gw, r)
    if due <= 0:
        return err(422, "nothing_to_pay", "برای این رزرو پرداخت آنلاین لازم/ممکن نیست.")
    # report the amount of the transaction that is really opened
    try:
        url, due = prepay.start_ex(g.conn, cfg, gw, r, due, _return_url(b.get("return_url")), mobile)
    except prepay.PrepayBusy:
        return err(409, "payment_starting", "پرداخت در حال آغاز است؛ چند لحظه بعد دوباره امتحان کنید.")
    except (GatewayRejected, GatewayUnavailable, prepay.PrepayError):
        return err(502, "gateway_error", "درگاه پرداخت در حال حاضر در دسترس نیست.")
    return ok({"payment": {"url": url, "amount": due}})
@bp.post("/public/reservations")
@api(public=True)
def public_reserve():
    """Guest reservation REQUEST from the website (no login). It always waits for the cashier (Telegram/panel); abuse is limited by rate limits per IP and per phone,
    a honeypot field, and a cap on open requests per phone."""
    b = body()
    cfg = wy().cfg
    # honeypot: real visitors never fill it
    if b.get("website"):
        return err(422, "invalid", "درخواست نامعتبر است.")
    # generous: many visitors can share one café/NAT address
    if not security.rate_limit(g.conn, f"gr:ip:{client_ip()}", 60, 3600):
        return err(429, "rate_limited", "تعداد درخواست‌ها زیاد است؛ کمی بعد تلاش کنید.")
    phone = util.norm_phone(str(b.get("phone", "")))
    name = str(b.get("name", "")).strip()
    if not util.valid_phone(phone) or not name or len(name) > 100:
        return err(422, "invalid_customer", "نام و شمارهٔ تماس معتبر لازم است.")
    recent = g.conn.execute(
        "SELECT COUNT(*) n FROM reservations r JOIN accounts a ON a.id=r.account_id WHERE a.phone=? AND r.source='site' AND r.created_at>?",
        (phone, util.iso(util.now() - __import__("datetime").timedelta(hours=1)))
    ).fetchone()["n"]
    # only successful requests count, honest typos never lock anyone out
    if recent >= 4:
        return err(429, "rate_limited", "برای این شماره در یک ساعت گذشته درخواست‌های زیادی ثبت شده است.")
    open_n = g.conn.execute(
        "SELECT COUNT(*) n FROM reservations r JOIN accounts a ON a.id=r.account_id WHERE a.phone=? AND r.status='pending'",
        (phone,)
    ).fetchone()["n"]
    if open_n >= 3:
        return err(429, "too_many_open", "شما چند درخواست در انتظار تأیید دارید؛ منتظر تأیید کافه باشید.")
    key = request.headers.get("Idempotency-Key", "").strip()[:64] or None
    try:
        aid, _ = accounts.upsert_external(g.conn, cfg, name, phone, None, source="site")
        row, created, pay = _create_with_payment(
            aid, b, "site", f"guest:{client_ip()}" if key else None, key, force_pending=True, mobile=phone
        )
    except (resv.ResError, accounts.AccountError, ValueError, TypeError) as e:
        return err(422, "reservation_failed", str(e))
    msg = "برای قطعی‌شدن رزرو، پرداخت را تکمیل کنید." if pay and pay[
        "required"
    ] else "درخواست شما ثبت شد؛ پس از تأیید کافه با شما تماس گرفته می‌شود."
    if settings_mod.get(g.conn, "rsv_internet_enabled"):
        msg += " اینترنت در ساعت رزرو: به وای‌فای کافه وصل شوید و با شمارهٔ موبایل و کد رزرو وارد پورتال شوید."
    return ok({"public_id": row["public_id"], "status": row["status"], "amount": row["amount"],
        "starts_at": row["starts_at"], "ends_at": row["ends_at"], "replayed": not created, "payment": pay,
               "awaiting_payment": bool(row["awaiting_payment"]), "message": msg}, 201 if created else 200)
def _guest_row(public_id, phone):
    """Find a reservation by public id and the phone it was booked with; None when the phone is missing or
    wrong."""
    phone = util.norm_phone(str(phone or ""))
    return g.conn.execute(
        "SELECT r.*,a.phone FROM reservations r JOIN accounts a ON a.id=r.account_id WHERE r.public_id=? AND a.phone=?",
        (public_id, phone)
    ).fetchone() if phone else None
@bp.get("/public/reservations/<public_id>")
@api(public=True)
def public_reservation_status(public_id):
    """Guest tracking of one booking (needs the booking's phone): status, amount, and what is still payable."""
    if not security.rate_limit(g.conn, f"gs:{client_ip()}", 60, 3600):
        return err(429, "rate_limited", "Too many requests")
    r = _guest_row(public_id, request.args.get("phone"))
    if not r:
        return err(404, "not_found", "رزرو پیدا نشد.")
    d = res_dict(r)
    due = prepay.remaining_due(g.conn, wy().cfg, wy().gateway, r)
    return ok(
        {k: d[k] for k in ("public_id", "status", "resource", "starts_at", "ends_at", "people", "amount",
                           "paid_amount", "awaiting_payment", "pay_by", "unpaid_amount")}
        | {"status_label": ("منتظر پرداخت" if r["awaiting_payment"] and r["status"] == "pending"
                            else resv.LABEL[r["status"]]),
           "can_pay": due > 0, "amount_due": due}
    )
@bp.post("/public/reservations/<public_id>/pay")
@api(public=True)
def public_reservation_pay(public_id):
    """A guest pays a reservation online, identified by public id and phone; rate-limited per IP."""
    if not security.rate_limit(g.conn, f"gp:{client_ip()}", 30, 3600):
        return err(429, "rate_limited", "Too many requests")
    b = body()
    r = _guest_row(public_id, b.get("phone"))
    return _pay_link(r, b, r["phone"]) if r else err(404, "not_found", "رزرو پیدا نشد.")
@bp.post("/public/reservations/<public_id>/cancel")
@api(public=True)
def public_reservation_cancel(public_id):
    """A guest cancels a reservation, identified by public id and phone; rate-limited per IP."""
    if not security.rate_limit(g.conn, f"gs:{client_ip()}", 60, 3600):
        return err(429, "rate_limited", "Too many requests")
    r = _guest_row(public_id, body().get("phone"))
    if not r:
        return err(404, "not_found", "رزرو پیدا نشد.")
    try:
        return ok({"status": resv.cancel_by_customer(g.conn, wy().cfg, public_id, r["account_id"])["status"]})
    except resv.ResError as e:
        return err(422, "cancel_failed", str(e))

# ---- policies: the manager (panel) and the website (API key) edit the SAME rows
@bp.get("/settings")
@api(perm="settings.manage", scope="settings:read")
def settings_get():
    """All settings with their version and labels."""
    return ok(
        {
            "values": settings_mod.get_all(g.conn),
            "version": settings_mod.version(g.conn),
            "labels": {k: v[4] for k, v in settings_mod.SPEC.items()}
        }
    )
@bp.put("/settings")
@api(perm="settings.manage", scope="settings:write")
def settings_put():
    """Change several settings at once; invalid values give 422."""
    try:
        diff = settings_mod.set_many(
            g.conn, body(), g.staff["username"] if g.staff else f"api:{g.api_key['name']}"
        )
    except settings_mod.SettingsError as e:
        return err(422, "invalid_settings", str(e))
    return ok(
        {
            "changed": {k: {"from": o, "to": n} for k, (o, n) in diff.items()},
            "version": settings_mod.version(g.conn)
        }
    )

# ---- menu & resources (managed by manager or website)
_INT_MIN = {"price": 0, "price_per_hour": 0, "capacity": 1, "sort_order": None}     # smallest allowed value
_FLAG_FIELDS = ("active", "per_person", "whole_only", "needs_approval", "walkin_only")
_TEXT_LEN = {
    "name": (1, 200), "kind": (1, 40), "category": (0, 100), "description": (0, 500), "code": (0, 40)
}
_PCT_FIELDS = ("map_x", "map_y")
_INT_MAX = 10 ** 12

def _whole(key, v, lo):
    """A whole number from JSON: an int, a float with no fraction, or digits in a string (never a bool)."""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    elif isinstance(v, str) and re.fullmatch(r"-?\d{1,15}", v.strip()):
        v = int(v.strip())
    if isinstance(v, bool) or not isinstance(v, int):
        raise ValueError(f"{key} must be a whole number")
    if (lo is not None and v < lo) or abs(v) > _INT_MAX:
        raise ValueError(f"{key} is out of range")
    return v

def _clean_fields(raw, fields):
    """The whitelisted fields of a posted body with their types checked and normalised (numbers to int,
    flags to 0/1); ValueError with a fixed message for anything else, so a wrong value is never stored."""
    out = {}
    for k in fields:
        if k not in raw:
            continue
        v = raw[k]
        if k in _INT_MIN:
            out[k] = _whole(k, v, _INT_MIN[k])
        elif k in _FLAG_FIELDS:
            out[k] = 1 if flag(raw, k) else 0
        elif k in _PCT_FIELDS:
            if v is not None and (
                isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 100
            ):
                raise ValueError(f"{k} must be a number from 0 to 100")
            out[k] = v
        elif k in _TEXT_LEN:
            lo, hi = _TEXT_LEN[k]
            if v is None and k == "code":
                out[k] = None
                continue
            if not isinstance(v, str) or not lo <= len(v.strip()) <= hi:
                raise ValueError(f"{k} must be text of {lo} to {hi} characters")
            out[k] = v.strip()
        else:
            out[k] = v
    return out

def _simple_crud(table, fields, cols):
    """Build the create/update pair for a plain table: only whitelisted fields, every value type-checked,
    negative prices refused, every change audited. The caller never sees database error text."""
    def create():
        """Insert a row from the posted fields; 422 on missing or invalid fields."""
        try:
            b = _clean_fields(body(), fields)
            cols_ = list(cols) + [k for k in fields if k in b and k not in cols]
            vals = [b[k] for k in cols_]
            now = util.iso()
            with tx(g.conn):
                cur = g.conn.execute(
                    f"INSERT INTO {table}({','.join(cols_)},created_at,updated_at) VALUES({','.join('?' * len(cols_))},?,?)",
                    (*vals, now, now)
                )
                audit.log(g.conn, f"{table}.created", table, cur.lastrowid, b)
        except (KeyError, ValueError, TypeError) as e:
            return err(422, "invalid", f"invalid fields: {e}")
        except Exception as e:
            # the real cause goes to the log only: database error text must not reach the caller
            current_app.logger.warning("%s create failed: %s", table, type(e).__name__)
            return err(422, "invalid", "could not save")
        return ok({"id": cur.lastrowid}, 201)
    def update(iid):
        """Update the permitted fields of one row; 404 when it does not exist, 422 when there is nothing to
        update or a value is invalid."""
        try:
            b = _clean_fields(body(), fields)
        except ValueError as e:
            return err(422, "invalid", f"invalid fields: {e}")
        if not b:
            return err(422, "invalid", "nothing to update")
        try:
            with tx(g.conn):
                if not g.conn.execute(f"SELECT 1 FROM {table} WHERE id=?", (iid,)).fetchone():
                    return err(404, "not_found", "not found")
                g.conn.execute(
                    f"UPDATE {table} SET {','.join(k + '=?' for k in b)},updated_at=? WHERE id=?",
                    (*b.values(), util.iso(), iid)
                )
                audit.log(g.conn, f"{table}.updated", table, iid, b)
        except Exception as e:
            current_app.logger.warning("%s update failed: %s", table, type(e).__name__)
            return err(422, "invalid", "could not save")
        return ok({"id": iid})
    return create, update
_mc, _mu = _simple_crud(
    "menu_items", ("name", "category", "price", "active", "sort_order"), ("name", "price")
)
RES_FIELDS = (
    "name",
    "kind",
    "capacity",
    "price_per_hour",
    "per_person",
    "active",
    "sort_order",
    "description",
    "code",
    "whole_only",
    "needs_approval",
    "map_x",
    "map_y",
    "walkin_only"
)
_rc, _ru = _simple_crud("resources", RES_FIELDS, ("name", "capacity", "price_per_hour"))
@bp.get("/menu")
@api(perm="tab.manage", scope="tab:read")
def menu_list():
    """All menu items, active ones first."""
    return ok(
        [
            dict(m) for m in g.conn.execute(
                "SELECT * FROM menu_items ORDER BY active DESC,sort_order,category,id"
            )
        ]
    )
@bp.post("/menu")
@api(perm="menu.manage", scope="menu:write")
def menu_create():
    """Create a menu item."""
    return _mc()
@bp.patch("/menu/<int:iid>")
@api(perm="menu.manage", scope="menu:write")
def menu_update(iid):
    """Update the permitted fields of a menu item."""
    return _mu(iid)
@bp.get("/resources")
@api(perm="reservations.view", scope="reservations:read")
def resources_list():
    """Rooms and tables (resources), active ones first."""
    return ok([dict(m) for m in g.conn.execute("SELECT * FROM resources ORDER BY active DESC,sort_order,id")])
@bp.post("/resources")
@api(perm="resources.manage", scope="resources:write")
def resources_create():
    """Create a resource (room or table)."""
    return _rc()
@bp.patch("/resources/<int:iid>")
@api(perm="resources.manage", scope="resources:write")
def resources_update(iid):
    """Update the permitted fields of a resource."""
    return _ru(iid)

# ---- site accounts: the website registers/finds customers HERE; one account serves internet, tab and
# reservations
@bp.post("/customers/register")
@api(perm="customers.manage", scope="customers:write")
def customers_register():
    """Find or create a customer by name and phone for an outside system such as the website or an app."""
    b = body()
    try:
        aid, new = accounts.upsert_external(
            g.conn,
            wy().cfg,
            b.get("name"),
            b.get("phone"),
            b.get("password"),
            source="site" if g.api_key else "cashier",
            branch_id=branch_scope(),
            ext_ref=b.get("ext_ref")
        )
    except accounts.AccountError as e:
        return err(422, "invalid_customer", str(e))
    return ok({"id": aid, "created": new}, 201 if new else 200)

# ---- tab (café purchases on the customer's account)
@bp.get("/customers/<int:aid>/tab")
@api(perm="tab.manage", scope="tab:read")
def tab_get(aid):
    """A customer's tab: the amount due and its charges."""
    if not g.conn.execute("SELECT 1 FROM accounts WHERE id=?", (aid,)).fetchone():
        return err(404, "not_found", "customer not found")
    return ok(
        {
            "balance_due": tab_svc.balance(g.conn, aid),
            "charges": [charge_dict(c) for c in tab_svc.list_charges(g.conn, aid)]
        }
    )
@bp.post("/customers/<int:aid>/charges")
@api(perm="tab.manage", scope="tab:write")
def tab_charge(aid):
    """Add a charge to a customer's tab; an Idempotency-Key makes a retry safe."""
    b = body()
    scope, key = _idem("tab:")
    try:
        ch, created = tab_svc.create_charge(
            g.conn, wy().cfg, account_id=aid, items=b.get("items"),
            amount=b.get("amount"), description=b.get("description", ""),
            staff=_staff_or_owner() if g.staff else None,
            idem_scope=scope, idem_key=key,
            allow_over_limit=bool(g.staff and g.staff["role"] in ("owner", "manager")
                                  and flag(b, "allow_over_limit", False)))
    except (tab_svc.TabError, ValueError, TypeError) as e:
        return err(422, "charge_failed", str(e))
    return ok(
        charge_dict(ch) | {"replayed": not created, "balance_due": tab_svc.balance(g.conn, aid)},
        201 if created else 200
    )
@bp.post("/customers/<int:aid>/collect")
@api(perm="tab.manage", scope="tab:write")
def tab_collect(aid):
    """Record a payment collected against a customer's tab."""
    b = body()
    try:
        res = tab_svc.collect(
            g.conn,
            wy().cfg,
            account_id=aid,
            amount=b.get("amount"),
            method=b.get("method", "cash"),
            staff=_staff_or_owner()
        )
    except (tab_svc.TabError, ValueError, TypeError) as e:
        return err(422, "collect_failed", str(e))
    return ok(res, 201)
@bp.post("/charges/<int:cid>/void")
@api(perm="tab.void")
def tab_void(cid):
    """Void a tab charge with a reason."""
    try:
        tab_svc.void(g.conn, cid, body().get("reason", ""), g.staff)
    except tab_svc.TabError as e:
        return err(422, "void_failed", str(e))
    return ok({"id": cid, "status": "void"})
@bp.get("/receivables")
@api(perm="tab.manage", scope="accounting:read")
def receivables():
    """Customers who owe on their tab, with the total due."""
    return ok(
        [dict(r) for r in tab_svc.receivables(g.conn)],
        total=sum(r["due"] for r in tab_svc.receivables(g.conn, 100000))
    )

# ---- reservations
@bp.get("/reservations")
@api(perm="reservations.view", scope="reservations:read")
def reservations_list():
    """Reservations, filterable by status and date."""
    sql = "SELECT * FROM reservations WHERE 1=1"
    p = []
    if request.args.get("status"):
        sql += " AND status=?"
        p.append(request.args["status"])
    if request.args.get("date"):
        try:
            lo, hi, _, _ = reports.day_range(wy().cfg, request.args["date"], request.args["date"])
        except ValueError:
            return err(422, "invalid", "invalid date")
        sql += " AND starts_at>=? AND starts_at<?"
        p += [lo, hi]
    after, limit = page_args()
    rows = g.conn.execute(sql + " AND id>? ORDER BY id LIMIT ?", (*p, after, limit)).fetchall()
    return ok([res_dict(r) for r in rows], next_after_id=rows[-1]["id"] if rows else after)
@bp.post("/reservations")
@api(perm="reservations.manage", scope="reservations:write")
def reservations_create():
    """Create a booking for a customer (or an external guest by name and phone); idempotent, replays are flagged."""
    b = body()
    scope, key = _idem("rv:")
    try:
        aid = b.get("account_id")
        if not aid:
            aid, _ = accounts.upsert_external(
                g.conn,
                wy().cfg,
                b.get("name"),
                b.get("phone"),
                None,
                source="cashier" if g.staff else "api",
                branch_id=branch_scope()
            )
        row, created = resv.create(g.conn, wy().cfg, account_id=int(aid),
            resource_id=b.get("resource_id") or b.get("resource"), start=b.get("start"),
            minutes=b.get("minutes"), hours=b.get("hours"), people=b.get("people", 1),
                                   source="cashier" if g.staff else "api", staff=g.staff,
                                   note=b.get("note", ""), idem_scope=scope, idem_key=key)
    except (resv.ResError, accounts.AccountError, ValueError, TypeError) as e:
        return err(422, "reservation_failed", str(e))
    return ok(res_dict(row) | {"replayed": not created}, 201 if created else 200)
_ACTIONS = {
    "confirm": "confirm",
    "reject": "reject",
    "check-in": "check_in",
    "complete": "complete",
    "no-show": "no_show",
    "cancel": "cancel"
}
@bp.post("/reservations/<int:rid>/<action>")
@api(perm="reservations.manage", scope="reservations:write")
def reservations_action(rid, action):
    """Apply a staff decision (one of the known actions) to a reservation; an unknown action is a 404."""
    if action not in _ACTIONS:
        return err(404, "not_found", "unknown action")
    try:
        row, changed = resv.decide(
            g.conn,
            wy().cfg,
            rid,
            _ACTIONS[action],
            staff=g.staff,
            via="panel" if g.staff else "api",
            actor_name=g.staff["username"] if g.staff else f"api:{g.api_key['name']}",
            note=body().get("note", "")
        )
    except resv.ResError as e:
        return err(422, "reservation_failed", str(e))
    if not changed:
        return err(409, "invalid_state", f"reservation is already {row['status']}")
    return ok(res_dict(row))

# ---- the customer's own view (website / mobile app with a customer bearer token)
@bp.get("/customer/tab")
@api(customer=True)
def c_tab():
    """The signed-in customer's tab."""
    if not g.customer:
        return err(403, "forbidden", "customer token required")
    return ok(
        {
            "balance_due": tab_svc.balance(g.conn, g.customer["id"]),
            "charges": [charge_dict(c) for c in tab_svc.list_charges(g.conn, g.customer["id"])]
        }
    )
@bp.get("/customer/reservations")
@api(customer=True)
def c_res_list():
    """The logged-in customer's bookings with the same pay fields (can_pay, amount_due, status_label) as guest tracking."""
    if not g.customer:
        return err(403, "forbidden", "customer token required")
    cfg, gw = wy().cfg, wy().gateway
    out = []
    for r in g.conn.execute(
        "SELECT * FROM reservations WHERE account_id=? ORDER BY id DESC LIMIT 50", (g.customer["id"],)
    ).fetchall():
        # same numbers as the guest tracking API: the site decides the "pay" button from these, not from
        # awaiting_payment
        due = prepay.remaining_due(g.conn, cfg, gw, r)
        out.append(
            res_dict(r) | {
                "can_pay": due > 0,
                "amount_due": due,
                "status_label": "منتظر پرداخت" if r["awaiting_payment"]
                and r["status"] == "pending" else resv.LABEL[r["status"]]
            }
        )
    return ok(out)
@bp.post("/customer/reservations")
@api(customer=True)
def c_res_create():
    """The logged-in customer books a slot; rate-limited, idempotent, and starts the online payment when one is required."""
    if not g.customer:
        return err(403, "forbidden", "customer token required")
    if not security.rate_limit(g.conn, f"cr:{g.customer['id']}", 20, 3600):
        return err(429, "rate_limited", "Too many reservations")
    b = body()
    scope, key = _idem("rv:")
    try:
        row, created, pay = _create_with_payment(
            g.customer["id"],
            b,
            "site",
            scope,
            key,
            mobile=g.customer["phone"],
            skip_gateway=b.get("pay_with") == "wallet" and wallet_svc.enabled(g.conn)
        )
    except (resv.ResError, ValueError, TypeError) as e:
        return err(422, "reservation_failed", str(e))
    return ok(res_dict(row) | {"replayed": not created, "payment": pay}, 201 if created else 200)
@bp.get("/customer/wallet")
@api(customer=True)
def c_wallet():
    """The signed-in customer's credit balance and whether credit is switched on."""
    if not g.customer:
        return err(403, "forbidden", "customer token required")
    return ok(
        {"enabled": wallet_svc.enabled(g.conn), "balance": wallet_svc.balance(g.conn, g.customer["id"])}
    )
@bp.post("/customer/reservations/<public_id>/pay-wallet")
@api(customer=True)
def c_res_pay_wallet(public_id):
    """Pay the booking from the customer's credit. Customer tokens only come from signing in with the password, so this is a password-authenticated spend."""
    if not g.customer:
        return err(403, "forbidden", "customer token required")
    if not security.rate_limit(g.conn, f"cw:{g.customer['id']}", 30, 3600):
        return err(429, "rate_limited", "Too many attempts")
    r = g.conn.execute(
        "SELECT * FROM reservations WHERE public_id=? AND account_id=?", (public_id, g.customer["id"])
    ).fetchone()
    if not r:
        return err(404, "not_found", "رزرو پیدا نشد.")
    try:
        row = prepay.pay_with_wallet(g.conn, wy().cfg, r, g.customer["id"])
    except prepay.PrepayError as e:
        return err(422, "wallet_failed", str(e))
    return ok(res_dict(row) | {"wallet_balance": wallet_svc.balance(g.conn, g.customer["id"])})
@bp.post("/customer/reservations/<public_id>/pay")
@api(customer=True)
def c_res_pay(public_id):
    """The signed-in customer pays one of their reservations online."""
    if not g.customer:
        return err(403, "forbidden", "customer token required")
    r = g.conn.execute(
        "SELECT * FROM reservations WHERE public_id=? AND account_id=?", (public_id, g.customer["id"])
    ).fetchone()
    return _pay_link(r, body(), g.customer["phone"]) if r else err(404, "not_found", "رزرو پیدا نشد.")
@bp.post("/customer/reservations/<public_id>/cancel")
@api(customer=True)
def c_res_cancel(public_id):
    """The signed-in customer cancels one of their reservations."""
    if not g.customer:
        return err(403, "forbidden", "customer token required")
    try:
        return ok(res_dict(resv.cancel_by_customer(g.conn, wy().cfg, public_id, g.customer["id"])))
    except resv.ResError as e:
        return err(422, "cancel_failed", str(e))

# ---- accounting: link customers/orders to the accounting system's own ids, acknowledge the journal,
# reconcile
@bp.put("/links/<system>/<entity>/<int:eid>")
@api(perm="accounting.manage", scope="accounting:write")
def link_put(system, entity, eid):
    """Link an internal customer/order/charge/plan to the id it has in an external system (one link per system)."""
    ref = str(body().get("ref", "")).strip()[:100]
    if entity not in ("customer", "order", "charge", "plan") or not ref or not system.isalnum():
        return err(
            422, "invalid", "entity must be customer/order/charge/plan, system alphanumeric, ref required"
        )
    tbl = {"customer": "accounts", "order": "orders", "charge": "charges", "plan": "plans"}[entity]
    if not g.conn.execute(f"SELECT 1 FROM {tbl} WHERE id=?", (eid,)).fetchone():
        return err(404, "not_found", f"{entity} not found")
    try:
        with tx(g.conn):
            g.conn.execute(
                "INSERT INTO external_refs(system,entity,entity_id,ref,created_at) VALUES(?,?,?,?,?) ON CONFLICT(system,entity,entity_id) DO UPDATE SET ref=excluded.ref",
                (system, entity, eid, ref, util.iso())
            )
            audit.log(g.conn, "link.set", entity, eid, {"system": system, "ref": ref})
    except Exception as e:
        return err(
            409, "ref_in_use", "this ref is already linked to another record"
        ) if "UNIQUE" in str(e) else err(422, "invalid", str(e)[:100])
    return ok({"system": system, "entity": entity, "id": eid, "ref": ref})
@bp.get("/links/<system>/<entity>")
@api(perm="accounting.view", scope="accounting:read")
def link_lookup(system, entity):
    """Look up how our records map to an outside system's ids (system and entity, optionally ref or id)."""
    q = "SELECT * FROM external_refs WHERE system=? AND entity=?"
    p = [system, entity]
    if request.args.get("ref"):
        q += " AND ref=?"
        p.append(request.args["ref"])
    if request.args.get("id"):
        q += " AND entity_id=?"
        p.append(request.args.get("id", type=int))
    after, limit = page_args()
    rows = g.conn.execute(q + " AND id>? ORDER BY id LIMIT ?", (*p, after, limit)).fetchall()
    return ok(
        [{"entity_id": r["entity_id"], "ref": r["ref"]} for r in rows],
        next_after_id=rows[-1]["id"] if rows else after
    )
@bp.get("/accounting/reconcile")
@api(perm="accounting.view", scope="accounting:read")
def acc_reconcile():
    """Accounting reconciliation report: journal cursor, unlinked customers and debtors, and the ledger-versus-books checks."""
    system = request.args.get("system", "accounting")
    cur = g.conn.execute("SELECT journal_acked_id FROM sync_cursors WHERE system=?", (system,)).fetchone()
    acked = cur["journal_acked_id"] if cur else 0
    top = g.conn.execute("SELECT COALESCE(MAX(id),0) m FROM ledger_transactions").fetchone()["m"]
    unlinked = g.conn.execute(
        "SELECT COUNT(*) n FROM accounts a WHERE NOT EXISTS(SELECT 1 FROM external_refs r WHERE r.system=? AND r.entity='customer' AND r.entity_id=a.id)",
        (system,)
    ).fetchone()["n"]
    debtors = tab_svc.receivables(g.conn, 100000)
    unlinked_debtors = [
        d["id"] for d in debtors if not g.conn.execute(
            "SELECT 1 FROM external_refs WHERE system=? AND entity='customer' AND entity_id=?",
            (system, d["id"])
        ).fetchone()
    ]
    tb = ledger.trial_balance(g.conn)
    ar = sum(r["debit"] - r["credit"] for r in tb if r["account"] == "1300")
    return ok({"system": system, "journal_last_id": top, "journal_acked_id": acked,
        "journal_unacked": g.conn.execute("SELECT COUNT(*) n FROM ledger_transactions WHERE id>?", (acked,)).fetchone()["n"],
               "customers_unlinked": unlinked, "debtors_unlinked": unlinked_debtors,
               "receivables_total": sum(d["due"] for d in debtors), "ledger_receivables_balance": ar,
               "receivables_match_ledger": ar == sum(d["due"] for d in debtors),
               "deposits_match_ledger": sum(r["credit"] - r["debit"] for r in tb if r["account"] == "2100")
               == g.conn.execute(
                   "SELECT COALESCE(SUM(paid_amount+excess_amount-applied_amount-fee_amount-refunded_amount),0) d "
                   "FROM reservations"
               ).fetchone()["d"],
               "refunds_due_match_ledger": sum(r["credit"] - r["debit"] for r in tb if r["account"] == "2110")
               == g.conn.execute(
                   "SELECT (SELECT COALESCE(SUM(amount),0) FROM reservation_refunds WHERE status='due')"
                   "+(SELECT COALESCE(SUM(amount),0) FROM food_refunds WHERE status='due')"
                   "+(SELECT COALESCE(SUM(amount),0) FROM refunds WHERE status='due') a"
               ).fetchone()["a"],
               "wallet_matches_ledger": __import__("wifiyar.services.wallet", fromlist=["x"]).ledger_matches(g.conn),
               "balanced": sum(r["debit"] for r in tb) == sum(r["credit"] for r in tb)})
@bp.post("/accounting/ack")
@api(perm="accounting.manage", scope="accounting:write")
def acc_ack():
    """The accounting software confirms it imported the journal up to `up_to_id` (0 up to the latest
    transaction)."""
    b = body()
    system = str(b.get("system", "accounting"))
    up = b.get("up_to_id")
    top = g.conn.execute("SELECT COALESCE(MAX(id),0) m FROM ledger_transactions").fetchone()["m"]
    if not isinstance(up, int) or up < 0 or up > top:
        return err(422, "invalid", f"up_to_id must be an integer between 0 and {top}")
    with tx(g.conn):
        cur = g.conn.execute("SELECT journal_acked_id FROM sync_cursors WHERE system=?", (system,)).fetchone()
        new = max(up, cur["journal_acked_id"] if cur else 0)      # never moves backwards
        g.conn.execute(
            "INSERT INTO sync_cursors(system,journal_acked_id,updated_at) VALUES(?,?,?) ON CONFLICT(system) DO UPDATE SET journal_acked_id=excluded.journal_acked_id,updated_at=excluded.updated_at",
            (system, new, util.iso())
        )
        audit.log(g.conn, "accounting.ack", "system", system, {"up_to_id": new})
    return ok({"system": system, "journal_acked_id": new})


# ---- flexible pricing rules (manager in the panel, or the website with an API key)
from ..services import pricing as pricing_svc
def rule_dict(q, names):
    """A price rule as JSON, with the name of its resource."""
    return {
        k: q[k] for k in (
            "id",
            "name",
            "resource_id",
            "days",
            "from_time",
            "to_time",
            "date_from",
            "date_to",
            "mode",
            "value",
            "priority",
            "active"
        )
    } | {"text": pricing_svc.describe(q, names)}
@bp.get("/price-rules")
@api(perm="resources.manage", scope="resources:write")
def rules_list():
    """All price rules; rules that apply to every resource come first."""
    names = {r["id"]: r["name"] for r in g.conn.execute("SELECT id,name FROM resources")}
    return ok(
        [
            rule_dict(q, names) for q in g.conn.execute(
                "SELECT * FROM price_rules ORDER BY resource_id IS NOT NULL, id"
            )
        ]
    )
@bp.post("/price-rules")
@api(perm="resources.manage", scope="resources:write")
def rules_create():
    """Create a price rule (audited); an invalid rule gives 422."""
    try:
        rid = pricing_svc.save(g.conn, body())
        audit.log(g.conn, "price_rule.created", "price_rule", rid, body())
    except pricing_svc.PricingError as e:
        return err(422, "invalid_rule", str(e))
    return ok({"id": rid}, 201)
@bp.patch("/price-rules/<int:rid>")
@api(perm="resources.manage", scope="resources:write")
def rules_update(rid):
    """Change a price rule (audited): the stored rule merged with the request body."""
    cur = g.conn.execute("SELECT * FROM price_rules WHERE id=?", (rid,)).fetchone()
    if not cur:
        return err(404, "not_found", "rule not found")
    try:
        pricing_svc.save(g.conn, {**dict(cur), **body()}, rid)
        audit.log(g.conn, "price_rule.updated", "price_rule", rid, body())
    except pricing_svc.PricingError as e:
        return err(422, "invalid_rule", str(e))
    return ok({"id": rid})
@bp.delete("/price-rules/<int:rid>")
@api(perm="resources.manage", scope="resources:write")
def rules_delete(rid):
    """Delete a price rule (audited); 404 when it does not exist."""
    with tx(g.conn):
        n = g.conn.execute("DELETE FROM price_rules WHERE id=?", (rid,)).rowcount
        audit.log(g.conn, "price_rule.deleted", "price_rule", rid)
    return ok({"deleted": bool(n)}) if n else err(404, "not_found", "rule not found")
@bp.get("/price-preview")
@api(perm="reservations.view", scope="reservations:read")
def price_preview():
    """'Why this price?' - the same calculation as a real booking, with the rule that applied to every slot."""
    a = request.args
    return ok(
        resv.quote(
            g.conn,
            wy().cfg,
            a.get("resource") or a.get("resource_id"),
            a.get("start"),
            minutes=a.get("minutes", type=int),
            hours=a.get("hours", type=float),
            people=a.get("people", 1, type=int)
        )
    )


# ---- refund queue: money to give back (cancelled paid reservations). The money itself is returned from the
# gateway panel; this records it.
@bp.get("/reservation-refunds")
@api(perm="sales.refund", scope="accounting:read")
def rrefunds_list():
    """Reservation refunds with the booking and customer, optionally filtered by status (due / done)."""
    rows = g.conn.execute("""SELECT f.*,r.public_id,a.name,a.phone FROM reservation_refunds f JOIN reservations r ON r.id=f.reservation_id JOIN accounts a ON a.id=r.account_id WHERE (?='' OR f.status=?) ORDER BY f.id DESC LIMIT 200""",
                          (request.args.get("status", ""), request.args.get("status", ""))).fetchall()
    return ok(
        [
            {
                k: x[k] for k in (
                    "id",
                    "reservation_id",
                    "public_id",
                    "amount",
                    "reason",
                    "status",
                    "method",
                    "created_at",
                    "done_at",
                    "name",
                    "phone"
                )
            } for x in rows
        ]
    )
@bp.get("/order-refunds")
@api(perm="sales.refund", scope="accounting:read")
def orefunds_list():
    """Refunds of internet sales with the order, optionally filtered by status (due / done)."""
    st = request.args.get("status", "")
    rows = g.conn.execute(
        "SELECT f.*,o.public_id FROM refunds f JOIN orders o ON o.id=f.order_id WHERE (?='' OR f.status=?) "
        "ORDER BY f.id DESC LIMIT 500",
        (st, st)
    ).fetchall()
    return ok(
        [
            {
                k: x[k] for k in (
                    "id", "order_id", "public_id", "amount", "reason", "status", "method", "created_at", "done_at"
                )
            } for x in rows
        ]
    )
@bp.post("/order-refunds/<int:fid>/done")
@api(perm="sales.refund", scope="accounting:write")
def orefunds_done(fid):
    """Record that a due refund of an internet sale was paid out with `method`; 422 for an unknown method,
    409 when the refund is not payable."""
    m = (body() or {}).get("method", "gateway")
    if m not in orders.ORDER_REFUND_METHODS:
        err_text = "method must be one of: " + ", ".join(orders.ORDER_REFUND_METHODS)
        return err(422, "invalid_method", err_text)
    try:
        orders.refund_done(g.conn, fid, g.staff, m, cfg=wy().cfg)
    except orders.OrderError as e:
        return err(409, "invalid_state", str(e))
    return ok({"id": fid, "status": "done", "method": m})
@bp.post("/reservation-refunds/<int:fid>/done")
@api(perm="sales.refund", scope="accounting:write")
def rrefunds_done(fid):
    """Record that a reservation refund was paid out with `method`; 422 for an unknown method, 409 when the
    refund is not payable."""
    m = (body() or {}).get("method", "gateway")
    if m not in prepay.REFUND_METHODS:
        return err(422, "invalid_method", "method must be one of: " + ", ".join(prepay.REFUND_METHODS))
    try:
        prepay.refund_done(g.conn, fid, g.staff, m, cfg=wy().cfg)
    except prepay.PrepayError as e:
        return err(409, "invalid_state", str(e))
    return ok({"id": fid, "status": "done", "method": m})
