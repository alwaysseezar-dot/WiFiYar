"""Online café orders for a food court. A customer orders from a public page (no account, no Wi-Fi needed), pays the FULL amount through the
gateway, and only then does the order enter the café's queue with a daily number. The café prepares it, prints a label (number + name) and puts it
on the counter; the customer collects it by name/number. Cancelling a paid order creates a refund that a manager pays back IN PERSON."""
import json, re
from datetime import datetime, time, timedelta
from .. import util, audit, settings
from ..db import tx, atomic
from . import ledger, events, shifts

class FoodError(ValueError):
    pass

OPEN_STATES = ("paid", "preparing", "ready")                       # visible in the café's queue
TRANSITIONS = {
    "paid": ("preparing", "ready", "delivered"), "preparing": ("ready", "delivered"), "ready": ("delivered",)
}
MAX_QTY = 10
MAX_ITEMS = 20
# unpaid orders created in the last 15 minutes: beyond this the page pauses (a flood would otherwise burn
# gateway requests and fill the table)
MAX_UNPAID_RECENT = 300
STATUS_FA = {"awaiting_payment": "در انتظار پرداخت", "paid": "ثبت شد؛ در صف آماده‌سازی",
    "preparing": "در حال آماده‌سازی", "ready": "آماده است؛ به پیشخان مراجعه کنید",
             "delivered": "تحویل داده شد", "cancelled": "لغو شد", "expired": "منقضی شد", "failed": "پرداخت انجام نشد"}
REFUND_METHODS = {
    "cash": "نقد", "pos": "کارتخوان", "transfer": "کارت‌به‌کارت/انتقال", "wallet": "به اعتبار حساب مشتری"
}
COUNTER_METHODS = ("cash", "pos", "transfer")

def _local(cfg, dt=None):
    """A datetime (default: now) in the café's timezone."""
    return (dt or util.now()).astimezone(util.cafe_timezone(cfg))


def _cafe_clock(day, value, tzinfo):
    """Build a café-local boundary; 24:00 means midnight at the end of the given day."""
    if value == "24:00":
        return datetime.combine(day, time.min, tzinfo=tzinfo) + timedelta(days=1)
    hour, minute = map(int, value.split(":"))
    return datetime.combine(day, time(hour, minute), tzinfo=tzinfo)


def _food_window_open(pol, now):
    """Online ordering is open 30 minutes before café opening until 30 minutes before closing."""
    if pol["open_time"] == "00:00" and pol["close_time"] == "24:00":
        return True
    # The opening offset may fall on the previous calendar date.
    for offset in (-1, 0, 1):
        day = now.date() + timedelta(days=offset)
        opens = _cafe_clock(day, pol["open_time"], now.tzinfo) - timedelta(minutes=30)
        closes = _cafe_clock(day, pol["close_time"], now.tzinfo) - timedelta(minutes=30)
        if opens <= now < closes:
            return True
    return False
def _clean(v, n):
    """Squash whitespace, drop control characters and < >, and cut to `n` characters."""
    return re.sub(r"[\x00-\x1f\x7f<>]", "", re.sub(r"\s+", " ", str(v or ""))).strip()[:n]

def items_of(fo):
    """The order's items decoded from JSON."""
    return json.loads(fo["items"])
def items_text(fo):
    """The items as one Persian line such as 'name×2، name'."""
    return "، ".join(f"{i['name']}×{i['qty']}" if i["qty"] > 1 else i["name"] for i in items_of(fo))

def availability(conn, cfg, gw):
    """(ok, message): can a customer place an online order right now? Never true without a configured gateway (orders are always prepaid)."""
    pol = settings.get_all(conn)
    if gw is None or not pol["food_orders_enabled"]:
        return False, "سفارش آنلاین فعلاً فعال نیست؛ لطفاً سفارش را در پیشخان ثبت کنید."
    now = _local(cfg)
    if not _food_window_open(pol, now):
        return False, f"سفارش آنلاین از ساعت {pol['food_open_time']} تا {pol['food_close_time']} فعال است."
    unpaid = conn.execute(
        "SELECT COUNT(*) c FROM food_orders WHERE status='awaiting_payment' AND created_at>?",
        (util.iso(util.now() - timedelta(minutes=15)),)
    ).fetchone()["c"]
    if unpaid >= MAX_UNPAID_RECENT:
        return False, "سیستم موقتاً شلوغ است؛ چند دقیقه دیگر دوباره امتحان کنید یا سفارش را در پیشخان بدهید."
    n = conn.execute(
        "SELECT COUNT(*) c FROM food_orders WHERE status IN ('paid','preparing')"
    ).fetchone()["c"]
    if n >= pol["food_max_open"]:
        return False, "الان سفارش‌های زیادی در صف داریم؛ چند دقیقه دیگر دوباره امتحان کنید."
    return True, ""

def menu(conn, branch_id=None):
    """Active menu items of a branch grouped by category, in sort order."""
    rows = conn.execute(
        "SELECT id,name,category,price,sold_out FROM menu_items WHERE active=1 AND (branch_id IS NULL OR branch_id=? OR ? IS NULL) ORDER BY sort_order,category,id",
        (branch_id, branch_id)
    ).fetchall()
    groups = {}
    for r in rows:
        groups.setdefault(r["category"] or "سایر", []).append(r)
    return list(groups.items())

def create(conn, cfg, *, name, items, note="", account_id=None, branch_id=None, idem_key=None):
    """Price comes from OUR menu at this moment, never from the browser. Returns (row, created)."""
    name = _clean(name, 30)
    if not name:
        raise FoodError("نام را وارد کنید تا سفارش با همان نام تحویل داده شود.")
    note = _clean(note, 120)
    lines, total, n_items = _lines(conn, items, branch_id=branch_id)
    selected_ids = [line["menu_id"] for line in lines]
    selected_branches = {
        row["branch_id"] for row in conn.execute(
            "SELECT DISTINCT branch_id FROM menu_items WHERE id IN (%s)" %
            ",".join("?" for _ in selected_ids), selected_ids
        ).fetchall() if row["branch_id"] is not None
    }
    if branch_id is None:
        if len(selected_branches) > 1:
            raise FoodError("اقلام سفارش متعلق به شعبه‌های متفاوت هستند.")
        branch_id = next(iter(selected_branches), None)
    if account_id:
        account = conn.execute(
            "SELECT branch_id FROM accounts WHERE id=?", (account_id,)
        ).fetchone()
        if not account:
            raise FoodError("حساب مشتری پیدا نشد.")
        if (
            branch_id is not None and account["branch_id"] not in (None, branch_id)
        ):
            raise FoodError("مشتری و سفارش متعلق به شعبه‌های متفاوت هستند.")
        if branch_id is None:
            branch_id = account["branch_id"]
    if total < cfg.MIN_ONLINE_AMOUNT:
        raise FoodError(f"حداقل مبلغ سفارش آنلاین {cfg.MIN_ONLINE_AMOUNT:,} {cfg.CURRENCY_LABEL} است.")
    return _insert(
        conn,
        name=name,
        note=note,
        lines=lines,
        total=total,
        n_items=n_items,
        account_id=account_id,
        branch_id=branch_id,
        idem_key=idem_key
    )

def _lines(conn, items, branch_id=None):
    """Price menu items and reject any item outside the requested branch."""

    want = {}
    for it in items or []:
        try:
            mid, q = int(it["menu_id"]), int(it["qty"])
        except (KeyError, TypeError, ValueError):
            raise FoodError("اقلام سفارش نامعتبر است.")
        if q <= 0:
            continue
        if q > MAX_QTY:
            raise FoodError(f"حداکثر {MAX_QTY} عدد از هر قلم.")
        want[mid] = want.get(mid, 0) + q
    if not want:
        raise FoodError("هیچ قلمی انتخاب نشده است.")
    if sum(want.values()) > MAX_ITEMS:
        raise FoodError(f"حداکثر {MAX_ITEMS} قلم در هر سفارش.")
    lines, total = [], 0
    for mid, q in want.items():
        m = conn.execute("SELECT * FROM menu_items WHERE id=? AND active=1", (mid,)).fetchone()
        if not m:
            raise FoodError("یکی از اقلام دیگر در منو نیست؛ صفحه را تازه کنید.")
        if branch_id is not None and m["branch_id"] not in (None, branch_id):
            raise FoodError("یکی از اقلام متعلق به شعبهٔ دیگری است.")
        if m["sold_out"]:
            raise FoodError(f"«{m['name']}» تمام شده است.")
        lines.append({"menu_id": m["id"], "name": m["name"], "price": m["price"], "qty": q})
        total += m["price"] * q
    return lines, total, sum(want.values())

def _insert(
    conn,
    *,
    name,
    note,
    lines,
    total,
    n_items,
    account_id=None,
    branch_id=None,
    idem_key=None,
    channel="online",
    sold_by=None
):
    """Insert a food order row from the priced lines; the idempotency key is cut to 64 characters."""
    idem_key = (idem_key or "")[:64] or None
    if idem_key:
        ex = conn.execute("SELECT * FROM food_orders WHERE idem_key=?", (idem_key,)).fetchone()
        # double submit / refresh: the same order, not a second one
        if ex:
            return ex, False
    pid = util.public_id("fo_")
    with tx(conn):
        cur = conn.execute("INSERT INTO food_orders(public_id,name,note,items,amount,status,account_id,branch_id,idem_key,channel,sold_by,created_at) VALUES(?,?,?,?,?,'awaiting_payment',?,?,?,?,?,?)",
                           (pid, name, note, json.dumps(lines, ensure_ascii=False), total, account_id,
                            branch_id, idem_key, channel, sold_by, util.iso()))
        audit.log(
            conn,
            "food.created",
            "food_order",
            cur.lastrowid,
            {"amount": total, "items": n_items, "channel": channel}
        )
    return conn.execute("SELECT * FROM food_orders WHERE id=?", (cur.lastrowid,)).fetchone(), True

def serve_open(conn, cfg, fo):
    """Send a seated customer's order to the queue now; the money is taken at exit (settle_open)."""
    day = _local(cfg).date().isoformat()
    num = conn.execute(
        "SELECT COALESCE(MAX(number),0)+1 n FROM food_orders WHERE day=?", (day,)
    ).fetchone()["n"]
    conn.execute("UPDATE food_orders SET status='paid',paid_at=?,day=?,number=? WHERE id=?",
                 (util.iso(), day, num, fo["id"]))


def open_orders(conn, session_id):
    """Orders of a seat session that are still to be paid."""
    return conn.execute(
        "SELECT o.* FROM food_orders o JOIN seat_orders l ON l.order_id=o.id "
        "WHERE l.session_id=? AND o.paid_with IS NULL AND o.status<>'cancelled'", (session_id,)).fetchall()


def settle_open(conn, cfg, session_id, method, staff):
    """Take the money of a session's open orders, into the cash shift of the person taking it."""
    with tx(conn):
        orders = open_orders(conn, session_id)
        if orders and method not in COUNTER_METHODS:
            raise FoodError("این نشست سفارش باز دارد؛ نقدی، کارت‌خوان یا کارت‌به‌کارت را انتخاب کنید.")
        if orders:
            shifts.require_open(conn, cfg, staff, method, FoodError)
        for fo in orders:
            conn.execute("UPDATE food_orders SET paid_with=?,paid_at=?,sold_by=? WHERE id=?",
                         (method, util.iso(), staff["id"], fo["id"]))
            ledger.post_food_counter_sale(
                conn, conn.execute("SELECT * FROM food_orders WHERE id=?", (fo["id"],)).fetchone(), method)


@atomic
def create_counter(conn, cfg, *, name, items, note="", method, staff, idem_key=None):
    """An order taken and PAID at the counter (cash / card reader / transfer). It joins the same queue and the same daily numbering at once; the money
    belongs to the cash shift of the person who took it."""
    if method not in COUNTER_METHODS:
        raise FoodError("روش دریافت نامعتبر است.")
    shifts.require_open(conn, cfg, staff, method, FoodError)
    name = _clean(name, 30) or "مشتری"
    note = _clean(note, 120)
    lines, total, n_items = _lines(conn, items, branch_id=staff["branch_id"])
    with tx(conn):
        fo, created = _insert(
            conn,
            name=name,
            note=note,
            lines=lines,
            total=total,
            n_items=n_items,
            branch_id=staff["branch_id"],
            idem_key=idem_key,
            channel="counter",
            sold_by=staff["id"]
        )
        # double tap: the same order, never a second sale
        if not created:
            return fo, False
        return _mark_paid(conn, cfg, fo, payment_id=None, via=method)[0], True

def fulfil(conn, cfg, pay):
    """Runs INSIDE the transaction that marks the payment verified, so exactly once. The order gets today's next number and enters the queue."""
    fo = conn.execute("SELECT * FROM food_orders WHERE id=?", (pay["food_order_id"],)).fetchone()
    return _mark_paid(conn, cfg, fo, payment_id=pay["id"], via="gateway")

def pay_with_wallet(conn, cfg, fo):
    """A signed-in customer pays the whole order from their credit: no gateway, the order enters the queue at once."""
    with tx(conn):
        fo = conn.execute("SELECT * FROM food_orders WHERE id=?", (fo["id"],)).fetchone()
        if fo["status"] != "awaiting_payment" or not fo["account_id"]:
            raise FoodError("این سفارش را نمی‌شود از اعتبار پرداخت کرد.")
        from . import wallet
        try:
            wallet.spend(
                conn,
                fo["account_id"],
                fo["amount"],
                "spend_food",
                "food_order",
                fo["id"],
                note=fo["public_id"],
                branch_id=fo["branch_id"]
            )
        except wallet.WalletError as e:
            raise FoodError(str(e))
        return _mark_paid(conn, cfg, fo, payment_id=None, via="wallet")[0]

def _mark_paid(conn, cfg, fo, *, payment_id, via):
    """Mark an order paid exactly once: next number of the day, ledger posting and queue entry; a replay
    changes nothing, and a late payment after expiry still counts because the money arrived."""
    # replay: never number or post twice
    if fo["status"] in OPEN_STATES + ("delivered", "cancelled"):
        return fo, False
    day = _local(cfg).date().isoformat()
    num = conn.execute(
        "SELECT COALESCE(MAX(number),0)+1 n FROM food_orders WHERE day=?", (day,)
    ).fetchone()["n"]
    # late payment after expiry still counts: the money DID arrive
    conn.execute(
        "UPDATE food_orders SET status='paid',paid_at=?,day=?,number=?,paid_with=? WHERE id=?",
        (util.iso(), day, num, via, fo["id"])
    )
    fo = conn.execute("SELECT * FROM food_orders WHERE id=?", (fo["id"],)).fetchone()
    if via == "wallet":
        ledger.post_food_wallet_sale(conn, fo)
    elif via in COUNTER_METHODS:
        ledger.post_food_counter_sale(conn, fo, via)
    else:
        ledger.post_food_sale(conn, fo)
    from .. import telegram
    # the staff member who took it is standing at the queue: no message needed
    if via in COUNTER_METHODS:
        return fo, True
    telegram.enqueue(
        conn,
        cfg,
        f"🥤 سفارش جدید شمارهٔ {num}\nنام: {fo['name']}\n{items_text(fo)}" + (
            f"\nتوضیح: {fo['note']}" if fo["note"] else ""
        ) + f"\nمبلغ: {fo['amount']:,} {cfg.CURRENCY_LABEL} (پرداخت‌شده{' از اعتبار' if via == 'wallet' else ''})",
        ref=fo["public_id"]
    )
    audit.log(
        conn,
        "food.paid",
        "food_order",
        fo["id"],
        {"number": num, "amount": fo["amount"], "payment_id": payment_id, "via": via}
    )
    events.emit(
        conn,
        "food_order.paid",
        {"public_id": fo["public_id"], "number": num, "name": fo["name"], "amount": fo["amount"]}
    )
    return fo, True

def advance(conn, fid, to, staff):
    """Move an order to status `to` when TRANSITIONS allows it; otherwise refuse (a colleague may have
    moved it already)."""
    with tx(conn):
        fo = conn.execute("SELECT * FROM food_orders WHERE id=?", (fid,)).fetchone()
        if not fo or (
            staff and staff["branch_id"] is not None
            and fo["branch_id"] != staff["branch_id"]
        ):
            raise FoodError("سفارش پیدا نشد.")
        if to not in TRANSITIONS.get(fo["status"], ()):
            raise FoodError(
                "این تغییر وضعیت برای سفارش مجاز نیست (شاید همکار دیگری قبلاً آن را تغییر داده است)."
            )
        conn.execute(
            f"UPDATE food_orders SET status=?,{to}_at=?,staff_id=? WHERE id=?",
            (to, util.iso(), staff["id"], fid)
        )
        audit.log(conn, f"food.{to}", "food_order", fid, {"number": fo["number"]})
    return conn.execute("SELECT * FROM food_orders WHERE id=?", (fid,)).fetchone()

def cancel(conn, cfg, fid, staff, reason):
    """Manager only. A paid order that will not be delivered becomes a refund owed to the customer (paid back in person)."""
    reason = _clean(reason, 120)
    if not reason:
        raise FoodError("علت لغو را بنویسید.")
    with tx(conn):
        fo = conn.execute("SELECT * FROM food_orders WHERE id=?", (fid,)).fetchone()
        if (
            not fo or fo["status"] not in OPEN_STATES
            or (staff and staff["branch_id"] is not None and fo["branch_id"] != staff["branch_id"])
        ):
            raise FoodError("فقط سفارش‌های پرداخت‌شده و تحویل‌نشده قابل لغو هستند.")
        conn.execute(
            "UPDATE food_orders SET status='cancelled',cancelled_at=?,cancel_reason=?,staff_id=? WHERE id=?",
            (util.iso(), reason, staff["id"], fid)
        )
        if fo["paid_with"] is None and conn.execute(
                "SELECT 1 FROM seat_orders WHERE order_id=?", (fid,)).fetchone():
            audit.log(conn, "food.cancelled", "food_order", fid, {"reason": reason, "unpaid": True})
            return None
        rid = conn.execute(
            "INSERT INTO food_refunds(food_order_id,amount,reason,created_at) VALUES(?,?,?,?)",
            (fid, fo["amount"], reason, util.iso())
        ).lastrowid
        ledger.post_food_refund_due(conn, fo, rid, fo["amount"])
        from .. import telegram
        telegram.enqueue(
            conn,
            cfg,
            f"💸 سفارش {fo['number']} ({fo['name']}) لغو شد.\nبرگشت وجه حضوری: {fo['amount']:,} {cfg.CURRENCY_LABEL}\nعلت: {reason}",
            ref=fo["public_id"]
        )
        audit.log(
            conn,
            "food.cancelled",
            "food_order",
            fid,
            {"number": fo["number"], "amount": fo["amount"], "reason": reason, "refund_id": rid}
        )
        events.emit(
            conn,
            "food_order.cancelled",
            {"public_id": fo["public_id"], "number": fo["number"], "amount": fo["amount"]}
        )
    return rid

@atomic
def refund_done(conn, rid, staff, method, cfg=None):
    """Record an owed café refund as paid with `method`; one already recorded is refused, and 'wallet' puts
    the money back on the customer's credit."""
    if method not in REFUND_METHODS:
        raise FoodError("روش برگشت وجه نامعتبر است.")
    shifts.require_open(conn, cfg, staff, method, FoodError)
    with tx(conn):
        r = conn.execute("SELECT * FROM food_refunds WHERE id=?", (rid,)).fetchone()
        if not r or r["status"] != "due":
            raise FoodError("این برگشت وجه قبلاً ثبت شده یا وجود ندارد.")
        fo = conn.execute("SELECT * FROM food_orders WHERE id=?", (r["food_order_id"],)).fetchone()
        if (
            not fo
            or (staff and staff["branch_id"] is not None and fo["branch_id"] != staff["branch_id"])
        ):
            raise FoodError("سفارش یا بازپرداخت پیدا نشد.")
        if method == "wallet":                                              # an order paid with credit (or by a known customer) goes back to the credit
            if not fo["account_id"]:
                raise FoodError("این سفارش حساب مشتری ندارد؛ برگشت وجه را نقد یا کارتی بدهید.")
            from . import wallet
            wallet.credit_refund(
                conn, fo["account_id"], r["amount"], "food_refund", rid,
                note=f"order {fo['public_id']}", branch_id=fo["branch_id"]
            )
        conn.execute(
            "UPDATE food_refunds SET status='done',method=?,done_at=?,done_by=? WHERE id=?",
            (method, util.iso(), staff["id"], rid)
        )
        ledger.post_food_refund_done(conn, fo, rid, r["amount"], method)
        audit.log(conn, "food.refund_done", "food_order", fo["id"], {"amount": r["amount"], "method": method})

def set_sold_out(conn, mid, sold_out, staff):
    """Switch a menu item's sold-out flag (audited); branch staff may change only their branch items."""
    with tx(conn):
        item = conn.execute("SELECT branch_id FROM menu_items WHERE id=?", (mid,)).fetchone()
        if (
            not item
            or (staff and staff["branch_id"] is not None and item["branch_id"] != staff["branch_id"])
        ):
            return False
        n = conn.execute(
            "UPDATE menu_items SET sold_out=?,updated_at=? WHERE id=?",
            (1 if sold_out else 0, util.iso(), mid)
        ).rowcount
        if n:
            audit.log(
                conn,
                "menu.sold_out" if sold_out else "menu.available",
                "menu",
                mid,
                {"by": staff["username"]}
            )
    return bool(n)

# a seated customer's order goes to the kitchen with status 'paid' before any money is taken: screens must say
# so
UNPAID = ("(food_orders.paid_with IS NULL AND EXISTS(SELECT 1 FROM seat_orders l WHERE l.order_id=food_orders.id))"
          " AS unpaid")

def queue(conn, branch_id=None):
    """Orders waiting in the café queue (paid, or to be paid at exit), optionally limited to one branch."""
    sql = f"SELECT *,{UNPAID} FROM food_orders WHERE status IN ('paid','preparing','ready')"
    params = []
    if branch_id is not None:
        sql += " AND branch_id=?"
        params.append(branch_id)
    return conn.execute(sql + " ORDER BY paid_at,id", params).fetchall()

def recent(conn, limit=15, branch_id=None):
    """Latest delivered or cancelled orders, optionally limited to one branch."""
    sql = f"SELECT *,{UNPAID} FROM food_orders WHERE status IN ('delivered','cancelled')"
    params = []
    if branch_id is not None:
        sql += " AND branch_id=?"
        params.append(branch_id)
    sql += " ORDER BY COALESCE(delivered_at,cancelled_at) DESC LIMIT ?"
    params.append(limit)
    return conn.execute(sql, params).fetchall()

def refunds_due(conn, branch_id=None):
    """Refunds still owed, optionally restricted to one branch."""
    sql = (
        "SELECT r.*,f.number,f.name,f.public_id,f.account_id,f.paid_with "
        "FROM food_refunds r JOIN food_orders f ON f.id=r.food_order_id WHERE r.status='due'"
    )
    params = []
    if branch_id is not None:
        sql += " AND f.branch_id=?"
        params.append(branch_id)
    return conn.execute(sql + " ORDER BY r.id", params).fetchall()
