"""Central JSON API v1 - the single backend for the admin UI, website, mobile app and accounting software.
Auth: staff session cookie (+X-CSRF-Token), API key (Authorization: Bearer wyk_...), or customer bearer token."""
import json, re
from flask import Blueprint, g, jsonify, request, current_app
from .. import util, security, audit, rbac, backup, health, webhooks, routers as routers_mod
from ..db import tx
from ..services import accounts, credits, ledger, network, orders, plans, reports, shifts
from ..payments import service as pay
from ..payments.base import GatewayRejected, GatewayUnavailable
from ..sync import queue, reconcile
from .auth import api, client_ip, set_session
from . import wy
from .. import settings as settings_mod, telegram as tg
from ..services import reservations as resv, tab as tab_svc, wallet as wallet_svc
from ..services import prepay, pricing as pricing_svc
import hashlib as _hl

def ok(data=None, status=200, **extra):
    """JSON success envelope {data, ...} with the given HTTP status."""
    r = jsonify({"data": data, **extra})
    r.status_code = status
    return r

def err(code, ecode, msg, **extra):
    """JSON error answer: HTTP status `code`, machine-readable `ecode` and a human message."""
    return current_app.json_err(code, ecode, msg)

def body():
    """The JSON request body as a dict; invalid JSON or a non-object gives an empty dict."""
    d = request.get_json(silent=True)
    return d if isinstance(d, dict) else {}
_TRUE, _FALSE = {"true", "1", "yes", "on"}, {"false", "0", "no", "off", ""}

class BadFlag(ValueError):
    pass

def flag(b, key, default=False):
    """Strict boolean from a JSON body. A missing key gives the default; an explicit null is rejected. Accepts true/false, 0/1 and the strings true/false/1/0/yes/no/on/off; anything else is rejected (bool("false") would be True)."""
    if key not in b:
        return default
    v = b[key]
    if isinstance(v, bool):
        return v
    if isinstance(v, int) and v in (0, 1):
        return bool(v)
    if isinstance(v, str):
        t = v.strip().lower()
        if t in _TRUE:
            return True
        if t in _FALSE:
            return False
    raise BadFlag(f"'{key}' must be true or false")

def nat_limited(key, rate, ident=None, include_ip=True):
    """True when this request is over budget. Strict limits are device/identifier scoped; the optional
    generous IP ceiling is retained for ordinary public endpoints, but authentication deliberately omits it
    so one café guest cannot exhaust the login budget for everyone behind the same NAT.
    """
    n, w = rate
    checks = [(f"{key}:d:{g.device}", n, w)]
    if ident:
        checks.append((f"{key}:i:{ident}", n, w))
    if include_ip:
        checks.append((f"{key}:ip:{client_ip()}", n * 30, w))
    return not security.rate_limits(g.conn, checks)

def branch_scope():
    """Branch id of the signed-in staff member; None for all branches and for non-staff callers."""
    return g.staff["branch_id"] if g.staff else None


# Static lookup SQL for ID-based authorization. Never build the table or JOIN from request input.
_BRANCH_LOOKUPS = {
    "account": "SELECT branch_id FROM accounts WHERE id=?",
    "order": "SELECT branch_id FROM orders WHERE id=?",
    "reservation": (
        "SELECT x.branch_id AS resource_branch,a.branch_id AS account_branch "
        "FROM reservations r JOIN resources x ON x.id=r.resource_id "
        "JOIN accounts a ON a.id=r.account_id WHERE r.id=?"
    ),
    "router": "SELECT branch_id FROM routers WHERE id=?",
    "resource": "SELECT branch_id FROM resources WHERE id=?",
    "plan": "SELECT branch_id FROM plans WHERE id=?",
    "menu_item": "SELECT branch_id FROM menu_items WHERE id=?",
    "staff": "SELECT branch_id FROM staff WHERE id=?",
    "shift": "SELECT branch_id FROM cash_shifts WHERE id=?",
    "token": "SELECT branch_id FROM tokens WHERE id=?",
    "charge": "SELECT branch_id FROM charges WHERE id=?",
    "device": (
        "SELECT a.branch_id FROM devices d JOIN accounts a ON a.id=d.account_id WHERE d.id=?"
    ),
    "session": (
        "SELECT r.branch_id AS router_branch,a.branch_id AS account_branch "
        "FROM sessions s JOIN routers r ON r.id=s.router_id "
        "JOIN accounts a ON a.id=s.account_id WHERE s.id=?"
    ),
    "price_rule": (
        "SELECT r.branch_id FROM price_rules p LEFT JOIN resources r ON r.id=p.resource_id WHERE p.id=?"
    ),
    "discount": (
        "SELECT p.branch_id FROM discounts d LEFT JOIN plans p ON p.id=d.plan_id WHERE d.id=?"
    ),
    "order_refund": (
        "SELECT o.branch_id FROM refunds f JOIN orders o ON o.id=f.order_id WHERE f.id=?"
    ),
    "reservation_refund": (
        "SELECT x.branch_id AS resource_branch,a.branch_id AS account_branch "
        "FROM reservation_refunds f JOIN reservations r ON r.id=f.reservation_id "
        "JOIN resources x ON x.id=r.resource_id "
        "JOIN accounts a ON a.id=r.account_id WHERE f.id=?"
    ),
    "ledger_transaction": "SELECT branch_id FROM ledger_transactions WHERE id=?",
}


def branch_access(entity, row_id, allow_global=True):
    """Whether an ID-addressed row belongs to the caller's branch.

    NULL branch rows are intentionally shared and remain visible by default. Pass
    allow_global=False for operations that must never mutate shared/global records.
    Owner sessions and API-key callers have no branch scope and retain access to all existing rows.
    """
    query = _BRANCH_LOOKUPS.get(entity)
    if query is None:
        raise ValueError(f"unknown branch-scoped entity: {entity}")
    row = g.conn.execute(query, (row_id,)).fetchone()
    if row is None:
        return False
    branch_id = branch_scope()
    if branch_id is None:
        return True
    if entity in ("reservation", "reservation_refund"):
        values = (row["resource_branch"], row["account_branch"])
        return all(value == branch_id or (allow_global and value is None) for value in values)
    if entity == "session":
        values = (row["router_branch"], row["account_branch"])
        return all(value == branch_id or (allow_global and value is None) for value in values)
    return row["branch_id"] == branch_id or (allow_global and row["branch_id"] is None)


def branch_clause(alias, column="branch_id", allow_global=True):
    """SQL predicate and parameters for branch-filtering a trusted table alias/column."""
    branch_id = branch_scope()
    if branch_id is None:
        return "", ()
    if allow_global:
        return f" AND ({alias}.{column} IS NULL OR {alias}.{column}=?)", (branch_id,)
    return f" AND {alias}.{column}=?", (branch_id,)

def page_args(default=100):
    """Read after_id and limit (1 to 500) from the query string for cursor paging; unreadable numbers give
    the defaults."""
    try:
        return max(0, int(request.args.get("after_id", 0))), max(
            1, min(500, int(request.args.get("limit", default)))
        )
    except ValueError:
        return 0, default

def order_dict(o):
    """JSON shape of an order together with its payments."""
    pays = g.conn.execute(
        "SELECT gateway,authority,status,transaction_id,card_pan FROM payments WHERE order_id=? ORDER BY id",
        (o["id"],)
    ).fetchall()
    return {"id": o["id"], "public_id": o["public_id"], "account_id": o["account_id"],
        "channel": o["channel"], "kind": o["kind"], "status": o["status"],
            "plan": json.loads(o["plan_snapshot"])["name"], "plan_id": o["plan_id"],
            "quantity": o["quantity"], "list_amount": o["list_amount"],
            "discount_amount": o["discount_amount"],
            "amount": o["amount"], "refunded_amount": o["refunded_amount"], "currency": o["currency"],
            "payment_method": o["payment_method"], "staff_id": o["staff_id"],
            "branch_id": o["branch_id"], "created_at": o["created_at"], "paid_at": o["paid_at"],
            "payments": [dict(p) for p in pays]}

def plan_dict(p):
    """A plan row as a plain dict."""
    return {k: p[k] for k in p.keys()}

def customer_dict(a, detail=False):
    """A customer as the API shows it, with credit and open balance; detail=True adds grants, devices, sessions and orders."""
    d = {
        "id": a["id"],
        "kind": a["kind"],
        "name": a["name"],
        "username": a["username"],
        "phone": a["phone"],
        "status": a["status"],
        "branch_id": a["branch_id"],
        "created_at": a["created_at"],
        "ext_ref": a["ext_ref"]
    }
    d["credit"] = credits.summary(g.conn, a["id"], branch_scope())
    charge_sql = (
        "SELECT COALESCE(SUM(amount-paid_amount),0) b FROM charges "
        "WHERE account_id=? AND status='open'"
    )
    charge_params = [a["id"]]
    if branch_scope() is not None:
        charge_sql += " AND (branch_id IS NULL OR branch_id=?)"
        charge_params.append(branch_scope())
    d["balance_due"] = g.conn.execute(charge_sql, charge_params).fetchone()["b"]
    if detail:
        grant_sql = "SELECT * FROM credit_grants WHERE account_id=?"
        grant_params = [a["id"]]
        if branch_scope() is not None:
            grant_sql += " AND (branch_id IS NULL OR branch_id=?)"
            grant_params.append(branch_scope())
        d["grants"] = [
            dict(row) for row in g.conn.execute(
                grant_sql + " ORDER BY id DESC LIMIT 50", grant_params
            )
        ]
        device_sql = (
            "SELECT d.* FROM devices d WHERE d.account_id=?"
        )
        device_params = [a["id"]]
        if branch_scope() is not None:
            device_sql += (
                " AND EXISTS (SELECT 1 FROM sessions s JOIN routers r ON r.id=s.router_id "
                "WHERE s.device_id=d.id AND r.branch_id=?)"
            )
            device_params.append(branch_scope())
        d["devices"] = [
            dict(row) for row in g.conn.execute(device_sql + " ORDER BY d.id DESC", device_params)
        ]
        session_sql = (
            "SELECT s.* FROM sessions s JOIN routers r ON r.id=s.router_id "
            "WHERE s.account_id=?"
        )
        session_params = [a["id"]]
        if branch_scope() is not None:
            session_sql += " AND r.branch_id=?"
            session_params.append(branch_scope())
        d["sessions"] = [
            dict(row) for row in g.conn.execute(
                session_sql + " ORDER BY s.id DESC LIMIT 30", session_params
            )
        ]
        order_sql = "SELECT * FROM orders WHERE account_id=?"
        order_params = [a["id"]]
        if branch_scope() is not None:
            order_sql += " AND branch_id=?"
            order_params.append(branch_scope())
        d["orders"] = [
            order_dict(row) for row in g.conn.execute(
                order_sql + " ORDER BY id DESC LIMIT 30", order_params
            )
        ]
    return d

def _rep(fn):
    """Run a report function for the start/end query range; a bad range is a 422."""
    try:
        return ok(fn(g.conn, wy().cfg, request.args.get("start"), request.args.get("end"), branch_scope()))
    except ValueError as e:
        return err(422, "invalid_range", str(e))

def _customer_token(acc):
    """Create a bearer-token session of kind customer_api for a customer and return the token."""
    cfg = wy().cfg
    return security.create_session(
        g.conn,
        "customer_api",
        acc["id"],
        client_ip(),
        request.user_agent.string,
        cfg.CUSTOMER_SESSION_DAYS * 86400
    )

def _do_customer_login():
    """Customer login: pair-scoped hard limit; shared-NAT and global identifier limits only add a small delay."""
    cfg = wy().cfg
    b = body()
    identifier = str(b.get("username") or b.get("identifier") or b.get("phone") or "").strip()
    if nat_limited("cl", cfg.LOGIN_RATE, include_ip=False):
        return err(429, "rate_limited", "Too many attempts")
    ip = client_ip()
    blocked, delay = security.login_throttle(g.conn, cfg, ip, identifier, "customer")
    if blocked:
        return err(429, "rate_limited", "Too many attempts")
    st, acc = accounts.customer_login(g.conn, cfg, identifier, str(b.get("password", "")))
    if st != "ok":
        security.login_failed(g.conn, cfg, ip, identifier, "customer")
        security.login_delay(delay)
        return err(401, "invalid_credentials", "نام کاربری یا رمز عبور نادرست است.")
    return ok(
        {
            "access_token": _customer_token(acc),
            "token_type": "Bearer",
            "expires_in": cfg.CUSTOMER_SESSION_DAYS * 86400,
            "customer": {
                "id": acc["id"], "name": acc["name"],
                "username": acc["username"], "phone": acc["phone"]
            }
        }
    )


def _staff_or_owner():
    """The signed-in staff member, or the first active owner when the call comes from an API key or a
    customer."""
    return g.staff or g.conn.execute(
        "SELECT * FROM staff WHERE role='owner' AND active=1 AND branch_id IS NULL "
        "ORDER BY id LIMIT 1"
    ).fetchone()

def _idem(scope_prefix=""):
    """The request's Idempotency-Key scoped to the caller: (scope, key), or (None, None) without a key."""
    k = request.headers.get("Idempotency-Key", "").strip()[:64]
    return (
        f"{scope_prefix}{g.api_key['id'] if g.api_key else 's' + str(g.staff['id']) if g.staff else 'c' + str(g.customer['id'])}",
        k
    ) if k else (None, None)

def charge_dict(c):
    """A tab charge as a plain dict with its public fields."""
    return {
        k: c[k] for k in (
            "id",
            "public_id",
            "account_id",
            "kind",
            "description",
            "amount",
            "paid_amount",
            "status",
            "created_at"
        )
    } | {"items": json.loads(c["items"])}

def res_dict(r):
    """A reservation as JSON, with its payment state and the amount still unpaid."""
    p = resv._payload(g.conn, wy().cfg, r)
    p.update({"ends_at": r["ends_at"], "note": r["note"], "decided_via": r["decided_via"],
        "decided_at": r["decided_at"], "created_at": r["created_at"],
              "paid_amount": r["paid_amount"], "awaiting_payment": bool(r["awaiting_payment"]),
              "pay_by": r["pay_by"], "unpaid_amount": max(0, r["amount"] - r["paid_amount"]),
              "paid_from": r["paid_from"]})
    return p

def _return_url(u):
    """Only send the customer back to OUR website (an origin listed in SITE_ORIGINS) - never to an arbitrary address."""
    u = str(u or "").strip()
    return u if u and any(
        u == o or u.startswith(o + "/") for o in wy().cfg.SITE_ORIGINS + [wy().cfg.PUBLIC_BASE_URL]
    ) else None

def _create_with_payment(
    account_id, b, source, scope, key, staff=None, force_pending=False, mobile=None,
    contact_phone=None, skip_gateway=False
):
    """Create a reservation and, when online payment applies, the gateway transaction. Returns (row, created, payment_dict|None)."""
    cfg, gw = wy().cfg, wy().gateway
    contact_phone = util.norm_phone(contact_phone or b.get("contact_phone") or b.get("phone") or "") or None
    res = b.get("resource") or b.get("resource_id")
    q = resv.quote(
        g.conn,
        cfg,
        res,
        b.get("start"),
        minutes=b.get("minutes"),
        hours=b.get("hours"),
        people=b.get("people", 1),
        seat_numbers=b.get("seat_numbers")
    )
    plan = prepay.plan(g.conn, cfg, gw, q["amount"]) if q.get("valid") else {
        "mode": 0, "required": False, "due": 0
    }
    row, created = resv.create(g.conn, cfg, account_id=account_id, resource_id=res, start=b.get("start"),
        minutes=b.get("minutes"), hours=b.get("hours"), people=b.get("people", 1), source=source,
        staff=staff,
                               note=str(b.get("note", ""))[:300], idem_scope=scope, idem_key=key,
                               force_pending=force_pending, awaiting_payment=plan["required"],
                               required_amount=plan["due"] if plan["required"] else 0,
                               seat_numbers=b.get("seat_numbers"), contact_phone=contact_phone)
    pay = None
    ret = _return_url(b.get("return_url"))
    if plan["mode"] and (created or row["awaiting_payment"]) and row["status"] in prepay.ACTIVE:
        due = prepay.remaining_due(g.conn, cfg, gw, row)        # from the amount the booking owed when it was made, not from today's percentage
        if due and plan["required"] and row["awaiting_payment"] and not skip_gateway:                # skip_gateway: the customer pays from their credit in the next call
            # `due` becomes the amount of the transaction the customer is really sent to
            try:
                url, due = prepay.start_ex(g.conn, cfg, gw, row, due, ret, mobile)
            except prepay.PrepayBusy:
                # Keep the reservation and expose a retryable conflict to the browser.
                raise
            except (GatewayRejected, GatewayUnavailable, prepay.PrepayError):
                if created:
                    resv.decide(
                        g.conn,
                        cfg,
                        row["id"],
                        "cancel",
                        via="system",
                        actor_name="سیستم (درگاه پرداخت در دسترس نبود)",
                        note="gateway_error"
                    )
                raise resv.ResError("درگاه پرداخت در حال حاضر در دسترس نیست؛ کمی بعد تلاش کنید.")
            pay = {"required": True, "url": url, "amount": due, "pay_by": row["pay_by"]}
        elif due:
            pay = {"required": False, "available": True, "amount": due}
    return g.conn.execute("SELECT * FROM reservations WHERE id=?", (row["id"],)).fetchone(), created, pay

def _pay_link(r, b, mobile=None):
    """Start (or continue) an online payment for a reservation and return the bank URL; 422 when nothing is
    due."""
    cfg, gw = wy().cfg, wy().gateway
    due = prepay.remaining_due(g.conn, cfg, gw, r)
    if due <= 0:
        return err(422, "nothing_to_pay", "برای این رزرو پرداخت آنلاین لازم/ممکن نیست.")
    # report the amount of the transaction that is really opened
    try:
        url, due = prepay.start_ex(g.conn, cfg, gw, r, due, _return_url(b.get("return_url")), mobile)
    except prepay.PrepayBusy:
        return err(409, "payment_starting", "پرداخت در حال آغاز است؛ چند لحظه بعد دوباره امتحان کنید.")
    except (GatewayRejected, GatewayUnavailable, prepay.PrepayError):
        return err(502, "gateway_error", "درگاه پرداخت در حال حاضر در دسترس نیست.")
    return ok({"payment": {"url": url, "amount": due}})

def _guest_row(public_id, phone):
    """Find a reservation by public id and the phone it was booked with; None when either value is missing or
    wrong. Public reservation codes accept Persian, Arabic or ASCII digits."""
    public_id = util.ascii_digits(str(public_id or ""))
    phone = util.norm_phone(str(phone or ""))
    aliases = util.phone_aliases(phone)
    if not util.valid_phone(phone):
        return None
    return g.conn.execute(
        "SELECT r.*,COALESCE(NULLIF(r.contact_phone,''),a.phone) AS phone "
        "FROM reservations r JOIN accounts a ON a.id=r.account_id "
        "WHERE r.public_id=? AND COALESCE(NULLIF(r.contact_phone,''),a.phone) IN (%s)" %
        ",".join("?" for _ in aliases),
        (public_id, *aliases)
    ).fetchone()

_INT_MIN = {"price": 0, "price_per_hour": 0, "capacity": 1, "sort_order": None}     # smallest allowed value
_FLAG_FIELDS = ("active", "per_person", "whole_only", "needs_approval", "walkin_only")
_TEXT_LEN = {
    "name": (1, 200), "kind": (1, 40), "category": (0, 100), "description": (0, 500), "code": (0, 40)
}
_PCT_FIELDS = ("map_x", "map_y")
_INT_MAX = 10 ** 12

def _whole(key, v, lo):
    """A whole number from JSON: an int, a float with no fraction, or digits in a string (never a bool)."""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    elif isinstance(v, str) and re.fullmatch(r"-?\d{1,15}", v.strip()):
        v = int(v.strip())
    if isinstance(v, bool) or not isinstance(v, int):
        raise ValueError(f"{key} must be a whole number")
    if (lo is not None and v < lo) or abs(v) > _INT_MAX:
        raise ValueError(f"{key} is out of range")
    return v

def _clean_fields(raw, fields):
    """The whitelisted fields of a posted body with their types checked and normalised (numbers to int,
    flags to 0/1); ValueError with a fixed message for anything else, so a wrong value is never stored."""
    out = {}
    for k in fields:
        if k not in raw:
            continue
        v = raw[k]
        if k in _INT_MIN:
            out[k] = _whole(k, v, _INT_MIN[k])
        elif k in _FLAG_FIELDS:
            out[k] = 1 if flag(raw, k) else 0
        elif k in _PCT_FIELDS:
            if v is not None and (
                isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 100
            ):
                raise ValueError(f"{k} must be a number from 0 to 100")
            out[k] = v
        elif k in _TEXT_LEN:
            lo, hi = _TEXT_LEN[k]
            if v is None and k == "code":
                out[k] = None
                continue
            if not isinstance(v, str) or not lo <= len(v.strip()) <= hi:
                raise ValueError(f"{k} must be text of {lo} to {hi} characters")
            out[k] = v.strip()
        else:
            out[k] = v
    return out

def _simple_crud(table, fields, cols):
    """Build the create/update pair for a plain table: only whitelisted fields, every value type-checked,
    negative prices refused, every change audited. The caller never sees database error text."""
    def create():
        """Insert a row from the posted fields; 422 on missing or invalid fields."""
        try:
            b = _clean_fields(body(), fields)
            cols_ = list(cols) + [k for k in fields if k in b and k not in cols]
            vals = [b[k] for k in cols_]
            if branch_scope() is not None and "branch_id" in {
                row["name"] for row in g.conn.execute(f"PRAGMA table_info({table})")
            }:
                cols_.append("branch_id")
                vals.append(branch_scope())
            now = util.iso()
            with tx(g.conn):
                cur = g.conn.execute(
                    f"INSERT INTO {table}({','.join(cols_)},created_at,updated_at) VALUES({','.join('?' * len(cols_))},?,?)",
                    (*vals, now, now)
                )
                audit.log(g.conn, f"{table}.created", table, cur.lastrowid, b)
        except (KeyError, ValueError, TypeError) as e:
            return err(422, "invalid", f"invalid fields: {e}")
        except Exception as e:
            # the real cause goes to the log only: database error text must not reach the caller
            current_app.logger.warning("%s create failed: %s", table, type(e).__name__)
            return err(422, "invalid", "could not save")
        return ok({"id": cur.lastrowid}, 201)
    def update(iid):
        """Update the permitted fields of one row; 404 when it does not exist, 422 when there is nothing to
        update or a value is invalid."""
        try:
            b = _clean_fields(body(), fields)
        except ValueError as e:
            return err(422, "invalid", f"invalid fields: {e}")
        if not b:
            return err(422, "invalid", "nothing to update")
        try:
            with tx(g.conn):
                if not g.conn.execute(f"SELECT 1 FROM {table} WHERE id=?", (iid,)).fetchone():
                    return err(404, "not_found", "not found")
                if table in ("menu_items", "resources") and not branch_access(
                    "menu_item" if table == "menu_items" else "resource", iid, allow_global=False
                ):
                    return err(404, "not_found", "not found")
                g.conn.execute(
                    f"UPDATE {table} SET {','.join(k + '=?' for k in b)},updated_at=? WHERE id=?",
                    (*b.values(), util.iso(), iid)
                )
                audit.log(g.conn, f"{table}.updated", table, iid, b)
        except Exception as e:
            current_app.logger.warning("%s update failed: %s", table, type(e).__name__)
            return err(422, "invalid", "could not save")
        return ok({"id": iid})
    return create, update
_mc, _mu = _simple_crud(
    "menu_items", ("name", "category", "price", "active", "sort_order"), ("name", "price")
)
RES_FIELDS = (
    "name",
    "kind",
    "capacity",
    "price_per_hour",
    "per_person",
    "active",
    "sort_order",
    "description",
    "code",
    "whole_only",
    "needs_approval",
    "map_x",
    "map_y",
    "walkin_only"
)
_rc, _ru = _simple_crud("resources", RES_FIELDS, ("name", "capacity", "price_per_hour"))

def rule_dict(q, names):
    """A price rule as JSON, with the name of its resource."""
    return {
        k: q[k] for k in (
            "id",
            "name",
            "resource_id",
            "days",
            "from_time",
            "to_time",
            "date_from",
            "date_to",
            "mode",
            "value",
            "priority",
            "active"
        )
    } | {"text": pricing_svc.describe(q, names)}

__all__ = [name for name in globals() if not name.startswith('__')]
