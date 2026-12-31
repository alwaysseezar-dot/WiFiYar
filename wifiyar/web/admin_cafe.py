"""ADMIN routes: cafe domain."""
from .admin import bp
from .admin_common import *


def _assert_account_branch(aid, allow_shared=True):
    """Hide a foreign account id while preserving explicitly shared-account workflows."""
    target = g.conn.execute("SELECT branch_id FROM accounts WHERE id=?", (aid,)).fetchone()
    if not target or (
        _bs() is not None
        and target["branch_id"] != _bs()
        and not (allow_shared and target["branch_id"] is None)
    ):
        abort(404)
    return target


def _assert_resource_branch(rid):
    """Resolve an active reservable resource only inside the caller's branch."""
    target = g.conn.execute(
        "SELECT branch_id FROM resources WHERE id=? AND active=1 AND walkin_only=0",
        (rid,)
    ).fetchone()
    if not target or (
        _bs() is not None and target["branch_id"] not in (None, _bs())
    ):
        abort(404)
    return target


def _assert_reservation_branch(rid):
    """Allow a reservation only when both its resource and customer are local or shared."""
    target = g.conn.execute(
        "SELECT x.branch_id AS resource_branch,a.branch_id AS account_branch "
        "FROM reservations r JOIN resources x ON x.id=r.resource_id "
        "JOIN accounts a ON a.id=r.account_id WHERE r.id=?",
        (rid,)
    ).fetchone()
    if not target or (
        _bs() is not None
        and (
            target["resource_branch"] not in (None, _bs())
            or target["account_branch"] not in (None, _bs())
        )
    ):
        abort(404)
    return target

@bp.get("/tab")
@staff_page("tab.manage")
def tab_home():
    """Tab (pay-later account) home: search customers by username, phone or name."""
    q = request.args.get("q", "").strip()
    rows = []
    if q:
        sql = "SELECT * FROM accounts WHERE (username LIKE ? OR phone LIKE ? OR name LIKE ?)"
        params = [f"%{q.casefold()}%", f"%{util.norm_phone(q)}%", f"%{q}%"]
        if _bs() is not None:
            sql += " AND (branch_id IS NULL OR branch_id=?)"
            params.append(_bs())
        rows = g.conn.execute(sql + " ORDER BY id DESC LIMIT 20", params).fetchall()
    return render_template(
        "admin/tab.html",
        q=q,
        rows=rows,
        bal=lambda a: tab_svc.balance(g.conn, a, _bs()),
        debtors=tab_svc.receivables(g.conn, 30, _bs())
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
    a = g.conn.execute("SELECT * FROM accounts WHERE id=?", (aid,)).fetchone()
    if not a or (_bs() is not None and a["branch_id"] not in (None, _bs())):
        abort(404)
    return render_template("admin/tab_customer.html", a=a, bal=tab_svc.balance(g.conn, aid, _bs()),
        wal=wallet_svc.balance(g.conn, aid), wallet_on=wallet_svc.enabled(g.conn),
        charges=tab_svc.list_charges(g.conn, aid, 30, branch_id=_bs()), limit=settings_mod.get(g.conn, "tab_limit"),
        idem=uuid.uuid4().hex,
                           menu=g.conn.execute("SELECT * FROM menu_items WHERE active=1 AND (branch_id IS NULL OR branch_id=? OR ? IS NULL) ORDER BY sort_order,category,id", (_bs(), _bs())).fetchall())

def _qty_items(form):
    """The ordered menu lines of the `qty_<menu id>` fields; ValueError when an id or a quantity is not a whole
    number (an empty box or zero means "not ordered")."""
    items = []
    for k, v in form.items():
        if k.startswith("qty_") and v.strip():
            qty = int(v.replace(",", ""))
            if qty > 0:
                items.append({"menu_id": int(k[4:]), "qty": qty})
    return items

@bp.post("/tab/<int:aid>/charge")
@staff_page("tab.manage")
def tab_charge_form(aid):
    """Put a charge on a customer's tab (or an itemised café order) from the panel."""
    _assert_account_branch(aid, allow_shared=True)
    f = request.form
    try:
        items = _qty_items(f)
    except ValueError:
        # a quantity that cannot be read must stop the whole charge: dropping the line would bill too little
        flash("تعداد اقلام باید عدد صحیح باشد؛ چیزی ثبت نشد.", "error")
        return redirect(url_for("admin.tab_customer", aid=aid))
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
    _assert_account_branch(aid, allow_shared=True)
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
    _assert_account_branch(aid, allow_shared=True)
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
    _assert_account_branch(aid, allow_shared=True)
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
    c = g.conn.execute(
        "SELECT account_id,branch_id FROM charges WHERE id=?", (cid,)
    ).fetchone()
    if not c or (_bs() is not None and c["branch_id"] != _bs()):
        abort(404)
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
        try:
            iid = int(f["id"]) if f.get("id") else None
        except ValueError:
            flash("شناسهٔ آیتم منو معتبر نیست.", "error")
            return redirect(url_for("admin.menu_page"))
        if not vals[0] or vals[2] < 0:
            flash("نام و قیمت معتبر لازم است.", "error")
        else:
            with tx(g.conn):
                if iid is not None:
                    existing = g.conn.execute(
                        "SELECT branch_id FROM menu_items WHERE id=?", (iid,)
                    ).fetchone()
                    if not existing or (_bs() is not None and existing["branch_id"] != _bs()):
                        abort(404)
                    g.conn.execute(
                        "UPDATE menu_items SET name=?,category=?,price=?,active=?,updated_at=? WHERE id=?",
                        (*vals, util.iso(), iid)
                    )
                    audit.log(g.conn, "menu.updated", "menu", iid, dict(f))
                else:
                    cur = g.conn.execute(
                        "INSERT INTO menu_items(name,category,price,active,branch_id,created_at,updated_at) "
                        "VALUES(?,?,?,?,?,?,?)",
                        (*vals, _bs(), util.iso(), util.iso())
                    )
                    audit.log(g.conn, "menu.created", "menu", cur.lastrowid, dict(f))
            flash("ذخیره شد.", "success")
        return redirect(url_for("admin.menu_page"))
    ed = g.conn.execute(
        "SELECT * FROM menu_items WHERE id=?", (request.args.get("edit", 0, type=int),)
    ).fetchone() if request.args.get("edit") else None
    if ed and _bs() is not None and ed["branch_id"] != _bs():
        abort(404)
    menu_sql = "SELECT * FROM menu_items"
    menu_params = []
    if _bs() is not None:
        menu_sql += " WHERE branch_id IS NULL OR branch_id=?"
        menu_params.append(_bs())
    return render_template(
        "admin/menu.html",
        rows=g.conn.execute(
            menu_sql + " ORDER BY active DESC,sort_order,category,id", menu_params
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
        # s7 is the public, editable table tariff. Its booking semantics must remain
        # chair-selectable; mid-table is only the cashier occupancy resource.
        if code == "s7":
            vals = vals[:4] + (0,) + vals[5:8] + (0,) + vals[9:12] + (0,)
        if not vals[0] or vals[3] < 0:
            flash("نام و قیمت معتبر لازم است.", "error")
        elif code and not __import__("re").fullmatch(r"[a-z0-9_\-]{1,30}", code):
            flash("کد فضا فقط حروف لاتین کوچک، عدد، خط تیره و زیرخط.", "error")
        else:
            cols = "name=?,kind=?,capacity=?,price_per_hour=?,per_person=?,active=?,description=?,code=?,whole_only=?,needs_approval=?,map_x=?,map_y=?,walkin_only=?"
            try:
                with tx(g.conn):
                    if f.get("id"):
                        iid = int(f["id"])
                        existing = g.conn.execute(
                            "SELECT branch_id,code,price_per_hour,per_person,whole_only,walkin_only "
                            "FROM resources WHERE id=?", (iid,)
                        ).fetchone()
                        if not existing or (_bs() is not None and existing["branch_id"] != _bs()):
                            abort(404)
                        if existing["code"] in ("s7", "mid-table"):
                            # These resource codes define the website/cashier shared tariff contract.
                            vals = vals[:7] + (existing["code"],) + vals[8:]
                        if existing["code"] == "mid-table":
                            # Keep the obsolete field stable; the cashier now reads the s7 tariff.
                            vals = vals[:3] + (existing["price_per_hour"], existing["per_person"]) + vals[5:8] + (
                                existing["whole_only"],
                            ) + vals[9:12] + (existing["walkin_only"],)
                        elif existing["code"] == "s7":
                            vals = vals[:4] + (0,) + vals[5:8] + (0,) + vals[9:12] + (0,)
                        g.conn.execute(
                            f"UPDATE resources SET {cols},updated_at=? WHERE id=?",
                            (*vals, util.iso(), iid)
                        )
                        audit.log(g.conn, "resources.updated", "resource", iid, dict(f))
                    else:
                        cur = g.conn.execute(
                            "INSERT INTO resources(name,kind,capacity,price_per_hour,per_person,active,"
                            "description,code,whole_only,needs_approval,map_x,map_y,walkin_only,branch_id,"
                            "created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (*vals, _bs(), util.iso(), util.iso())
                        )
                        audit.log(g.conn, "resources.created", "resource", cur.lastrowid, dict(f))
                flash("ذخیره شد.", "success")
            except Exception as e:
                flash("این کد فضا قبلاً استفاده شده است." if "UNIQUE" in str(e) else "ذخیره نشد.", "error")
        return redirect(url_for("admin.resources_page"))
    ed = g.conn.execute(
        "SELECT * FROM resources WHERE id=?", (request.args.get("edit", 0, type=int),)
    ).fetchone() if request.args.get("edit") else None
    if ed and _bs() is not None and ed["branch_id"] != _bs():
        abort(404)
    resource_sql = "SELECT * FROM resources"
    resource_params = []
    if _bs() is not None:
        resource_sql += " WHERE branch_id IS NULL OR branch_id=?"
        resource_params.append(_bs())
    return render_template(
        "admin/resources.html",
        rows=g.conn.execute(
            resource_sql + " ORDER BY active DESC,sort_order,id", resource_params
        ).fetchall(),
        edit=ed,
        s7_tariff=g.conn.execute(
            "SELECT price_per_hour FROM resources WHERE code='s7' AND active=1"
        ).fetchone()
    )

# ---------------- flexible pricing (weekday / hour / date range) ----------------
from ..services import pricing as pricing_svc, price_grid
PRESETS = {"weekend": {"name": "آخر هفته", "days": "56", "mode": "percent", "value": 30},
    "evening": {"name": "عصرهای شلوغ", "from_time": "17:00", "to_time": "22:00", "mode": "percent", "value": 40},
           "morning": {"name": "صبح‌های ارزان‌تر", "from_time": "08:00", "to_time": "12:00", "mode": "percent", "value": -20},
           "holiday": {"name": "روز خاص / تعطیلی", "mode": "percent", "value": 50, "date_from": "", "date_to": ""}}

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
            rid = pricing_svc.save(
                g.conn, b, int(f["id"]) if f.get("id") else None, branch_id=_bs()
            )
            audit.log(g.conn, "price_rule.saved", "price_rule", rid, b)
            flash("قانون قیمت ذخیره شد؛ سایت و صندوق همین الان از آن استفاده می‌کنند.", "success")
        except (pricing_svc.PricingError, ValueError) as e:
            flash(str(e), "error")
        return redirect(url_for("admin.pricing_page"))
    resource_sql = "SELECT id,name FROM resources"
    resource_params = []
    rule_sql = "SELECT p.* FROM price_rules p LEFT JOIN resources r ON r.id=p.resource_id"
    rule_params = []
    if _bs() is not None:
        resource_sql += " WHERE branch_id IS NULL OR branch_id=?"
        resource_params.append(_bs())
        rule_sql += " WHERE p.resource_id IS NULL OR r.branch_id IS NULL OR r.branch_id=?"
        rule_params.append(_bs())
    names = {row["id"]: row["name"] for row in g.conn.execute(resource_sql, resource_params)}
    rules = g.conn.execute(
        rule_sql + " ORDER BY p.resource_id IS NOT NULL, p.id", rule_params
    ).fetchall()
    edit = g.conn.execute(
        "SELECT p.*,r.branch_id FROM price_rules p LEFT JOIN resources r ON r.id=p.resource_id "
        "WHERE p.id=?", (request.args.get("edit", 0, type=int),)
    ).fetchone() if request.args.get("edit") else None
    if edit and _bs() is not None and (
        edit["resource_id"] is None or edit["branch_id"] != _bs()
    ):
        abort(404)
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
        resources=g.conn.execute(
            "SELECT * FROM resources WHERE active=1 AND (code IS NULL OR code<>'mid-table') "
            + ("AND (branch_id IS NULL OR branch_id=?) " if _bs() is not None else "")
            + "ORDER BY sort_order,id",
            (_bs(),) if _bs() is not None else ()
        ).fetchall(),
        mid_table_id=g.conn.execute(
            "SELECT id FROM resources WHERE code='mid-table' LIMIT 1"
        ).fetchone()["id"] if g.conn.execute(
            "SELECT 1 FROM resources WHERE code='mid-table' LIMIT 1"
        ).fetchone() else None,
        presets=PRESETS
    )

@bp.post("/pricing/<int:rid>/<action>")
@staff_page("resources.manage")
def pricing_action(rid, action):
    """Toggle or delete a price rule; any other action is a 404."""
    if action not in ("toggle", "delete"):
        abort(404)
    rule = g.conn.execute(
        "SELECT p.resource_id,r.branch_id FROM price_rules p "
        "LEFT JOIN resources r ON r.id=p.resource_id WHERE p.id=?", (rid,)
    ).fetchone()
    if not rule or (_bs() is not None and (
        rule["resource_id"] is None or rule["branch_id"] != _bs()
    )):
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
        resources=g.conn.execute(
            "SELECT * FROM resources WHERE active=1 "
            + ("AND (branch_id IS NULL OR branch_id=?) " if _bs() is not None else "")
            + "ORDER BY sort_order,id",
            (_bs(),) if _bs() is not None else ()
        ).fetchall()
    )

@bp.route("/settings", methods=["GET", "POST"])
@staff_page("settings.manage")
def settings_page():
    """Show and save the café policies (hours, slots, deposits, cancellation, wallet limits)."""
    if _bs() is not None:
        abort(403)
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
    """Reservation board restricted to the caller's resource and customer branches."""
    branch_id = _bs()
    branch_sql = ""
    branch_params = []
    if branch_id is not None:
        branch_sql = (
            " AND (s.branch_id IS NULL OR s.branch_id=?) "
            "AND (a.branch_id IS NULL OR a.branch_id=?)"
        )
        branch_params = [branch_id, branch_id]
    view = request.args.get(
        "view",
        "pending" if g.conn.execute(
            "SELECT 1 FROM reservations r JOIN resources s ON s.id=r.resource_id "
            "JOIN accounts a ON a.id=r.account_id "
            "WHERE r.status='pending' AND r.awaiting_payment=0" + branch_sql,
            branch_params
        ).fetchone() else "today"
    )
    cfg = wy().cfg
    now = util.iso()
    base = (
        "SELECT r.*,s.name rname,a.name cname,COALESCE(NULLIF(r.contact_phone,''),a.phone) phone "
        "FROM reservations r JOIN resources s ON s.id=r.resource_id "
        "JOIN accounts a ON a.id=r.account_id"
    )
    if view == "pending":
        sql = base + " WHERE r.status='pending' AND r.awaiting_payment=0" + branch_sql
        rows = g.conn.execute(sql + " ORDER BY r.starts_at", branch_params).fetchall()
    elif view == "unpaid":
        sql = base + " WHERE r.status='pending' AND r.awaiting_payment=1" + branch_sql
        rows = g.conn.execute(sql + " ORDER BY r.pay_by", branch_params).fetchall()
    elif view == "upcoming":
        sql = base + " WHERE r.status IN ('pending','confirmed') AND r.starts_at>=?" + branch_sql
        rows = g.conn.execute(sql + " ORDER BY r.starts_at LIMIT 200", [now, *branch_params]).fetchall()
    elif view == "past":
        sql = base + " WHERE r.status NOT IN ('pending','confirmed','checked_in')" + branch_sql
        rows = g.conn.execute(sql + " ORDER BY r.id DESC LIMIT 100", branch_params).fetchall()
    else:
        view = "today"
        lo, hi, _, _ = reports.day_range(cfg)
        sql = (
            base + " WHERE r.starts_at>=? AND r.starts_at<? "
            "AND r.status NOT IN ('rejected','cancelled')" + branch_sql
        )
        rows = g.conn.execute(sql + " ORDER BY r.starts_at", [lo, hi, *branch_params]).fetchall()
    # Attach the exact numbered middle-table chairs to each management row in one batch query.
    row_ids = [r["id"] for r in rows]
    seat_map = {}
    if row_ids:
        marks = ",".join("?" for _ in row_ids)
        for seat in g.conn.execute(
            f"SELECT reservation_id,seat_no FROM reservation_seats WHERE reservation_id IN ({marks}) ORDER BY seat_no",
            row_ids
        ).fetchall():
            seat_map.setdefault(seat["reservation_id"], []).append(seat["seat_no"])
        rows = [dict(r) | {"seat_numbers": seat_map.get(r["id"], [])} for r in rows]

    count_base = (
        "SELECT COUNT(*) FROM reservations r JOIN resources s ON s.id=r.resource_id "
        "JOIN accounts a ON a.id=r.account_id WHERE "
    )
    counts = {
        "pending": g.conn.execute(
            count_base + "r.status='pending' AND r.awaiting_payment=0" + branch_sql,
            branch_params
        ).fetchone()[0],
        "unpaid": g.conn.execute(
            count_base + "r.status='pending' AND r.awaiting_payment=1" + branch_sql,
            branch_params
        ).fetchone()[0],
        "refunds": g.conn.execute(
            "SELECT COUNT(*) FROM reservation_refunds f "
            "JOIN reservations r ON r.id=f.reservation_id "
            "JOIN resources s ON s.id=r.resource_id JOIN accounts a ON a.id=r.account_id "
            "WHERE f.status='due'" + branch_sql,
            branch_params
        ).fetchone()[0]
    }
    refunds = g.conn.execute(
        "SELECT f.*,r.public_id,a.name,COALESCE(NULLIF(r.contact_phone,''),a.phone) phone FROM reservation_refunds f "
        "JOIN reservations r ON r.id=f.reservation_id "
        "JOIN resources s ON s.id=r.resource_id JOIN accounts a ON a.id=r.account_id "
        "WHERE f.status='due'" + branch_sql + " ORDER BY f.id",
        branch_params
    ).fetchall() if rbac.can(g.staff["role"], "sales.refund") else []
    resource_sql = "SELECT * FROM resources WHERE active=1"
    resource_params = []
    if branch_id is not None:
        resource_sql += " AND (branch_id IS NULL OR branch_id=?)"
        resource_params.append(branch_id)
    resource_sql += " ORDER BY sort_order,id"
    lanes, now_x, marks = _today_lanes(branch_sql, branch_params)
    return render_template(
        "admin/reservations.html",
        lanes=lanes,
        now_x=now_x,
        marks=marks,
        rows=rows,
        view=view,
        counts=counts,
        refunds=refunds,
        labels=resv.LABEL,
        resources=g.conn.execute(resource_sql, resource_params).fetchall(),
        chair_booking_enabled=bool(settings_mod.get(g.conn, "chair_booking_enabled")),
        today=util.now().astimezone(
            __import__("zoneinfo").ZoneInfo(cfg.TIMEZONE)
        ).date().isoformat()
    )

def _today_lanes(branch_sql, branch_params):
    """Today's live bookings as bars over opening hours, one lane per space. Positions are percentages, right to left."""
    from datetime import timedelta
    from zoneinfo import ZoneInfo
    from .. import settings
    pol, zone = settings.get_all(g.conn), ZoneInfo(wy().cfg.TIMEZONE)
    now = util.now().astimezone(zone)
    def clock(value):
        """Minutes after midnight for an "HH:MM" setting."""
        h, m = str(value).split(":")[:2]
        return int(h) * 60 + int(m)
    first, last = clock(pol["open_time"]), clock(pol["close_time"])
    last = last if last > first else 24 * 60
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    def place(minute):
        """Position of a minute on the opening-hours bar, 0 to 100 percent."""
        return round(min(max((minute - first) * 100 / (last - first), 0), 100), 2)
    rows = g.conn.execute(
        "SELECT r.starts_at,r.ends_at,r.status,s.name room,a.name who FROM reservations r "
        "JOIN resources s ON s.id=r.resource_id JOIN accounts a ON a.id=r.account_id "
        "WHERE (r.status IN ('confirmed','checked_in') OR (r.status='pending' AND r.awaiting_payment=0)) "
        "AND r.ends_at>? AND r.starts_at<?" + branch_sql + " ORDER BY s.sort_order,s.id,r.starts_at",
        [util.iso(midnight), util.iso(midnight + timedelta(days=1))] + list(branch_params)).fetchall()
    lanes = {}
    for r in rows:
        start, end = [
            (
                util.parse(r[k]).astimezone(zone) - midnight
            ).total_seconds() / 60 for k in ("starts_at", "ends_at")
        ]
        lanes.setdefault(r["room"], []).append(dict(
            x=round(100 - place(end), 2), w=round(place(end) - place(start), 2), status=r["status"],
            label=f"{r['who'] or ''} {int(start // 60)}:{int(start % 60):02d}–{int(end // 60)}:{int(end % 60):02d}"))
    minute = now.hour * 60 + now.minute
    now_x = round(100 - place(minute), 2) if first <= minute <= last else None
    marks = [(round(100 - place(h * 60), 2), h) for h in range((first + 59) // 60, last // 60 + 1, 3)]
    return lanes, now_x, marks

@bp.post("/reservations/new")
@staff_page("reservations.manage")
def reservation_new():
    """Create a reservation at the counter for a customer found or created from name and phone."""
    f = request.form
    _assert_resource_branch(_int(f.get("resource_id")))
    try:
        resource_id = _int(f.get("resource_id"))
        target = g.conn.execute(
            "SELECT code FROM resources WHERE id=? AND active=1", (resource_id,)
        ).fetchone()
        seat_numbers = [int(x) for x in f.getlist("seat_numbers") if str(x).strip()]
        people = _int(f.get("people"), 1)
        if target and target["code"] == "s7":
            if settings_mod.get(g.conn, "chair_booking_enabled"):
                if not seat_numbers:
                    raise resv.ResError("برای میز وسط، صندلی‌های شماره‌دار را انتخاب کنید.")
                if len(seat_numbers) != people:
                    raise resv.ResError("تعداد صندلی‌های انتخاب‌شده باید با تعداد نفرات برابر باشد.")
                if (
                    len(set(seat_numbers)) != len(seat_numbers)
                    or any(number < 1 or number > 13 for number in seat_numbers)
                ):
                    raise resv.ResError("شمارهٔ صندلی باید یکتا و بین ۱ تا ۱۳ باشد.")
            else:
                if seat_numbers and sorted(set(seat_numbers)) != list(range(1, 14)):
                    raise resv.ResError("فروش میز ۷ در این حالت فقط به‌صورت کل میز (۱۳ صندلی) ممکن است.")
                seat_numbers = list(range(1, 14))
                people = 13
        aid, _ = accounts.upsert_external(
            g.conn, wy().cfg, f.get("name"), f.get("phone"), None, source="cashier", branch_id=_bs()
        )
        row, created = resv.create(g.conn, wy().cfg, account_id=aid, resource_id=resource_id,
            start=f"{f.get('date')}T{f.get('time')}", hours=float(f.get("hours") or 1),
            people=people, seat_numbers=seat_numbers or None,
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
    _assert_reservation_branch(rid)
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
    return redirect(url_for("admin.reservations_page"))

@bp.post("/reservation-refunds/<int:fid>/done")
@staff_page("sales.refund")
def reservation_refund_done(fid):
    """Record payment only when the refund's reservation belongs to this branch."""
    from ..services import prepay
    target = g.conn.execute(
        "SELECT reservation_id FROM reservation_refunds WHERE id=?", (fid,)
    ).fetchone()
    if not target:
        abort(404)
    _assert_reservation_branch(target["reservation_id"])
    try:
        prepay.refund_done(g.conn, fid, g.staff, request.form.get("method", "gateway"), cfg=wy().cfg)
        flash("برگشت وجه ثبت شد.", "success")
    except prepay.PrepayError as e:
        flash(str(e), "error")
    return redirect(url_for("admin.reservations_page", view="past"))

__all__ = [name for name in globals() if not name.startswith('__')]


@bp.route("/pricing/hours", methods=["GET", "POST"])
@staff_page("resources.manage")
def pricing_hours():
    """The price table: spaces down, hours across, one editable price per cell."""
    day = request.values.get("day", "all")
    day = day if day in tuple("0123456") else "all"
    days = price_grid.ALL if day == "all" else day
    spaces = [r for r in g.conn.execute("SELECT * FROM resources WHERE active=1 AND (walkin_only=0 OR code='mid-seat') "
                                        "ORDER BY walkin_only,sort_order,id")
              if _bs() is None or r["branch_id"] in (None, _bs())]
    hours = price_grid.hours(g.conn)
    if request.method == "POST":
        saved, bad = 0, 0
        for r in spaces:
            if _bs() is not None and r["branch_id"] != _bs():
                continue
            changes = {}
            for h in hours:
                new = request.form.get(f"p_{r['id']}_{h}", "").replace(",", "").replace("٬", "").strip()
                if new == request.form.get(f"o_{r['id']}_{h}", "").replace(",", ""):
                    continue
                if new and not (new.isdecimal() and int(new) <= 100_000_000):
                    bad += 1
                    continue
                changes[h] = int(new) if new else None
            if changes:
                price_grid.save(g.conn, r, days, changes)
                audit.log(
                    g.conn,
                    "price_grid.saved",
                    "resource",
                    r["id"],
                    {"days": days, "hours": {str(h): v for h, v in changes.items()}}
                )
                saved += len(changes)
        flash(f"{saved} خانه ذخیره شد؛ سایت و صندوق همین الان از آن استفاده می‌کنند.", "success")
        if bad:
            flash(f"{bad} خانه عدد درستی نبود و تغییر نکرد.", "error")
        return redirect(url_for("admin.pricing_hours", day=day))
    rows = [
        (r, price_grid.shown(g.conn, r, days), _bs() is not None and r["branch_id"] != _bs()) for r in spaces
    ]
    return render_template("admin/pricing_hours.html", rows=rows, hours=hours, day=day, days=pricing_svc.DAYS)


# ---------------- public Cafe Pi service-call queue ----------------
@bp.get("/service-calls")
@staff_page("queue.manage")
def service_calls():
    """Open and recent public waiter calls, visible only to staff assigned to the resource branch."""
    sql = (
        "SELECT c.*,r.name resource_name,s.username completed_by_name "
        "FROM cafe_service_calls c JOIN resources r ON r.id=c.resource_id "
        "LEFT JOIN staff s ON s.id=c.completed_by "
        "WHERE 1=1"
    )
    params = []
    if _bs() is not None:
        sql += " AND (r.branch_id IS NULL OR r.branch_id=?)"
        params.append(_bs())
    rows = g.conn.execute(
        sql + " ORDER BY CASE WHEN c.status='open' THEN 0 ELSE 1 END, c.created_at DESC LIMIT 100",
        params
    ).fetchall()
    return render_template("admin/service_calls.html", rows=rows)


@bp.post("/service-calls/<int:call_id>/complete")
@staff_page("queue.manage")
def service_call_complete(call_id):
    """Mark a public waiter request handled, without exposing requests from another branch."""
    target = g.conn.execute(
        "SELECT r.branch_id FROM cafe_service_calls c JOIN resources r ON r.id=c.resource_id WHERE c.id=?",
        (call_id,)
    ).fetchone()
    if not target or (_bs() is not None and target["branch_id"] not in (None, _bs())):
        abort(404)
    with tx(g.conn):
        row = g.conn.execute(
            "SELECT c.public_id,c.status,c.resource_id FROM cafe_service_calls c WHERE c.id=?",
            (call_id,)
        ).fetchone()
        if not row:
            abort(404)
        if row["status"] == "open":
            completed_at = util.iso()
            g.conn.execute(
                "UPDATE cafe_service_calls SET status='completed',completed_at=?,completed_by=? "
                "WHERE id=? AND status='open'",
                (completed_at, g.staff["id"], call_id)
            )
            audit.log(
                g.conn,
                "cafe.service_call.completed",
                "cafe_service_call",
                call_id,
                {"public_id": row["public_id"], "resource_id": row["resource_id"]}
            )
            flash("درخواست انجام‌شده ثبت شد.", "success")
        else:
            flash("این درخواست قبلاً انجام‌شده ثبت شده است.", "success")
    return redirect(url_for("admin.service_calls"))
