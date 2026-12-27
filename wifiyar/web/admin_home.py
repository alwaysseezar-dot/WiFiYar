"""ADMIN routes: home domain."""
import re
from .admin import bp
from .admin_common import *

@bp.get("/")
@staff_page("dashboard.view")
def dashboard():
    """Dashboard figures for the staff member's branch; support staff get only the number of online
    sessions."""
    d = reports.dashboard(g.conn, wy().cfg, _bs()) if rbac.can(
        g.staff["role"], "reports.view"
    ) or g.staff["role"] == "cashier" else None
    if g.staff["role"] == "support":
        live_sql = (
            "SELECT COUNT(*) n FROM sessions s JOIN routers r ON r.id=s.router_id "
            "JOIN accounts a ON a.id=s.account_id WHERE s.ended_at IS NULL"
        )
        live_params = []
        if _bs() is not None:
            live_sql += " AND r.branch_id=? AND (a.branch_id IS NULL OR a.branch_id=?)"
            live_params.extend((_bs(), _bs()))
        d = {"online_now_sessions": g.conn.execute(live_sql, live_params).fetchone()["n"]}
    worker_down = health.worker_status(g.conn, wy().cfg) == "down"
    st, comps = (
        health.overall(g.conn, wy().cfg)
        if _bs() is None and rbac.can(g.staff["role"], "health.view")
        else (None, {})
    )
    return render_template(
        "admin/dashboard.html",
        d=d,
        hstatus=st,
        worker_down=worker_down,
        now_items=_now_items(),
        floor=_floor_pins(),
    )

LATE_ORDER_MINUTES = 15

@bp.app_template_filter("age_min")
def age_min(stamp):
    """Whole minutes since a stored UTC time; 0 when there is none."""
    return max(0, int((util.now() - util.parse(stamp)).total_seconds() // 60)) if stamp else 0

def _floor_pins():
    """Spaces for the small live map on the today page: position on the plan and whether it is free."""
    if not rbac.can(g.staff["role"], "seats.manage"):
        return []
    from .floor import _spaces
    return [dict(x=p["r"]["map_x"], y=p["r"]["map_y"], name=p["r"]["name"],
                 state="soon" if p["soon"] else "busy" if p["sessions"] else "free") for p in _spaces()]

def _now_items():
    """What is waiting for staff right now, most urgent first: people seated and café orders in the queue."""
    from ..services import food, seats
    role, items = g.staff["role"], []
    if rbac.can(role, "seats.manage"):
        for x in seats.active(g.conn, _bs()):
            mins = age_min(x["started_at"])
            said = re.search(r"مدت اعلامی: (\d+)", x["note"] or "")
            plan = int(said.group(1)) if said else 0
            late = bool(plan) and mins > plan
            items.append(dict(mins=mins, full=plan or 60, late=late, title=x["resource"], sub=x["name"] or "",
                              state="از زمان اعلامی گذشته" if late else "حاضر", url=f"/admin/seats/{x['id']}/settle", action="حساب کردن"))
        owing = g.conn.execute(
            "SELECT DISTINCT s.id FROM seat_sessions s JOIN seat_orders l ON l.session_id=s.id "
            "JOIN food_orders o ON o.id=l.order_id WHERE s.status='paid' AND o.paid_with IS NULL AND o.status<>'cancelled'")
        for row in owing.fetchall():
            x = g.conn.execute("SELECT s.*, r.name resource FROM seat_sessions s JOIN resources r ON r.id=s.resource_id "
                               "WHERE s.id=?", (row["id"],)).fetchone()
            if _bs() is None or x["branch_id"] == _bs():
                items.append(dict(mins=age_min(x["ended_at"]), full=1, late=True, title=x["resource"],
                                  sub=x["name"] or "",
                                  state="سفارش منو تسویه نشده", url=f"/admin/seats/{x['id']}/settle", action="حساب کردن"))
        for x in seats.unpaid(g.conn, _bs()):
            items.append(dict(mins=age_min(x["ended_at"]), full=1, late=True, title=x["resource"], sub=x["name"] or "",
                              state="رفته، پول ثبت نشده", url=f"/admin/seats/{x['id']}/settle", action="حساب کردن"))
    if rbac.can(role, "queue.manage"):
        for o in food.queue(g.conn, g.staff["branch_id"]):
            mins = age_min(o["paid_at"])
            late = o["status"] != "ready" and mins >= LATE_ORDER_MINUTES
            items.append(dict(mins=mins, full=LATE_ORDER_MINUTES, late=late, title=f"سفارش {o['number']}",
                              sub=o["name"] or "", state="دیر شده" if late else food.STATUS_FA.get(o["status"], ""),
                              url="/admin/queue", action="دیدن"))
    return sorted(items, key=lambda i: (not i["late"], -i["mins"] / i["full"]))

# ---------------- customers ----------------
@bp.get("/customers")
@staff_page("customers.view")
def customers():
    """Customer list searchable by username, phone or name within the staff member's branch."""
    q = request.args.get("q", "").strip()
    sql = "SELECT * FROM accounts WHERE 1=1"
    p = []
    if q:
        sql += " AND (username LIKE ? OR phone LIKE ? OR name LIKE ?)"
        p += [f"%{q.casefold()}%", f"%{q}%", f"%{q}%"]
    if _bs() is not None:
        sql += " AND (branch_id IS NULL OR branch_id=?)"
        p.append(_bs())
    rows = g.conn.execute(sql + " ORDER BY id DESC LIMIT 100", p).fetchall()
    return render_template(
        "admin/customers.html", rows=rows, q=q,
        summ={row["id"]: credits.summary(g.conn, row["id"], _bs()) for row in rows}
    )

@bp.get("/customers/<int:aid>")
@staff_page("customers.view")
def customer(aid):
    """Customer detail: credit summary, devices, grants, recent sessions and orders, and the plans that can
    be given."""
    a = g.conn.execute("SELECT * FROM accounts WHERE id=?", (aid,)).fetchone()
    if not a or (_bs() is not None and a["branch_id"] not in (None, _bs())):
        abort(404)
    grants_sql = "SELECT * FROM credit_grants WHERE account_id=?"
    grants_params = [aid]
    sessions_sql = (
        "SELECT s.*,r.code rc FROM sessions s JOIN routers r ON r.id=s.router_id "
        "JOIN accounts a ON a.id=s.account_id WHERE s.account_id=?"
    )
    sessions_params = [aid]
    orders_sql = "SELECT * FROM orders WHERE account_id=?"
    orders_params = [aid]
    plans_sql = "SELECT * FROM plans WHERE active=1"
    plans_params = []
    if _bs() is not None:
        grants_sql += " AND (branch_id IS NULL OR branch_id=?)"
        grants_params.append(_bs())
        sessions_sql += " AND r.branch_id=? AND (a.branch_id IS NULL OR a.branch_id=?)"
        sessions_params.extend((_bs(), _bs()))
        orders_sql += " AND branch_id=?"
        orders_params.append(_bs())
        plans_sql += " AND (branch_id IS NULL OR branch_id=?)"
        plans_params.append(_bs())
    return render_template(
        "admin/customer.html",
        a=a,
        summ=credits.summary(g.conn, aid, _bs()),
        devices=network.account_devices(g.conn, aid, branch_id=_bs()),
        hidden_devices=network.hidden_device_count(g.conn, aid, _bs()),
        grants=g.conn.execute(grants_sql + " ORDER BY id DESC LIMIT 30", grants_params).fetchall(),
        sessions=g.conn.execute(
            sessions_sql + " ORDER BY s.id DESC LIMIT 20", sessions_params
        ).fetchall(),
        orders=g.conn.execute(
            orders_sql + " ORDER BY id DESC LIMIT 20", orders_params
        ).fetchall(),
        plans=g.conn.execute(plans_sql, plans_params).fetchall()
    )

@bp.post("/customers/<int:aid>/status")
@staff_page("customers.manage")
def customer_status(aid):
    """Change status only for an account owned by the caller's branch."""
    target = g.conn.execute("SELECT branch_id FROM accounts WHERE id=?", (aid,)).fetchone()
    if not target or (_bs() is not None and target["branch_id"] != _bs()):
        abort(404)
    st = request.form.get("status")
    try:
        accounts.set_customer_status(g.conn, aid, st, branch_id=_bs())
    except accounts.AccountError as e:
        flash(str(e), "error")
        return redirect(url_for("admin.customer", aid=aid))
    queue.enqueue_account_sync(g.conn, aid)
    if st == "suspended":
        network.kick(
            g.conn, wy().cfg, wy().pool, aid, reason="suspended", branch_id=_bs()
        )
    return redirect(url_for("admin.customer", aid=aid))

@bp.post("/customers/<int:aid>/kick")
@staff_page("sessions.kick")
def customer_kick(aid):
    """Disconnect the customer's sessions, or only one device when `mac` is given."""
    target = g.conn.execute("SELECT branch_id FROM accounts WHERE id=?", (aid,)).fetchone()
    if not target or (_bs() is not None and target["branch_id"] not in (None, _bs())):
        abort(404)
    network.kick(
        g.conn,
        wy().cfg,
        wy().pool,
        aid,
        mac=util.norm_mac(request.form.get("mac", "")) or None,
        reason="staff_kick",
        branch_id=_bs()
    )
    flash("قطع شد.", "success")
    return redirect(url_for("admin.sessions"))

@bp.post("/devices/<int:did>/block")
@staff_page("devices.manage")
def device_block(did):
    """Block or unblock a device; blocking also disconnects it."""
    d = g.conn.execute(
        "SELECT d.*,a.branch_id AS account_branch FROM devices d "
        "JOIN accounts a ON a.id=d.account_id WHERE d.id=?",
        (did,)
    ).fetchone() or abort(404)
    if _bs() is not None and (
        d["account_branch"] != _bs()
        or not g.conn.execute(
            "SELECT 1 FROM sessions s JOIN routers r ON r.id=s.router_id "
            "WHERE s.device_id=? AND r.branch_id=?",
            (did, _bs())
        ).fetchone()
    ):
        # The blocked flag belongs to the customer device globally. A branch operator
        # must not change it for a shared customer or a device owned by another branch.
        abort(404)
    blocked = request.form.get("blocked") == "1"
    g.conn.execute("UPDATE devices SET blocked=? WHERE id=?", (int(blocked), did))
    audit.log(g.conn, "device.blocked" if blocked else "device.unblocked", "device", did, {"mac": d["mac"]})
    if blocked:
        network.kick(
            g.conn, wy().cfg, wy().pool, d["account_id"], mac=d["mac"],
            reason="device_blocked", branch_id=_bs()
        )
    return redirect(url_for("admin.customer", aid=d["account_id"]))

@bp.post("/customers/<int:aid>/password")
@staff_page("customers.reset_password")
def customer_password(aid):
    """Reset a password only for an account owned by the caller's branch."""
    target = g.conn.execute("SELECT branch_id FROM accounts WHERE id=?", (aid,)).fetchone()
    if not target or (_bs() is not None and target["branch_id"] != _bs()):
        abort(404)
    try:
        accounts.reset_customer_password(
            g.conn, wy().cfg, aid, request.form.get("password", ""), branch_id=_bs()
        )
        flash("رمز موقت تنظیم شد؛ آن را به مشتری بدهید و بخواهید از پورتال تغییرش دهد.", "success")
    except accounts.AccountError as e:
        flash(str(e), "error")
    return redirect(url_for("admin.customer", aid=aid))

@bp.post("/customers/<int:aid>/credit")
@staff_page("credit.adjust")
def customer_credit(aid):
    """Give a customer a plan's credit by hand; a plan and a note are required."""
    p = g.conn.execute("SELECT * FROM plans WHERE id=?", (request.form.get("plan_id"),)).fetchone()
    a = g.conn.execute("SELECT branch_id FROM accounts WHERE id=?", (aid,)).fetchone()
    if not a or (_bs() is not None and a["branch_id"] not in (None, _bs())):
        abort(404)
    if not p or (_bs() is not None and p["branch_id"] not in (None, _bs())):
        abort(404)
    if (
        not a or (_bs() is not None and a["branch_id"] not in (None, _bs()))
        or not p or (_bs() is not None and p["branch_id"] not in (None, _bs()))
        or not request.form.get("note", "").strip()
    ):
        flash("بسته و توضیح الزامی است.", "error")
    else:
        accounts.adjust_credit(
            g.conn, aid, plans.snapshot(p), request.form["note"], g.staff["id"], branch_id=_bs()
        )
        queue.enqueue_account_sync(g.conn, aid)
        flash("اعتبار اضافه شد.", "success")
    return redirect(url_for("admin.customer", aid=aid))

@bp.get("/sessions")
@staff_page("sessions.view")
def sessions():
    """Sessions that are still open (online now)."""
    sql = (
        "SELECT s.*,a.name,a.phone,r.code rc FROM sessions s "
        "JOIN accounts a ON a.id=s.account_id JOIN routers r ON r.id=s.router_id "
        "WHERE s.ended_at IS NULL"
    )
    params = []
    if _bs() is not None:
        sql += " AND r.branch_id=? AND (a.branch_id IS NULL OR a.branch_id=?)"
        params.extend((_bs(), _bs()))
    rows = g.conn.execute(sql + " ORDER BY s.started_at DESC", params).fetchall()
    return render_template("admin/sessions.html", rows=rows)

__all__ = [name for name in globals() if not name.startswith('__')]
