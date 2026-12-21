"""API routes: catalog domain."""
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

__all__ = [name for name in globals() if not name.startswith('__')]
