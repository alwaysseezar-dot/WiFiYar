"""Public café ordering for the food court: no login, no Wi-Fi needed (QR code / hotspot page). Orders are PAID FIRST; only paid orders reach the queue."""
from urllib.parse import urlparse
from flask import Blueprint, g, render_template, request, redirect, abort, jsonify
from .. import util, security
from ..services import food
from ..payments import service as pay
from ..payments.base import GatewayRejected, GatewayUnavailable
from .auth import client_ip, spend_ok
from . import wy

bp = Blueprint("order", __name__)

def _limited(key, n, w):
    """Strict per device (anonymous cookie); the per-IP ceiling is generous because a whole food court can share one NAT address."""
    if not security.rate_limit(g.conn, f"{key}:d:{g.anon}", n, w):
        return True
    return not security.rate_limit(g.conn, f"{key}:ip:{client_ip()}", n * 40, w)

def _gateway_origin(cfg):
    """Origin (scheme://host) of the bank's StartPay page for the CSP form-action; empty when not
    configured."""
    p = urlparse(cfg.ZARINPAL_STARTPAY_BASE)
    return f"{p.scheme}://{p.netloc}" if p.scheme in ("http", "https") and p.netloc else ""

def _page(msg=None, form=None, code=200):
    """Render the order page: the menu, whether ordering is open (and why not), the form values and the
    customer's credit when it can be spent."""
    cfg = wy().cfg
    ok, why = food.availability(g.conn, cfg, wy().gateway)
    g.csp_form = _gateway_origin(cfg)            # the form's own page must allow the redirect to the bank (form-action covers redirects)
    from .. import settings
    from ..services import wallet
    wal = wallet.balance(g.conn, g.customer["id"]) if spend_ok() and wallet.enabled(g.conn) else None
    return render_template("portal/order.html", groups=food.menu(g.conn), open=ok, closed_msg=why,
        error=msg, form=form or {}, wal=wal,
        who=(g.customer["name"] if g.customer and wal is not None else ""),
                           prep=settings.get(g.conn, "food_prep_minutes"), idem=util.public_id("i_")), code

@bp.get("/order")
def order_page():
    """The public order page."""
    return _page()

@bp.post("/order")
def order_submit():
    """Place a café order (rate-limited); refused with 409 while ordering is closed."""
    cfg = wy().cfg
    gw = wy().gateway
    if _limited("fo", 6, 600):
        abort(429)
    f = request.form
    ok, why = food.availability(g.conn, cfg, gw)
    if not ok:
        return _page(why, f, 409)
    items = [{"menu_id": k[4:], "qty": v} for k, v in f.items() if k.startswith("qty_") and v.strip()]
    try:
        with_wallet = f.get("pay") == "wallet" and spend_ok()
        fo, _ = food.create(
            g.conn,
            cfg,
            name=f.get("name"),
            items=items,
            note=f.get("note"),
            idem_key=f.get("idem"),
            account_id=g.customer["id"] if with_wallet else None
        )
        if with_wallet and fo["status"] == "awaiting_payment":
            fo = food.pay_with_wallet(g.conn, cfg, fo)
        if fo["status"] != "awaiting_payment":
            return redirect(f"/order/{fo['public_id']}", 303)
        return redirect(pay.start_food(g.conn, cfg, gw, fo), 303)
    except food.FoodError as e:
        return _page(str(e), f, 422)
    except (GatewayRejected, GatewayUnavailable):
        return _page("اتصال به درگاه پرداخت برقرار نشد؛ چند لحظه بعد دوباره تلاش کنید.", f, 503)

def _own(public_id):
    """Load a café order by its public id (the unguessable id is the access key); 404 otherwise."""
    fo = g.conn.execute("SELECT * FROM food_orders WHERE public_id=?", (public_id,)).fetchone()
    if not fo:
        abort(404)
    return fo

def _state(fo):
    """The order state the status page shows and polls: status, label, number, name, amount, estimated
    minutes and whether it is final."""
    from .. import settings
    return {"status": fo["status"], "label": food.STATUS_FA[fo["status"]], "number": fo["number"],
        "name": fo["name"], "amount": fo["amount"],
            "eta_min": settings.get(g.conn, "food_prep_minutes") if fo["status"] in ("paid", "preparing") else 0,
            "final": fo["status"] in ("delivered", "cancelled", "expired", "failed")}

@bp.get("/order/<public_id>")
def order_status(public_id):
    """The order status page: ticket number and live status."""
    fo = _own(public_id)
    return render_template(
        "portal/order_status.html",
        fo=fo,
        st=_state(fo),
        items=food.items_of(fo),
        retry=request.args.get("r") == "failed"
    )

@bp.get("/order/<public_id>/state")
def order_state(public_id):
    """The order state as JSON for the status page's polling; never cached."""
    r = jsonify(_state(_own(public_id)))
    r.headers["Cache-Control"] = "no-store"
    return r
