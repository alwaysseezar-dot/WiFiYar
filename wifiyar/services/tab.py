"""Customer tab ("حساب دفتری"): café purchases and reservation fees are recorded on the customer's account and collected later.
Every movement is posted to the ledger (DR receivables / CR café revenue; collection DR cash|pos|bank / CR receivables)."""
import json
from .. import util, audit, settings
from ..db import tx, atomic
from . import ledger, events, shifts

class TabError(ValueError):
    pass

def balance(conn, account_id, branch_id=None, include_shared=True):
    """What a customer still owes, optionally limited to a branch and shared charges."""
    sql = "SELECT COALESCE(SUM(amount-paid_amount),0) b FROM charges WHERE account_id=? AND status='open'"
    params = [account_id]
    if branch_id is not None:
        sql += " AND (branch_id IS NULL OR branch_id=?)" if include_shared else " AND branch_id=?"
        params.append(branch_id)
    return conn.execute(sql, params).fetchone()["b"]

def create_charge(
    conn,
    cfg,
    *,
    account_id,
    items=None,
    amount=None,
    description="",
    kind="cafe",
    staff=None,
    branch_id=None,
    ref=None,
    idem_key=None,
    idem_scope=None,
    allow_over_limit=False
):
    """items: [{'menu_id': n, 'qty': k}] priced from the CURRENT menu and snapshotted, or a custom amount + description. Returns (charge_row, created)."""
    acc = conn.execute("SELECT id,status,branch_id FROM accounts WHERE id=?", (account_id,)).fetchone()
    if not acc:
        raise TabError("مشتری پیدا نشد.")
    if staff and staff["branch_id"] is not None and acc["branch_id"] not in (None, staff["branch_id"]):
        raise TabError("مشتری در شعبهٔ دیگری است.")
    lines = []
    total = 0
    for it in items or []:
        q = int(it.get("qty", 0))
        if q <= 0:
            continue
        m = conn.execute("SELECT * FROM menu_items WHERE id=? AND active=1", (it.get("menu_id"),)).fetchone()
        if not m:
            raise TabError("یکی از اقلام منو پیدا نشد یا غیرفعال است.")
        if staff and staff["branch_id"] is not None and m["branch_id"] not in (None, staff["branch_id"]):
            raise TabError("یکی از اقلام منو متعلق به شعبهٔ دیگری است.")
        lines.append({"menu_id": m["id"], "name": m["name"], "price": m["price"], "qty": q})
        total += m["price"] * q
    if amount:
        total += int(amount)
        lines.append(
            {"name": (description or "سایر").strip()[:80], "price": int(amount), "qty": 1}
        ) if not items else None
    if total <= 0:
        raise TabError("مبلغ یا اقلام را وارد کنید.")
    desc = (description or "، ".join(f"{l['name']}×{l['qty']}" for l in lines))[:200]
    h = json.dumps([kind, account_id, lines, total], sort_keys=True)
    if idem_key:
        old = conn.execute(
            "SELECT * FROM charges WHERE idem_scope=? AND idem_key=?", (idem_scope, idem_key)
        ).fetchone()
        if old:
            if old["idem_hash"] != h:
                raise TabError("Idempotency-Key با درخواست دیگری استفاده شده است.")
            return old, False
    limit = settings.get(conn, "tab_limit")
    if (
        limit
        and not allow_over_limit
        and balance(conn, account_id, staff["branch_id"] if staff else None) + total > limit
    ):
        raise TabError(
            f"سقف بدهی این مشتری ({limit:,} {cfg.CURRENCY_LABEL}) پر می‌شود؛ ابتدا تسویه کنید یا مدیر اجازه دهد."
        )
    with tx(conn):
        cur = conn.execute("""INSERT INTO charges(public_id,account_id,staff_id,branch_id,kind,ref_type,ref_id,description,items,amount,idem_scope,idem_key,idem_hash,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                           (util.public_id("chg_"), account_id, staff["id"] if staff else None,
                            branch_id if branch_id is not None else (staff["branch_id"] if staff else None), kind,
                            ref[0] if ref else None, ref[1] if ref else None,
                            desc, json.dumps(lines, ensure_ascii=False), total, idem_scope, idem_key,
                            h if idem_key else None, util.iso()))
        ch = conn.execute("SELECT * FROM charges WHERE id=?", (cur.lastrowid,)).fetchone()
        ledger.post_charge(conn, ch)
        audit.log(
            conn,
            "charge.created",
            "charge",
            ch["id"],
            {
                "account_id": account_id,
                "amount": total,
                "kind": kind,
                "over_limit_allowed": bool(limit and allow_over_limit)
            }
        )
        events.emit(
            conn,
            "charge.created",
            {
                "charge_id": ch["id"],
                "public_id": ch["public_id"],
                "account_id": account_id,
                "amount": total,
                "kind": kind,
                "description": desc
            }
        )
    return ch, True

@atomic
def collect(conn, cfg, *, account_id, amount, method, staff):
    """Take money against the customer's open charges, oldest first. Partial payments allowed; paying more than owed is refused."""
    if method not in ("cash", "pos", "transfer", "wallet"):
        raise TabError("روش دریافت نامعتبر است.")
    shifts.require_open(conn, cfg, staff, method, TabError)
    acc = conn.execute("SELECT branch_id FROM accounts WHERE id=?", (account_id,)).fetchone()
    if not acc:
        raise TabError("مشتری پیدا نشد.")
    if staff and staff["branch_id"] is not None and acc["branch_id"] not in (None, staff["branch_id"]):
        raise TabError("مشتری در شعبهٔ دیگری است.")
    amount = int(amount)
    if amount <= 0:
        raise TabError("مبلغ باید بیشتر از صفر باشد.")
    with tx(conn):
        branch_id = staff["branch_id"] if staff else None
        owed = balance(conn, account_id, branch_id, include_shared=branch_id is None)
        if amount > owed:
            raise TabError(f"این مشتری فقط {owed:,} {cfg.CURRENCY_LABEL} بدهی دارد.")
        left = amount
        rid = util.public_id("rcp_")
        applied = []
        charge_sql = "SELECT * FROM charges WHERE account_id=? AND status='open'"
        charge_params = [account_id]
        if branch_id is not None:
            charge_sql += " AND branch_id=?"
            charge_params.append(branch_id)
        for ch in conn.execute(charge_sql + " ORDER BY id", charge_params).fetchall():
            if left <= 0:
                break
            take = min(left, ch["amount"] - ch["paid_amount"])
            pid = conn.execute(
                "INSERT INTO charge_payments(charge_id,amount,method,staff_id,receipt_id,created_at) VALUES(?,?,?,?,?,?)",
                (ch["id"], take, method, staff["id"] if staff else None, rid, util.iso())
            ).lastrowid
            conn.execute(
                "UPDATE charges SET paid_amount=paid_amount+?, status=CASE WHEN paid_amount+?>=amount THEN 'paid' ELSE 'open' END WHERE id=?",
                (take, take, ch["id"])
            )
            ledger.post_collection(conn, ch, pid, method, take)
            if method == "wallet":
                from . import wallet
                try:
                    wallet.spend(
                        conn, account_id, take, "spend_tab", "charge_payment", pid,
                        note=rid, staff=staff, branch_id=ch["branch_id"]
                    )
                except wallet.WalletError as e:
                    raise TabError(str(e))
            applied.append({"charge_id": ch["id"], "amount": take})
            left -= take
        audit.log(
            conn,
            "charge.collected",
            "account",
            account_id,
            {"amount": amount, "method": method, "receipt": rid, "applied": applied}
        )
        events.emit(
            conn,
            "charge.collected",
            {
                "account_id": account_id,
                "amount": amount,
                "method": method,
                "receipt_id": rid,
                "remaining_balance": owed - amount
            }
        )
    return {"receipt_id": rid, "collected": amount, "remaining": owed - amount, "applied": applied}

def void(conn, charge_id, reason, staff):
    """Void an open charge that has no payment on it yet; a reason is required (audited)."""
    if not (reason or "").strip():
        raise TabError("علت ابطال الزامی است.")
    with tx(conn):
        ch = conn.execute("SELECT * FROM charges WHERE id=?", (charge_id,)).fetchone()
        if not ch or ch["status"] != "open" or ch["paid_amount"] > 0:
            raise TabError("فقط بدهی‌ای که هیچ پرداختی روی آن نشده قابل ابطال است.")
        if staff and staff["branch_id"] is not None and ch["branch_id"] != staff["branch_id"]:
            raise TabError("این بدهی متعلق به شعبهٔ دیگری است.")
        conn.execute(
            "UPDATE charges SET status='void',voided_at=?,void_reason=? WHERE id=?",
            (util.iso(), reason.strip(), charge_id)
        )
        ledger.post_charge_void(conn, ch)
        audit.log(conn, "charge.voided", "charge", charge_id, {"reason": reason, "amount": ch["amount"]})
        events.emit(
            conn,
            "charge.voided",
            {"charge_id": charge_id, "public_id": ch["public_id"], "amount": ch["amount"]}
        )

def list_charges(conn, account_id, limit=50, branch_id=None):
    """The customer's latest charges, optionally limited to a branch plus shared charges."""
    sql = "SELECT * FROM charges WHERE account_id=?"
    params = [account_id]
    if branch_id is not None:
        sql += " AND (branch_id IS NULL OR branch_id=?)"
        params.append(branch_id)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    return conn.execute(sql, params).fetchall()

def receivables_summary(conn, limit=200, branch_id=None):
    """Return a bounded debtor list and an exact all-debtor total from one aggregate query."""
    sql = (
        "WITH per_account AS ("
        "SELECT a.id,a.name,a.phone,SUM(c.amount-c.paid_amount) due,MIN(c.created_at) oldest "
        "FROM charges c JOIN accounts a ON a.id=c.account_id WHERE c.status='open'"
    )
    params = []
    if branch_id is not None:
        sql += " AND c.branch_id=?"
        params.append(branch_id)
    sql += (
        " GROUP BY a.id HAVING SUM(c.amount-c.paid_amount)>0"
        "), summary AS (SELECT COALESCE(SUM(due),0) total_due FROM per_account) "
        "SELECT p.id,p.name,p.phone,p.due,p.oldest,summary.total_due "
        "FROM summary LEFT JOIN per_account p ON 1=1 ORDER BY p.due DESC LIMIT ?"
    )
    params.append(max(1, int(limit)))
    result = conn.execute(sql, params).fetchall()
    total_due = result[0]["total_due"] if result else 0
    rows = []
    for row in result:
        if row["id"] is None:
            continue
        item = dict(row)
        item.pop("total_due", None)
        rows.append(item)
    return rows, total_due


def receivables(conn, limit=200, branch_id=None):
    """Return the legacy bounded debtor list; use receivables_summary for the exact aggregate total."""
    return receivables_summary(conn, limit=limit, branch_id=branch_id)[0]
