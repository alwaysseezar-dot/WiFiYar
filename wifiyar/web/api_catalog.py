"""API routes: catalog domain."""
import sqlite3
from .api import bp
from .api_common import *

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
    """Plans visible to the caller's branch, including shared plans."""
    sql = "SELECT * FROM plans"
    params = []
    if branch_scope() is not None:
        sql += " WHERE branch_id IS NULL OR branch_id=?"
        params.append(branch_scope())
    sql += " ORDER BY sort_order,id"
    return ok([plan_dict(p) for p in g.conn.execute(sql, params)])

@bp.post("/plans")
@api(perm="plans.manage", scope="plans:write")
def plans_create():
    """Create a plan (audited); branch staff create plans only in their own branch."""
    data = body()
    if branch_scope() is not None:
        requested = data.get("branch_id")
        if requested not in (None, branch_scope(), str(branch_scope())):
            return err(404, "not_found", "branch not found")
        data["branch_id"] = branch_scope()
    try:
        with tx(g.conn):
            pid = plans.create(g.conn, data)
            audit.log(g.conn, "plan.created", "plan", pid, data)
    except plans.PlanError as e:
        return err(422, "invalid_plan", str(e))
    return ok({"id": pid}, 201)

@bp.patch("/plans/<int:pid>")
@api(perm="plans.manage", scope="plans:write")
def plans_update(pid):
    """Update a plan in the caller's branch; shared plans are read-only to branch staff."""
    if not branch_access("plan", pid, allow_global=False):
        return err(404, "not_found", "plan not found")
    data = body()
    if branch_scope() is not None:
        requested = data.get("branch_id")
        if requested not in (None, branch_scope(), str(branch_scope())):
            return err(404, "not_found", "plan not found")
        data.pop("branch_id", None)
    try:
        with tx(g.conn):
            plans.update(g.conn, pid, data)
            audit.log(g.conn, "plan.updated", "plan", pid, data)
    except plans.PlanError as e:
        return err(422, "invalid_plan", str(e))
    return ok({"id": pid})

@bp.post("/discounts")
@api(perm="discounts.manage", scope="plans:write")
def discounts_create():
    """Create a discount (audited); branch staff may attach it only to their own branch plan."""
    data = body()
    if branch_scope() is not None:
        plan_id = data.get("plan_id")
        try:
            plan_id = int(plan_id)
        except (TypeError, ValueError):
            return err(422, "invalid_discount", "plan_id is invalid")
        if not branch_access("plan", plan_id, allow_global=False):
            return err(404, "not_found", "plan not found")
        data["plan_id"] = plan_id
    try:
        with tx(g.conn):
            did = plans.create_discount(g.conn, data)
            audit.log(g.conn, "discount.created", "discount", did, data)
    except (plans.PlanError, KeyError, ValueError, sqlite3.IntegrityError) as e:
        return err(422, "invalid_discount", str(e))
    return ok({"id": did}, 201)

# ------------------------------------------------------------------ customers / sessions / devices

@bp.get("/menu")
@api(perm="tab.manage", scope="tab:read")
def menu_list():
    """Menu items visible to the caller's branch, including shared items."""
    sql = "SELECT * FROM menu_items"
    params = []
    if branch_scope() is not None:
        sql += " WHERE branch_id IS NULL OR branch_id=?"
        params.append(branch_scope())
    sql += " ORDER BY active DESC,sort_order,category,id"
    return ok([dict(row) for row in g.conn.execute(sql, params)])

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

__all__ = [name for name in globals() if not name.startswith('__')]
