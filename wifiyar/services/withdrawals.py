"""Cash-out of customer credit: the money is held when asked for, staff approve, transfer it by hand and mark it
done. Gift credit (positive manual adjustments) is spent first and can never be withdrawn."""
from .. import util, audit, telegram
from ..db import tx, atomic
from . import ledger, shifts, wallet


class WithdrawalError(ValueError):
    pass


def _origin(conn, ref_type, ref_id):
    """The purchase a refund-to-credit entry belongs to, as (ref_type, ref_id) of its spend entry."""
    q = {"refund": ("order", "SELECT order_id FROM refunds WHERE id=?"),
         "food_refund": ("food_order", "SELECT food_order_id FROM food_refunds WHERE id=?"),
         "reservation_refund": ("reservation",
                                "SELECT reservation_id FROM reservation_refunds WHERE id=?")}.get(ref_type)
    row = conn.execute(q[1], (ref_id,)).fetchone() if q else None
    return (q[0], row[0]) if row else None


def _gift_left(conn, account_id):
    """How much of the balance is still gift. A purchase paid with gift credit that is refunded is gift again."""
    gift, used = 0, {}
    for e in conn.execute("SELECT * FROM wallet_entries WHERE account_id=? ORDER BY id", (account_id,)):
        amount, ref = e["amount"], (e["ref_type"], e["ref_id"])
        if e["kind"] == "adjust" and amount > 0:
            gift += amount
        elif e["kind"] == "adjust" or e["kind"].startswith("spend_"):
            take = min(gift, -amount)
            gift -= take
            used[ref] = used.get(ref, 0) + take
        elif e["kind"] == "refund_credit":
            origin = _origin(conn, *ref)
            back = min(used.get(origin, 0), amount)
            gift += back
            if back:
                used[origin] -= back
    return gift


def withdrawable(conn, account_id):
    """The part of the balance that may be paid out as money."""
    balance = wallet.balance(conn, account_id)
    return max(0, balance - _gift_left(conn, account_id))


def get(conn, withdrawal_id):
    """One withdrawal request by id, or None."""
    return conn.execute("SELECT * FROM wallet_withdrawals WHERE id=?", (withdrawal_id,)).fetchone()


def open_request(conn, account_id):
    """The customer's request that is not finished yet, or None."""
    return conn.execute(
        "SELECT * FROM wallet_withdrawals WHERE account_id=? AND status IN ('requested','approved')",
        (account_id,)).fetchone()


def open_requests(conn, branch_id=None):
    """Unfinished requests, optionally restricted to customer accounts owned by a branch."""
    sql = (
        "SELECT w.*,a.name,a.phone FROM wallet_withdrawals w "
        "JOIN accounts a ON a.id=w.account_id WHERE w.status IN ('requested','approved')"
    )
    params = []
    if branch_id is not None:
        sql += " AND a.branch_id=?"
        params.append(branch_id)
    return conn.execute(sql + " ORDER BY w.id", params).fetchall()


STATUS_FA = {
    "requested": "در انتظار بررسی",
    "approved": "دیده شد؛ منتظر واریز",
    "done": "واریز شد",
    "rejected": "رد شد"
}


def recent(conn, account_id, limit=3):
    """The customer's latest requests, newest first (a rejected one carries its reason)."""
    return conn.execute("SELECT * FROM wallet_withdrawals WHERE account_id=? ORDER BY id DESC LIMIT ?",
                        (account_id, limit)).fetchall()


def history(conn, limit=30, branch_id=None):
    """Latest finished requests, optionally restricted to customer accounts owned by a branch."""
    sql = (
        "SELECT w.*,a.name,a.phone FROM wallet_withdrawals w "
        "JOIN accounts a ON a.id=w.account_id WHERE w.status IN ('done','rejected')"
    )
    params = []
    if branch_id is not None:
        sql += " AND a.branch_id=?"
        params.append(branch_id)
    sql += " ORDER BY COALESCE(w.done_at,w.rejected_at) DESC, w.id DESC LIMIT ?"
    params.append(limit)
    return conn.execute(sql, params).fetchall()


def request(conn, cfg, account, amount):
    """Hold `amount` of the customer's credit and alert the staff; returns the request."""
    with tx(conn):
        a = conn.execute("SELECT * FROM accounts WHERE id=?", (account["id"],)).fetchone()
        if not a or a["kind"] != "registered" or a["status"] != "active":
            raise WithdrawalError("برداشت فقط برای حساب ثبت‌نام‌شده و فعال است.")
        if a["pw_reset_pending"]:
            raise WithdrawalError("ابتدا رمز عبور خودتان را تغییر دهید.")
        if open_request(conn, a["id"]):
            raise WithdrawalError("یک درخواست برداشت در حال رسیدگی دارید.")
        if amount <= 0 or amount > withdrawable(conn, a["id"]):
            raise WithdrawalError("مبلغ بیشتر از اعتبار قابل برداشت است یا درست نیست.")
        wid = conn.execute("INSERT INTO wallet_withdrawals(account_id,amount,created_at) VALUES(?,?,?)",
                           (a["id"], amount, util.iso())).lastrowid
        entry = wallet._entry(
            conn, a["id"], -amount, "withdraw", ref=("withdrawal", wid),
            branch_id=a["branch_id"]
        )
        ledger.post_wallet_hold(conn, entry)
        telegram.enqueue(conn, cfg, f"💸 درخواست برداشت از اعتبار: {amount:,} {cfg.CURRENCY_LABEL} - "
                                    f"{a['name']} {a['phone'] or ''}")
    return get(conn, wid)


def _assert_staff_branch(conn, withdrawal, staff):
    """A branch-scoped staff member may act only on requests for accounts owned by that branch."""
    if staff and staff["branch_id"] is not None:
        account = conn.execute(
            "SELECT branch_id FROM accounts WHERE id=?", (withdrawal["account_id"],)
        ).fetchone()
        if not account or account["branch_id"] != staff["branch_id"]:
            raise WithdrawalError("این درخواست متعلق به شعبهٔ دیگری است.")


def _hold_branch(conn, withdrawal_id):
    """Return the branch recorded on the original wallet hold for this withdrawal."""
    row = conn.execute(
        "SELECT branch_id FROM wallet_entries "
        "WHERE ref_type='withdrawal' AND ref_id=? AND kind='withdraw' ORDER BY id LIMIT 1",
        (withdrawal_id,)
    ).fetchone()
    return row["branch_id"] if row else None


def _move(conn, withdrawal_id, allowed, status, columns, values):
    """Change the status only from one of `allowed`; returns the request as it was before."""
    w = get(conn, withdrawal_id)
    if not w or w["status"] not in allowed:
        raise WithdrawalError("این درخواست در وضعیتی نیست که بتوان این کار را انجام داد.")
    sets = ",".join(f"{c}=?" for c in columns)
    conn.execute(f"UPDATE wallet_withdrawals SET status=?,{sets} WHERE id=?",
                 (status, *values, withdrawal_id))
    audit.log(conn, f"wallet.withdrawal_{status}", "withdrawal", withdrawal_id, {"amount": w["amount"]})
    return w


def approve(conn, withdrawal_id, staff):
    """A clerk has seen the request and will transfer the money."""
    with tx(conn):
        withdrawal = get(conn, withdrawal_id)
        if not withdrawal:
            raise WithdrawalError("این درخواست در وضعیتی نیست که بتوان این کار را انجام داد.")
        _assert_staff_branch(conn, withdrawal, staff)
        _move(conn, withdrawal_id, ("requested",), "approved", ("approved_at", "approved_by"),
              (util.iso(), staff["id"]))


@atomic
def done(conn, cfg, withdrawal_id, staff):
    """The clerk has transferred the money: post it out of the bank account and count it in the shift."""
    shifts.require_open(conn, cfg, staff, "transfer", WithdrawalError)
    with tx(conn):
        withdrawal = get(conn, withdrawal_id)
        if not withdrawal:
            raise WithdrawalError("این درخواست در وضعیتی نیست که بتوان این کار را انجام داد.")
        _assert_staff_branch(conn, withdrawal, staff)
        w = _move(conn, withdrawal_id, ("approved",), "done", ("done_at", "done_by"),
                  (util.iso(), staff["id"]))
        ledger.post_wallet_payout(conn, w, _hold_branch(conn, w["id"]))


def reject(conn, withdrawal_id, staff, reason):
    """Refuse a request with a reason; the held money goes back to the credit."""
    if not (reason or "").strip():
        raise WithdrawalError("علت رد را بنویسید.")
    with tx(conn):
        withdrawal = get(conn, withdrawal_id)
        if not withdrawal:
            raise WithdrawalError("این درخواست در وضعیتی نیست که بتوان این کار را انجام داد.")
        _assert_staff_branch(conn, withdrawal, staff)
        w = _move(conn, withdrawal_id, ("requested", "approved"), "rejected",
                  ("rejected_at", "rejected_by", "reason"), (util.iso(), staff["id"], reason.strip()[:200]))
        entry = wallet._entry(
            conn, w["account_id"], w["amount"], "withdraw_return",
            ref=("withdrawal", w["id"]), branch_id=_hold_branch(conn, w["id"])
        )
        ledger.post_wallet_hold(conn, entry)
