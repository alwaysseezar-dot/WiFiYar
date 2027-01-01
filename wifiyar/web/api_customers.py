"""API routes: customers domain."""
from .api import bp
from .api_common import *
from .api_common import _whole
from datetime import datetime

@bp.get("/customers")
@api(perm="customers.view", scope="customers:read")
def customers_list():
    """Customers searchable by username, phone or name, limited to the caller's branch."""
    q = request.args.get("q", "").strip()
    bs = branch_scope()
    sql = "SELECT * FROM accounts WHERE 1=1"
    p = []
    if q:
        sql += " AND (username LIKE ? OR phone LIKE ? OR name LIKE ?)"
        p += [f"%{q.casefold()}%", f"%{q}%", f"%{q}%"]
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
            if not branch_access("account", aid):
                return err(404, "not_found", "customer not found")
            if new:
                audit.log(g.conn, "customer.created", "account", aid, {"phone": b.get("phone")})
    except accounts.AccountError as e:
        return err(422, "invalid_customer", str(e))
    if not branch_access("account", aid):
        return err(404, "not_found", "customer not found")
    return ok({"id": aid, "created": new}, 201 if new else 200)

@bp.get("/customers/<int:aid>")
@api(perm="customers.view", scope="customers:read")
def customers_get(aid):
    """One customer with details, or 404."""
    a = g.conn.execute("SELECT * FROM accounts WHERE id=?", (aid,)).fetchone()
    if not a or not branch_access("account", aid):
        return err(404, "not_found", "customer not found")
    return ok(customer_dict(a, True))

@bp.post("/customers/<int:aid>/status")
@api(perm="customers.manage", scope="customers:write")
def customers_status(aid):
    """Change a customer's status and queue the router sync; suspending also disconnects them."""
    if not branch_access("account", aid, allow_global=False):
        return err(404, "not_found", "customer not found")
    try:
        accounts.set_customer_status(
            g.conn, aid, body().get("status"), branch_id=branch_scope()
        )
    except accounts.AccountError as e:
        return err(422, "invalid", str(e))
    queue.enqueue_account_sync(g.conn, aid)
    if body().get("status") == "suspended":
        network.kick(
            g.conn, wy().cfg, wy().pool, aid, reason="suspended", branch_id=branch_scope()
        )
    return ok({"id": aid, "status": body().get("status")})

@bp.post("/customers/<int:aid>/password")
@api(perm="customers.reset_password")
def customers_password(aid):
    """Set a temporary password for a customer (needs customers.reset_password)."""
    if not branch_access("account", aid, allow_global=False):
        return err(404, "not_found", "customer not found")
    try:
        accounts.reset_customer_password(
            g.conn, wy().cfg, aid, str(body().get("password", "")), branch_id=branch_scope()
        )
    except accounts.AccountError as e:
        return err(422, "invalid", str(e))
    return ok({"id": aid, "reset": True})

@bp.post("/customers/<int:aid>/credit")
@api(perm="credit.adjust")
def customers_credit(aid):
    """Give a customer a plan's credit by hand; plan_id and note are required."""
    b = body()
    if not branch_access("account", aid):
        return err(404, "not_found", "customer not found")
    p = g.conn.execute("SELECT * FROM plans WHERE id=?", (b.get("plan_id"),)).fetchone()
    if not p or not branch_access("plan", p["id"]) or not (b.get("note") or "").strip():
        return err(422, "invalid", "plan_id and note are required")
    gid = accounts.adjust_credit(
        g.conn, aid, plans.snapshot(p), b["note"], g.staff["id"], branch_id=branch_scope()
    )
    queue.enqueue_account_sync(g.conn, aid)
    return ok({"grant_id": gid}, 201)

@bp.get("/sessions")
@api(perm="sessions.view", scope="sessions:read")
def sessions_list():
    """The newest 200 sessions; only online ones unless active=0."""
    sql = (
        "SELECT s.*,a.name,a.phone,r.code router FROM sessions s "
        "JOIN accounts a ON a.id=s.account_id JOIN routers r ON r.id=s.router_id WHERE 1=1"
    )
    if branch_scope() is not None:
        sql += " AND r.branch_id=? AND (a.branch_id IS NULL OR a.branch_id=?)"
        params = [branch_scope(), branch_scope()]
    else:
        params = []
    if request.args.get("active", "1") == "1":
        sql += " AND s.ended_at IS NULL"
    return ok([dict(s) for s in g.conn.execute(sql + " ORDER BY s.id DESC LIMIT 200", params)])

@bp.post("/customers/<int:aid>/kick")
@api(perm="sessions.kick")
def customers_kick(aid):
    """Disconnect a customer's sessions, or only one device when `mac` is given."""
    if not branch_access("account", aid):
        return err(404, "not_found", "customer not found")
    network.kick(
        g.conn,
        wy().cfg,
        wy().pool,
        aid,
        mac=util.norm_mac(body().get("mac", "")) or None,
        reason="staff_kick",
        branch_id=branch_scope()
    )
    return ok({"kicked": True})

@bp.post("/devices/<int:did>/block")
@api(perm="devices.manage")
def device_block(did):
    """Block or unblock a device; 404 for an unknown device, 422 for a bad flag."""
    d = g.conn.execute("SELECT * FROM devices WHERE id=?", (did,)).fetchone()
    if not d or not branch_access("device", did, allow_global=False):
        return err(404, "not_found", "device not found")
    try:
        blocked = flag(body(), "blocked", True)
    except BadFlag as e:
        return err(422, "invalid", str(e))
    g.conn.execute("UPDATE devices SET blocked=? WHERE id=?", (int(blocked), did))
    audit.log(g.conn, "device.blocked" if blocked else "device.unblocked", "device", did, {"mac": d["mac"]})
    if blocked:
        network.kick(
            g.conn, wy().cfg, wy().pool, d["account_id"], mac=d["mac"],
            reason="device_blocked", branch_id=branch_scope()
        )
    return ok({"id": did, "blocked": blocked})

def _expiry(value):
    """An optional ISO 8601 time with a time zone, in the stored UTC format; None / "" means no expiry."""
    if value is None or value == "":
        return None
    wrong = "expires_at must be a time with a zone, such as 2027-01-31T23:59:59Z"
    try:
        d = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if d.tzinfo is None or not 2000 <= d.year <= 9998:
            raise ValueError(wrong)
        return util.iso(d)
    except (AttributeError, ValueError):
        raise ValueError(wrong)

@bp.post("/api-keys")
@api(perm="api_keys.manage")
def keys_create():
    """Create an API key with a non-empty set of scopes; the key itself is shown once."""
    if branch_scope() is not None:
        return err(
            403,
            "global_scope_required",
            "This operation is available only to an unscoped owner or global API key"
        )
    b = body()
    raw = b.get("scopes", [])
    sc = set(raw) if isinstance(raw, list) and all(isinstance(x, str) for x in raw) else set()
    if not sc or not sc <= rbac.SCOPES:
        return err(422, "invalid_scopes", f"scopes must be a non-empty subset of {sorted(rbac.SCOPES)}")
    name = b.get("name", "key")
    if not isinstance(name, str) or not name.strip():
        return err(422, "invalid_input", "name must be non-empty text")
    try:
        per_minute = _whole("per_minute", b.get("per_minute", 120), 1)
        expires_at = _expiry(b.get("expires_at"))
    except ValueError as e:
        return err(422, "invalid_input", str(e))
    with tx(g.conn):
        k = security.create_api_key(g.conn, name.strip()[:60], sc, g.staff["id"], per_minute, expires_at)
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
    if branch_scope() is not None:
        return err(
            403,
            "global_scope_required",
            "This operation is available only to an unscoped owner or global API key"
        )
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
    if branch_scope() is not None:
        return err(
            403,
            "global_scope_required",
            "This operation is available only to an unscoped owner or global API key"
        )
    g.conn.execute("UPDATE api_keys SET revoked_at=? WHERE id=? AND revoked_at IS NULL", (util.iso(), kid))
    audit.log(g.conn, "api_key.revoked", "api_key", kid)
    return ok({"revoked": True})

@bp.get("/staff")
@api(perm="staff.manage")
def staff_list():
    """Staff accounts."""
    sql = "SELECT * FROM staff"
    params = []
    if branch_scope() is not None:
        sql += " WHERE branch_id=?"
        params.append(branch_scope())
    sql += " ORDER BY id"
    return ok(
        [
            {
                k: row[k] for k in (
                    "id", "username", "name", "role", "active", "branch_id", "last_login_at"
                )
            } for row in g.conn.execute(sql, params)
        ]
    )

@bp.post("/staff")
@api(perm="staff.manage")
def staff_create():
    """Create a staff account (audited); invalid input is rejected."""
    b = body()
    own_branch = branch_scope()
    if own_branch is not None and b.get("branch_id") not in (None, own_branch, str(own_branch)):
        return err(404, "not_found", "branch not found")
    assigned_branch = own_branch if own_branch is not None else b.get("branch_id")
    try:
        with tx(g.conn):
            sid = accounts.create_staff(
                g.conn,
                wy().cfg,
                b.get("username", ""),
                b.get("name", ""),
                b.get("role", ""),
                b.get("password", ""),
                assigned_branch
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
    if not branch_access("staff", sid, allow_global=False):
        return err(404, "not_found", "staff not found")
    try:
        active = flag(body(), "active", False)
    except BadFlag as e:
        return err(422, "invalid", str(e))
    try:
        accounts.set_staff_active(g.conn, sid, active, branch_id=branch_scope())
    except accounts.AccountError:
        # The row may disappear after branch_access() checked it; keep the API
        # contract stable and report a not-found result rather than HTTP 500.
        return err(404, "not_found", "staff not found")
    return ok({"id": sid})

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
    if not branch_access("account", aid):
        return err(404, "not_found", "customer not found")
    return ok({"id": aid, "created": new}, 201 if new else 200)

# ---- tab (café purchases on the customer's account)
@bp.get("/customers/<int:aid>/tab")
@api(perm="tab.manage", scope="tab:read")
def tab_get(aid):
    """A customer's tab: the amount due and its charges."""
    if not branch_access("account", aid):
        return err(404, "not_found", "customer not found")
    if not g.conn.execute("SELECT 1 FROM accounts WHERE id=?", (aid,)).fetchone():
        return err(404, "not_found", "customer not found")
    return ok(
        {
            "balance_due": tab_svc.balance(g.conn, aid, branch_scope()),
            "charges": [
                charge_dict(c) for c in tab_svc.list_charges(g.conn, aid, branch_id=branch_scope())
            ]
        }
    )

@bp.post("/customers/<int:aid>/charges")
@api(perm="tab.manage", scope="tab:write")
def tab_charge(aid):
    """Add a charge to a customer's tab; an Idempotency-Key makes a retry safe."""
    if not branch_access("account", aid):
        return err(404, "not_found", "customer not found")
    b = body()
    scope, key = _idem("tab:")
    try:
        ch, created = tab_svc.create_charge(
            g.conn, wy().cfg, account_id=aid, items=b.get("items"),
            amount=b.get("amount"), description=b.get("description", ""),
            staff=g.staff,
            idem_scope=scope, idem_key=key,
            allow_over_limit=bool(g.staff and g.staff["role"] in ("owner", "developer", "manager")
                                  and flag(b, "allow_over_limit", False)))
    except (tab_svc.TabError, ValueError, TypeError) as e:
        return err(422, "charge_failed", str(e))
    return ok(
        charge_dict(ch) | {
            "replayed": not created,
            "balance_due": tab_svc.balance(g.conn, aid, branch_scope())
        },
        201 if created else 200
    )

@bp.post("/customers/<int:aid>/collect")
@api(perm="tab.manage", scope="tab:write")
def tab_collect(aid):
    """Record a payment collected against a customer's tab."""
    if not branch_access("account", aid):
        return err(404, "not_found", "customer not found")
    b = body()
    method = b.get("method", "cash")
    if g.api_key and method != "wallet":
        return err(
            403, "human_staff_required",
            "A human cashier or manager must record drawer and bank collections."
        )
    try:
        res = tab_svc.collect(
            g.conn,
            wy().cfg,
            account_id=aid,
            amount=b.get("amount"),
            method=method,
            staff=g.staff
        )
    except (tab_svc.TabError, ValueError, TypeError) as e:
        return err(422, "collect_failed", str(e))
    return ok(res, 201)

__all__ = [name for name in globals() if not name.startswith('__')]
