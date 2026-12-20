"""Staff web panel (server-rendered). Every route declares its permission; roles never rely on hidden links."""
import re
import csv, io, json, uuid
from flask import Blueprint, g, render_template, request, redirect, url_for, flash, abort, Response
from .. import util, security, audit, rbac, health, backup, alerts, routers as routers_mod
from ..db import tx
from ..services import (
    withdrawals,
    accounts, credits, network, orders, plans, reports, ledger, shifts,
    wallet as wallet_svc, tab as tab_svc, reservations as resv,
)
from .. import settings as settings_mod
from ..sync import queue
from .auth import staff_page, public_page, client_ip, set_session
from . import wy

bp = Blueprint("admin", __name__, url_prefix="/admin")

def _bs():
    """Branch id of the signed-in staff member; None means all branches."""
    return g.staff["branch_id"]

@bp.route("/login", methods=["GET", "POST"])
@public_page
def login():
    """Staff login page: rate-limited, audits failed and successful attempts, and opens the dashboard on success."""
    cfg = wy().cfg
    if request.method == "POST":
        name = request.form.get("username", "")
        if security.login_blocked(g.conn, cfg, client_ip(), name):
            abort(429)
        flooded = security.login_flooded(g.conn, cfg, client_ip(), name)
        if flooded:
            security.flooded_login_delay()          # a flood of made-up names: no hashing, same answer and timing
            st, row = "bad", None
        else:
            st, row = accounts.staff_login(
                g.conn,
                cfg,
                request.form.get("username", ""),
                request.form.get("password", ""),
                request.form.get("totp", "")
            )
        if st == "ok":
            set_session("staff", row["id"], cfg.STAFF_ABSOLUTE_H * 3600, replace_token=g.staff_token)
            audit.log(
                g.conn,
                "staff.login",
                "staff",
                row["id"],
                {},
                actor={"actor_type": "staff", "actor_id": str(row["id"]), "actor_name": row["username"]}
            )
            return redirect(url_for("admin.dashboard"))
        security.login_failed(g.conn, cfg, client_ip(), name)
        if not flooded:                              # a flood must not also fill the audit log
            audit.log(
                g.conn,
                "staff.login_failed",
                "staff",
                None,
                {"username": request.form.get("username", "")[:40], "reason": st}
            )
        flash("نام کاربری یا رمز عبور نادرست است." if st != "locked" else "حساب موقتاً قفل شده است.", "error")
    return render_template("admin/login.html")

@bp.post("/logout")
@public_page
def logout():
    """Sign the staff member out: audit entry, revoke the session and drop the cookie."""
    if g.staff:
        audit.log(g.conn, "staff.logout", "staff", g.staff["id"])
    security.destroy_session(g.conn, g.staff_token)
    g.cookies.append(("staff", None, 0))
    return redirect(url_for("admin.login"))

@bp.route("/password", methods=["GET", "POST"])
@staff_page(None)
def password():
    """Change the staff member's own password; on success the cookie is dropped and they sign in again."""
    if request.method == "POST":
        try:
            accounts.change_staff_password(
                g.conn, wy().cfg, g.staff["id"], request.form.get("old", ""), request.form.get("new", "")
            )
            g.cookies.append(("staff", None, 0))
            flash("رمز تغییر کرد؛ دوباره وارد شوید.", "success")
            return redirect(url_for("admin.login"))
        except accounts.AccountError as e:
            flash(str(e), "error")
    return render_template("admin/password.html")

@bp.route("/2fa", methods=["GET", "POST"])
@staff_page(None)
def twofa():
    """Enable or disable two-step login (TOTP) for the signed-in staff member."""
    cfg = wy().cfg
    act = request.form.get("act")
    if request.method == "POST":
        try:
            if act == "start":
                accounts.totp_begin(g.conn, cfg, g.staff["id"])
            elif act == "enable":
                accounts.totp_enable(g.conn, cfg, g.staff["id"], request.form.get("code", ""))
                flash("ورود دو مرحله‌ای فعال شد ✓", "success")
            elif act == "disable":
                accounts.totp_disable(
                    g.conn, cfg, g.staff["id"], request.form.get("password", ""), request.form.get("code", "")
                )
                flash("ورود دو مرحله‌ای غیرفعال شد.", "success")
        except accounts.AccountError as e:
            flash(str(e), "error")
        return redirect(url_for("admin.twofa"))
    row = g.conn.execute("SELECT totp_enabled FROM staff WHERE id=?", (g.staff["id"],)).fetchone()
    secret = accounts.totp_pending_secret(g.conn, cfg, g.staff["id"])
    return render_template("admin/twofa.html", enabled=bool(row["totp_enabled"]), secret=secret,
        uri=security.totp_uri(secret, g.staff["username"], cfg.BRAND) if secret else None,
                           grouped=(
                               " ".join(secret[i:i + 4] for i in range(0, len(secret), 4)) if secret else None
                           ),
                           required=g.staff["role"] in cfg.REQUIRE_2FA_ROLES)

@bp.post("/staff/<int:sid>/2fa-reset")
@staff_page("staff.manage")
def staff_2fa_reset(sid):
    """Reset a staff member's two-step sign-in (needs staff.manage)."""
    accounts.totp_admin_reset(g.conn, sid)
    flash("ورود دو مرحله‌ای این کاربر بازنشانی شد.", "success")
    return redirect(url_for("admin.staff_page_view"))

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
@bp.route("/pos", methods=["GET", "POST"])
@staff_page("sales.create")
def pos():
    """Point of sale: sell a plan at the counter; a repeated submit is recognised by its idempotency key."""
    cfg = wy().cfg
    plist = plans.list_sellable(g.conn, "cashier", _bs())
    result = None
    if request.method == "POST":
        f = request.form
        kind = f.get("kind", "credit")
        try:
            shifts.require_open(g.conn, cfg, g.staff, f.get("method", "cash"), orders.OrderError)       # BEFORE a walk-in account is created
            aid = None
            if kind == "credit":
                aid, _ = accounts.create_walkin(g.conn, f.get("name"), f.get("phone"), _bs())
            o, delivered, created = orders.sell_at_cashier(g.conn, cfg, g.staff,
                plan_id=int(f.get("plan_id", 0)), payment_method=f.get("method", "cash"), kind=kind,
                account_id=aid,
                                                           quantity=int(f.get("quantity", 1) or 1),
                                                           discount_code=f.get("discount") or None,
                                                           redeem_days=(
                                                               int(f["redeem_days"]) if f.get("redeem_days") else None
                                                           ),
                                                           idem_key=(f.get("idem") or "")[:64] or None)
            if aid:
                queue.enqueue_account_sync(g.conn, aid)
            if not created:
                flash("این فروش قبلاً ثبت شده بود (ثبت تکراری انجام نشد).", "success")
            result = (o, delivered)
        except (orders.OrderError, accounts.AccountError, ValueError) as e:
            flash(str(e), "error")
    return render_template(
        "admin/pos.html",
        plans=plist,
        result=result,
        idem=uuid.uuid4().hex,
        shift_missing=cfg.SHIFT_REQUIRED and shifts.get_open(g.conn, shifts.drawer_of(g.staff)) is None
    )

@bp.route("/shift", methods=["GET", "POST"])
@staff_page("shifts.close")
def shift():
    """Cashier shift: open it with the opening cash, close it with the counted cash/card/transfer, and record cash moves."""
    cfg = wy().cfg
    d = shifts.drawer_of(g.staff)
    if request.method == "POST":
        f = request.form
        act = f.get("action", "")
        try:
            if act == "open":
                shifts.open_shift(g.conn, cfg, g.staff, f.get("opening_cash"), f.get("note", ""))
                flash("شیفت شروع شد ✓", "success")
            elif act == "close":
                s = shifts.close(
                    g.conn,
                    cfg,
                    g.staff,
                    f.get("counted_cash"),
                    f.get("note", ""),
                    f.get("counted_pos"),
                    f.get("counted_transfer")
                )
                df = s["difference"]
                flash(
                    "شیفت بسته شد ✓" + (" — نقد درست است." if df == 0 else f" — اختلاف نقد: {df:+,}"),
                    "success" if df == 0 else "error"
                )
            elif act == "cash":
                shifts.cash_move(g.conn, g.staff, f.get("kind"), f.get("amount"), f.get("reason"))
                flash("ثبت شد ✓", "success")
            else:
                abort(400)
        except shifts.ShiftError as e:
            flash(str(e), "error")
        return redirect(url_for("admin.shift"))
    sh = shifts.get_open(g.conn, d)
    sm = shifts.summary(g.conn, sh) if sh else None
    reveal = rbac.can(g.staff["role"], "shifts.view_all")
    late = shifts.overdue(g.conn, cfg, d)
    return render_template("admin/shift.html", sh=sh,
        sm=(sm if reveal else shifts.blind(sm)) if sm else None, reveal=reveal,
        prev=shifts.last_closed(g.conn, d),
                           late=late[0][1] if late else None,
                           mine=shifts.list_shifts(g.conn, g.staff["id"], limit=10),
                           required=cfg.SHIFT_REQUIRED)

@bp.get("/shifts")
@staff_page("shifts.view_all")
def shifts_page():
    """Cash shifts (optionally only those waiting for review), the shifts open now and the overdue ones."""
    cfg = wy().cfg
    return render_template("admin/shifts.html",
        rows=shifts.list_shifts(g.conn, None, _bs(), review_only=request.args.get("review") == "1"),
        review=request.args.get("review") == "1",
                           open_now=[(s, shifts.summary(g.conn, s)) for s in g.conn.execute("SELECT c.*, o.username opener FROM cash_shifts c JOIN staff o ON o.id=c.staff_id WHERE c.status='open'").fetchall()],
                           late={s["id"]: h for s, h in shifts.overdue(g.conn, cfg)},
                           can_manage=rbac.can(g.staff["role"], "shifts.manage"))

@bp.get("/shifts/<int:sid>")
@staff_page("shifts.view_all")
def shift_detail(sid):
    """One cash shift with its summary; 404 when it does not exist."""
    sh = shifts.get_shift(g.conn, sid)
    if not sh:
        abort(404)
    return render_template(
        "admin/shift_detail.html",
        sh=sh,
        sm=shifts.summary(g.conn, sh),
        can_manage=rbac.can(g.staff["role"], "shifts.manage")
    )

@bp.post("/shifts/<int:sid>/review")
@staff_page("shifts.manage")
def shift_review(sid):
    """Record a manager's review comment on a shift."""
    try:
        shifts.review(g.conn, g.staff, sid, request.form.get("comment", ""))
        flash("بررسی مدیر ثبت شد ✓", "success")
    except shifts.ShiftError as e:
        flash(str(e), "error")
    return redirect(url_for("admin.shift_detail", sid=sid))

@bp.post("/shifts/<int:sid>/force-close")
@staff_page("shifts.manage")
def shift_force_close(sid):
    """Close a shift from the manager side with the counted cash and a note."""
    f = request.form
    try:
        shifts.close(
            g.conn,
            wy().cfg,
            g.staff,
            f.get("counted_cash"),
            f.get("note", ""),
            None,
            None,
            forced=True,
            shift_id=sid
        )
        flash("شیفت به‌صورت اجباری بسته شد و برای بررسی علامت خورد.", "success")
    except shifts.ShiftError as e:
        flash(str(e), "error")
    return redirect(url_for("admin.shifts_page"))

# ---------------- customers ----------------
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
@bp.route("/plans", methods=["GET", "POST"])
@staff_page("plans.view")
def plans_page():
    """List, create and edit sellable plans (owner/manager only for changes; denied attempts are audited)."""
    if request.method == "POST":
        if not rbac.can(g.staff["role"], "plans.manage"):
            audit.log(g.conn, "access.denied", "route", "admin.plans_page", {"method": "POST"})
            abort(403)
        f = request.form
        down = int(f.get("down_kbps") or 2048)
        d = {"code": f.get("code") or "p" + __import__("secrets").token_hex(3), "name": f.get("name"),
            "description": f.get("description", ""), "price": f.get("price"),
             "time_seconds": int(float(f.get("time_minutes") or 0) * 60),
             "data_bytes": int(float(f.get("data_mb") or 0) * 1024 * 1024),
             "validity_seconds": int(float(f.get("validity_hours") or 0) * 3600), "down_kbps": down,
             "up_kbps": int(f.get("up_kbps") or max(1, down // 2)), "devices": f.get("devices") or 1,
             "sell_online": 1 if f.get("sell_online") else 0, "sell_cashier": 1 if f.get("sell_cashier") else 0,
             "time_mode": f.get("time_mode", "connected"), "start_mode": f.get("start_mode", "purchase")}
        try:
            with tx(g.conn):
                if f.get("id"):
                    plans.update(g.conn, int(f["id"]), {k: v for k, v in d.items() if k != "code"})
                    audit.log(g.conn, "plan.updated", "plan", f["id"], d)
                else:
                    pid = plans.create(g.conn, d)
                    audit.log(g.conn, "plan.created", "plan", pid, d)
            flash("ذخیره شد.", "success")
        except (plans.PlanError, ValueError) as e:
            flash(str(e), "error")
        return redirect(url_for("admin.plans_page"))
    edit = g.conn.execute(
        "SELECT * FROM plans WHERE id=?", (request.args.get("edit", 0, type=int),)
    ).fetchone() if request.args.get("edit") else None
    return render_template(
        "admin/plans.html",
        edit=edit,
        rows=g.conn.execute("SELECT * FROM plans ORDER BY active DESC,sort_order,id").fetchall(),
        discounts=g.conn.execute("SELECT * FROM discounts ORDER BY id DESC").fetchall()
    )

@bp.post("/plans/<int:pid>/toggle")
@staff_page("plans.manage")
def plan_toggle(pid):
    """Switch a plan between active and inactive (audited)."""
    with tx(g.conn):
        g.conn.execute("UPDATE plans SET active=1-active,updated_at=? WHERE id=?", (util.iso(), pid))
        audit.log(g.conn, "plan.toggled", "plan", pid)
    return redirect(url_for("admin.plans_page"))

@bp.post("/discounts")
@staff_page("discounts.manage")
def discount_create():
    """Create a discount code from the form."""
    f = request.form
    try:
        with tx(g.conn):
            did = plans.create_discount(
                g.conn,
                {
                    "name": f.get("name"),
                    "code": f.get("code"),
                    "kind": f.get("kind"),
                    "value": f.get("value"),
                    "plan_id": f.get("plan_id") or None,
                    "channel": f.get("channel") or None
                }
            )
            audit.log(g.conn, "discount.created", "discount", did, dict(f))
    except (plans.PlanError, ValueError, KeyError, TypeError) as e:      # TypeError: a missing field reaches int(None)
        flash(str(e), "error")
    return redirect(url_for("admin.plans_page"))

# ---------------- orders / tokens ----------------
@bp.get("/orders")
@staff_page("sales.view")
def orders_page():
    """Sales list; staff without sales.view_all see only their own orders, branch staff only their branch."""
    sql = "SELECT o.*,a.phone,a.kind akind,s.username su FROM orders o LEFT JOIN accounts a ON a.id=o.account_id LEFT JOIN staff s ON s.id=o.staff_id WHERE 1=1"
    p = []
    if not rbac.can(g.staff["role"], "sales.view_all"):
        sql += " AND o.staff_id=?"
        p.append(g.staff["id"])
    if _bs() is not None:
        sql += " AND o.branch_id=?"
        p.append(_bs())
    due = []
    if rbac.can(g.staff["role"], "sales.refund"):
        due = g.conn.execute(
            "SELECT f.*,o.public_id,a.phone FROM refunds f JOIN orders o ON o.id=f.order_id "
            "LEFT JOIN accounts a ON a.id=o.account_id WHERE f.status='due' ORDER BY f.id"
        ).fetchall()
    return render_template(
        "admin/orders.html",
        rows=g.conn.execute(sql + " ORDER BY o.id DESC LIMIT 200", p).fetchall(),
        plan_name=lambda o: json.loads(o["plan_snapshot"])["name"],
        due_refunds=due,
        plans_list=plans.list_sellable(g.conn, "cashier", _bs())
    )

def _own_order(oid):
    """Load an order the staff member may see (own orders unless sales.view_all, own branch); 404
    otherwise."""
    o = g.conn.execute(
        "SELECT o.*,a.phone,a.name cname,s.name sname FROM orders o LEFT JOIN accounts a ON a.id=o.account_id LEFT JOIN staff s ON s.id=o.staff_id WHERE o.id=?",
        (oid,)
    ).fetchone()
    if (
        not o
        or (not rbac.can(g.staff["role"], "sales.view_all") and o["staff_id"] != g.staff["id"])
        or (_bs() is not None and o["branch_id"] != _bs())
    ):
        abort(404)
    return o

@bp.get("/orders/<int:oid>/receipt")
@staff_page("sales.view")
def order_receipt(oid):
    """Printable receipt of an order."""
    o = _own_order(oid)
    return render_template("admin/receipt.html", o=o, snap=json.loads(o["plan_snapshot"]))

@bp.get("/orders/export.csv")
@staff_page("reports.export")
def orders_csv():
    """Export orders as CSV for a period; the export itself is audited."""
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(
        [
            "date_utc",
            "order",
            "channel",
            "method",
            "plan",
            "qty",
            "list",
            "discount",
            "amount",
            "refunded",
            "status",
            "staff"
        ]
    )
    sql = "SELECT o.*,s.username su FROM orders o LEFT JOIN staff s ON s.id=o.staff_id WHERE 1=1"
    p = []
    if _bs() is not None:
        sql += " AND o.branch_id=?"
        p.append(_bs())
    for o in g.conn.execute(sql + " ORDER BY o.id", p):
        w.writerow(
            [
                o["created_at"],
                o["public_id"],
                o["channel"],
                o["paid_from"] or o["payment_method"],
                util.safe_csv(json.loads(o["plan_snapshot"])["name"]),
                o["quantity"],
                o["list_amount"],
                o["discount_amount"],
                o["amount"],
                o["refunded_amount"],
                o["status"],
                util.safe_csv(o["su"] or "online")
            ]
        )
    audit.log(g.conn, "report.exported", "report", "orders", {})
    return Response(
        out.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=orders.csv"}
    )

@bp.post("/orders/<int:oid>/correct")
@staff_page("sales.correct")
def order_correct(oid):
    """Correct a mistaken, completely unused sale: money to the customer's credit, or exchange of a pass."""
    _own_order(oid)
    try:
        plan = request.form.get("new_plan_id")
        out = orders.correct_sale(g.conn, wy().cfg, oid, request.form.get("reason", ""), g.staff,
                                  int(plan) if plan else None)
        for a in out["accounts"]:
            queue.enqueue_account_sync(g.conn, a)
            network.kick(g.conn, wy().cfg, wy().pool, a, reason="refund")
        if out["tokens"]:
            flash("بستهٔ جدید صادر شد: " + " ، ".join(t["code"] for t in out["tokens"]), "ok")
        else:
            flash("فروش اصلاح شد و مبلغ به اعتبار مشتری برگشت.", "ok")
    except (orders.OrderError, ValueError) as e:
        flash(str(e), "error")
    return redirect(url_for("admin.orders_page"))

@bp.get("/withdrawals")
@staff_page("wallet.payout")
def withdrawals_page():
    """Customers' requests to take money out of their credit, with the three steps for the clerk."""
    return render_template("admin/withdrawals.html", rows=withdrawals.open_requests(g.conn),
                           done_rows=withdrawals.history(g.conn), status_fa=withdrawals.STATUS_FA)

@bp.post("/withdrawals/<int:wid>/<step>")
@staff_page("wallet.payout")
def withdrawal_step(wid, step):
    """approve | done | reject one request; a refused step shows its reason."""
    try:
        if step == "approve":
            withdrawals.approve(g.conn, wid, g.staff)
        elif step == "done":
            withdrawals.done(g.conn, wy().cfg, wid, g.staff)
        elif step == "reject":
            withdrawals.reject(g.conn, wid, g.staff, request.form.get("reason", ""))
        else:
            abort(404)
    except withdrawals.WithdrawalError as e:
        flash(str(e), "error")
    return redirect(url_for("admin.withdrawals_page"))

@bp.post("/order-refunds/<int:fid>/done")
@staff_page("sales.refund")
def order_refund_done(fid):
    """Record that a due refund of an internet sale was paid out, with the method used."""
    try:
        orders.refund_done(g.conn, fid, g.staff, request.form.get("method", "gateway"), cfg=wy().cfg)
        flash("برگشت وجه ثبت شد.", "success")
    except orders.OrderError as e:
        flash(str(e), "error")
    return redirect(url_for("admin.orders_page"))

@bp.get("/tokens")
@staff_page("tokens.view")
def tokens_page():
    """The latest 300 tokens."""
    return render_template(
        "admin/tokens.html",
        rows=g.conn.execute(
            "SELECT t.*,a.phone FROM tokens t LEFT JOIN accounts a ON a.id=t.account_id ORDER BY t.id DESC LIMIT 300"
        ).fetchall()
    )

@bp.post("/tokens/<int:tid>/revoke")
@staff_page("tokens.revoke")
def token_revoke(tid):
    """Revoke a token with a reason."""
    try:
        orders.revoke_token(g.conn, tid, request.form.get("reason", "revoked by staff"), g.staff)
        flash("توکن باطل شد.", "success")
    except orders.OrderError as e:
        flash(str(e), "error")
    return redirect(url_for("admin.tokens_page"))

# ---------------- reports ----------------
@bp.get("/reports")
@staff_page("reports.view")
def reports_page():
    """Sales and usage reports for a date range; an invalid range shows the message and the default range."""
    a = (request.args.get("start"), request.args.get("end"))
    try:
        s = reports.sales(g.conn, wy().cfg, *a, _bs())
        u = reports.usage(g.conn, wy().cfg, *a, _bs())
    except ValueError as e:
        flash(str(e), "error")
        s = reports.sales(g.conn, wy().cfg, None, None, _bs())
        u = reports.usage(g.conn, wy().cfg, None, None, _bs())
    return render_template(
        "admin/reports.html",
        peak=reports.peak_hours(g.conn, wy().cfg, s["start"], s["end"], _bs()),
        s=s,
        u=u,
        liab=reports.liability(g.conn, wy().cfg, _bs()),
        tb=ledger.trial_balance(g.conn, *reports.day_range(wy().cfg, s["start"], s["end"])[:2])
    )

@bp.get("/reports/export.csv")
@staff_page("reports.export")
def reports_csv():
    """Download the sales report as CSV; an invalid range goes back to the report page with the message."""
    try:
        s = reports.sales(g.conn, wy().cfg, request.args.get("start"), request.args.get("end"), _bs())
    except ValueError as e:      # a bad date / a reversed or too long range: the same message the report page shows
        flash(str(e), "error")
        return redirect(url_for("admin.reports_page"))
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["day", "orders", "gross", "discounts", "paid", "refunds", "net"])
    for d, x in s["by_day"].items():
        w.writerow(
            [util.safe_csv(d), x["orders"], x["gross"], x["discounts"], x["paid"], x["refunds"], x["net"]]
        )
    audit.log(g.conn, "report.exported", "report", "sales", {"start": s["start"], "end": s["end"]})
    return Response(
        out.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=sales-{s['start']}-{s['end']}.csv"}
    )

# ---------------- infrastructure ----------------
@bp.route("/routers", methods=["GET", "POST"])
@staff_page("routers.view")
def routers_page():
    """List routers and register a new one (password stored encrypted, never shown again)."""
    if request.method == "POST":
        if not rbac.can(g.staff["role"], "routers.manage"):
            audit.log(g.conn, "access.denied", "route", "admin.routers_page", {"method": "POST"})
            abort(403)
        f = request.form
        try:
            with tx(g.conn):
                routers_mod.create_router(g.conn, wy().cfg, branch_id=int(f["branch_id"]), code=f["code"],
                    name=f["name"], host=f["host"], username=f["username"], password=f["password"],
                    port=int(f.get("port") or 8729), use_tls=f.get("use_tls") == "1",
                    tls_fingerprint=f.get("tls_fingerprint") or None, login_mode=f.get("login_mode", "api"))
            flash("روتر ثبت شد؛ رمز به‌صورت رمزنگاری‌شده فقط روی سرور نگهداری می‌شود.", "success")
        except (ValueError, KeyError) as e:
            flash(f"ثبت نشد: {e}", "error")
        except Exception as e:
            flash("کد روتر تکراری است." if "UNIQUE" in str(e) else "خطا", "error")
        return redirect(url_for("admin.routers_page"))
    return render_template(
        "admin/routers.html",
        rows=[routers_mod.public_view(r) for r in g.conn.execute("SELECT * FROM routers")],
        branches=g.conn.execute("SELECT * FROM branches").fetchall()
    )

@bp.post("/routers/<int:rid>/test")
@staff_page("routers.manage")
def router_test(rid):
    """Try the API connection of one router and report the result as a flash message."""
    r = g.conn.execute("SELECT * FROM routers WHERE id=?", (rid,)).fetchone() or abort(404)
    try:
        a = wy().pool.get(r)
        res = a.system_resource()
        servers = a.hotspot_servers()
        if r["hotspot_server"] in servers:
            flash(
                f"اتصال موفق ✓  نسخه RouterOS: {res['version']} · مدل: {res['board']} · هات‌اسپات «{r['hotspot_server']}» پیدا شد.",
                "success"
            )
        else:
            flash(
                f"اتصال موفق است ولی هات‌اسپاتی به نام «{r['hotspot_server']}» روی روتر نیست. هات‌اسپات‌های موجود: {', '.join(servers) or 'هیچ'}",
                "error"
            )
    except Exception as e:
        wy().pool.drop(r)
        flash("اتصال برقرار نشد: " + str(e)[:200], "error")
    audit.log(g.conn, "router.tested", "router", rid)
    return redirect(url_for("admin.routers_page"))

@bp.post("/routers/<int:rid>/login-mode")
@staff_page("routers.manage")
def router_login_mode(rid):
    """Switch a router's login mode between 'api' and 'form' (audited)."""
    mode = request.form.get("mode")
    if mode not in ("api", "form"):
        abort(400)
    with tx(g.conn):
        g.conn.execute("UPDATE routers SET login_mode=? WHERE id=?", (mode, rid))
        audit.log(g.conn, "router.login_mode_changed", "router", rid, {"mode": mode})
    flash("روش ورود تغییر کرد.", "success")
    return redirect(url_for("admin.routers_page"))

@bp.post("/routers/<int:rid>/login-origins")
@staff_page("routers.manage")
def router_login_origins(rid):
    """Save the list of login-page addresses (host or host:port, comma-separated, at most 8) of a router;
    an invalid list is rejected."""
    raw = (request.form.get("origins") or "").strip().lower()
    items = [x.strip() for x in raw.split(",") if x.strip()]
    if (
        len(items) > 8
        or any(not re.fullmatch(r"(https?://)?[a-z0-9.\-]{1,100}(:\d{1,5})?", x) for x in items)
    ):
        flash("فهرست آدرس‌های ورود نامعتبر است (هاست یا هاست:پورت، با کاما، حداکثر ۸ مورد).", "error")
        return redirect(url_for("admin.routers_page"))
    with tx(g.conn):
        g.conn.execute("UPDATE routers SET login_origins=? WHERE id=?", (",".join(items), rid))
        audit.log(g.conn, "router.login_origins_changed", "router", rid, {"origins": items})
    flash("آدرس‌های ورود هات‌اسپات ثبت شد.", "success")
    return redirect(url_for("admin.routers_page"))

@bp.post("/branches")
@staff_page("routers.manage")
def branch_create():
    """Create a branch from a Latin code and a name."""
    code = request.form.get("code", "").strip().lower()
    name = request.form.get("name", "").strip()
    if not __import__("re").fullmatch(r"[a-z0-9\-]{2,32}", code) or not name:
        flash("کد شعبه (لاتین، بدون فاصله) و نام الزامی است.", "error")
    else:
        try:
            with tx(g.conn):
                cur = g.conn.execute(
                    "INSERT INTO branches(code,name,created_at) VALUES(?,?,?)", (code, name, util.iso())
                )
                audit.log(g.conn, "branch.created", "branch", cur.lastrowid, {"code": code, "name": name})
            flash("شعبه ساخته شد.", "success")
        except Exception as e:
            flash("این کد شعبه قبلاً وجود دارد." if "UNIQUE" in str(e) else "خطا", "error")
    return redirect(url_for("admin.routers_page"))

@bp.get("/payments/review")
@staff_page("payments.review")
def payments_review_page():
    """List the payments that wait for a manager's decision."""
    from ..payments import service as pay_svc
    return render_template("admin/payments_review.html", rows=pay_svc.review_list(g.conn))

@bp.post("/payments/<int:pid>/resolve")
@staff_page("payments.review")
def payments_review_resolve(pid):
    """Apply a manager's decision (action and note) to a payment under review."""
    from ..payments import service as pay_svc
    try:
        res = pay_svc.review_resolve(
            g.conn, wy().cfg, wy().gateway, pid, request.form.get("action", ""), request.form.get("note", "")
        )
        flash(f"ثبت شد: {res}", "success")
    except pay_svc.PaymentError as e:
        flash(str(e), "error")
    return redirect(url_for("admin.payments_review_page"))

@bp.get("/health")
@staff_page("health.view")
def health_page():
    """Health page: the overall status and every component."""
    st, comps = health.overall(g.conn, wy().cfg)
    cfg = wy().cfg
    offsite = None
    if alerts.offsite_missing(cfg):
        offsite = {"text": alerts.offsite_text(cfg), "next_at": util.iso(alerts.offsite_next_at(g.conn))}
    return render_template("admin/health.html", st=st, comps=comps, offsite=offsite)

@bp.post("/health/offsite-snooze")
@staff_page("backup.manage")
def offsite_snooze():
    """Push the reminder about the missing outside copy of the backups one more day away; audited."""
    until = alerts.snooze_offsite(g.conn)
    audit.log(g.conn, "backup.offsite_snoozed", "backup", "offsite", {"until": util.iso(until)})
    flash("هشدار بعدی یک روز دیرتر می‌شود.", "success")
    return redirect(url_for("admin.health_page"))

@bp.get("/audit")
@staff_page("audit.view")
def audit_page():
    """Latest 300 audit rows, optionally filtered by action prefix, and whether the hash chain is intact."""
    q = "SELECT * FROM audit_log"
    p = []
    if request.args.get("action"):
        q += " WHERE action LIKE ?"
        p.append(request.args["action"] + "%")
    good, info = audit.verify_chain(g.conn)
    return render_template(
        "admin/audit.html", rows=g.conn.execute(q + " ORDER BY id DESC LIMIT 300", p).fetchall(), intact=good
    )

@bp.route("/staff", methods=["GET", "POST"])
@staff_page("staff.manage")
def staff_page_view():
    """List staff and create a user who must change the password at the first login."""
    if request.method == "POST":
        f = request.form
        try:
            with tx(g.conn):
                sid = accounts.create_staff(
                    g.conn,
                    wy().cfg,
                    f.get("username", ""),
                    f.get("name", ""),
                    f.get("role", ""),
                    f.get("password", ""),
                    int(f["branch_id"]) if f.get("branch_id") else None
                )
                audit.log(
                    g.conn,
                    "staff.created",
                    "staff",
                    sid,
                    {"role": f.get("role"), "username": f.get("username")}
                )
            flash("کاربر ساخته شد؛ در اولین ورود باید رمز را تغییر دهد.", "success")
        except accounts.AccountError as e:
            flash(str(e), "error")
        return redirect(url_for("admin.staff_page_view"))
    return render_template(
        "admin/staff.html",
        rows=g.conn.execute("SELECT * FROM staff ORDER BY id").fetchall(),
        branches=g.conn.execute("SELECT * FROM branches").fetchall()
    )

@bp.post("/staff/<int:sid>/active")
@staff_page("staff.manage")
def staff_toggle(sid):
    """Activate or deactivate a staff account; nobody can deactivate themselves."""
    if sid == g.staff["id"]:
        flash("نمی‌توانید خودتان را غیرفعال کنید.", "error")
    else:
        accounts.set_staff_active(g.conn, sid, request.form.get("active") == "1")
    return redirect(url_for("admin.staff_page_view"))

@bp.route("/backups", methods=["GET", "POST"])
@staff_page("backup.manage")
def backups_page():
    """List the backups; a POST makes a manual backup and writes an audit entry."""
    if request.method == "POST":
        info = backup.create(wy().cfg, "manual", g.conn)
        audit.log(g.conn, "backup.created", "backup", info["filename"], {"size": info["size"]})
        flash("پشتیبان ساخته شد: " + info["filename"], "success")
        return redirect(url_for("admin.backups_page"))
    return render_template("admin/backups.html", rows=backup.list_backups(wy().cfg))

@bp.get("/routers/<int:rid>/preflight")
@staff_page("routers.manage")
def router_preflight(rid):
    """Run the pre-flight checks against a router and show the verdict (audited)."""
    from .. import preflight
    r = g.conn.execute("SELECT * FROM routers WHERE id=?", (rid,)).fetchone() or abort(404)
    try:
        checks = preflight.run(wy().pool.get(r), r, wy().cfg)
    finally:
        wy().pool.drop(r)
    audit.log(g.conn, "router.preflight", "router", rid, {"verdict": preflight.verdict(checks)})
    return render_template("admin/preflight.html", r=r, checks=checks, verdict=preflight.verdict(checks))


# ================================================================== v5: tab (café), reservations, menu,
# resources, policies
def _int(v, d=0):
    """int() that accepts thousands separators and returns `d` for anything unreadable."""
    try:
        return int(str(v).replace(",", "").strip() or d)
    except ValueError:
        return d

@bp.get("/tab")
@staff_page("tab.manage")
def tab_home():
    """Tab (pay-later account) home: search customers by phone or name."""
    q = request.args.get("q", "").strip()
    rows = []
    if q:
        rows = g.conn.execute(
            "SELECT * FROM accounts WHERE phone LIKE ? OR name LIKE ? ORDER BY id DESC LIMIT 20",
            (f"%{util.norm_phone(q)}%", f"%{q}%")
        ).fetchall()
    return render_template(
        "admin/tab.html",
        q=q,
        rows=rows,
        bal=lambda a: tab_svc.balance(g.conn, a),
        debtors=tab_svc.receivables(g.conn, 30)
    )

@bp.post("/tab/new")
@staff_page("tab.manage")
def tab_new():
    """Create or reuse a customer account for the tab from a name and a phone number."""
    try:
        aid, _ = accounts.upsert_external(
            g.conn,
            wy().cfg,
            request.form.get("name"),
            request.form.get("phone"),
            None,
            source="cashier",
            branch_id=_bs()
        )
        return redirect(url_for("admin.tab_customer", aid=aid))
    except accounts.AccountError as e:
        flash(str(e), "error")
        return redirect(url_for("admin.tab_home"))

@bp.get("/tab/<int:aid>")
@staff_page("tab.manage")
def tab_customer(aid):
    """One customer's tab: balance, credit, recent charges, the limit and the menu to charge from."""
    a = g.conn.execute("SELECT * FROM accounts WHERE id=?", (aid,)).fetchone() or abort(404)
    return render_template("admin/tab_customer.html", a=a, bal=tab_svc.balance(g.conn, aid),
        wal=wallet_svc.balance(g.conn, aid), wallet_on=wallet_svc.enabled(g.conn),
        charges=tab_svc.list_charges(g.conn, aid, 30), limit=settings_mod.get(g.conn, "tab_limit"),
        idem=uuid.uuid4().hex,
                           menu=g.conn.execute("SELECT * FROM menu_items WHERE active=1 AND (branch_id IS NULL OR branch_id=? OR ? IS NULL) ORDER BY sort_order,category,id", (_bs(), _bs())).fetchall())

@bp.post("/tab/<int:aid>/charge")
@staff_page("tab.manage")
def tab_charge_form(aid):
    """Put a charge on a customer's tab (or an itemised café order) from the panel."""
    f = request.form
    items = [
        {"menu_id": int(k[4:]), "qty": _int(v)} for k, v in f.items() if k.startswith("qty_") and _int(v) > 0
    ]
    try:
        ch, created = tab_svc.create_charge(
            g.conn, wy().cfg, account_id=aid, items=items,
            amount=_int(f.get("amount")) or None, description=f.get("description", ""), staff=g.staff,
            idem_scope=f"staff:{g.staff['id']}", idem_key=(f.get("idem") or None),
            allow_over_limit=rbac.can(g.staff["role"], "tab.void") and f.get("over") == "1")
        flash(
            (
                "ثبت شد ✓ " if created else "این خرید قبلاً ثبت شده بود. "
            ) + f"{ch['amount']:,} {wy().cfg.CURRENCY_LABEL}",
            "success"
        )
    except (tab_svc.TabError, ValueError) as e:
        flash(str(e), "error")
    return redirect(url_for("admin.tab_customer", aid=aid))

@bp.post("/tab/<int:aid>/collect")
@staff_page("tab.manage")
def tab_collect_form(aid):
    """Record a payment collected against a customer's tab."""
    try:
        r = tab_svc.collect(
            g.conn,
            wy().cfg,
            account_id=aid,
            amount=_int(request.form.get("amount")),
            method=request.form.get("method", "cash"),
            staff=g.staff
        )
        flash(f"دریافت شد ✓ {r['collected']:,} · مانده بدهی: {r['remaining']:,}", "success")
    except (tab_svc.TabError, ValueError) as e:
        flash(str(e), "error")
    return redirect(url_for("admin.tab_customer", aid=aid))

@bp.post("/tab/<int:aid>/wallet-topup")
@staff_page("tab.manage")
def wallet_topup_form(aid):
    """The customer hands money to the cashier at the counter; it becomes credit on their account."""
    try:
        e = wallet_svc.topup_counter(
            g.conn,
            wy().cfg,
            account_id=aid,
            amount=_int(request.form.get("amount")),
            method=request.form.get("method", "cash"),
            staff=g.staff
        )
        flash(f"اعتبار شارژ شد ✓ {e['amount']:,}", "success")
    except wallet_svc.WalletError as e:
        flash(str(e), "error")
    return redirect(url_for("admin.tab_customer", aid=aid))

@bp.post("/tab/<int:aid>/wallet-adjust")
@staff_page("wallet.adjust")
def wallet_adjust_form(aid):
    """A manager adds or removes credit by hand; a reason is mandatory."""
    amount = _int(request.form.get("amount")) * (-1 if request.form.get("dir") == "sub" else 1)
    try:
        e = wallet_svc.adjust(
            g.conn,
            wy().cfg,
            account_id=aid,
            amount=amount,
            reason=request.form.get("reason", ""),
            staff=g.staff
        )
        flash(f"اعتبار اصلاح شد: {e['amount']:+,}", "success")
    except wallet_svc.WalletError as e:
        flash(str(e), "error")
    return redirect(url_for("admin.tab_customer", aid=aid))

@bp.post("/charges/<int:cid>/void")
@staff_page("tab.void")
def charge_void(cid):
    """Void a tab charge with a reason (needs tab.void)."""
    c = g.conn.execute("SELECT account_id FROM charges WHERE id=?", (cid,)).fetchone() or abort(404)
    try:
        tab_svc.void(g.conn, cid, request.form.get("reason", ""), g.staff)
        flash("باطل شد.", "success")
    except tab_svc.TabError as e:
        flash(str(e), "error")
    return redirect(url_for("admin.tab_customer", aid=c["account_id"]))

@bp.route("/menu", methods=["GET", "POST"])
@staff_page("menu.manage")
def menu_page():
    """List, create and edit café menu items."""
    if request.method == "POST":
        f = request.form
        vals = (
            f.get("name", "").strip(),
            f.get("category", "").strip(),
            _int(f.get("price")),
            1 if f.get("active") else 0
        )
        if not vals[0] or vals[2] < 0:
            flash("نام و قیمت معتبر لازم است.", "error")
        else:
            with tx(g.conn):
                if f.get("id"):
                    g.conn.execute(
                        "UPDATE menu_items SET name=?,category=?,price=?,active=?,updated_at=? WHERE id=?",
                        (*vals, util.iso(), int(f["id"]))
                    )
                    audit.log(g.conn, "menu.updated", "menu", f["id"], dict(f))
                else:
                    cur = g.conn.execute(
                        "INSERT INTO menu_items(name,category,price,active,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                        (*vals, util.iso(), util.iso())
                    )
                    audit.log(g.conn, "menu.created", "menu", cur.lastrowid, dict(f))
            flash("ذخیره شد.", "success")
        return redirect(url_for("admin.menu_page"))
    ed = g.conn.execute(
        "SELECT * FROM menu_items WHERE id=?", (request.args.get("edit", 0, type=int),)
    ).fetchone() if request.args.get("edit") else None
    return render_template(
        "admin/menu.html",
        rows=g.conn.execute(
            "SELECT * FROM menu_items ORDER BY active DESC,sort_order,category,id"
        ).fetchall(),
        edit=ed
    )

@bp.route("/resources", methods=["GET", "POST"])
@staff_page("resources.manage")
def resources_page():
    """List, create and edit bookable resources (rooms/seats) with their prices and rules."""
    if request.method == "POST":
        f = request.form
        code = (f.get("code") or "").strip().lower() or None
        def pct(k):
            """A percentage from a form field, or None when it is missing or outside 0 to 100."""
            try:
                v = float(f.get(k, ""))
                return v if 0 <= v <= 100 else None
            except ValueError:
                return None
        vals = (f.get("name", "").strip(), f.get("kind", "room"), max(1, _int(f.get("capacity"), 1)),
            _int(f.get("price_per_hour")), 1 if f.get("per_person") else 0, 1 if f.get("active") else 0,
            f.get("description", "")[:200],
                code, 1 if f.get("whole_only") else 0, 1 if f.get("needs_approval") else 0, pct("map_x"),
                pct("map_y"), 1 if f.get("walkin_only") else 0)
        if not vals[0] or vals[3] < 0:
            flash("نام و قیمت معتبر لازم است.", "error")
        elif code and not __import__("re").fullmatch(r"[a-z0-9_\-]{1,30}", code):
            flash("کد فضا فقط حروف لاتین کوچک، عدد، خط تیره و زیرخط.", "error")
        else:
            cols = "name=?,kind=?,capacity=?,price_per_hour=?,per_person=?,active=?,description=?,code=?,whole_only=?,needs_approval=?,map_x=?,map_y=?,walkin_only=?"
            try:
                with tx(g.conn):
                    if f.get("id"):
                        g.conn.execute(
                            f"UPDATE resources SET {cols},updated_at=? WHERE id=?",
                            (*vals, util.iso(), int(f["id"]))
                        )
                        audit.log(g.conn, "resources.updated", "resource", f["id"], dict(f))
                    else:
                        cur = g.conn.execute(
                            "INSERT INTO resources(name,kind,capacity,price_per_hour,per_person,active,description,code,whole_only,needs_approval,map_x,map_y,walkin_only,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (*vals, util.iso(), util.iso())
                        )
                        audit.log(g.conn, "resources.created", "resource", cur.lastrowid, dict(f))
                flash("ذخیره شد.", "success")
            except Exception as e:
                flash("این کد فضا قبلاً استفاده شده است." if "UNIQUE" in str(e) else "ذخیره نشد.", "error")
        return redirect(url_for("admin.resources_page"))
    ed = g.conn.execute(
        "SELECT * FROM resources WHERE id=?", (request.args.get("edit", 0, type=int),)
    ).fetchone() if request.args.get("edit") else None
    return render_template(
        "admin/resources.html",
        rows=g.conn.execute("SELECT * FROM resources ORDER BY active DESC,sort_order,id").fetchall(),
        edit=ed
    )

# ---------------- flexible pricing (weekday / hour / date range) ----------------
from ..services import pricing as pricing_svc
PRESETS = {"weekend": {"name": "آخر هفته", "days": "56", "mode": "percent", "value": 30},
    "evening": {"name": "عصرهای شلوغ", "from_time": "17:00", "to_time": "22:00", "mode": "percent", "value": 40},
           "morning": {"name": "صبح‌های ارزان‌تر", "from_time": "08:00", "to_time": "12:00", "mode": "percent", "value": -20},
           "holiday": {"name": "روز خاص / تعطیلی", "mode": "percent", "value": 50, "date_from": "", "date_to": ""}}

def _price_check_args(form):
    """Parse the preview form -> quote result (shared by /pricing and /price-check)."""
    if not form.get("resource"):
        return None
    return resv.quote(
        g.conn,
        wy().cfg,
        form.get("resource"),
        f"{form.get('date')}T{form.get('time')}",
        hours=float(form.get("hours") or 1),
        people=_int(form.get("people"), 1)
    )

@bp.route("/pricing", methods=["GET", "POST"])
@staff_page("resources.manage")
def pricing_page():
    """List, create and edit price rules; the site and the cashier use a saved rule immediately."""
    if request.method == "POST":
        f = request.form
        b = {"name": f.get("name"), "resource_id": f.get("resource_id") or None,
             "days": "".join(f.getlist("days")), "from_time": f.get("from_time") or "00:00",
             "to_time": "24:00" if f.get("whole_day") or not f.get("to_time") else f.get("to_time"),
             "date_from": f.get("date_from") or None, "date_to": f.get("date_to") or None,
             "mode": f.get("mode"), "value": f.get("value"), "priority": f.get("priority") or 100}
        if f.get("whole_day"):
            b["from_time"] = "00:00"
        try:
            rid = pricing_svc.save(g.conn, b, int(f["id"]) if f.get("id") else None)
            audit.log(g.conn, "price_rule.saved", "price_rule", rid, b)
            flash("قانون قیمت ذخیره شد؛ سایت و صندوق همین الان از آن استفاده می‌کنند.", "success")
        except (pricing_svc.PricingError, ValueError) as e:
            flash(str(e), "error")
        return redirect(url_for("admin.pricing_page"))
    names = {r["id"]: r["name"] for r in g.conn.execute("SELECT id,name FROM resources")}
    rules = g.conn.execute("SELECT * FROM price_rules ORDER BY resource_id IS NOT NULL, id").fetchall()
    edit = g.conn.execute(
        "SELECT * FROM price_rules WHERE id=?", (request.args.get("edit", 0, type=int),)
    ).fetchone() if request.args.get("edit") else None
    preset = PRESETS.get(request.args.get("preset", ""))
    form = dict(edit) if edit else (
        {"days": "0123456", "from_time": "00:00", "to_time": "24:00",
         "mode": "percent", "value": 30, "priority": 100, **preset}
        if preset else
        {"days": "0123456", "from_time": "00:00", "to_time": "24:00",
         "mode": "percent", "value": 30, "priority": 100}
    )
    return render_template(
        "admin/pricing.html",
        rules=[(q, pricing_svc.describe(q, names)) for q in rules],
        form=form,
        edit=edit,
        days=pricing_svc.DAYS,
        resources=g.conn.execute("SELECT * FROM resources WHERE active=1 ORDER BY sort_order,id").fetchall(),
        presets=PRESETS
    )

@bp.post("/pricing/<int:rid>/<action>")
@staff_page("resources.manage")
def pricing_action(rid, action):
    """Toggle or delete a price rule; any other action is a 404."""
    if action not in ("toggle", "delete"):
        abort(404)
    with tx(g.conn):
        if action == "toggle":
            g.conn.execute(
                "UPDATE price_rules SET active=1-active,updated_at=? WHERE id=?", (util.iso(), rid)
            )
        else:
            g.conn.execute("DELETE FROM price_rules WHERE id=?", (rid,))
        audit.log(g.conn, f"price_rule.{action}", "price_rule", rid)
    return redirect(url_for("admin.pricing_page"))

@bp.route("/price-check", methods=["GET", "POST"])
@staff_page("reservations.view")
def price_check():
    """For cashier/manager: 'how much for room X, this day, these hours - and why?' (works for phone enquiries)."""
    q = None
    if request.method == "POST":
        try:
            q = _price_check_args(request.form)
        except ValueError:
            flash("ورودی نامعتبر است.", "error")
    tomorrow = (
        util.now().astimezone(
            __import__("zoneinfo").ZoneInfo(wy().cfg.TIMEZONE)
        ).date() + __import__("datetime").timedelta(days=1)
    ).isoformat()
    return render_template(
        "admin/price_check.html",
        q=q,
        f=request.form if request.method == "POST" else {
            "date": tomorrow, "time": "18:00", "hours": "2", "people": "1"
        },
        resources=g.conn.execute("SELECT * FROM resources WHERE active=1 ORDER BY sort_order,id").fetchall()
    )

@bp.route("/settings", methods=["GET", "POST"])
@staff_page("settings.manage")
def settings_page():
    """Show and save the café policies (hours, slots, deposits, cancellation, wallet limits)."""
    if request.method == "POST":
        ch = {
            k: request.form.get(k, "") for k,
            v in settings_mod.SPEC.items() if v[1] is not settings_mod._bool and k in request.form
        }
        for k, v in settings_mod.SPEC.items():
            if v[1] is settings_mod._bool:
                ch[k] = "1" if request.form.get(k) else "0"
        try:
            diff = settings_mod.set_many(g.conn, ch, g.staff["username"])
            flash(
                "ذخیره شد؛ سایت و همهٔ بخش‌ها همین الان از قوانین جدید استفاده می‌کنند." if diff else "تغییری نبود.",
                "success"
            )
        except settings_mod.SettingsError as e:
            flash(str(e), "error")
        return redirect(url_for("admin.settings_page"))
    return render_template(
        "admin/settings.html",
        vals=settings_mod.get_all(g.conn),
        spec=settings_mod.SPEC,
        groups=settings_mod.GROUPS,
        version=settings_mod.version(g.conn)
    )

@bp.get("/reservations")
@staff_page("reservations.view")
def reservations_page():
    """Reservation board with filters, counts per status and the refunds still due."""
    view = request.args.get(
        "view",
        "pending" if g.conn.execute(
            "SELECT 1 FROM reservations WHERE status='pending' AND awaiting_payment=0"
        ).fetchone() else "today"
    )
    cfg = wy().cfg
    now = util.iso()
    base = "SELECT r.*,s.name rname,a.name cname,a.phone FROM reservations r JOIN resources s ON s.id=r.resource_id JOIN accounts a ON a.id=r.account_id"
    if view == "pending":
        rows = g.conn.execute(
            base + " WHERE r.status='pending' AND r.awaiting_payment=0 ORDER BY r.starts_at"
        ).fetchall()
    elif view == "unpaid":
        rows = g.conn.execute(
            base + " WHERE r.status='pending' AND r.awaiting_payment=1 ORDER BY r.pay_by"
        ).fetchall()
    elif view == "upcoming":
        rows = g.conn.execute(
            base + " WHERE r.status IN ('pending','confirmed') AND r.starts_at>=? ORDER BY r.starts_at LIMIT 200",
            (now,)
        ).fetchall()
    elif view == "past":
        rows = g.conn.execute(
            base + " WHERE r.status NOT IN ('pending','confirmed','checked_in') ORDER BY r.id DESC LIMIT 100"
        ).fetchall()
    else:
        view = "today"
        lo, hi, _, _ = reports.day_range(cfg)
        rows = g.conn.execute(
            base + " WHERE r.starts_at>=? AND r.starts_at<? AND r.status NOT IN ('rejected','cancelled') ORDER BY r.starts_at",
            (lo, hi)
        ).fetchall()
    counts = {k: g.conn.execute(q).fetchone()[0] for k, q in (
        ("pending", "SELECT COUNT(*) FROM reservations WHERE status='pending' AND awaiting_payment=0"),
        ("unpaid", "SELECT COUNT(*) FROM reservations WHERE status='pending' AND awaiting_payment=1"),
        ("refunds", "SELECT COUNT(*) FROM reservation_refunds WHERE status='due'"),
    )}
    refunds = g.conn.execute(
        "SELECT f.*,r.public_id,a.name,a.phone FROM reservation_refunds f JOIN reservations r ON r.id=f.reservation_id JOIN accounts a ON a.id=r.account_id WHERE f.status='due' ORDER BY f.id"
    ).fetchall() if rbac.can(g.staff["role"], "sales.refund") else []
    return render_template("admin/reservations.html", rows=rows, view=view, counts=counts, refunds=refunds,
        labels=resv.LABEL,
        resources=g.conn.execute("SELECT * FROM resources WHERE active=1 ORDER BY sort_order,id").fetchall(),
                           today=util.now().astimezone(
                               __import__("zoneinfo").ZoneInfo(cfg.TIMEZONE)
                           ).date().isoformat())

@bp.post("/reservations/new")
@staff_page("reservations.manage")
def reservation_new():
    """Create a reservation at the counter for a customer found or created from name and phone."""
    f = request.form
    try:
        aid, _ = accounts.upsert_external(
            g.conn, wy().cfg, f.get("name"), f.get("phone"), None, source="cashier", branch_id=_bs()
        )
        row, created = resv.create(g.conn, wy().cfg, account_id=aid, resource_id=_int(f.get("resource_id")),
            start=f"{f.get('date')}T{f.get('time')}", hours=float(f.get("hours") or 1),
            people=_int(f.get("people"), 1),
                                   source="cashier", staff=g.staff, note=f.get("note", ""),
                                   idem_scope=f"staff:{g.staff['id']}", idem_key=f.get("idem") or None)
        flash("رزرو ثبت و قطعی شد ✓", "success")
    except (resv.ResError, accounts.AccountError, ValueError) as e:
        flash(str(e), "error")
    return redirect(url_for("admin.reservations_page", view="today"))

@bp.post("/reservations/<int:rid>/<action>")
@staff_page("reservations.manage")
def reservation_action(rid, action):
    """Apply a manager action to a booking (confirm, reject, cancel, check in, no-show, ...)."""
    m = {
        "confirm": "confirm",
        "reject": "reject",
        "check-in": "check_in",
        "complete": "complete",
        "no-show": "no_show",
        "cancel": "cancel"
    }
    if action not in m:
        abort(404)
    try:
        row, changed = resv.decide(
            g.conn, wy().cfg, rid, m[action], staff=g.staff, via="panel", actor_name=g.staff["username"]
        )
        flash(
            "انجام شد ✓" if changed else f"این رزرو قبلاً {resv.LABEL[row['status']]} شده است.",
            "success" if changed else "error"
        )
    except resv.ResError as e:
        flash(str(e), "error")
    return redirect(request.referrer or url_for("admin.reservations_page"))

@bp.post("/reservation-refunds/<int:fid>/done")
@staff_page("sales.refund")
def reservation_refund_done(fid):
    """Record that a reservation refund was paid out, with the method used."""
    from ..services import prepay
    try:
        prepay.refund_done(g.conn, fid, g.staff, request.form.get("method", "gateway"), cfg=wy().cfg)
        flash("برگشت وجه ثبت شد.", "success")
    except prepay.PrepayError as e:
        flash(str(e), "error")
    return redirect(url_for("admin.reservations_page", view="past"))
