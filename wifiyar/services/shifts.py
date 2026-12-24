"""Cash shifts. A shift belongs to the cash DRAWER (one per branch; branch NULL = the single default drawer), never to a person:
whoever sells from the drawer - cashier, manager or owner - sells inside the drawer's open shift, and every row keeps who did it.

  open   -> opening cash is counted (the previous shift's count is the expected value; a different count needs a note and a review)
  during -> counter money needs the open shift; cash can be paid in / out with a reason
  close  -> BLIND count (the cashier does not see the expected cash first); a difference needs a note; a big one is flagged for the manager;
            a manager can close a forgotten shift. A closed shift never changes.

The shift of an open drawer is computed live from the rows nobody has claimed yet (shift_id IS NULL) since it opened; closing stamps those
rows with the shift id, so a closed shift can always be rebuilt exactly."""
import sqlite3
from .. import util, audit
from ..db import tx

class ShiftError(ValueError):
    pass

CASH = ("cash", "pos", "transfer")
IN_CASH = "('cash','pos','transfer')"
# (table, timestamp column, who-did-it column, extra filter)  - the ONLY place that decides what money belongs
# to a shift
SOURCES = {
    "orders": ("paid_at", "staff_id", "AND paid_at IS NOT NULL AND payment_method IN " + IN_CASH),
    "charge_payments": ("created_at", "staff_id", "AND method IN " + IN_CASH),
    # customer-tab collections
    "wallet_entries": ("created_at", "staff_id", "AND kind IN ('topup_cash','topup_pos','topup_transfer')"),    # credit top-ups at the counter
    "food_orders": ("paid_at", "sold_by", "AND channel='counter' AND paid_with IN " + IN_CASH),
    "seat_sessions": ("paid_at", "sold_by", "AND paid_with IN " + IN_CASH),
    # a gateway refund is only counted once it is recorded as paid; rows written before 0030 have no done_at /
    # done_by, so they count from created_at / staff_id as they always did
    "refunds": ("COALESCE(done_at,created_at)", "COALESCE(done_by,staff_id)", "AND status='done'"),
    "food_refunds": ("done_at", "done_by", "AND status='done' AND method IN " + IN_CASH),
    "wallet_withdrawals": ("done_at", "done_by", "AND status='done'"),
    "reservation_refunds": ("done_at", "done_by", "AND status='done' AND method IN ('cash','pos','transfer','gateway')"),
}

def drawer_of(staff):
    """Drawer id of a staff member: their branch id, or 0 for the single default drawer."""
    return staff["branch_id"] or 0
def _staff_ids(conn, drawer):
    """Ids of the staff who sell from a drawer."""
    return [r["id"] for r in conn.execute("SELECT id FROM staff WHERE COALESCE(branch_id,0)=?", (drawer,))]
def get_open(conn, drawer):
    """The open shift of a drawer, or None."""
    return conn.execute(
        "SELECT * FROM cash_shifts WHERE status='open' AND COALESCE(branch_id,0)=?", (drawer,)
    ).fetchone()
def last_closed(conn, drawer):
    """The most recently closed shift of a drawer, or None."""
    return conn.execute(
        "SELECT * FROM cash_shifts WHERE status='closed' AND COALESCE(branch_id,0)=? ORDER BY id DESC LIMIT 1",
        (drawer,)
    ).fetchone()
def get_shift(conn, sid):
    """One shift with the usernames and names of who opened and closed it."""
    return conn.execute(
        "SELECT c.*, o.username opener, o.name opener_name, k.username closer, k.name closer_name FROM cash_shifts c JOIN staff o ON o.id=c.staff_id LEFT JOIN staff k ON k.id=c.closed_by WHERE c.id=?",
        (sid,)
    ).fetchone()

def require_open(conn, cfg, staff, method=None, exc=ShiftError):
    """Called BEFORE counter money is recorded. Returns the open shift, or None when shifts are optional and none is open.
    Only cash / card reader / transfer need it: credit, tab and online payments never touch the drawer. exc = the caller's own error type."""
    if staff is None or (method is not None and method not in CASH):
        return None
    s = get_open(conn, drawer_of(staff))
    if s is None and cfg is not None and cfg.SHIFT_REQUIRED:
        raise exc("شیفت صندوق باز نیست. اول از صفحهٔ «شیفت» آن را شروع کنید.")
    return s

def _scope(conn, shift, table):
    """SQL condition and parameters for the rows of a shift: unstamped rows since opening for an open
    shift, rows stamped with its id for a closed one; None when the drawer has no staff."""
    ts, who, extra = SOURCES[table]
    if shift["status"] == "open":
        ids = _staff_ids(conn, shift["branch_id"] or 0)
        if not ids:
            return None
        return f"shift_id IS NULL AND {ts}>=? AND {who} IN ({','.join('?' * len(ids))}) {extra}", [
            shift["opened_at"], *ids
        ]
    return f"shift_id=? {extra}", [shift["id"]]

def _rows(conn, shift, table, cols):
    """The rows of `table` (columns `cols`) that belong to the shift."""
    sc = _scope(conn, shift, table)
    return [] if sc is None else conn.execute(f"SELECT {cols} FROM {table} WHERE {sc[0]}", sc[1]).fetchall()

def summary(conn, shift):
    """Everything the shift holds, computed from the rows (live for an open shift, by stamp for a closed one)."""
    sales = dict.fromkeys(CASH, 0)
    refunds = dict.fromkeys(CASH + ("gateway",), 0)
    by = {}
    n = 0
    def who(s):
        """Per-seller totals, created on first use."""
        return by.setdefault(s, {"cash": 0, "pos": 0, "transfer": 0, "count": 0, "refunds": 0})
    def sale(s, m, a):
        """Add a sale of `a` paid with `m` to the overall and the seller's totals."""
        nonlocal n
        sales[m] += a
        w = who(s)
        w[m] += a
        w["count"] += 1
        n += 1
    def refund(s, m, a):
        """Add a refund; money returned to the customer's credit never left the drawer, so it is skipped."""
        # money that went back to the customer's CREDIT never left the drawer
        if m not in refunds:
            return
        refunds[m] += a
        if m in CASH:
            who(s)["refunds"] += a
    for r in _rows(conn, shift, "orders", "staff_id s, payment_method m, amount a"):
        sale(r["s"], r["m"], r["a"])
    for r in _rows(conn, shift, "charge_payments", "staff_id s, method m, amount a"):
        sale(r["s"], r["m"], r["a"])
    for r in _rows(conn, shift, "wallet_entries", "staff_id s, kind k, amount a"):
        sale(r["s"], r["k"][6:], r["a"])
    for r in _rows(conn, shift, "food_orders", "sold_by s, paid_with m, amount a"):
        sale(r["s"], r["m"], r["a"])
    for r in _rows(conn, shift, "seat_sessions", "sold_by s, paid_with m, amount a"):
        sale(r["s"], r["m"], r["a"])
    for r in _rows(conn, shift, "refunds", "staff_id s, method m, amount a"):
        refund(r["s"], r["m"], r["a"])
    for r in _rows(conn, shift, "food_refunds", "done_by s, method m, amount a"):
        refund(r["s"], r["m"], r["a"])
    for r in _rows(conn, shift, "reservation_refunds", "done_by s, method m, amount a"):
        refund(r["s"], r["m"], r["a"])
    for r in _rows(conn, shift, "wallet_withdrawals", "done_by s, amount a"):
        refund(r["s"], "transfer", r["a"])
    moves = conn.execute(
        "SELECT m.*, s.username FROM cash_movements m JOIN staff s ON s.id=m.staff_id WHERE m.shift_id=? ORDER BY m.id",
        (shift["id"],)
    ).fetchall()
    cin = sum(m["amount"] for m in moves if m["kind"] == "in")
    cout = sum(m["amount"] for m in moves if m["kind"] == "out")
    names = {
        r["id"]: r["name"] or r["username"] for r in conn.execute("SELECT id, username, name FROM staff")
    }
    rtot = sum(refunds[m] for m in CASH)
    return {"open": shift["status"] == "open", "shift_id": shift["id"], "since": shift["opened_at"],
        "opening_cash": shift["opening_cash"], "orders": n, "sales": sales, "refunds": refunds,
            "refunds_total": rtot, "cash_in": cin, "cash_out": cout, "movements": moves,
            "by_staff": {names.get(k, str(k)): v for k, v in by.items()},
            "expected_cash": shift["opening_cash"] + sales["cash"] - refunds["cash"] + cin - cout,
            "expected_pos": sales["pos"] - refunds["pos"], "expected_transfer": sales["transfer"] - refunds["transfer"]}

EXPECTED_KEYS = ("expected_cash", "expected_pos", "expected_transfer")
def blind(sm):
    """What a cashier may see BEFORE counting: no expected amounts (so the count cannot be copied from the screen)."""
    return {k: v for k, v in sm.items() if k not in EXPECTED_KEYS}

def current(conn, staff_id):
    """The summary of the open shift of this person's drawer (empty summary, open=False, when none is open)."""
    st = conn.execute("SELECT * FROM staff WHERE id=?", (staff_id,)).fetchone()
    sh = get_open(conn, drawer_of(st)) if st else None
    if sh:
        return summary(conn, sh)
    return {"open": False, "shift_id": None, "since": None, "opening_cash": 0, "orders": 0,
        "sales": dict.fromkeys(CASH, 0), "refunds": dict.fromkeys(CASH + ("gateway",), 0),
        "refunds_total": 0,
            "cash_in": 0, "cash_out": 0, "movements": [], "by_staff": {}, "expected_cash": 0,
            "expected_pos": 0, "expected_transfer": 0}

def _int(v, what, minimum=0):
    """Parse a money amount (separators allowed); ShiftError for a non-number or a value below `minimum`."""
    try:
        x = int(str(v).replace(",", "").replace("٬", "").strip())
    except (TypeError, ValueError):
        raise ShiftError(f"{what} باید عدد باشد.")
    if x < minimum:
        raise ShiftError(f"{what} نمی‌تواند منفی باشد.")
    return x

def open_shift(conn, cfg, staff, opening_cash, note=""):
    """Open a drawer's shift with the counted opening cash; refused when one is already open, and a count
    that differs from the expected one needs a note and a review."""
    opening = _int(opening_cash, "موجودی اول کشو")
    note = (note or "").strip()[:300]
    d = drawer_of(staff)
    with tx(conn):
        cur = get_open(conn, d)
        if cur:
            who = conn.execute(
                "SELECT COALESCE(NULLIF(name,''),username) n FROM staff WHERE id=?", (cur["staff_id"],)
            ).fetchone()["n"]
            raise ShiftError(
                f"یک شیفت باز است (از {cur['opened_at'][:16].replace('T', ' ')} توسط {who}). اول آن را ببندید."
            )
        prev = last_closed(conn, d)
        exp = prev["counted_cash"] if prev is not None else None
        mismatch = exp is not None and abs(opening - exp) > cfg.SHIFT_DIFF_TOLERANCE
        if mismatch and not note:
            raise ShiftError(
                f"شیفت قبل {exp:,} شمارش کرده بود، ولی شما {opening:,} وارد کردید. دلیل اختلاف را در توضیح بنویسید."
            )
        try:
            sid = conn.execute("INSERT INTO cash_shifts(staff_id,branch_id,status,opened_at,opening_cash,opening_expected,note,needs_review) VALUES(?,?,'open',?,?,?,?,?)",
                               (staff["id"], staff["branch_id"], util.iso(), opening, exp, note or None,
                                1 if mismatch else 0)).lastrowid
        except sqlite3.IntegrityError:
            raise ShiftError("همین الان شیفت دیگری باز شد.")
        audit.log(conn, "shift.opened", "shift", sid, {"opening_cash": opening, "previous_count": exp})
    return get_shift(conn, sid)

def cash_move(conn, staff, kind, amount, reason):
    """Cash put into / taken out of the drawer outside a sale (change, a supplier, tips, a bank deposit). A reason is required."""
    if kind not in ("in", "out"):
        raise ShiftError("نوع حرکت نامعتبر است.")
    amount = _int(amount, "مبلغ")
    reason = (reason or "").strip()[:200]
    if amount <= 0:
        raise ShiftError("مبلغ باید بیشتر از صفر باشد.")
    if len(reason) < 3:
        raise ShiftError("دلیل را بنویسید.")
    with tx(conn):
        sh = get_open(conn, drawer_of(staff))
        if not sh:
            raise ShiftError("شیفت باز نیست.")
        mid = conn.execute(
            "INSERT INTO cash_movements(shift_id,kind,amount,reason,staff_id,created_at) VALUES(?,?,?,?,?,?)",
            (sh["id"], kind, amount, reason, staff["id"], util.iso())
        ).lastrowid
        audit.log(conn, "shift.cash_" + kind, "shift", sh["id"], {"amount": amount, "reason": reason})
    return mid

def _stamp(conn, shift):
    """Stamp the rows of a shift with its id when it closes so they stay with it."""
    for table in SOURCES:
        sc = _scope(conn, shift, table)
        if sc:
            conn.execute(f"UPDATE {table} SET shift_id=? WHERE {sc[0]}", [shift["id"], *sc[1]])

def close(
    conn,
    cfg,
    staff,
    counted_cash,
    note="",
    counted_pos=None,
    counted_transfer=None,
    forced=False,
    shift_id=None
):
    """Blind close. forced=True is a manager closing a shift somebody forgot (the count may be unknown). Returns the closed shift row."""
    note = (note or "").strip()[:300]
    with tx(conn):
        sh = conn.execute(
            "SELECT * FROM cash_shifts WHERE id=? AND status='open'", (shift_id,)
        ).fetchone() if shift_id else get_open(conn, drawer_of(staff))
        if not sh:
            raise ShiftError("شیفتی باز نیست.")
        if staff and staff["branch_id"] is not None and sh["branch_id"] != staff["branch_id"]:
            raise ShiftError("شیفت پیدا نشد.")
        sm = summary(conn, sh)
        unknown = counted_cash is None or str(counted_cash).strip() == ""
        if unknown and not forced:
            raise ShiftError("نقدی را که در کشو شمارش کرده‌اید وارد کنید.")
        counted = None if unknown else _int(counted_cash, "مبلغ شمارش‌شده")
        if forced and not note:
            raise ShiftError("برای بستن اجباری، دلیل را بنویسید.")
        diff = None if counted is None else counted - sm["expected_cash"]
        if diff not in (None, 0) and not note:
            raise ShiftError("بین نقد شمارش‌شده و نقد مورد انتظار اختلاف هست. دلیل را در توضیح بنویسید.")
        cp = None if counted_pos in (None, "") else _int(counted_pos, "مجموع کارتخوان")
        ct = None if counted_transfer in (None, "") else _int(counted_transfer, "مجموع کارت‌به‌کارت")
        review = 1 if (
            forced or sh["needs_review"] or (diff is not None and abs(diff) > cfg.SHIFT_DIFF_TOLERANCE)
        ) else 0
        _stamp(conn, sh)
        full_note = " | ".join(x for x in (sh["note"], note) if x)[:600] or None
        conn.execute("""UPDATE cash_shifts SET status='closed', closed_at=?, closed_by=?, expected_cash=?, expected_pos=?, expected_transfer=?, refunds_total=?, cash_in=?, cash_out=?, orders_count=?,
                        counted_cash=?, counted_pos=?, counted_transfer=?, difference=?, note=?, forced=?, needs_review=? WHERE id=?""",
                     (util.iso(), staff["id"], sm["expected_cash"], sm["expected_pos"],
                      sm["expected_transfer"], sm["refunds_total"], sm["cash_in"], sm["cash_out"],
                      sm["orders"],
                      counted, cp, ct, diff, full_note, 1 if forced else 0, review, sh["id"]))
        audit.log(
            conn,
            "shift.closed" if not forced else "shift.force_closed",
            "shift",
            sh["id"],
            {
                "expected_cash": sm["expected_cash"],
                "counted_cash": counted,
                "difference": diff,
                "by": staff["username"]
            }
        )
    return get_shift(conn, sh["id"])

def review(conn, staff, shift_id, comment):
    """The manager looked at a flagged shift (a difference, a forced close or an opening count that did not match)."""
    comment = (comment or "").strip()[:300]
    if len(comment) < 3:
        raise ShiftError("نظر مدیر را بنویسید.")
    with tx(conn):
        sh = get_shift(conn, shift_id)
        if (
            not sh or sh["status"] != "closed"
            or (staff["branch_id"] is not None and sh["branch_id"] != staff["branch_id"])
        ):
            raise ShiftError("شیفت پیدا نشد یا هنوز بسته نشده است.")
        conn.execute(
            "UPDATE cash_shifts SET needs_review=0, review_note=?, reviewed_by=?, reviewed_at=? WHERE id=?",
            (comment, staff["id"], util.iso(), shift_id)
        )
        audit.log(conn, "shift.reviewed", "shift", shift_id, {"comment": comment})

def overdue(conn, cfg, drawer=None):
    """Open shifts that have been open longer than SHIFT_WARN_HOURS: [(shift row, hours)]."""
    out = []
    for sh in conn.execute("SELECT * FROM cash_shifts WHERE status='open'").fetchall():
        if drawer is not None and (sh["branch_id"] or 0) != drawer:
            continue
        hours = (util.now() - util.parse(sh["opened_at"])).total_seconds() / 3600
        if hours >= cfg.SHIFT_WARN_HOURS:
            out.append((sh, hours))
    return out

def list_shifts(conn, staff_id=None, branch_id=None, limit=50, review_only=False):
    """Shifts filtered by staff member, branch or need for review, at most `limit`."""
    q = (
        "SELECT c.*, o.username username, o.name sname, k.username closer FROM cash_shifts c JOIN staff o ON o.id=c.staff_id LEFT JOIN staff k ON k.id=c.closed_by WHERE 1=1"
    )
    p = []
    if staff_id:
        q += " AND (c.staff_id=? OR c.closed_by=?)"
        p += [staff_id, staff_id]
    if branch_id is not None:
        q += " AND c.branch_id=?"
        p.append(branch_id)
    if review_only:
        q += " AND c.needs_review=1"
    return conn.execute(q + " ORDER BY c.id DESC LIMIT ?", (*p, limit)).fetchall()
