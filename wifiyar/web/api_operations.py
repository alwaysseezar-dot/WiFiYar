"""API routes: operations domain."""
from .api import bp
from .api_common import *
import sqlite3

# ------------------------------------------------------------------ routers / health / audit / ops
@bp.get("/routers")
@api(perm="routers.view")
def routers_list():
    """Routers in the caller's branch (no secrets)."""
    sql = "SELECT * FROM routers"
    params = []
    if branch_scope() is not None:
        sql += " WHERE branch_id=?"
        params.append(branch_scope())
    sql += " ORDER BY id"
    return ok([routers_mod.public_view(row) for row in g.conn.execute(sql, params)])

@bp.post("/routers")
@api(perm="routers.manage")
def routers_create():
    """Register a router. The password is stored encrypted and never echoed; env:/file: secret references are refused here."""
    b = body()
    own_branch = branch_scope()
    try:
        requested_branch = int(b["branch_id"])
    except (KeyError, TypeError, ValueError):
        return err(422, "invalid_router", "branch_id is required")
    if own_branch is not None and requested_branch != own_branch:
        return err(404, "not_found", "branch not found")
    assigned_branch = own_branch if own_branch is not None else requested_branch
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
            rid = routers_mod.create_router(g.conn, wy().cfg, branch_id=assigned_branch, code=b["code"],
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
        if isinstance(e, sqlite3.IntegrityError):
            return err(422, "invalid_router", "a required router field is missing or not allowed")
        raise
    return ok({"id": rid}, 201)     # the password is never echoed

@bp.post("/routers/<int:rid>/test")
@api(perm="routers.manage")
def routers_test(rid):
    """Check that the router answers: version, board, uptime and whether its hotspot server exists. Never raises."""
    r = g.conn.execute("SELECT * FROM routers WHERE id=?", (rid,)).fetchone()
    if not r or not branch_access("router", rid, allow_global=False):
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
    if not branch_access("router", rid, allow_global=False):
        return err(404, "not_found", "router not found")
    queue.enqueue(g.conn, rid, "full_sync")
    audit.log(g.conn, "router.sync_requested", "router", rid)
    return ok({"queued": True}, 202)

@bp.get("/health")
@api(perm="health.view", scope="health:read")
def health_detail():
    """Overall health status and every component."""
    if branch_scope() is not None:
        return err(
            403,
            "global_scope_required",
            "This operation is available only to an unscoped owner or global API key"
        )
    st, comps = health.overall(g.conn, wy().cfg)
    return ok({"status": st, "components": comps})

@bp.get("/audit")
@api(perm="audit.view")
def audit_list():
    """Audit rows after `after_id`, optionally for one action."""
    if branch_scope() is not None:
        return err(
            403,
            "global_scope_required",
            "This operation is available only to an unscoped owner or global API key"
        )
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
    """Check the audit hash chain; only an unscoped owner may inspect the global chain."""
    if branch_scope() is not None:
        return err(
            403,
            "global_scope_required",
            "This operation is available only to an unscoped owner or global API key"
        )
    good, info = audit.verify_chain(g.conn)
    return ok({"intact": good, "rows" if good else "first_bad_id": info})

@bp.post("/backups")
@api(perm="backup.manage")
def backups_create():
    """Make a manual backup (audited)."""
    if branch_scope() is not None:
        return err(
            403,
            "global_scope_required",
            "This operation is available only to an unscoped owner or global API key"
        )
    info = backup.create(wy().cfg, "manual", g.conn)
    audit.log(g.conn, "backup.created", "backup", info["filename"], {"size": info["size"]})
    return ok(info, 201)

@bp.get("/backups")
@api(perm="backup.manage")
def backups_list():
    """List the backups."""
    if branch_scope() is not None:
        return err(
            403,
            "global_scope_required",
            "This operation is available only to an unscoped owner or global API key"
        )
    return ok(backup.list_backups(wy().cfg))

# ------------------------------------------------------------------ customer API (mobile app / website)

# ---- policies: the manager (panel) and the website (API key) edit the SAME rows
@bp.get("/settings")
@api(perm="settings.manage", scope="settings:read")
def settings_get():
    """All settings with their version and labels."""
    if branch_scope() is not None:
        return err(
            403,
            "global_scope_required",
            "This operation is available only to an unscoped owner or global API key"
        )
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
    if branch_scope() is not None:
        return err(
            403,
            "global_scope_required",
            "This operation is available only to an unscoped owner or global API key"
        )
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
@bp.get("/resources")
@api(perm="reservations.view", scope="reservations:read")
def resources_list():
    """Rooms and tables (resources), active ones first."""
    sql = "SELECT * FROM resources"
    params = []
    if branch_scope() is not None:
        sql += " WHERE branch_id IS NULL OR branch_id=?"
        params.append(branch_scope())
    sql += " ORDER BY active DESC,sort_order,id"
    return ok([dict(row) for row in g.conn.execute(sql, params)])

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
    scope_entity = {"customer": "account", "order": "order", "charge": "charge", "plan": "plan"}[entity]
    if not g.conn.execute(f"SELECT 1 FROM {tbl} WHERE id=?", (eid,)).fetchone():
        return err(404, "not_found", f"{entity} not found")
    if not branch_access(scope_entity, eid, allow_global=False):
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
    if entity not in ("customer", "order", "charge", "plan"):
        return err(422, "invalid", "unknown entity")
    q = "SELECT * FROM external_refs WHERE system=? AND entity=?"
    p = [system, entity]
    branch_tables = {
        "customer": "accounts",
        "order": "orders",
        "charge": "charges",
        "plan": "plans"
    }
    if branch_scope() is not None:
        table = branch_tables[entity]
        q += (
            f" AND entity_id IN (SELECT id FROM {table} "
            "WHERE branch_id IS NULL OR branch_id=?)"
        )
        p.append(branch_scope())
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

__all__ = [name for name in globals() if not name.startswith('__')]
