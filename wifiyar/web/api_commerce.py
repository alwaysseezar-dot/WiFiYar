"""API routes: commerce domain."""
from .api import bp
from .api_common import *
from .. import webhooks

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
            "SELECT * FROM staff WHERE role='owner' AND active=1 AND branch_id IS NULL "
            "ORDER BY id LIMIT 1"
        ).fetchone()
        if staff is None:
            return err(403, "global_owner_required", "A global owner is required for API-key sales")
    kind = b.get("kind", "credit")
    aid = b.get("account_id")
    try:
        if kind == "credit" and not aid and b.get("phone"):
            aid, _ = accounts.create_walkin(g.conn, b.get("name"), b.get("phone"), staff["branch_id"])
        if aid and not branch_access("account", aid):
            return err(404, "not_found", "customer not found")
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
    except TypeError:
        return err(422, "invalid_sale", "plan_id, quantity and redeem_days must be whole numbers")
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
        or not branch_access("order", oid, allow_global=False)
        or (g.staff and not rbac.can(g.staff["role"], "sales.view_all") and o["staff_id"] != g.staff["id"])
    ):
        return err(404, "not_found", "order not found")
    return ok(order_dict(o))

@bp.post("/orders/<int:oid>/correct")
@api(perm="sales.correct")
def orders_correct(oid):
    """Correct a completely unused sale (reason, optional new_plan_id for a pass without an account); 422 when refused."""
    if not branch_access("order", oid, allow_global=False):
        return err(404, "not_found", "order not found")
    b = body()
    new_plan = b.get("new_plan_id")
    if new_plan is not None:
        if (
            isinstance(new_plan, bool)
            or not (isinstance(new_plan, int) or (isinstance(new_plan, str) and new_plan.strip().isdecimal()))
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
    """The latest 300 tokens in the caller's branch; never the code or its hash."""
    sql = (
        "SELECT id,public_no,plan_id,status,redeem_by,account_id,redeemed_at,"
        "order_id,batch_id,created_at FROM tokens"
    )
    params = []
    if branch_scope() is not None:
        sql += " WHERE branch_id=?"
        params.append(branch_scope())
    sql += " ORDER BY id DESC LIMIT 300"
    rows = g.conn.execute(sql, params).fetchall()
    return ok([dict(r) for r in rows])      # never includes code or code_hash

@bp.post("/tokens/<int:tid>/revoke")
@api(perm="tokens.revoke")
def tokens_revoke(tid):
    """Revoke a token with a reason."""
    if not branch_access("token", tid, allow_global=False):
        return err(404, "not_found", "token not found")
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
    if not branch_access("shift", sid, allow_global=False):
        return err(404, "not_found", "shift not found")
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
    rows = ledger.journal(g.conn, after, limit, branch_scope())
    return ok(rows, next_after_id=rows[-1]["id"] if rows else after)   # poll with after_id=<next_after_id>: lossless incremental sync

@bp.get("/accounting/trial-balance")
@api(perm="accounting.view", scope="accounting:read")
def acc_tb():
    """Trial balance for the start/end range; a bad range is a 422."""
    try:
        lo, hi, s, e = reports.day_range(wy().cfg, request.args.get("start"), request.args.get("end"))
    except ValueError as ex:
        return err(422, "invalid_range", str(ex))
    return ok(ledger.trial_balance(g.conn, lo, hi, branch_scope()), start=s, end=e)

@bp.post("/webhooks")
@api(perm="webhooks.manage")
def wh_create():
    """Create a webhook endpoint; invalid input gives 422."""
    if branch_scope() is not None:
        return err(
            403,
            "global_scope_required",
            "This operation is available only to an unscoped owner or global API key"
        )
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
    if branch_scope() is not None:
        return err(
            403,
            "global_scope_required",
            "This operation is available only to an unscoped owner or global API key"
        )
    return ok(
        [
            {
                "id": w["id"], "name": w["name"],
                "url": webhooks.display_url(wy().cfg, w["url"]),
                "events": w["events"], "active": w["active"]
            } for w in g.conn.execute("SELECT * FROM webhook_endpoints")
        ]
    )

@bp.post("/charges/<int:cid>/void")
@api(perm="tab.void")
def tab_void(cid):
    """Void a tab charge with a reason."""
    if not branch_access("charge", cid, allow_global=False):
        return err(404, "not_found", "charge not found")
    try:
        tab_svc.void(g.conn, cid, body().get("reason", ""), g.staff)
    except tab_svc.TabError as e:
        return err(422, "void_failed", str(e))
    return ok({"id": cid, "status": "void"})

@bp.get("/receivables")
@api(perm="tab.manage", scope="accounting:read")
def receivables():
    """Customers who owe on their tab, with the total due."""
    branch_id = branch_scope()
    return ok(
        [dict(r) for r in tab_svc.receivables(g.conn, branch_id=branch_id)],
        total=sum(r["due"] for r in tab_svc.receivables(g.conn, 100000, branch_id))
    )

@bp.get("/accounting/reconcile")
@api(perm="accounting.view", scope="accounting:read")
def acc_reconcile():
    """Accounting reconciliation report, limited to the caller's branch when one is assigned."""
    branch_id = branch_scope()
    system = request.args.get("system", "accounting")
    if branch_id is not None:
        system = f"{system}:branch:{branch_id}"
    tx_filter = ""
    tx_params = []
    account_filter = ""
    account_params = []
    if branch_id is not None:
        tx_filter = " WHERE branch_id=?"
        tx_params.append(branch_id)
        account_filter = " AND a.branch_id=?"
        account_params.append(branch_id)
    cur = g.conn.execute(
        "SELECT journal_acked_id FROM sync_cursors WHERE system=?", (system,)
    ).fetchone()
    acked = cur["journal_acked_id"] if cur else 0
    top = g.conn.execute(
        "SELECT COALESCE(MAX(id),0) m FROM ledger_transactions" + tx_filter,
        tx_params
    ).fetchone()["m"]
    unlinked = g.conn.execute(
        "SELECT COUNT(*) n FROM accounts a WHERE 1=1" + account_filter +
        " AND NOT EXISTS(SELECT 1 FROM external_refs r WHERE r.system=? "
        "AND r.entity='customer' AND r.entity_id=a.id)",
        (*account_params, system)
    ).fetchone()["n"]
    debtors = tab_svc.receivables(g.conn, 100000, branch_id)
    unlinked_debtors = [
        debtor["id"] for debtor in debtors if not g.conn.execute(
            "SELECT 1 FROM external_refs WHERE system=? AND entity='customer' AND entity_id=?",
            (system, debtor["id"])
        ).fetchone()
    ]
    tb = ledger.trial_balance(g.conn, branch_id=branch_id)
    receivables_total = sum(debtor["due"] for debtor in debtors)
    ar = sum(row["debit"] - row["credit"] for row in tb if row["account"] == "1300")
    deposit_sql = (
        "SELECT COALESCE(SUM(r.paid_amount+r.excess_amount-r.applied_amount-r.fee_amount-r.refunded_amount),0) d "
        "FROM reservations r JOIN resources x ON x.id=r.resource_id "
        "JOIN accounts a ON a.id=r.account_id"
    )
    deposit_params = []
    refund_res_sql = (
        "SELECT COALESCE(SUM(f.amount),0) s FROM reservation_refunds f "
        "JOIN reservations r ON r.id=f.reservation_id JOIN resources x ON x.id=r.resource_id "
        "JOIN accounts a ON a.id=r.account_id WHERE f.status='due'"
    )
    refund_food_sql = (
        "SELECT COALESCE(SUM(f.amount),0) s FROM food_refunds f "
        "JOIN food_orders o ON o.id=f.food_order_id WHERE f.status='due'"
    )
    refund_order_sql = (
        "SELECT COALESCE(SUM(f.amount),0) s FROM refunds f "
        "JOIN orders o ON o.id=f.order_id WHERE f.status='due'"
    )
    refund_params = []
    if branch_id is not None:
        deposit_sql += " WHERE COALESCE(x.branch_id,a.branch_id)=?"
        deposit_params.append(branch_id)
        refund_res_sql += " AND COALESCE(x.branch_id,a.branch_id)=?"
        refund_food_sql += " AND o.branch_id=?"
        refund_order_sql += " AND o.branch_id=?"
        refund_params.extend((branch_id, branch_id, branch_id))
    deposits_total = g.conn.execute(deposit_sql, deposit_params).fetchone()["d"]
    refunds_due_total = sum(
        g.conn.execute(sql, refund_params[index:index + 1]).fetchone()["s"]
        if branch_id is not None else g.conn.execute(sql).fetchone()["s"]
        for index, sql in enumerate((refund_res_sql, refund_food_sql, refund_order_sql))
    )
    journal_unacked_sql = "SELECT COUNT(*) n FROM ledger_transactions WHERE id>?"
    journal_params = [acked]
    if branch_id is not None:
        journal_unacked_sql += " AND branch_id=?"
        journal_params.append(branch_id)
    return ok({
        "system": system,
        "journal_last_id": top,
        "journal_acked_id": acked,
        "journal_unacked": g.conn.execute(journal_unacked_sql, journal_params).fetchone()["n"],
        "customers_unlinked": unlinked,
        "debtors_unlinked": unlinked_debtors,
        "receivables_total": receivables_total,
        "ledger_receivables_balance": ar,
        "receivables_match_ledger": ar == receivables_total,
        "deposits_match_ledger": sum(
            row["credit"] - row["debit"] for row in tb if row["account"] == "2100"
        ) == deposits_total,
        "refunds_due_match_ledger": sum(
            row["credit"] - row["debit"] for row in tb if row["account"] == "2110"
        ) == refunds_due_total,
        "wallet_matches_ledger": __import__(
            "wifiyar.services.wallet", fromlist=["x"]
        ).ledger_matches(g.conn, branch_id),
        "balanced": sum(row["debit"] for row in tb) == sum(row["credit"] for row in tb)
    })

@bp.post("/accounting/ack")
@api(perm="accounting.manage", scope="accounting:write")
def acc_ack():
    """The accounting software confirms it imported the journal up to `up_to_id` (0 up to the latest
    transaction)."""
    b = body()
    system = str(b.get("system", "accounting"))
    if branch_scope() is not None:
        system = f"{system}:branch:{branch_scope()}"
    up = b.get("up_to_id")
    top_sql = "SELECT COALESCE(MAX(id),0) m FROM ledger_transactions"
    top_params = []
    if branch_scope() is not None:
        top_sql += " WHERE branch_id IS NULL OR branch_id=?"
        top_params.append(branch_scope())
    top = g.conn.execute(top_sql, top_params).fetchone()["m"]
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

@bp.get("/order-refunds")
@api(perm="sales.refund", scope="accounting:read")
def orefunds_list():
    """Refunds of internet sales with the order, optionally filtered by status (due / done)."""
    st = request.args.get("status", "")
    sql = (
        "SELECT f.*,o.public_id FROM refunds f JOIN orders o ON o.id=f.order_id "
        "WHERE (?='' OR f.status=?)"
    )
    params = [st, st]
    if branch_scope() is not None:
        sql += " AND o.branch_id=?"
        params.append(branch_scope())
    rows = g.conn.execute(sql + " ORDER BY f.id DESC LIMIT 500", params).fetchall()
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
    if not branch_access("order_refund", fid, allow_global=False):
        return err(404, "not_found", "refund not found")
    m = (body() or {}).get("method", "gateway")
    if m not in orders.ORDER_REFUND_METHODS:
        err_text = "method must be one of: " + ", ".join(orders.ORDER_REFUND_METHODS)
        return err(422, "invalid_method", err_text)
    try:
        orders.refund_done(g.conn, fid, g.staff, m, cfg=wy().cfg)
    except orders.OrderError as e:
        return err(409, "invalid_state", str(e))
    return ok({"id": fid, "status": "done", "method": m})

__all__ = [name for name in globals() if not name.startswith('__')]
