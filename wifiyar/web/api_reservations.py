"""API routes: reservations domain."""
from .api import bp
from .api_common import *

# ---- public, read-only (for the website): rules + prices + availability. ETag = config version, so caches
# stay consistent
@bp.get("/public/config")
@api(public=True)
def public_config():
    """Public site configuration with an ETag (304 when unchanged); per-device limit, generous per-address flood ceiling."""
    if nat_limited("pc", (120, 60)):
        return err(429, "rate_limited", "Too many requests")
    cfgd = settings_mod.public_config(g.conn, wy().cfg)
    cfgd["payments_enabled"] = wy().gateway is not None
    etag = f'"{cfgd["version"]}"'
    if request.headers.get("If-None-Match") == etag:
        r = current_app.response_class(status=304)
        r.headers["ETag"] = etag
        return r
    r = ok(cfgd)
    r.headers["ETag"] = etag
    r.headers["Cache-Control"] = "public, max-age=30"
    return r

@bp.get("/public/availability")
@api(public=True)
def public_availability():
    """Room and table availability for the public booking calendar; per-device limit, generous per-address flood ceiling."""
    if nat_limited("pa", (120, 60)):
        return err(429, "rate_limited", "Too many requests")
    try:
        return ok(
            resv.availability(
                g.conn,
                wy().cfg,
                request.args.get("resource") or request.args.get("resource_id") or "",
                request.args.get("date", "")
            )
        )
    except resv.ResError as e:
        return err(422, "invalid", str(e))

@bp.get("/public/availability/summary")
@api(public=True)
def public_availability_summary():
    """One call for the whole floor plan: per space free/partial/full for a date (colours the map pins)."""
    if nat_limited("pa", (120, 60)):
        return err(429, "rate_limited", "Too many requests")
    try:
        return ok(resv.day_summary(g.conn, wy().cfg, request.args.get("date", "")))
    except resv.ResError as e:
        return err(422, "invalid", str(e))

@bp.get("/public/day")
@api(public=True)
def public_day():
    """The cinema-style screen in one call: a date -> every space with each slot's state (free/taken/past) and price."""
    if nat_limited("pa", (120, 60)):
        return err(429, "rate_limited", "Too many requests")
    try:
        return ok(resv.day_grid(g.conn, wy().cfg, request.args.get("date", "")))
    except resv.ResError as e:
        return err(422, "invalid", str(e))

@bp.get("/public/quote")
@api(public=True)
def public_quote():
    """The price the customer will pay, computed by the server (peak-aware) - the website never re-implements pricing."""
    if nat_limited("pq", (240, 60)):
        return err(429, "rate_limited", "Too many requests")
    a = request.args
    resource_id = a.get("resource") or a.get("resource_id")
    try:
        seats = [int(x) for x in a.get("seats", "").split(",") if x.strip()] if a.get("seats") else None
    except ValueError:
        return err(422, "invalid", "شماره صندلی نامعتبر است.")
    return ok(
        resv.quote(
            g.conn,
            wy().cfg,
            resource_id,
            a.get("start"),
            minutes=a.get("minutes", type=int),
            hours=a.get("hours", type=float),
            people=a.get("people", 1, type=int),
            seat_numbers=seats
        )
    )
from ..services import prepay
from ..payments.base import GatewayRejected, GatewayUnavailable

def _guest_phone(raw):
    """The normalised phone used as the per-phone rate-limit identifier (None when absent)."""
    return util.norm_phone(str(raw or "")) or None

@bp.post("/public/reservations")
@api(public=True)
def public_reserve():
    """Guest reservation request. The reservation owns its contact phone independently of the account."""
    b = body()
    cfg = wy().cfg
    if b.get("website"):
        return err(422, "invalid", "درخواست نامعتبر است.")

    key = request.headers.get("Idempotency-Key", "").strip()[:64] or None
    scope = f"guest:{g.device}" if key else None
    previous = None
    if key:
        previous = g.conn.execute(
            """SELECT r.account_id,COALESCE(NULLIF(r.contact_phone,''),a.phone) AS phone
               FROM reservations r JOIN accounts a ON a.id=r.account_id
               WHERE r.idem_scope=? AND r.idem_key=? AND r.source='site'""",
            (scope, key)
        ).fetchone()

    if previous:
        if not security.rate_limits(g.conn, [(f"gr:ip:{client_ip()}", 300, 3600)]):
            return err(429, "rate_limited", "تعداد درخواست‌ها زیاد است؛ کمی بعد تلاش کنید.")
    elif nat_limited("gr", (10, 3600)):
        # Apply the per-IP flood ceiling even to invalid phone submissions.
        # Invalid submissions do not consume per-phone/open-booking budgets.
        return err(429, "rate_limited", "تعداد درخواست‌ها زیاد است؛ کمی بعد تلاش کنید.")

    phone = util.norm_phone(str(b.get("phone", "")))
    name = str(b.get("name", "")).strip()
    if not util.valid_phone(phone) or not name or len(name) > 100:
        return err(422, "invalid_customer", "نام و شمارهٔ تماس معتبر لازم است.")

    if previous:
        if phone != util.norm_phone(previous["phone"] or ""):
            return err(
                409, "idempotency_conflict", "این کلید درخواست قبلاً برای شمارهٔ دیگری استفاده شده است."
            )
        # A replay is not a new reservation: do not spend the per-device budget
        # or apply the open/hourly booking caps again.
        aid = previous["account_id"]
    else:
        # A genuinely new request also pays the per-device and per-phone budgets.
        cutoff = util.iso(util.now() - __import__("datetime").timedelta(hours=1))
        recent = g.conn.execute(
            """SELECT
                 (SELECT COUNT(*) FROM reservations
                  WHERE source='site' AND created_at>?
                    AND contact_phone IS NOT NULL AND contact_phone<>''
                    AND wifiyar_norm_phone(contact_phone)=?)
               + (SELECT COUNT(*) FROM reservations r
                  WHERE r.source='site' AND r.created_at>?
                    AND (r.contact_phone IS NULL OR r.contact_phone='')
                    AND r.account_id IN (
                        SELECT id FROM accounts
                        WHERE phone IS NOT NULL AND phone<>''
                          AND wifiyar_norm_phone(phone)=?
                    )) n""",
            (cutoff, phone, cutoff, phone)
        ).fetchone()["n"]
        # Only successful requests count; honest typos never lock anyone out.
        if recent >= 4:
            return err(429, "rate_limited", "برای این شماره در یک ساعت گذشته درخواست‌های زیادی ثبت شده است.")
        open_n = g.conn.execute(
            """SELECT
                 (SELECT COUNT(*) FROM reservations
                  WHERE status='pending' AND contact_phone IS NOT NULL AND contact_phone<>''
                    AND wifiyar_norm_phone(contact_phone)=?)
               + (SELECT COUNT(*) FROM reservations r
                  WHERE r.status='pending' AND (r.contact_phone IS NULL OR r.contact_phone='')
                    AND r.account_id IN (
                        SELECT id FROM accounts
                        WHERE phone IS NOT NULL AND phone<>''
                          AND wifiyar_norm_phone(phone)=?
                    )) n""",
            (phone, phone)
        ).fetchone()["n"]
        if open_n >= 3:
            return err(429, "too_many_open", "شما چند درخواست در انتظار تأیید دارید؛ منتظر تأیید کافه باشید.")
        try:
            aid, _ = accounts.upsert_external(g.conn, cfg, name, phone, None, source="site")
        except accounts.AccountError as e:
            return err(422, "invalid_customer", str(e))

    try:
        row, created, pay = _create_with_payment(
            aid,
            b,
            "site",
            scope,
            key,
            force_pending=True,
            mobile=phone,
            skip_gateway=bool(previous),
            contact_phone=phone
        )
    except prepay.PrepayBusy as e:
        return err(409, "payment_starting", str(e))
    except (resv.ResError, accounts.AccountError, ValueError, TypeError) as e:
        return err(422, "reservation_failed", str(e))
    msg = "برای قطعی‌شدن رزرو، پرداخت را تکمیل کنید." if pay and pay[
        "required"
    ] else "درخواست شما ثبت شد؛ پس از تأیید کافه با شما تماس گرفته می‌شود."
    if settings_mod.get(g.conn, "rsv_internet_enabled"):
        msg += " اینترنت در ساعت رزرو: به وای‌فای کافه وصل شوید و با شمارهٔ موبایل و کد رزرو وارد پورتال شوید."
    return ok({"public_id": row["public_id"], "status": row["status"], "amount": row["amount"],
        "starts_at": row["starts_at"], "ends_at": row["ends_at"], "replayed": not created, "payment": pay,
               "people": row["people"], "seat_numbers": res_dict(row)["seat_numbers"],
               "awaiting_payment": bool(row["awaiting_payment"]), "message": msg}, 201 if created else 200)


@bp.get("/public/reservations/<public_id>")
@api(public=True)
def public_reservation_status(public_id):
    """Guest tracking of one booking (needs the booking's phone): status, amount, and what is still payable."""
    if nat_limited("gs", (30, 3600), ident=_guest_phone(request.args.get("phone"))):
        return err(429, "rate_limited", "Too many requests")
    r = _guest_row(public_id, request.args.get("phone"))
    if not r:
        return err(404, "not_found", "رزرو پیدا نشد.")
    d = res_dict(r)
    due = prepay.remaining_due(g.conn, wy().cfg, wy().gateway, r)
    return ok(
        {k: d[k] for k in ("public_id", "status", "resource", "starts_at", "ends_at", "people", "seat_numbers",
                           "phone", "amount",
                           "paid_amount", "awaiting_payment", "pay_by", "unpaid_amount")}
        | {"status_label": ("منتظر پرداخت" if r["awaiting_payment"] and r["status"] == "pending"
                            else resv.LABEL[r["status"]]),
           "can_pay": due > 0, "amount_due": due}
    )

@bp.post("/public/reservations/<public_id>/pay")
@api(public=True)
def public_reservation_pay(public_id):
    """A guest pays a reservation online, identified by public id and phone; strict per device and per phone, generous per address."""
    b = body()
    if nat_limited("gp", (10, 3600), ident=_guest_phone(b.get("phone"))):
        return err(429, "rate_limited", "Too many requests")
    r = _guest_row(public_id, b.get("phone"))
    return _pay_link(r, b, r["phone"]) if r else err(404, "not_found", "رزرو پیدا نشد.")

@bp.post("/public/reservations/<public_id>/cancel")
@api(public=True)
def public_reservation_cancel(public_id):
    """A guest cancels a reservation, identified by public id and phone; strict per device and per phone, generous per address."""
    b = body()
    if nat_limited("gs", (30, 3600), ident=_guest_phone(b.get("phone"))):
        return err(429, "rate_limited", "Too many requests")
    r = _guest_row(public_id, b.get("phone"))
    if not r:
        return err(404, "not_found", "رزرو پیدا نشد.")
    try:
        return ok({"status": resv.cancel_by_customer(g.conn, wy().cfg, r["id"], r["account_id"])["status"]})
    except resv.ResError as e:
        return err(422, "cancel_failed", str(e))

# ---- reservations
@bp.get("/reservations")
@api(perm="reservations.view", scope="reservations:read")
def reservations_list():
    """Reservations, filterable by status and date."""
    sql = (
        "SELECT r.* FROM reservations r JOIN resources x ON x.id=r.resource_id "
        "JOIN accounts a ON a.id=r.account_id WHERE 1=1"
    )
    p = []
    if branch_scope() is not None:
        sql += (
            " AND (x.branch_id IS NULL OR x.branch_id=?) "
            "AND (a.branch_id IS NULL OR a.branch_id=?)"
        )
        p.extend((branch_scope(), branch_scope()))
    if request.args.get("status"):
        sql += " AND r.status=?"
        p.append(request.args["status"])
    if request.args.get("date"):
        try:
            lo, hi, _, _ = reports.day_range(wy().cfg, request.args["date"], request.args["date"])
        except ValueError:
            return err(422, "invalid", "invalid date")
        sql += " AND starts_at>=? AND starts_at<?"
        p += [lo, hi]
    after, limit = page_args()
    rows = g.conn.execute(sql + " AND r.id>? ORDER BY r.id LIMIT ?", (*p, after, limit)).fetchall()
    return ok([res_dict(r) for r in rows], next_after_id=rows[-1]["id"] if rows else after)

@bp.post("/reservations")
@api(perm="reservations.manage", scope="reservations:write")
def reservations_create():
    """Create a booking for a customer (or an external guest by name and phone); idempotent, replays are flagged."""
    b = body()
    scope, key = _idem("rv:")
    try:
        aid = b.get("account_id")
        if not aid:
            aid, _ = accounts.upsert_external(
                g.conn,
                wy().cfg,
                b.get("name"),
                b.get("phone"),
                None,
                source="cashier" if g.staff else "api",
                branch_id=branch_scope()
            )
        if not branch_access("account", int(aid)):
            return err(404, "not_found", "customer not found")
        resource_value = b.get("resource_id") or b.get("resource")
        resource = resv.resolve_resource(g.conn, resource_value)
        if not branch_access("resource", resource["id"]):
            return err(404, "not_found", "resource not found")
        row, created = resv.create(g.conn, wy().cfg, account_id=int(aid),
            resource_id=b.get("resource_id") or b.get("resource"), start=b.get("start"),
            minutes=b.get("minutes"), hours=b.get("hours"), people=b.get("people", 1),
                                   source="cashier" if g.staff else "api", staff=g.staff,
                                   note=b.get("note", ""), idem_scope=scope, idem_key=key)
    except (resv.ResError, accounts.AccountError, ValueError, TypeError) as e:
        return err(422, "reservation_failed", str(e))
    return ok(res_dict(row) | {"replayed": not created}, 201 if created else 200)
_ACTIONS = {
    "confirm": "confirm",
    "reject": "reject",
    "check-in": "check_in",
    "complete": "complete",
    "no-show": "no_show",
    "cancel": "cancel"
}

@bp.post("/reservations/<int:rid>/<action>")
@api(perm="reservations.manage", scope="reservations:write")
def reservations_action(rid, action):
    """Apply a staff decision (one of the known actions) to a reservation; an unknown action is a 404."""
    if not branch_access("reservation", rid):
        return err(404, "not_found", "reservation not found")
    if action not in _ACTIONS:
        return err(404, "not_found", "unknown action")
    try:
        row, changed = resv.decide(
            g.conn,
            wy().cfg,
            rid,
            _ACTIONS[action],
            staff=g.staff,
            via="panel" if g.staff else "api",
            actor_name=g.staff["username"] if g.staff else f"api:{g.api_key['name']}",
            note=body().get("note", "")
        )
    except resv.ResError as e:
        return err(422, "reservation_failed", str(e))
    if not changed:
        return err(409, "invalid_state", f"reservation is already {row['status']}")
    return ok(res_dict(row))

# ---- the customer's own view (website / mobile app with a customer bearer token)
@bp.get("/customer/tab")
@api(customer=True)
def c_tab():
    """The signed-in customer's tab."""
    if not g.customer:
        return err(403, "forbidden", "customer token required")
    return ok(
        {
            "balance_due": tab_svc.balance(g.conn, g.customer["id"]),
            "charges": [charge_dict(c) for c in tab_svc.list_charges(g.conn, g.customer["id"])]
        }
    )

@bp.get("/customer/reservations")
@api(customer=True)
def c_res_list():
    """The logged-in customer's bookings with the same pay fields (can_pay, amount_due, status_label) as guest tracking."""
    if not g.customer:
        return err(403, "forbidden", "customer token required")
    cfg, gw = wy().cfg, wy().gateway
    out = []
    for r in g.conn.execute(
        "SELECT * FROM reservations WHERE account_id=? ORDER BY id DESC LIMIT 50", (g.customer["id"],)
    ).fetchall():
        # same numbers as the guest tracking API: the site decides the "pay" button from these, not from
        # awaiting_payment
        due = prepay.remaining_due(g.conn, cfg, gw, r)
        out.append(
            res_dict(r) | {
                "can_pay": due > 0,
                "amount_due": due,
                "status_label": "منتظر پرداخت" if r["awaiting_payment"]
                and r["status"] == "pending" else resv.LABEL[r["status"]]
            }
        )
    return ok(out)

@bp.post("/customer/reservations")
@api(customer=True)
def c_res_create():
    """The logged-in customer books a slot; the submitted reservation phone is stored on the booking."""
    if not g.customer:
        return err(403, "forbidden", "customer token required")
    b = body()
    raw_phone = str(b.get("phone") or "").strip()
    phone = util.norm_phone(raw_phone or (g.customer["phone"] or ""))
    if not util.valid_phone(phone):
        return err(422, "invalid_customer", "شمارهٔ تماس معتبر برای این رزرو لازم است.")
    scope, key = _idem("rv:")
    previous = None
    if key:
        previous = g.conn.execute(
            "SELECT 1 FROM reservations "
            "WHERE idem_scope=? AND idem_key=? AND account_id=? AND source='site'",
            (scope, key, g.customer["id"])
        ).fetchone()
    if previous:
        replay_checks = [
            (f"cr:replay:{g.customer['id']}", 100, 3600),
            (f"cr:ip:{client_ip()}", 300, 3600)
        ]
        if not security.rate_limits(g.conn, replay_checks):
            return err(429, "rate_limited", "Too many reservation retries")
    elif not security.rate_limit(g.conn, f"cr:{g.customer['id']}", 20, 3600):
        return err(429, "rate_limited", "Too many reservations")
    try:
        row, created, pay = _create_with_payment(
            g.customer["id"],
            b,
            "site",
            scope,
            key,
            mobile=phone,
            contact_phone=phone,
            skip_gateway=bool(previous) or (
                b.get("pay_with") == "wallet" and wallet_svc.enabled(g.conn)
            )
        )
    except prepay.PrepayBusy as e:
        return err(409, "payment_starting", str(e))
    except (resv.ResError, ValueError, TypeError) as e:
        return err(422, "reservation_failed", str(e))
    return ok(res_dict(row) | {"replayed": not created, "payment": pay}, 201 if created else 200)


@bp.get("/customer/wallet")
@api(customer=True)
def c_wallet():
    """The signed-in customer's credit balance and whether credit is switched on."""
    if not g.customer:
        return err(403, "forbidden", "customer token required")
    return ok(
        {"enabled": wallet_svc.enabled(g.conn), "balance": wallet_svc.balance(g.conn, g.customer["id"])}
    )

@bp.post("/customer/reservations/<public_id>/pay-wallet")
@api(customer=True)
def c_res_pay_wallet(public_id):
    """Pay the booking from the customer's credit. Customer tokens only come from signing in with the password, so this is a password-authenticated spend."""
    if not g.customer:
        return err(403, "forbidden", "customer token required")
    if not security.rate_limit(g.conn, f"cw:{g.customer['id']}", 30, 3600):
        return err(429, "rate_limited", "Too many attempts")
    r = g.conn.execute(
        "SELECT * FROM reservations WHERE public_id=? AND account_id=?", (public_id, g.customer["id"])
    ).fetchone()
    if not r:
        return err(404, "not_found", "رزرو پیدا نشد.")
    try:
        row = prepay.pay_with_wallet(g.conn, wy().cfg, r, g.customer["id"])
    except prepay.PrepayError as e:
        return err(422, "wallet_failed", str(e))
    return ok(res_dict(row) | {"wallet_balance": wallet_svc.balance(g.conn, g.customer["id"])})

@bp.post("/customer/reservations/<public_id>/pay")
@api(customer=True)
def c_res_pay(public_id):
    """The signed-in customer pays one of their reservations online."""
    if not g.customer:
        return err(403, "forbidden", "customer token required")
    r = g.conn.execute(
        "SELECT * FROM reservations WHERE public_id=? AND account_id=?", (public_id, g.customer["id"])
    ).fetchone()
    return _pay_link(
        r, body(), r["contact_phone"] or g.customer["phone"]
    ) if r else err(404, "not_found", "رزرو پیدا نشد.")

@bp.post("/customer/reservations/<public_id>/cancel")
@api(customer=True)
def c_res_cancel(public_id):
    """The signed-in customer cancels one of their reservations."""
    if not g.customer:
        return err(403, "forbidden", "customer token required")
    try:
        return ok(res_dict(resv.cancel_by_customer(g.conn, wy().cfg, public_id, g.customer["id"])))
    except resv.ResError as e:
        return err(422, "cancel_failed", str(e))

@bp.get("/price-rules")
@api(perm="resources.manage", scope="resources:write")
def rules_list():
    """Price rules relevant to the caller's branch; global rules remain visible."""
    names_sql = "SELECT id,name FROM resources"
    rule_sql = (
        "SELECT p.* FROM price_rules p LEFT JOIN resources r ON r.id=p.resource_id"
    )
    params = []
    if branch_scope() is not None:
        rule_sql += " WHERE p.resource_id IS NULL OR r.branch_id IS NULL OR r.branch_id=?"
        params.append(branch_scope())
    names_sql += " WHERE branch_id IS NULL OR branch_id=?" if branch_scope() is not None else ""
    name_params = [branch_scope()] if branch_scope() is not None else []
    names = {row["id"]: row["name"] for row in g.conn.execute(names_sql, name_params)}
    return ok(
        [
            rule_dict(row, names)
            for row in g.conn.execute(rule_sql + " ORDER BY p.resource_id IS NOT NULL, p.id", params)
        ]
    )

@bp.post("/price-rules")
@api(perm="resources.manage", scope="resources:write")
def rules_create():
    """Create a price rule (audited); branch staff must bind it to a resource in their branch."""
    data = body()
    if branch_scope() is not None:
        resource_id = data.get("resource_id")
        if not resource_id:
            return err(404, "not_found", "resource not found")
        try:
            resource_id = int(resource_id)
        except (TypeError, ValueError):
            return err(422, "invalid_rule", "resource_id is invalid")
        if not branch_access("resource", resource_id, allow_global=False):
            return err(404, "not_found", "resource not found")
        data["resource_id"] = resource_id
    try:
        rid = pricing_svc.save(g.conn, data)
        audit.log(g.conn, "price_rule.created", "price_rule", rid, data)
    except pricing_svc.PricingError as e:
        return err(422, "invalid_rule", str(e))
    return ok({"id": rid}, 201)

@bp.patch("/price-rules/<int:rid>")
@api(perm="resources.manage", scope="resources:write")
def rules_update(rid):
    """Change a price rule (audited): the stored rule merged with the request body."""
    if not branch_access("price_rule", rid, allow_global=False):
        return err(404, "not_found", "rule not found")
    cur = g.conn.execute("SELECT * FROM price_rules WHERE id=?", (rid,)).fetchone()
    if not cur:
        return err(404, "not_found", "rule not found")
    try:
        pricing_svc.save(g.conn, {**dict(cur), **body()}, rid)
        audit.log(g.conn, "price_rule.updated", "price_rule", rid, body())
    except pricing_svc.PricingError as e:
        return err(422, "invalid_rule", str(e))
    return ok({"id": rid})

@bp.delete("/price-rules/<int:rid>")
@api(perm="resources.manage", scope="resources:write")
def rules_delete(rid):
    """Delete a price rule (audited); 404 when it does not exist."""
    if not branch_access("price_rule", rid, allow_global=False):
        return err(404, "not_found", "rule not found")
    with tx(g.conn):
        n = g.conn.execute("DELETE FROM price_rules WHERE id=?", (rid,)).rowcount
        audit.log(g.conn, "price_rule.deleted", "price_rule", rid)
    return ok({"deleted": bool(n)}) if n else err(404, "not_found", "rule not found")

@bp.get("/price-preview")
@api(perm="reservations.view", scope="reservations:read")
def price_preview():
    """'Why this price?' - the same calculation as a real booking, with the rule that applied to every slot."""
    a = request.args
    return ok(
        resv.quote(
            g.conn,
            wy().cfg,
            a.get("resource") or a.get("resource_id"),
            a.get("start"),
            minutes=a.get("minutes", type=int),
            hours=a.get("hours", type=float),
            people=a.get("people", 1, type=int)
        )
    )

# ---- refund queue: money to give back (cancelled paid reservations). The money itself is returned from the
# gateway panel; this records it.
@bp.get("/reservation-refunds")
@api(perm="sales.refund", scope="accounting:read")
def rrefunds_list():
    """Reservation refunds with the booking and customer, optionally filtered by status (due / done)."""
    sql = (
        "SELECT f.*,r.public_id,a.name,a.phone FROM reservation_refunds f "
        "JOIN reservations r ON r.id=f.reservation_id "
        "JOIN accounts a ON a.id=r.account_id "
        "JOIN resources x ON x.id=r.resource_id WHERE (?='' OR f.status=?)"
    )
    params = [request.args.get("status", ""), request.args.get("status", "")]
    if branch_scope() is not None:
        sql += (
            " AND (x.branch_id IS NULL OR x.branch_id=?) "
            "AND (a.branch_id IS NULL OR a.branch_id=?)"
        )
        params.extend((branch_scope(), branch_scope()))
    rows = g.conn.execute(sql + " ORDER BY f.id DESC LIMIT 200", params).fetchall()
    return ok(
        [
            {
                k: x[k] for k in (
                    "id",
                    "reservation_id",
                    "public_id",
                    "amount",
                    "reason",
                    "status",
                    "method",
                    "created_at",
                    "done_at",
                    "name",
                    "phone"
                )
            } for x in rows
        ]
    )

@bp.post("/reservation-refunds/<int:fid>/done")
@api(perm="sales.refund", scope="accounting:write")
def rrefunds_done(fid):
    """Record that a reservation refund was paid out with `method`; 422 for an unknown method, 409 when the
    refund is not payable."""
    if not branch_access("reservation_refund", fid):
        return err(404, "not_found", "refund not found")
    m = (body() or {}).get("method", "gateway")
    if m not in prepay.REFUND_METHODS:
        return err(422, "invalid_method", "method must be one of: " + ", ".join(prepay.REFUND_METHODS))
    try:
        prepay.refund_done(g.conn, fid, g.staff, m, cfg=wy().cfg)
    except prepay.PrepayError as e:
        return err(409, "invalid_state", str(e))
    return ok({"id": fid, "status": "done", "method": m})


# ---- public, on-site service requests (no customer account or phone verification) ----
@bp.post("/public/service-calls")
@api(public=True)
def public_service_call():
    """Create an idempotent, rate-limited request for café staff to visit a selected public room/table."""
    import hashlib
    import secrets

    data = body()
    if data.get("website"):
        return err(422, "invalid_input", "Invalid request")
    ident = data.get("resource")
    if isinstance(ident, bool) or not isinstance(ident, (str, int)) or not str(ident).strip():
        return err(422, "invalid_resource", "Choose a room or table")
    note = data.get("note", "")
    if not isinstance(note, str):
        return err(422, "invalid_input", "The note must be text")
    note = " ".join(note.split())
    if len(note) > 160:
        return err(422, "invalid_input", "The note must be 160 characters or fewer")
    idem = request.headers.get("Idempotency-Key", "").strip()
    if not (16 <= len(idem) <= 64 and all(c.isalnum() or c in "-_" for c in idem)):
        return err(422, "idempotency_key_required", "Send a valid Idempotency-Key")
    try:
        resource = resv.resolve_resource(g.conn, ident)
    except resv.ResError:
        return err(422, "invalid_resource", "That room or table is not available for service requests")
    device = str(g.device)
    fingerprint = hashlib.sha256(
        (str(resource["id"]) + "\0" + note).encode("utf-8")
    ).hexdigest()

    def replay(row):
        """Return the existing call for an identical key, or refuse a conflicting retry."""
        if row["request_hash"] != fingerprint:
            return err(
                409, "idempotency_conflict", "This request key was already used for a different request"
            )
        return ok({
            "public_id": row["public_id"],
            "resource": row["resource_name"],
            "status": row["status"],
            "created_at": row["created_at"]
        })

    previous = g.conn.execute(
        "SELECT c.*,x.name resource_name FROM cafe_service_calls c "
        "JOIN resources x ON x.id=c.resource_id WHERE c.device_id=? AND c.idempotency_key=?",
        (device, idem)
    ).fetchone()
    if previous:
        return replay(previous)
    if nat_limited("cafe-service-call", (3, 900)):
        return err(429, "rate_limited", "Too many service requests; please try again shortly")

    with tx(g.conn):
        # Recheck under the write lock so simultaneous retries cannot create duplicate calls.
        previous = g.conn.execute(
            "SELECT c.*,x.name resource_name FROM cafe_service_calls c "
            "JOIN resources x ON x.id=c.resource_id WHERE c.device_id=? AND c.idempotency_key=?",
            (device, idem)
        ).fetchone()
        if previous:
            return replay(previous)
        public_id = "svc_" + secrets.token_urlsafe(12)
        created_at = util.iso()
        g.conn.execute(
            "INSERT INTO cafe_service_calls(public_id,resource_id,note,status,device_id,idempotency_key,"
            "request_hash,created_at) VALUES(?,?,?,'open',?,?,?,?)",
            (public_id, resource["id"], note, device, idem, fingerprint, created_at)
        )
        summary = "🛎 درخواست گارسون کافه پای\nفضا: " + resource["name"]
        if note:
            summary += "\nتوضیح: " + note
        summary += "\nکد درخواست: " + public_id
        tg.enqueue(g.conn, wy().cfg, summary, ref=public_id)
    return ok({
        "public_id": public_id,
        "resource": resource["name"],
        "status": "open",
        "created_at": created_at
    }, status=201)

__all__ = [name for name in globals() if not name.startswith('__')]
