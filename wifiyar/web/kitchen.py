"""Staff side of café orders: live queue, status buttons, printed labels, sold-out switches, in-person refunds."""
from flask import Blueprint, g, render_template, request, redirect, url_for, flash, abort, make_response
from ..services import food
from .. import util
from .auth import staff_page
from . import wy

bp = Blueprint("kitchen", __name__, url_prefix="/admin")

def _view():
    """Data for the queue cards: live orders with their items, recent orders, refunds due and the highest
    live order id."""
    branch_id = g.staff["branch_id"] if g.staff else None
    return dict(
        orders=[(o, food.items_of(o)) for o in food.queue(g.conn, branch_id)],
        recent=food.recent(g.conn, branch_id=branch_id),
        refunds=food.refunds_due(g.conn, branch_id),
                methods=food.REFUND_METHODS, status_fa=food.STATUS_FA,
        max_id=g.conn.execute(
            "SELECT COALESCE(MAX(id),0) m FROM food_orders "
            "WHERE status IN ('paid','preparing','ready')"
            + (" AND branch_id=?" if branch_id is not None else ""),
            (branch_id,) if branch_id is not None else ()
        ).fetchone()["m"]
    )

@bp.get("/queue")
@staff_page("queue.manage")
def queue_page():
    """The live café queue page, with the menu for the sold-out switches and the counter-order form."""
    branch_id = g.staff["branch_id"] if g.staff else None
    menu_sql = (
        "SELECT id,name,category,price,sold_out,branch_id FROM menu_items WHERE active=1"
    )
    menu_params = []
    if branch_id is not None:
        menu_sql += " AND (branch_id IS NULL OR branch_id=?)"
        menu_params.append(branch_id)
    menu = g.conn.execute(
        menu_sql + " ORDER BY sort_order,category,id", menu_params
    ).fetchall()
    return render_template("admin/queue.html", menu=menu, idem=util.public_id("c_"), **_view())

@bp.get("/queue/fragment")
@staff_page("queue.manage")
def queue_fragment():
    """Only the queue cards; the page fetches it to refresh itself."""
    return render_template("admin/_queue_cards.html", **_view())

def _back():
    """Redirect to the queue page."""
    return redirect(url_for("kitchen.queue_page"))

@bp.post("/queue/counter")
@staff_page("queue.manage")
def queue_counter():
    """An order taken and paid at the counter: same queue, same numbering, label prints like any other."""
    f = request.form
    items = [{"menu_id": k[4:], "qty": v} for k, v in f.items() if k.startswith("qty_") and v.strip()]
    try:
        fo, created = food.create_counter(
            g.conn,
            wy().cfg,
            name=f.get("name"),
            items=items,
            note=f.get("note"),
            method=f.get("method", "cash"),
            staff=g.staff,
            idem_key=f.get("idem")
        )
        flash(
            (
                f"سفارش شمارهٔ {fo['number']} ثبت شد ✓ " if created else f"این سفارش قبلاً ثبت شده بود (شمارهٔ {fo['number']}). "
            ) + f"{fo['amount']:,} {wy().cfg.CURRENCY_LABEL}",
            "success"
        )
    except food.FoodError as e:
        flash(str(e), "error")
    return _back()

@bp.post("/queue/<int:fid>/status")
@staff_page("queue.manage")
def queue_status(fid):
    """Move an order to the status given in `to`; an invalid move is shown as a message."""
    try:
        food.advance(g.conn, fid, request.form.get("to", ""), g.staff)
    except food.FoodError as e:
        flash(str(e), "error")
    return _back()

@bp.post("/queue/<int:fid>/cancel")
@staff_page("food.cancel")
def queue_cancel(fid):
    """Cancel an order (needs food.cancel); an in-person refund then appears in the refunds list."""
    try:
        refund = food.cancel(g.conn, wy().cfg, fid, g.staff, request.form.get("reason", ""))
    except food.FoodError as e:
        flash(str(e), "error")
    else:
        flash("سفارش لغو شد. پولی گرفته نشده بود و برگشت وجه ندارد." if refund is None
              else "سفارش لغو شد. برگشت وجه حضوری در فهرست پایین صفحه ثبت شد.", "success")
    return _back()

@bp.post("/queue/refunds/<int:rid>/done")
@staff_page("food.cancel")
def queue_refund_done(rid):
    """Record that an owed café refund was paid out with the chosen method."""
    try:
        food.refund_done(g.conn, rid, g.staff, request.form.get("method", ""), cfg=wy().cfg)
    except food.FoodError as e:
        flash(str(e), "error")
    else:
        flash("برگشت وجه ثبت شد.", "success")
    return _back()

@bp.post("/queue/soldout/<int:mid>")
@staff_page("queue.manage")
def queue_soldout(mid):
    """Switch a menu item's sold-out flag; 404 for an unknown item."""
    if not food.set_sold_out(g.conn, mid, request.form.get("sold_out") == "1", g.staff):
        abort(404)
    return _back()

@bp.get("/queue/<int:fid>/label")
@staff_page("queue.manage")
def queue_label(fid):
    """Printable label (number and name) of a numbered order; with print=1 it prints automatically."""
    fo = g.conn.execute(
        f"SELECT *,{food.UNPAID} FROM food_orders WHERE id=? AND number IS NOT NULL", (fid,)
    ).fetchone()
    if not fo or (
        g.staff["branch_id"] is not None and fo["branch_id"] != g.staff["branch_id"]
    ):
        abort(404)
    resp = make_response(
        render_template(
            "admin/food_label.html", fo=fo, items=food.items_of(fo), auto=request.args.get("print") == "1"
        )
    )
    # the queue page prints new labels through a hidden same-origin <iframe>; every other page stays
    # un-frameable (frame-ancestors 'none')
    resp.headers[
        "Content-Security-Policy"
    ] = "default-src 'self'; img-src 'self' data:; script-src 'self'; style-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'"
    resp.headers["X-Frame-Options"] = "SAMEORIGIN"
    return resp
