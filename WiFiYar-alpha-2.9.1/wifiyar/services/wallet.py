"""Customer credit (wallet): money the café holds for a customer. It goes UP by counter top-ups, online top-ups and refunds-given-as-credit, and DOWN when the
customer pays a tab or a café order with it. The balance is the SUM of append-only entries; it can never go below zero. Ledger: liability account 2120."""
from .. import util, audit, settings
from ..db import tx, atomic
from . import ledger, events, shifts

class WalletError(ValueError):
    pass
KIND_FA = {"topup_cash": "شارژ نقدی", "topup_pos": "شارژ با کارتخوان",
    "topup_transfer": "شارژ کارت‌به‌کارت", "topup_online": "شارژ آنلاین",
    "refund_credit": "برگشت وجه به اعتبار",
           "spend_tab": "پرداخت بدهی", "spend_food": "سفارش کافه", "spend_plan": "خرید بستهٔ اینترنت",
           "spend_reservation": "پرداخت رزرو", "adjust": "اصلاح توسط مدیر",
           "withdraw": "درخواست برداشت", "withdraw_return": "برگشت برداشت ردشده"}
COUNTER = {"cash": "topup_cash", "pos": "topup_pos", "transfer": "topup_transfer"}

def balance(conn, account_id, branch_id=None):
    """The customer's credit balance, optionally limited to one accounting branch."""
    sql = "SELECT COALESCE(SUM(amount),0) b FROM wallet_entries WHERE account_id=?"
    params = [account_id]
    if branch_id is not None:
        sql += " AND branch_id=?"
        params.append(branch_id)
    return conn.execute(sql, params).fetchone()["b"]
def pending_topups(conn, account_id):
    """Online top-ups the customer has started but not yet paid. They may still be paid, so they count against the balance cap - except those whose payment is waiting for a human (the cap must not be held hostage by a stuck payment; if it proves paid it is credited anyway)."""
    return conn.execute(
        "SELECT COALESCE(SUM(amount),0) p FROM wallet_topups WHERE account_id=? AND status='awaiting_payment' AND NOT EXISTS (SELECT 1 FROM payments p WHERE p.wallet_topup_id=wallet_topups.id AND p.needs_review=1)",
        (account_id,)
    ).fetchone()["p"]
def enabled(conn):
    """True when paid credit is switched on in the settings."""
    return bool(settings.get(conn, "wallet_enabled"))

def _entry(conn, account_id, amount, kind, *, ref=None, note="", staff=None, branch_id=None):
    """The only writer. Runs inside the caller's transaction (savepoint when nested) and refuses to overdraw."""
    with tx(conn):
        entry_branch = branch_id if branch_id is not None else (
            staff["branch_id"] if staff else None
        )
        # Wallet balance belongs to the single customer account, not to an individual branch.
        # The entry is still attributed to entry_branch for branch-level accounting.
        if balance(conn, account_id) + amount < 0:
            raise WalletError("اعتبار کافی نیست.")
        cur = conn.execute(
            "INSERT INTO wallet_entries(account_id,amount,kind,ref_type,ref_id,note,staff_id,branch_id,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (
                account_id, amount, kind, ref[0] if ref else None, ref[1] if ref else None,
                (note or "")[:200], staff["id"] if staff else None,
                entry_branch, util.iso()
            )
        )
        audit.log(
            conn, f"wallet.{kind}", "account", account_id, {"amount": amount, "entry_id": cur.lastrowid}
        )
        events.emit(
            conn,
            "wallet.changed",
            {
                "account_id": account_id, "amount": amount, "kind": kind,
                "balance": balance(conn, account_id)
            }
        )
    return conn.execute("SELECT * FROM wallet_entries WHERE id=?", (cur.lastrowid,)).fetchone()

def _check_topup(conn, cfg, account_id, amount):
    """Validate a top-up (credit enabled, active account, minimum amount and the other limits) and return
    the clean amount; WalletError otherwise."""
    pol = settings.get_all(conn)
    amount = int(amount or 0)
    if not pol["wallet_enabled"]:
        raise WalletError("اعتبار پولی فعلاً فعال نیست.")
    account = conn.execute(
        "SELECT id FROM accounts WHERE id=? AND status='active'", (account_id,)
    ).fetchone()
    if not account:
        raise WalletError("حساب پیدا نشد یا غیرفعال است.")
    if amount < pol["wallet_min_topup"]:
        raise WalletError(f"حداقل مبلغ شارژ {pol['wallet_min_topup']:,} {cfg.CURRENCY_LABEL} است.")
    if amount > pol["wallet_max_topup"]:
        raise WalletError(f"حداکثر مبلغ هر بار شارژ {pol['wallet_max_topup']:,} {cfg.CURRENCY_LABEL} است.")
    if balance(conn, account_id) + pending_topups(conn, account_id) + amount > pol["wallet_max_balance"]:
        raise WalletError(
            f"موجودی اعتبار (به‌همراه شارژهای در انتظار پرداخت) نمی‌تواند از {pol['wallet_max_balance']:,} {cfg.CURRENCY_LABEL} بیشتر شود."
        )
    return amount

@atomic
def topup_counter(conn, cfg, *, account_id, amount, method, staff):
    """The customer hands money to the cashier. It enters the drawer / card reader / bank account and becomes the customer's credit."""
    if method not in COUNTER:
        raise WalletError("روش دریافت نامعتبر است.")
    shifts.require_open(conn, cfg, staff, method, WalletError)
    with tx(conn):
        account = conn.execute(
            "SELECT branch_id FROM accounts WHERE id=? AND status='active'", (account_id,)
        ).fetchone()
        if (
            not account
            or (
                staff and staff["branch_id"] is not None
                and account["branch_id"] not in (None, staff["branch_id"])
            )
        ):
            raise WalletError("حساب پیدا نشد یا در شعبهٔ دیگری است.")
        amount = _check_topup(conn, cfg, account_id, amount)
        e = _entry(
            conn, account_id, amount, COUNTER[method],
            note=f"counter {method}", staff=staff,
            branch_id=staff["branch_id"] if staff else account["branch_id"]
        )
        ledger.post_wallet_topup(conn, e, ledger.METHOD_ACCOUNT[method])
    return e

def create_online_topup(conn, cfg, account_id, amount):
    """Create a top-up that awaits online payment; the check and the insert share one write lock so
    concurrent requests cannot both pass the cap (audited)."""
    with tx(conn):          # check and insert under one write lock: concurrent requests cannot both pass the cap
        amount = _check_topup(conn, cfg, account_id, amount)
        cur = conn.execute(
            "INSERT INTO wallet_topups(public_id,account_id,amount,status,created_at) VALUES(?,?,?,'awaiting_payment',?)",
            (util.public_id("wt_"), account_id, amount, util.iso())
        )
        audit.log(
            conn, "wallet.topup_created", "account", account_id, {"amount": amount, "topup_id": cur.lastrowid}
        )
    return conn.execute("SELECT * FROM wallet_topups WHERE id=?", (cur.lastrowid,)).fetchone()

def cancel_unstarted_topup(conn, topup_id):
    """The gateway transaction could not be created: the top-up never reached the bank, so it must not keep holding the balance cap."""
    with tx(conn):
        return conn.execute("""UPDATE wallet_topups SET status='failed' WHERE id=? AND status='awaiting_payment'
                               AND NOT EXISTS (SELECT 1 FROM payments WHERE wallet_topup_id=? AND authority NOT LIKE 'pending:%')""", (topup_id, topup_id)).rowcount

def fulfil_topup(conn, cfg, pay):
    """Runs INSIDE the transaction that marks the gateway payment verified, so exactly once. Late payments (after the page expired) still count: the money arrived."""
    t = conn.execute("SELECT * FROM wallet_topups WHERE id=?", (pay["wallet_topup_id"],)).fetchone()
    if t["status"] == "paid":
        return t, False
    conn.execute("UPDATE wallet_topups SET status='paid',paid_at=? WHERE id=?", (util.iso(), t["id"]))
    account = conn.execute(
        "SELECT branch_id FROM accounts WHERE id=?", (t["account_id"],)
    ).fetchone()
    e = _entry(
        conn,
        t["account_id"],
        t["amount"],
        "topup_online",
        ref=("wallet_topup", t["id"]),
        note=f"payment {pay['id']}",
        branch_id=account["branch_id"] if account else None
    )
    ledger.post_wallet_topup(conn, e, ledger.METHOD_ACCOUNT["gateway"])
    return conn.execute("SELECT * FROM wallet_topups WHERE id=?", (t["id"],)).fetchone(), True

def credit_refund(conn, account_id, amount, ref_type, ref_id, note="", branch_id=None):
    """A refund given back as credit, attributed to the same branch as the refunded transaction."""
    if int(amount) < 0:      # a negative "refund" would TAKE credit away
        raise WalletError("مبلغ نمی‌تواند منفی باشد.")
    return _entry(
        conn, account_id, int(amount), "refund_credit",
        ref=(ref_type, ref_id), note=note, branch_id=branch_id
    )

def spend(conn, account_id, amount, kind, ref_type, ref_id, note="", staff=None, branch_id=None):
    """Debit for a tab settlement or a café order. The caller posts the ledger lines (2120 -> 1300 / 4010)."""
    if kind not in ("spend_tab", "spend_food", "spend_plan", "spend_reservation"):
        raise WalletError("نوع خرج نامعتبر است.")
    if int(amount) < 0:      # a negative "spend" would ADD credit
        raise WalletError("مبلغ نمی‌تواند منفی باشد.")
    if staff is None and conn.execute(
        "SELECT 1 FROM accounts WHERE id=? AND pw_reset_pending=1", (account_id,)
    ).fetchone():
        # staff chose the current password (forgotten-password help): the customer sets their own before
        # spending credit
        raise WalletError(
            "رمز عبور شما را کارمند تنظیم کرده است؛ برای خرج کردن اعتبار، ابتدا رمز عبور خودتان را تغییر دهید."
        )
    return _entry(
        conn, account_id, -int(amount), kind, ref=(ref_type, ref_id),
        note=note, staff=staff, branch_id=branch_id
    )

def adjust(conn, cfg, *, account_id, amount, reason, staff):
    """A manager adds or removes credit by hand (compensation, a mistake). A reason is mandatory; it is kept on the entry and in the audit log."""
    amount = int(amount or 0)
    reason = (reason or "").strip()
    if not amount:
        raise WalletError("مبلغ اصلاح را وارد کنید.")
    if len(reason) < 3:
        raise WalletError("علت اصلاح را بنویسید.")
    pol = settings.get_all(conn)
    account = conn.execute(
        "SELECT branch_id FROM accounts WHERE id=? AND status='active'", (account_id,)
    ).fetchone()
    if (
        not account
        or (
            staff and staff["branch_id"] is not None
            and account["branch_id"] not in (None, staff["branch_id"])
        )
    ):
        raise WalletError("حساب پیدا نشد یا در شعبهٔ دیگری است.")
    if abs(amount) > pol["wallet_max_topup"]:
        raise WalletError(f"حداکثر مبلغ هر اصلاح {pol['wallet_max_topup']:,} {cfg.CURRENCY_LABEL} است.")
    with tx(conn):
        if (
            amount > 0
            and balance(conn, account_id) + pending_topups(conn, account_id) + amount > pol[
                "wallet_max_balance"
            ]
        ):
            raise WalletError("موجودی اعتبار از سقف مجاز بیشتر می‌شود.")
        e = _entry(
            conn, account_id, amount, "adjust", note=reason[:150], staff=staff,
            branch_id=staff["branch_id"] if staff else account["branch_id"]
        )              # refuses to go below zero
        ledger.post_wallet_adjust(conn, e)
    return e

def history(conn, account_id, limit=15):
    """The customer's latest credit entries, newest first."""
    return conn.execute(
        "SELECT * FROM wallet_entries WHERE account_id=? ORDER BY id DESC LIMIT ?", (account_id, limit)
    ).fetchall()

def ledger_matches(conn, branch_id=None):
    """Integrity check for all branches or one branch plus shared wallet entries."""
    ledger_sql = (
        "SELECT COALESCE(SUM(l.credit-l.debit),0) v FROM ledger_lines l "
        "JOIN ledger_transactions t ON t.id=l.txn_id WHERE l.account_code='2120'"
    )
    wallet_sql = "SELECT COALESCE(SUM(amount),0) s FROM wallet_entries"
    params = []
    if branch_id is not None:
        ledger_sql += " AND t.branch_id=?"
        wallet_sql += " WHERE branch_id=?"
        params.append(branch_id)
    ledger_value = conn.execute(ledger_sql, params).fetchone()["v"]
    wallet_value = conn.execute(wallet_sql, params).fetchone()["s"]
    return wallet_value == ledger_value
