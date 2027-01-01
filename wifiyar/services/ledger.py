"""Append-only double-entry journal. Every sale/refund posts balanced lines; accounting software pulls it via /api/v1/accounting."""
from .. import util

# Account numbers: 1xxx = where money sits (assets), 2xxx = money we owe customers (liabilities: reservation
# prepayments and wallet credit), 4xxx = income. Money taken in advance is NOT income until it is used, which
# is why a wallet top-up credits 2120 and the later purchase from the wallet debits 2120 again.
CHART = {
    "1100": ("Cash", "asset"), "1110": ("Card POS", "asset"), "1120": ("Bank transfer", "asset"),
    "1200": ("Online gateway clearing", "asset"),
    "1300": ("Customer receivables (tab)", "asset"),
    "2100": ("Customer deposits (reservation prepayments)", "liability"),
    "2110": ("Deposit refunds payable", "liability"), "2120": ("Customer credit (wallet)", "liability"),
    "2130": ("Wallet withdrawals payable", "liability"),
    "4000": ("Internet sales", "revenue"), "4010": ("Café sales", "revenue"),
    "4020": ("Reservation revenue", "revenue"), "4090": ("Sales discounts", "contra_revenue"),
    "4100": ("Sales refunds", "contra_revenue"),
}
METHOD_ACCOUNT = {
    "cash": "1100", "pos": "1110", "transfer": "1120", "gateway": "1200", "deposit": "2100", "wallet": "2120"
}

def _account_name(code):
    """Render an unknown persisted account code safely instead of failing the whole report."""
    entry = CHART.get(str(code))
    return entry[0] if entry else f"Unknown account ({str(code)[:32]})"


def post(conn, kind, ref_type, ref_id, lines, branch_id=None, memo=None, currency="IRT"):
    """lines: [(account_code, debit, credit)]; must balance."""
    # Zero lines carry no information (a sale without a discount, for example): dropping them keeps the
    # journal short. The balance check below is what protects the books; an unbalanced entry is a bug and must
    # stop loudly.
    lines = [l for l in lines if l[1] or l[2]]
    if sum(l[1] for l in lines) != sum(l[2] for l in lines):
        raise ValueError("unbalanced ledger transaction")
    if not lines:
        return None
    cur = conn.execute("INSERT INTO ledger_transactions(kind,ref_type,ref_id,branch_id,memo,occurred_at,currency) VALUES(?,?,?,?,?,?,?)",
                       (kind, ref_type, ref_id, branch_id, memo, util.iso(), currency))
    for code, d, c in lines:
        conn.execute(
            "INSERT INTO ledger_lines(txn_id,account_code,debit,credit) VALUES(?,?,?,?)",
            (cur.lastrowid, code, d, c)
        )
    return cur.lastrowid

def post_sale(conn, order):
    """Journal an internet sale (money or credit in, discount out, internet revenue); free orders post
    nothing."""
    if order["payment_method"] == "complimentary" or order["amount"] == 0 and order["list_amount"] == 0:
        return None
    acct = "2120" if order["paid_from"] == "wallet" else METHOD_ACCOUNT.get(order["payment_method"])      # paid from the customer's credit: the liability is used up
    # Revenue is booked at the LIST price and the discount sits in its own contra account (4090), so reports
    # can show how much was given away. amount + discount = list, which is what makes the entry balance.
    lines = [
        (acct, order["amount"], 0), ("4090", order["discount_amount"], 0), ("4000", 0, order["list_amount"])
    ]
    return post(
        conn,
        "sale",
        "order",
        order["id"],
        lines,
        order["branch_id"],
        f"Order {order['public_id']}",
        order["currency"]
    )

def post_refund(conn, order, refund_id, amount, method):
    """Journal a refund of an internet sale: sales-refunds up, the account that was paid down; returns the
    txn id."""
    acct = METHOD_ACCOUNT.get(method) or METHOD_ACCOUNT.get(order["payment_method"], "1100")
    return post(
        conn,
        "refund",
        "refund",
        refund_id,
        [("4100", amount, 0), (acct, 0, amount)],
        order["branch_id"],
        f"Refund of order {order['public_id']}",
        order["currency"]
    )

def journal(conn, after_id=0, limit=500, branch_id=None):
    """Return up to `limit` transactions after `after_id`, optionally limited to a branch plus shared entries."""
    sql = "SELECT * FROM ledger_transactions WHERE id>?"
    params = [after_id]
    if branch_id is not None:
        # scoped to one branch PLUS the shared (NULL-branch) entries, as documented
        sql += " AND (branch_id IS NULL OR branch_id=?)"
        params.append(branch_id)
    sql += " ORDER BY id LIMIT ?"
    params.append(min(limit, 1000))
    txns = conn.execute(sql, params).fetchall()
    out = []
    for t in txns:
        ls = conn.execute(
            "SELECT account_code,debit,credit FROM ledger_lines WHERE txn_id=? ORDER BY id", (t["id"],)
        ).fetchall()
        out.append({"id": t["id"], "kind": t["kind"], "ref_type": t["ref_type"], "ref_id": t["ref_id"],
                    "branch_id": t["branch_id"], "memo": t["memo"],
                    "occurred_at": t["occurred_at"], "currency": t["currency"],
                    "lines": [{"account": l["account_code"], "account_name": _account_name(l["account_code"]),
                               "debit": l["debit"], "credit": l["credit"]} for l in ls]})
    return out

def trial_balance(conn, start=None, end=None, branch_id=None):
    """Sum debits and credits over a time range, optionally for one branch plus shared entries."""
    q = "SELECT l.account_code a, SUM(l.debit) d, SUM(l.credit) c FROM ledger_lines l JOIN ledger_transactions t ON t.id=l.txn_id WHERE 1=1"
    p = []
    if branch_id is not None:
        # scoped to one branch PLUS the shared (NULL-branch) entries, as documented
        q += " AND (t.branch_id IS NULL OR t.branch_id=?)"
        p.append(branch_id)
    if start:
        q += " AND t.occurred_at>=?"
        p.append(start)
    if end:
        q += " AND t.occurred_at<?"
        p.append(end)
    rows = conn.execute(q + " GROUP BY l.account_code ORDER BY l.account_code", p).fetchall()
    return [
        {"account": r["a"], "name": _account_name(r["a"]), "debit": r["d"], "credit": r["c"]} for r in rows
    ]

CHARGE_REVENUE = {"cafe": "4010", "reservation": "4020", "other": "4010"}
def post_charge(conn, ch):
    """Journal a tab charge: customer receivable up, the revenue account of the charge kind up."""
    return post(
        conn,
        "charge",
        "charge",
        ch["id"],
        [("1300", ch["amount"], 0), (CHARGE_REVENUE[ch["kind"]], 0, ch["amount"])],
        ch["branch_id"],
        f"Charge {ch['public_id']}",
        _cur(conn)
    )
def post_collection(conn, charge, payment_id, method, amount):
    """Journal the payment of a tab charge: the money account goes up, the receivable down."""
    return post(
        conn,
        "collection",
        "charge_payment",
        payment_id,
        [(METHOD_ACCOUNT[method], amount, 0), ("1300", 0, amount)],
        charge["branch_id"],
        f"Collection for charge {charge['public_id']}",
        _cur(conn)
    )
def post_charge_void(conn, ch):
    """Reverse a voided tab charge: revenue and receivable both go down."""
    return post(
        conn,
        "charge_void",
        "charge",
        ch["id"],
        [(CHARGE_REVENUE[ch["kind"]], ch["amount"], 0), ("1300", 0, ch["amount"])],
        ch["branch_id"],
        f"Void of charge {ch['public_id']}",
        _cur(conn)
    )
def _cur(conn):
    """Currency of the latest order, or IRT when there is no order yet."""
    r = conn.execute("SELECT currency FROM orders ORDER BY id DESC LIMIT 1").fetchone()
    return r["currency"] if r else "IRT"


def _reservation_branch(conn, reservation):
    """The accounting branch for a reservation is the branch that owns its resource."""
    row = conn.execute(
        "SELECT COALESCE(r.branch_id,a.branch_id) branch_id "
        "FROM reservations b JOIN resources r ON r.id=b.resource_id "
        "JOIN accounts a ON a.id=b.account_id WHERE b.id=?",
        (reservation["id"],)
    ).fetchone()
    return row["branch_id"] if row else None

# money arrived before the service is delivered: online (gateway clearing) or taken from the customer's credit
# (2120)
def post_deposit(conn, res, payment_id, amount, via="gateway"):
    """Journal a reservation prepayment as a customer deposit (liability), from the gateway or from the
    customer's credit."""
    if via == "wallet":
        return post(
            conn,
            "deposit",
            "wallet_entry",
            payment_id,
            [("2120", amount, 0), ("2100", 0, amount)],
            _reservation_branch(conn, res),
            f"Deposit for reservation {res['public_id']} (credit)",
            _cur(conn)
        )
    return post(
        conn,
        "deposit",
        "payment",
        payment_id,
        [("1200", amount, 0), ("2100", 0, amount)],
        _reservation_branch(conn, res),
        f"Deposit for reservation {res['public_id']}",
        _cur(conn)
    )
def post_deposit_fee(conn, res, amount):                              # part of the deposit is kept (late-cancel / no-show fee) = revenue
    """Move the part of a deposit the café keeps (late cancel, no-show) from deposits to reservation
    revenue."""
    return post(
        conn,
        "deposit_fee",
        "reservation",
        res["id"],
        [("2100", amount, 0), ("4020", 0, amount)],
        _reservation_branch(conn, res),
        f"Fee kept from deposit of {res['public_id']}",
        _cur(conn)
    )
def post_refund_due(conn, res, refund_id, amount):                    # decided to give money back (not yet paid out)
    """Record that a deposit refund is owed: deposits go down, refunds payable go up (nothing paid out
    yet)."""
    return post(
        conn,
        "deposit_refund_due",
        "reservation_refund",
        refund_id,
        [("2100", amount, 0), ("2110", 0, amount)],
        _reservation_branch(conn, res),
        f"Refund due for {res['public_id']}",
        _cur(conn)
    )
def post_refund_done(conn, res, refund_id, amount, method="gateway"):  # money actually returned: in person (cash / card reader / transfer) or through the gateway panel
    """Record a deposit refund actually paid out (in person or through the gateway): refunds payable and
    the paying account go down."""
    return post(
        conn,
        "deposit_refund",
        "reservation_refund",
        refund_id,
        [("2110", amount, 0), (METHOD_ACCOUNT[method], 0, amount)],
        _reservation_branch(conn, res),
        f"Refund paid for {res['public_id']}",
        _cur(conn)
    )

def post_order_refund_due(conn, order, refund_id, amount):           # a gateway refund of an internet sale was decided
    """Record that a refund of an internet sale is owed through the gateway panel: sales refunds go up and
    refunds payable go up (nothing has left the bank yet)."""
    return post(
        conn,
        "refund_due",
        "refund",
        refund_id,
        [("4100", amount, 0), ("2110", 0, amount)],
        order["branch_id"],
        f"Refund due for order {order['public_id']}",
        order["currency"]
    )

def post_order_refund_done(conn, order, refund_id, amount, method):
    """Record that a due refund of an internet sale was actually paid out: refunds payable and the paying
    account go down."""
    return post(
        conn,
        "refund_paid",
        "refund",
        refund_id,
        [("2110", amount, 0), (METHOD_ACCOUNT[method], 0, amount)],
        order["branch_id"],
        f"Refund paid for order {order['public_id']}",
        order["currency"]
    )

# ---- online café (food-court) orders: paid up-front through the gateway, refunded in person by a manager
def post_food_sale(conn, fo):
    """Journal a paid online café order: gateway clearing up, café sales up."""
    return post(
        conn,
        "food_sale",
        "food_order",
        fo["id"],
        [("1200", fo["amount"], 0), ("4010", 0, fo["amount"])],
        fo["branch_id"],
        f"Café order {fo['public_id']}",
        _cur(conn)
    )
def post_food_refund_due(conn, fo, refund_id, amount):                # cancelled after payment: revenue reversed, money owed back
    """Reverse café revenue for an order cancelled after payment and record the refund as owed."""
    return post(
        conn,
        "food_refund_due",
        "food_refund",
        refund_id,
        [("4010", amount, 0), ("2110", 0, amount)],
        fo["branch_id"],
        f"Refund due for café order {fo['public_id']}",
        _cur(conn)
    )
def post_food_refund_done(conn, fo, refund_id, amount, method):       # paid out at the counter: cash / card reader / transfer
    """Record the payout of a café-order refund at the counter (cash, card reader or transfer)."""
    return post(
        conn,
        "food_refund",
        "food_refund",
        refund_id,
        [("2110", amount, 0), (METHOD_ACCOUNT[method], 0, amount)],
        fo["branch_id"],
        f"Refund paid for café order {fo['public_id']}",
        _cur(conn)
    )

# ---- customer credit (wallet): a liability. Counter top-ups come in through the method's account, online
# top-ups through gateway clearing.
def post_wallet_topup(conn, entry, debit_account):
    """Journal a credit top-up: the money account (`debit_account`) goes up, customer credit (liability)
    goes up."""
    return post(
        conn,
        "wallet_topup",
        "wallet_entry",
        entry["id"],
        [(debit_account, entry["amount"], 0), ("2120", 0, entry["amount"])],
        entry["branch_id"],
        f"Credit top-up (account {entry['account_id']})",
        _cur(conn)
    )
def post_food_counter_sale(conn, fo, method):                          # taken at the counter: money enters the drawer / card reader / bank account at once
    """Journal a café order paid at the counter with `method`: that money account up, café sales up."""
    return post(
        conn,
        "food_sale",
        "food_order",
        fo["id"],
        [(METHOD_ACCOUNT[method], fo["amount"], 0), ("4010", 0, fo["amount"])],
        fo["branch_id"],
        f"Café order {fo['public_id']} (counter {method})",
        _cur(conn)
    )
def post_food_wallet_sale(conn, fo):                                   # café order paid from the customer's credit
    """Journal a café order paid from the customer's credit: the credit liability goes down, café sales up."""
    return post(
        conn,
        "food_sale",
        "food_order",
        fo["id"],
        [("2120", fo["amount"], 0), ("4010", 0, fo["amount"])],
        fo["branch_id"],
        f"Café order {fo['public_id']} (credit)",
        _cur(conn)
    )

def post_wallet_adjust(conn, entry):                                    # a manager gives (or takes back) credit by hand: goodwill is a sales discount
    """Journal a manual credit change by a manager; goodwill (positive) is booked as a sales discount, a
    take-back reverses it."""
    a = entry["amount"]
    lines = [("4090", a, 0), ("2120", 0, a)] if a > 0 else [("2120", -a, 0), ("4090", 0, -a)]
    return post(
        conn,
        "wallet_adjust",
        "wallet_entry",
        entry["id"],
        lines,
        entry["branch_id"],
        f"Credit adjustment (account {entry['account_id']}): {entry['note']}",
        _cur(conn)
    )

def post_seat_sale(conn, s, method):                                    # a seated customer paid at the counter: space revenue (same account as reservations)
    """Journal a seated customer's counter payment as space (reservation) revenue."""
    return post(
        conn,
        "seat_sale",
        "seat_session",
        s["id"],
        [(METHOD_ACCOUNT[method], s["amount"], 0), ("4020", 0, s["amount"])],
        s["branch_id"],
        f"Seat session {s['public_id']} ({method})",
        _cur(conn)
    )

def post_seat_method_fix(conn, s, old, new):                            # a manager corrected HOW a counter payment was taken: move the amount between the two accounts
    """Move a seat payment between money accounts after a manager corrected how it was taken (old -> new)."""
    return post(
        conn,
        "seat_fix",
        "seat_session",
        s["id"],
        [(METHOD_ACCOUNT[new], s["amount"], 0), (METHOD_ACCOUNT[old], 0, s["amount"])],
        s["branch_id"],
        f"Seat payment method corrected {old} -> {new} ({s['public_id']})",
        _cur(conn)
    )

def post_wallet_hold(conn, entry):
    """Journal a withdrawal being held (negative entry) or given back (positive): credit <-> payable."""
    a = -entry["amount"]
    lines = [("2120", a, 0), ("2130", 0, a)] if a > 0 else [("2130", -a, 0), ("2120", 0, -a)]
    return post(conn, "wallet_withdrawal", "wallet_entry", entry["id"], lines, entry["branch_id"],
                f"Credit withdrawal hold (account {entry['account_id']})", _cur(conn))


def post_wallet_payout(conn, w, branch_id):
    """Journal the hand-made bank transfer of an approved withdrawal."""
    lines = [("2130", w["amount"], 0), ("1120", 0, w["amount"])]
    return post(conn, "wallet_payout", "withdrawal", w["id"], lines, branch_id,
                f"Credit withdrawal paid (account {w['account_id']})", _cur(conn))
