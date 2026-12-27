"""Full-screen floor map for the cashier and manager: live timers, next booking, walk-ins and menu orders."""
from datetime import timedelta
from flask import g, render_template, request, redirect, url_for, flash, abort
from .. import util, settings
from ..db import tx
from ..services import seats, food, reservations
from .auth import staff_page
from . import wy
from .seats import bp, _bs, _mine, _view


def _spaces():
    """Map spaces with their live sessions and next booking; the two walk-in middle spaces sit on s7."""
    cfg, now = wy().cfg, util.now()
    tz = util.cafe_timezone(cfg)
    rows = g.conn.execute("SELECT * FROM resources WHERE active=1 ORDER BY sort_order,id").fetchall()
    rows = [r for r in rows if _bs() is None or r["branch_id"] in (None, _bs())]
    chairs_on = settings.get(g.conn, "chair_booking_enabled")
    live = seats.active(g.conn, _bs())
    warn = settings.get(g.conn, "reservation_warn_minutes")
    out = []
    for r in rows:
        if r["map_x"] is None or r["walkin_only"]:
            continue
        options = [r]
        if r["code"] == "s7":
            codes = ("mid-table", "mid-seat") if chairs_on else ("mid-table",)
            options = [x for code in codes for x in rows if x["code"] == code]
        ids = {
            r["id"], *[x["id"] for x in rows if r["code"] == "s7" and x["code"] in ("mid-seat", "mid-table")]
        }
        sessions = []
        for s in live:
            if s["resource_id"] in ids:
                amount, minutes = seats.estimate(g.conn, cfg, s, now)
                sessions.append(
                    dict(s=s, amount=amount, minutes=minutes, start=seats.local_hm(cfg, s["started_at"]))
                )
        coming = g.conn.execute(
            f"SELECT id,starts_at FROM reservations WHERE resource_id IN ({','.join('?' * len(ids))}) "
            "AND status IN ('pending','confirmed') AND ends_at>? ORDER BY starts_at", (*ids, util.iso(now))).fetchall()
        nxt = coming[0] if coming else None
        text, free_for = "", 100000
        if nxt:
            at = util.parse(nxt["starts_at"]).astimezone(tz)
            day = "امروز" if at.date() == now.astimezone(tz).date() else at.strftime("%Y-%m-%d")
            text = f"{day} {at:%H:%M}"
            free_for = max(0, int((util.parse(nxt["starts_at"]) - now).total_seconds() // 60))
        out.append(dict(r=r, options=options, sessions=sessions, next=text, free_for=free_for,
                        soon=_due(coming, sessions, now, warn, tz)))
    return out


def _due(coming, sessions, now, warn, tz):
    """The first reservation that starts within `warn` minutes (or has started) on an occupied space.
    At the middle table a reservation for other chairs than the ones in use is no clash."""
    if not warn or not sessions:
        return None
    used = [x["s"]["chairs"] for x in sessions]
    taken = None if not all(used) else {int(n) for c in used for n in c.split(",")}
    for res in coming:
        left = int((util.parse(res["starts_at"]) - now).total_seconds() // 60)
        if left > warn:
            break
        chairs = {
            x[0] for x in g.conn.execute(
                "SELECT seat_no FROM reservation_seats WHERE reservation_id=?", (res["id"],)
            )
        }
        if taken is None or not chairs or chairs & taken:
            at = util.parse(res["starts_at"]).astimezone(tz)
            return dict(at=f"{at:%H:%M}", left=max(0, left))
    return None


def _bills():
    """Everyone who has left and still owes: time, menu orders and their sum."""
    rows = g.conn.execute(
        "SELECT * FROM seat_sessions s WHERE s.status='ended' OR (s.status='paid' AND EXISTS("
        "SELECT 1 FROM seat_orders l JOIN food_orders o ON o.id=l.order_id WHERE l.session_id=s.id "
        "AND o.paid_with IS NULL AND o.status<>'cancelled')) ORDER BY s.id").fetchall()
    out = []
    for s in rows:
        if _bs() is None or s["branch_id"] == _bs():
            menu = sum(o["amount"] for o in food.open_orders(g.conn, s["id"]))
            time = s["amount"] if s["status"] == "ended" else 0
            out.append(dict(s=s, menu=menu, time=time, total=menu + time))
    return out


@bp.post("/floor/<int:sid>/pay")
@staff_page("seats.manage")
def floor_pay(sid):
    """One payment for the time and every open order."""
    _mine(sid)
    try:
        seats.pay(g.conn, wy().cfg, sid, g.staff, request.form.get("method", ""))
        flash("پرداخت ثبت شد ✓", "success")
    except seats.SeatError as e:
        flash(str(e), "error")
    return redirect(url_for("seats.floor"))


@bp.get("/floor")
@staff_page("seats.manage")
def floor():
    """The floor map page."""
    return render_template("admin/floor.html", spaces=_spaces(), menu=food.menu(g.conn, _bs()),
                           idem=util.public_id("st_"), bills=_bills(), methods=food.COUNTER_METHODS)


@bp.post("/floor/start")
@staff_page("seats.manage")
def floor_start():
    """Seat a walk-in and atomically claim any selected middle-table chairs."""
    f = request.form
    try:
        chairs = sorted({int(n) for n in f.getlist("chair")})
        picked = g.conn.execute("SELECT code FROM resources WHERE id=?", (f.get("resource"),)).fetchone()
        code = picked["code"] if picked else ""
        people = f.get("people")
        if code == "mid-seat":
            if f.get("chair_choice") != "chairs" or not chairs or not settings.get(g.conn, "chair_booking_enabled"):
                raise seats.SeatError("صندلی‌ها را از پنجرهٔ انتخاب روی نقشه مشخص کنید.")
            people = len(chairs)
        elif code == "mid-table":
            if f.get("chair_choice") != "whole":
                raise seats.SeatError("برای شروع، انتخاب کل میز را در پنجرهٔ انتخاب تأیید کنید.")
            chairs = list(range(1, 14))
            people = 13
        else:
            chairs = []
        minutes = min(max(int(f.get("planned") or 60), 1), 720)
        seats.start(
            g.conn,
            wy().cfg,
            resource_id=f.get("resource"),
            people=people,
            name=f.get("name"),
            phone="",
            note=f"مدت اعلامی: {f.get('planned', '')} دقیقه",
            staff=g.staff,
            idem_key=f.get("idem"),
            force=f.get("force") == "1",
            chairs=chairs,
            minutes=minutes,
        )
        flash("تایمر شروع شد.", "success")
    except (seats.SeatError, ValueError) as e:
        flash(str(e), "error")
    return redirect(url_for("seats.floor"))


@bp.post("/floor/<int:sid>/stop")
@staff_page("seats.manage")
def floor_stop(sid):
    """Stop the timer; the bill then waits under the map for payment."""
    _mine(sid)
    try:
        seats.stop(g.conn, wy().cfg, sid, g.staff, None)
        flash("خروج ثبت شد.", "success")
    except seats.SeatError as e:
        flash(str(e), "error")
    return redirect(url_for("seats.floor"))


@bp.post("/floor/<int:sid>/order")
@staff_page("seats.manage")
def floor_order(sid):
    """A menu order for a seated customer: to the kitchen now, paid with the bill at exit."""
    seat_session = _mine(sid)
    if seat_session["status"] != "active":
        abort(409)
    # The seated session owns the order's branch. A global manager may place orders
    # for any floor, but the kitchen routing must follow that floor session, not the
    # manager's own (possibly NULL) staff branch.
    order_branch_id = seat_session["branch_id"]
    f = request.form
    try:
        items = [
            {"menu_id": k[2:], "qty": v} for k, v in f.items() if k.startswith("q_") and v not in ("", "0")
        ]
        lines, total, count = food._lines(g.conn, items, branch_id=order_branch_id)
        with tx(g.conn):
            who = (f.get("name") or "سالن")[:30]
            fo, created = food._insert(g.conn, name=who, note="", lines=lines, total=total,
                                       n_items=count, branch_id=order_branch_id, idem_key=f.get("idem"),
                                       channel="counter", sold_by=g.staff["id"])
            if created:
                food.serve_open(g.conn, wy().cfg, fo)
                g.conn.execute("INSERT INTO seat_orders(order_id,session_id) VALUES(?,?)", (fo["id"], sid))
        flash("سفارش ثبت شد و به صف آشپزخانه رفت.", "success")
    except food.FoodError as e:
        flash(str(e), "error")
    return redirect(url_for("seats.floor"))
