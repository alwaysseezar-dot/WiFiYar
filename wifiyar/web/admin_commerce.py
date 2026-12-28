"""ADMIN routes: commerce domain."""
from .admin import bp
from markupsafe import Markup

from .admin_common import *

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
                           open_now=[(s, shifts.summary(g.conn, s)) for s in g.conn.execute(
                               "SELECT c.*, o.username opener FROM cash_shifts c JOIN staff o ON o.id=c.staff_id "
                               "WHERE c.status='open'" + (" AND c.branch_id=? " if _bs() is not None else ""),
                               (_bs(),) if _bs() is not None else ()
                           ).fetchall()],
                           late={s["id"]: h for s, h in shifts.overdue(g.conn, cfg, _bs())},
                           can_manage=rbac.can(g.staff["role"], "shifts.manage"))

@bp.get("/shifts/<int:sid>")
@staff_page("shifts.view_all")
def shift_detail(sid):
    """One cash shift with its summary; 404 when it does not exist."""
    sh = shifts.get_shift(g.conn, sid)
    if not sh or (_bs() is not None and sh["branch_id"] != _bs()):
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
    """Record a review only for a shift in the caller's branch."""
    target = g.conn.execute("SELECT branch_id FROM cash_shifts WHERE id=?", (sid,)).fetchone()
    if not target or (_bs() is not None and target["branch_id"] != _bs()):
        abort(404)
    try:
        shifts.review(g.conn, g.staff, sid, request.form.get("comment", ""))
        flash("بررسی مدیر ثبت شد ✓", "success")
    except shifts.ShiftError as e:
        flash(str(e), "error")
    return redirect(url_for("admin.shift_detail", sid=sid))

@bp.post("/shifts/<int:sid>/force-close")
@staff_page("shifts.manage")
def shift_force_close(sid):
    """Force-close only a shift in the caller's branch."""
    target = g.conn.execute("SELECT branch_id FROM cash_shifts WHERE id=?", (sid,)).fetchone()
    if not target or (_bs() is not None and target["branch_id"] != _bs()):
        abort(404)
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
        try:
            down = int(f.get("down_kbps") or 2048)
            d = {"code": f.get("code") or "p" + __import__("secrets").token_hex(3), "name": f.get("name"),
                "description": f.get("description", ""), "price": f.get("price"),
                 "time_seconds": int(float(f.get("time_minutes") or 0) * 60),
                 "data_bytes": int(float(f.get("data_mb") or 0) * 1024 * 1024),
                 "validity_seconds": int(float(f.get("validity_hours") or 0) * 3600), "down_kbps": down,
                 "up_kbps": int(f.get("up_kbps") or max(1, down // 2)), "devices": f.get("devices") or 1,
                 "sell_online": 1 if f.get("sell_online") else 0, "sell_cashier": 1 if f.get("sell_cashier") else 0,
                 "time_mode": f.get("time_mode", "connected"), "start_mode": f.get("start_mode", "purchase")}
            plan_id = int(f["id"]) if f.get("id") else None
        except (ValueError, OverflowError):
            flash("در فرم بسته فقط عدد معتبر وارد کنید.", "error")
            return redirect(url_for("admin.plans_page"))
        try:
            with tx(g.conn):
                if plan_id is not None:
                    existing = g.conn.execute(
                        "SELECT branch_id FROM plans WHERE id=?", (plan_id,)
                    ).fetchone()
                    if not existing or (_bs() is not None and existing["branch_id"] != _bs()):
                        abort(404)
                    plans.update(g.conn, plan_id, {k: v for k, v in d.items() if k != "code"})
                    audit.log(g.conn, "plan.updated", "plan", f["id"], d)
                else:
                    if _bs() is not None:
                        d["branch_id"] = _bs()
                    pid = plans.create(g.conn, d)
                    audit.log(g.conn, "plan.created", "plan", pid, d)
            flash("ذخیره شد.", "success")
        except (plans.PlanError, ValueError) as e:
            flash(str(e), "error")
        return redirect(url_for("admin.plans_page"))
    edit = g.conn.execute(
        "SELECT * FROM plans WHERE id=?", (request.args.get("edit", 0, type=int),)
    ).fetchone() if request.args.get("edit") else None
    if edit and _bs() is not None and edit["branch_id"] != _bs():
        abort(404)
    plan_sql = "SELECT * FROM plans"
    discount_sql = "SELECT d.* FROM discounts d LEFT JOIN plans p ON p.id=d.plan_id"
    params = []
    if _bs() is not None:
        plan_sql += " WHERE branch_id IS NULL OR branch_id=?"
        discount_sql += " WHERE d.plan_id IS NULL OR p.branch_id IS NULL OR p.branch_id=?"
        params.append(_bs())
    plan_sql += " ORDER BY active DESC,sort_order,id"
    discount_sql += " ORDER BY d.id DESC"
    return render_template(
        "admin/plans.html",
        edit=edit,
        rows=g.conn.execute(plan_sql, (_bs(),) if _bs() is not None else ()).fetchall(),
        discounts=g.conn.execute(discount_sql, params).fetchall()
    )

@bp.post("/plans/<int:pid>/toggle")
@staff_page("plans.manage")
def plan_toggle(pid):
    """Switch a plan between active and inactive (audited)."""
    plan = g.conn.execute("SELECT branch_id FROM plans WHERE id=?", (pid,)).fetchone()
    if not plan or (_bs() is not None and plan["branch_id"] != _bs()):
        abort(404)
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
        if _bs() is not None:
            plan_id = _int(f.get("plan_id"))
            if not plan_id:
                abort(404)
            plan = g.conn.execute(
                "SELECT branch_id FROM plans WHERE id=?", (plan_id,)
            ).fetchone() if plan_id else None
            if not plan or plan["branch_id"] != _bs():
                abort(404)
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
        refund_sql = (
            "SELECT f.*,o.public_id,a.phone FROM refunds f JOIN orders o ON o.id=f.order_id "
            "LEFT JOIN accounts a ON a.id=o.account_id WHERE f.status='due'"
        )
        refund_params = []
        if _bs() is not None:
            refund_sql += " AND o.branch_id=?"
            refund_params.append(_bs())
        due = g.conn.execute(refund_sql + " ORDER BY f.id", refund_params).fetchall()
    return render_template(
        "admin/orders.html",
        rows=g.conn.execute(sql + " ORDER BY o.id DESC LIMIT 200", p).fetchall(),
        plan_name=lambda o: json.loads(o["plan_snapshot"])["name"],
        due_refunds=due,
        plans_list=plans.list_sellable(g.conn, "cashier", _bs())
    )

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
            codes = Markup(" ، ").join(Markup("<code>{}</code>").format(t["code"]) for t in out["tokens"])
            flash(Markup("بستهٔ جدید صادر شد: ") + codes, "ok")
        else:
            flash("فروش اصلاح شد و مبلغ به اعتبار مشتری برگشت.", "ok")
    except (orders.OrderError, ValueError) as e:
        flash(str(e), "error")
    return redirect(url_for("admin.orders_page"))

@bp.get("/withdrawals")
@staff_page("wallet.payout")
def withdrawals_page():
    """Customers' requests to take money out of their credit, with the three steps for the clerk."""
    return render_template(
        "admin/withdrawals.html",
        rows=withdrawals.open_requests(g.conn, _bs()),
        done_rows=withdrawals.history(g.conn, branch_id=_bs()),
        status_fa=withdrawals.STATUS_FA
    )

@bp.post("/withdrawals/<int:wid>/<step>")
@staff_page("wallet.payout")
def withdrawal_step(wid, step):
    """approve | done | reject one branch-owned request; hide foreign request ids."""
    target = g.conn.execute(
        "SELECT a.branch_id AS account_branch FROM wallet_withdrawals w "
        "JOIN accounts a ON a.id=w.account_id WHERE w.id=?",
        (wid,)
    ).fetchone()
    if not target or (_bs() is not None and target["account_branch"] != _bs()):
        abort(404)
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
    """Record payment of a due refund only when its order belongs to this branch."""
    target = g.conn.execute(
        "SELECT o.branch_id FROM refunds f JOIN orders o ON o.id=f.order_id WHERE f.id=?",
        (fid,)
    ).fetchone()
    if not target or (_bs() is not None and target["branch_id"] != _bs()):
        abort(404)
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
            "SELECT t.*,a.phone FROM tokens t LEFT JOIN accounts a ON a.id=t.account_id "
            + ("WHERE t.branch_id=? " if _bs() is not None else "")
            + "ORDER BY t.id DESC LIMIT 300",
            (_bs(),) if _bs() is not None else ()
        ).fetchall()
    )

@bp.post("/tokens/<int:tid>/revoke")
@staff_page("tokens.revoke")
def token_revoke(tid):
    """Revoke a token only when it belongs to the caller's branch."""
    target = g.conn.execute("SELECT branch_id FROM tokens WHERE id=?", (tid,)).fetchone()
    if not target or (_bs() is not None and target["branch_id"] != _bs()):
        abort(404)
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
        tb=ledger.trial_balance(
            g.conn,
            *reports.day_range(wy().cfg, s["start"], s["end"])[:2],
            branch_id=_bs()
        )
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

@bp.get("/payments/review")
@staff_page("payments.review")
def payments_review_page():
    """List the payments that wait for a manager's decision."""
    from ..payments import service as pay_svc
    if _bs() is not None:
        abort(403)
    return render_template("admin/payments_review.html", rows=pay_svc.review_list(g.conn))

@bp.post("/payments/<int:pid>/resolve")
@staff_page("payments.review")
def payments_review_resolve(pid):
    """Apply a manager's decision (action and note) to a payment under review."""
    from ..payments import service as pay_svc
    if _bs() is not None:
        abort(403)
    try:
        res = pay_svc.review_resolve(
            g.conn, wy().cfg, wy().gateway, pid, request.form.get("action", ""), request.form.get("note", "")
        )
        flash(f"ثبت شد: {res}", "success")
    except pay_svc.PaymentError as e:
        flash(str(e), "error")
    return redirect(url_for("admin.payments_review_page"))

__all__ = [name for name in globals() if not name.startswith('__')]
