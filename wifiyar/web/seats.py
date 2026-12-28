"""The cashier's 'who is sitting here' page: start / stop with the clock, automatic price, payment, receipt."""
import json
from flask import Blueprint, g, render_template, request, redirect, url_for, flash, abort
from .. import util, rbac
from ..services import seats
from .auth import staff_page
from .helpers import branch_scope
from . import wy

bp = Blueprint("seats", __name__, url_prefix="/admin")


def _bs():
    """Compatibility alias for floor.py; branch-scope logic lives in web.helpers."""
    return branch_scope(g.staff)


def _mine(sid):
    """Load a seat session the staff member may touch; 404 when it is missing or belongs to another branch."""
    s = g.conn.execute("SELECT * FROM seat_sessions WHERE id=?", (sid,)).fetchone()
    if not s or (_bs() is not None and s["branch_id"] != _bs()):
        abort(404)
    return s

def _view():
    """Data for the cards: live sessions with the price so far, and sessions that left but are not paid
    yet."""
    cfg = wy().cfg
    now = util.now()
    rows = []
    for s in seats.active(g.conn, _bs()):
        amount, minutes = seats.estimate(g.conn, cfg, s, now)
        rows.append((s, amount, minutes, seats.local_hm(cfg, s["started_at"])))
    un = [
        (
            s, seats.local_hm(cfg, s["started_at"]), seats.local_hm(cfg, s["ended_at"])
        ) for s in seats.unpaid(g.conn, _bs())
    ]
    return dict(active=rows, unpaid=un, methods=seats.PAY_METHODS)

def _back():
    """Redirect to the seats page, or back to the settle page when that is where the form was sent from."""
    sid = (request.view_args or {}).get("sid")
    if sid and request.form.get("next") == "settle":
        return redirect(url_for("seats.seats_settle", sid=sid))
    return redirect(url_for("seats.seats_page"))

@bp.get("/seats/<int:sid>/settle")
@staff_page("seats.manage")
def seats_settle(sid):
    """One session on one screen: register the exit, then record the money. Uses the same forms as the seats page."""
    x = _mine(sid)
    cfg = wy().cfg
    amount, minutes = x["amount"] or 0, x["billed_minutes"] or 0
    if x["status"] == "active":
        amount, minutes = seats.estimate(g.conn, cfg, x, util.now())
    # menu orders still open on this session are settled by the same payment, so they belong in the total
    from ..services import food
    menu = sum(o["amount"] for o in food.open_orders(g.conn, sid))
    time_due = amount if x["status"] in ("active", "ended") else 0
    room = g.conn.execute("SELECT name FROM resources WHERE id=?", (x["resource_id"],)).fetchone()
    return render_template("admin/settle.html", x=x, room=room["name"], amount=amount, minutes=minutes,
                           menu=menu, time_due=time_due,
                           since=seats.local_hm(cfg, x["started_at"]), methods=seats.PAY_METHODS)

@bp.get("/seats")
@staff_page("seats.manage")
def seats_page():
    """The seats page: the pricing rule in words, the start form, the live cards and the latest sessions."""
    from .. import settings
    p = settings.get_all(g.conn)
    rule = (f"{p['seat_free_minutes']} دقیقهٔ اول رایگان؛ حداقل {p['seat_min_minutes']} دقیقه حساب می‌شود. هر ساعتِ کامل با نرخ ساعتی؛ خردهٔ بعد از ساعت کامل: تا {p['seat_grace_minutes']} دقیقه رایگان، "
                                          f"تا {p['seat_step_limit_minutes']} دقیقه یک پله ({p['seat_round_minutes']} دقیقه)، بیشتر از آن دقیقاً به‌اندازهٔ مدت ماندن (نه رُند به بالا).")
    return render_template(
        "admin/seats.html",
        rule=rule,
        spaces=seats.spaces(g.conn, _bs()),
        idem=util.public_id("st_"),
        recent=seats.recent(g.conn, branch=_bs()),
        now_hm=seats.local_hm(wy().cfg, util.iso()),
        **_view()
    )

@bp.get("/seats/fragment")
@staff_page("seats.manage")
def seats_fragment():
    """Only the cards; the page fetches it to refresh without a reload."""
    return render_template("admin/_seat_cards.html", **_view())

@bp.post("/seats/start")
@staff_page("seats.manage")
def seats_start():
    """Register a customer's arrival; individual middle-table walk-ins must identify the exact chairs."""
    f = request.form
    try:
        resource_id = f.get("resource")
        resource = g.conn.execute(
            "SELECT code FROM resources WHERE id=? AND active=1", (resource_id,)
        ).fetchone()
        if not resource:
            raise seats.SeatError("جای نشستن پیدا نشد.")
        chairs = []
        people = f.get("people")
        if resource["code"] == "mid-seat":
            try:
                raw_chairs = [int(value) for value in f.getlist("chair")]
            except (TypeError, ValueError):
                raise seats.SeatError("شمارهٔ صندلی نامعتبر است.")
            chairs = sorted(set(raw_chairs))
            if not chairs or len(chairs) != len(raw_chairs):
                raise seats.SeatError("صندلی‌های مورد نظر را از نقشه انتخاب کنید.")
            people = len(chairs)
        s, created = seats.start(
            g.conn, wy().cfg, resource_id=resource_id, people=people,
            name=f.get("name"), phone=f.get("phone"), note=f.get("note"), staff=g.staff,
            started_hm=f.get("started"), idem_key=f.get("idem"),
            force=f.get("force") == "1", chairs=chairs
        )
        flash(
            f"ثبت شد: ساعت شروع {seats.local_hm(wy().cfg, s['started_at'])}" if created else "این ورود قبلاً ثبت شده بود.",
            "success"
        )
    except seats.SeatError as e:
        flash(str(e), "error")
    return _back()

@bp.post("/seats/<int:sid>/stop")
@staff_page("seats.manage")
def seats_stop(sid):
    """Register the exit (optionally with an earlier exit time) and compute the price; an already closed
    session is reported, not changed."""
    _mine(sid)
    try:
        s, changed = seats.stop(g.conn, wy().cfg, sid, g.staff, request.form.get("ended"))
        flash(
            (
                f"خروج ثبت شد: {s['billed_minutes']} دقیقه — مبلغ {s['amount']:,} {wy().cfg.CURRENCY_LABEL}" if s[
                    "amount"
                ] else "مدت نشستن در دقایق رایگان بود؛ هزینه‌ای ندارد."
            ) if changed else "این نشست قبلاً بسته شده بود.",
            "success"
        )
    except seats.SeatError as e:
        flash(str(e), "error")
    return _back()

@bp.post("/seats/<int:sid>/pay")
@staff_page("seats.manage")
def seats_pay(sid):
    """Record how a finished session was paid (cash, card reader, transfer or on account)."""
    _mine(sid)
    try:
        s, changed = seats.pay(
            g.conn, wy().cfg, sid, g.staff, request.form.get("method", ""), request.form.get("phone")
        )
        flash("پرداخت ثبت شد ✓" if changed else "این نشست قبلاً پرداخت شده بود.", "success")
    except seats.SeatError as e:
        flash(str(e), "error")
    return _back()

@bp.post("/seats/<int:sid>/cancel")
@staff_page("seats.manage")
def seats_cancel(sid):
    """Cancel a session that was registered by mistake, with a reason; a manager may do it later than a
    cashier."""
    _mine(sid)
    try:
        seats.cancel(
            g.conn,
            sid,
            g.staff,
            request.form.get("reason", ""),
            override=rbac.can(g.staff["role"], "seats.cancel")
        )
        flash("نشست لغو شد.", "success")
    except seats.SeatError as e:
        flash(str(e), "error")
    return _back()

def _may_override():
    """True when the role may change a session after the cashier's grace period (permission seats.cancel)."""
    return rbac.can(g.staff["role"], "seats.cancel")

@bp.post("/seats/<int:sid>/reprice")
@staff_page("seats.manage")
def seats_reprice(sid):
    """Correct the exit time of a finished session and price it again, with a reason."""
    _mine(sid)
    try:
        s = seats.reprice(
            g.conn,
            wy().cfg,
            sid,
            g.staff,
            request.form.get("ended"),
            request.form.get("reason", ""),
            override=_may_override()
        )
        flash(
            f"اصلاح شد: {s['billed_minutes']} دقیقه — مبلغ {s['amount']:,} {wy().cfg.CURRENCY_LABEL}",
            "success"
        )
    except seats.SeatError as e:
        flash(str(e), "error")
    return _back()

@bp.post("/seats/<int:sid>/reopen")
@staff_page("seats.manage")
def seats_reopen(sid):
    """Put a finished session back to 'in the café'; the clock continues from the original start."""
    _mine(sid)
    try:
        seats.reopen(g.conn, sid, g.staff, request.form.get("reason", ""), override=_may_override())
        flash("نشست به «در کافه» برگشت؛ ساعت از شروع اصلی ادامه دارد.", "success")
    except seats.SeatError as e:
        flash(str(e), "error")
    return _back()

@bp.post("/seats/<int:sid>/fix-method")
@staff_page("seats.cancel")
def seats_fix_method(sid):
    """Correct how a counter payment was taken (manager only); the ledger moves the amount between
    accounts."""
    _mine(sid)
    try:
        seats.fix_method(
            g.conn, wy().cfg, sid, g.staff, request.form.get("method", ""), request.form.get("reason", "")
        )
        flash("روش پرداخت اصلاح شد.", "success")
    except seats.SeatError as e:
        flash(str(e), "error")
    return _back()

@bp.get("/seats/<int:sid>/receipt")
@staff_page("seats.manage")
def seats_receipt(sid):
    """Printable receipt of a session with its price breakdown."""
    _mine(sid)
    s = g.conn.execute(
        "SELECT s.*,r.name resource,r.per_person,r.whole_only,r.price_per_hour FROM seat_sessions s JOIN resources r ON r.id=s.resource_id WHERE s.id=? AND s.status IN ('ended','paid')",
        (sid,)
    ).fetchone()
    if not s:
        abort(404)
    cfg = wy().cfg
    steps = json.loads(s["breakdown"] or "[]")
    rates = sorted({(b["rate"], b.get("rule")) for b in steps}, key=lambda x: x[0])
    orders = g.conn.execute(
        "SELECT o.* FROM food_orders o JOIN seat_orders l ON l.order_id=o.id WHERE l.session_id=?", (sid,)).fetchall()
    return render_template(
        "admin/seat_receipt.html",
        orders=orders,
        s=s,
        start=seats.local_hm(cfg, s["started_at"]),
        end=seats.local_hm(cfg, s["ended_at"]),
        rates=rates,
        methods=seats.PAY_METHODS
    )
