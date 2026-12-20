"""ADMIN routes: home domain."""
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
        d = {
            "online_now_sessions": g.conn.execute(
                "SELECT COUNT(*) n FROM sessions WHERE ended_at IS NULL"
            ).fetchone()["n"]
        }
    st, comps = health.overall(g.conn, wy().cfg) if rbac.can(g.staff["role"], "health.view") else (None, {})
    return render_template("admin/dashboard.html", d=d, hstatus=st)

# ---------------- POS / cashier ----------------

@bp.get("/customers")
@staff_page("customers.view")
def customers():
    """Customer list with a search on phone or name, limited to the staff member's branch."""
    q = request.args.get("q", "").strip()
    sql = "SELECT * FROM accounts WHERE 1=1"
    p = []
    if q:
        sql += " AND (phone LIKE ? OR name LIKE ?)"
        p += [f"%{q}%", f"%{q}%"]
    if _bs() is not None:
        sql += " AND (branch_id IS NULL OR branch_id=?)"
        p.append(_bs())
    rows = g.conn.execute(sql + " ORDER BY id DESC LIMIT 100", p).fetchall()
    return render_template(
        "admin/customers.html", rows=rows, q=q, summ={r["id"]: credits.summary(g.conn, r["id"]) for r in rows}
    )

@bp.get("/customers/<int:aid>")
@staff_page("customers.view")
def customer(aid):
    """Customer detail: credit summary, devices, grants, recent sessions and orders, and the plans that can
    be given."""
    a = g.conn.execute("SELECT * FROM accounts WHERE id=?", (aid,)).fetchone() or abort(404)
    return render_template("admin/customer.html", a=a, summ=credits.summary(g.conn, aid),
        devices=network.account_devices(g.conn, aid),
        hidden_devices=network.hidden_device_count(g.conn, aid),
        grants=g.conn.execute("SELECT * FROM credit_grants WHERE account_id=? ORDER BY id DESC LIMIT 30", (aid,)).fetchall(),
        sessions=g.conn.execute("SELECT s.*,r.code rc FROM sessions s JOIN routers r ON r.id=s.router_id WHERE account_id=? ORDER BY s.id DESC LIMIT 20", (aid,)).fetchall(),
        orders=g.conn.execute("SELECT * FROM orders WHERE account_id=? ORDER BY id DESC LIMIT 20", (aid,)).fetchall(),
        plans=g.conn.execute("SELECT * FROM plans WHERE active=1").fetchall())

@bp.post("/customers/<int:aid>/status")
@staff_page("customers.manage")
def customer_status(aid):
    """Change a customer's status (for example suspend) and queue the router sync."""
    st = request.form.get("status")
    try:
        accounts.set_customer_status(g.conn, aid, st)
    except accounts.AccountError as e:
        flash(str(e), "error")
        return redirect(url_for("admin.customer", aid=aid))
    queue.enqueue_account_sync(g.conn, aid)
    if st == "suspended":
        network.kick(g.conn, wy().cfg, wy().pool, aid, reason="suspended")
    return redirect(url_for("admin.customer", aid=aid))

@bp.post("/customers/<int:aid>/kick")
@staff_page("sessions.kick")
def customer_kick(aid):
    """Disconnect the customer's sessions, or only one device when `mac` is given."""
    network.kick(
        g.conn,
        wy().cfg,
        wy().pool,
        aid,
        mac=util.norm_mac(request.form.get("mac", "")) or None,
        reason="staff_kick"
    )
    flash("قطع شد.", "success")
    return redirect(request.referrer or url_for("admin.sessions"))

@bp.post("/devices/<int:did>/block")
@staff_page("devices.manage")
def device_block(did):
    """Block or unblock a device; blocking also disconnects it."""
    d = g.conn.execute("SELECT * FROM devices WHERE id=?", (did,)).fetchone() or abort(404)
    blocked = request.form.get("blocked") == "1"
    g.conn.execute("UPDATE devices SET blocked=? WHERE id=?", (int(blocked), did))
    audit.log(g.conn, "device.blocked" if blocked else "device.unblocked", "device", did, {"mac": d["mac"]})
    if blocked:
        network.kick(g.conn, wy().cfg, wy().pool, d["account_id"], mac=d["mac"], reason="device_blocked")
    return redirect(url_for("admin.customer", aid=d["account_id"]))

@bp.post("/customers/<int:aid>/password")
@staff_page("customers.reset_password")
def customer_password(aid):
    """Set a temporary password for a customer who forgot theirs; the customer changes it in the portal."""
    try:
        accounts.reset_customer_password(g.conn, wy().cfg, aid, request.form.get("password", ""))
        flash("رمز موقت تنظیم شد؛ آن را به مشتری بدهید و بخواهید از پورتال تغییرش دهد.", "success")
    except accounts.AccountError as e:
        flash(str(e), "error")
    return redirect(url_for("admin.customer", aid=aid))

@bp.post("/customers/<int:aid>/credit")
@staff_page("credit.adjust")
def customer_credit(aid):
    """Give a customer a plan's credit by hand; a plan and a note are required."""
    p = g.conn.execute("SELECT * FROM plans WHERE id=?", (request.form.get("plan_id"),)).fetchone()
    if not p or not request.form.get("note", "").strip():
        flash("بسته و توضیح الزامی است.", "error")
    else:
        accounts.adjust_credit(g.conn, aid, plans.snapshot(p), request.form["note"], g.staff["id"])
        queue.enqueue_account_sync(g.conn, aid)
        flash("اعتبار اضافه شد.", "success")
    return redirect(url_for("admin.customer", aid=aid))

@bp.get("/sessions")
@staff_page("sessions.view")
def sessions():
    """Sessions that are still open (online now)."""
    rows = g.conn.execute(
        "SELECT s.*,a.name,a.phone,r.code rc FROM sessions s JOIN accounts a ON a.id=s.account_id JOIN routers r ON r.id=s.router_id WHERE s.ended_at IS NULL ORDER BY s.started_at DESC"
    ).fetchall()
    return render_template("admin/sessions.html", rows=rows)

# ---------------- plans ----------------

__all__ = [name for name in globals() if not name.startswith('__')]
