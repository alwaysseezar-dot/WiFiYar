"""Orders = the single source of sales truth (online + cashier). Fulfilment is exactly-once via a compare-and-set on order status."""
import hashlib, json, secrets
from .. import util, audit, security
from ..db import tx, atomic
from .. import rbac
from . import credits, ledger, plans, events, shifts

class OrderError(ValueError):
    pass
class IdempotencyConflict(OrderError):
    pass

METHODS = {"online": {"gateway"}, "cashier": {"cash", "pos", "transfer", "complimentary"}}

def _hash(d):
    """SHA-256 of a dict's canonical JSON."""
    return hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()

def create_order(conn, cfg, *, channel, plan_id, account_id=None, quantity=1, kind="credit", payment_method,
        discount_code=None,
                 staff=None, branch_id=None, idem_scope=None, idem_key=None, note=None):
    """Returns (order_row, created_bool). Re-sending the same idempotency key returns the original order."""
    if payment_method not in METHODS[channel]:
        raise OrderError("payment method not allowed for this channel")
    if quantity < 1 or quantity > 200:
        raise OrderError("invalid quantity")
    if channel == "online" and quantity != 1:
        raise OrderError("online orders have quantity 1")
    if kind == "credit" and not account_id:
        raise OrderError("account required for credit sale")
    req_hash = _hash([channel, plan_id, account_id, quantity, kind, payment_method, discount_code])
    if idem_key:
        old = conn.execute(
            "SELECT * FROM orders WHERE idem_scope=? AND idem_key=?", (idem_scope, idem_key)
        ).fetchone()
        if old:
            if old["idem_hash"] != req_hash:
                raise IdempotencyConflict("Idempotency-Key reused with a different request")
            return old, False
    plan = conn.execute("SELECT * FROM plans WHERE id=? AND active=1", (plan_id,)).fetchone()
    if not plan:
        raise OrderError("plan not available")
    if not plan["sell_online" if channel == "online" else "sell_cashier"]:
        raise OrderError("plan not sold on this channel")
    if branch_id is None:
        branch_id = plan["branch_id"]
    account = (
        conn.execute("SELECT branch_id FROM accounts WHERE id=?", (account_id,)).fetchone()
        if account_id else None
    )
    if account_id and not account:
        raise OrderError("account not found")
    if account and account["branch_id"] is not None:
        if branch_id is not None and account["branch_id"] != branch_id:
            raise OrderError("account and plan belong to different branches")
        if branch_id is None:
            branch_id = account["branch_id"]
    if branch_id is not None and plan["branch_id"] not in (None, branch_id):
        raise OrderError("plan not available at this branch")
    list_total = plan["price"] * quantity
    disc, disc_id = plans.best_discount(conn, plan, channel, list_total, discount_code)
    amount = list_total - disc
    if payment_method == "complimentary":
        amount = 0
        disc = list_total
    if channel == "online" and amount < cfg.MIN_ONLINE_AMOUNT:
        raise OrderError("amount below the minimum for online payment")
    pid = util.public_id("ord_")
    try:
        with tx(conn):
            cur = conn.execute("""INSERT INTO orders(public_id,account_id,channel,kind,status,plan_id,plan_snapshot,quantity,list_amount,discount_amount,amount,discount_id,currency,
                payment_method,staff_id,branch_id,idem_scope,idem_key,idem_hash,note,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (pid, account_id, channel, kind, "created", plan["id"], json.dumps(plans.snapshot(plan)),
                 quantity, list_total, disc, amount, disc_id, cfg.CURRENCY,
                 payment_method, staff["id"] if staff else None, branch_id, idem_scope, idem_key,
                 req_hash if idem_key else None, note, util.iso()))
            if channel == "online":
                conn.execute("UPDATE orders SET status='awaiting_payment' WHERE id=?", (cur.lastrowid,))
    except Exception as e:
        if "UNIQUE" in str(e) and idem_key:   # concurrent duplicate request
            old = conn.execute(
                "SELECT * FROM orders WHERE idem_scope=? AND idem_key=?", (idem_scope, idem_key)
            ).fetchone()
            if old and old["idem_hash"] == req_hash:
                return old, False
        raise
    return conn.execute("SELECT * FROM orders WHERE id=?", (cur.lastrowid,)).fetchone(), True

def fulfil(conn, cfg, order_id, *, actor=None, redeem_days=None):
    """Mark paid and deliver (grants or tokens), post ledger, emit event - ONCE. Safe to call repeatedly."""
    with tx(conn):
        n = conn.execute(
            "UPDATE orders SET status='paid',paid_at=? WHERE id=? AND status IN ('created','awaiting_payment')",
            (util.iso(), order_id)
        ).rowcount
        o = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        delivered = {"grants": [], "tokens": []}
        if n == 0:
            return o, False, delivered
        snap = json.loads(o["plan_snapshot"])
        if o["kind"] == "credit":
            per = o["amount"] // o["quantity"]
            for i in range(o["quantity"]):
                p = per + (o["amount"] - per * o["quantity"] if i == 0 else 0)
                delivered["grants"].append(
                    credits.create_grant(
                        conn,
                        o["account_id"],
                        snap,
                        source=o["channel"],
                        order_id=o["id"],
                        branch_id=o["branch_id"],
                        price_paid=p
                    )
                )
        else:
            batch = util.public_id("b_")
            per = o["amount"] // o["quantity"]
            for i in range(o["quantity"]):
                _new_token(conn, cfg, o, snap, batch, delivered, per, redeem_days)
        ledger.post_sale(conn, o)
        audit.log(
            conn,
            "order.paid",
            "order",
            o["id"],
            {
                "public_id": o["public_id"],
                "amount": o["amount"],
                "channel": o["channel"],
                "method": o["payment_method"],
                "kind": o["kind"]
            },
            actor=actor
        )
        events.emit(conn, "order.paid",
                    {"order_id": o["id"], "public_id": o["public_id"], "amount": o["amount"],
                     "currency": o["currency"], "channel": o["channel"],
                     "payment_method": o["payment_method"], "plan": snap["name"],
                     "quantity": o["quantity"]})
    return o, True, delivered   # delivered["tokens"][i]["code"] is the only time a raw token code exists in memory

def _new_token(conn, cfg, o, snap, batch, delivered, price_each, redeem_days=None):
    """Insert one token with a fresh random code and public number, retrying a few times on a collision;
    the code is stored only as a hash."""
    redeem_by = util.iso(
        util.now() + __import__("datetime").timedelta(days=redeem_days)
    ) if redeem_days else None
    for _ in range(8):
        code = util.new_token_code(cfg.TOKEN_CODE_LENGTH, cfg.TOKEN_CODE_DIGITS_ONLY)
        no = "T-" + secrets.token_hex(4).upper()
        try:
            cur = conn.execute("INSERT INTO tokens(public_no,code_hash,order_id,plan_id,plan_snapshot,redeem_by,branch_id,batch_id,created_by,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                               (no, util.token_hash(cfg.SECRET_KEY, code), o["id"], snap["id"], o["plan_snapshot"],
                                redeem_by, o["branch_id"], batch, o["staff_id"], util.iso()))
            delivered["tokens"].append({"id": cur.lastrowid, "public_no": no, "code": code})
            return
        except Exception as e:
            if "UNIQUE" not in str(e):
                raise
    raise OrderError("token generation failed")

@atomic
def sell_at_cashier(
    conn,
    cfg,
    staff,
    *,
    plan_id,
    payment_method,
    kind="credit",
    account_id=None,
    quantity=1,
    discount_code=None,
    idem_key=None,
    note=None,
    redeem_days=None
):
    """redeem_days: unused tokens stop being redeemable after N days (None = never)."""
    if kind not in ("credit", "token"):
        raise OrderError("kind must be credit or token")
    shifts.require_open(conn, cfg, staff, payment_method, OrderError)            # cash / card reader / transfer need the open cash shift
    if redeem_days is not None and not (1 <= int(redeem_days) <= 3650):
        raise OrderError("redeem_days must be between 1 and 3650")
    if redeem_days is not None and kind != "token":
        raise OrderError("redeem_days applies to tokens only")
    branch = staff["branch_id"]
    if account_id and branch is not None:
        account = conn.execute(
            "SELECT branch_id FROM accounts WHERE id=?", (account_id,)
        ).fetchone()
        if not account or account["branch_id"] not in (None, branch):
            raise OrderError("customer is not available at this branch")
    o, created = create_order(conn, cfg, channel="cashier", plan_id=plan_id, account_id=account_id,
        quantity=quantity, kind=kind, payment_method=payment_method,
                              discount_code=discount_code, staff=staff, branch_id=branch,
                              idem_scope=f"staff:{staff['id']}" if idem_key else None, idem_key=idem_key,
                              note=note)
    # replay: raw token codes are never re-shown
    if not created:
        return o, {"grants": [], "tokens": []}, False
    o, _, delivered = fulfil(conn, cfg, o["id"], redeem_days=int(redeem_days) if redeem_days else None)
    return o, delivered, True

# ---------------- tokens ----------------
def refresh_token_brake(conn, cfg):
    """Publish global token-guessing state and a recovery event when its fixed window rolls over."""
    from .. import health
    now = int(util.now().timestamp())
    window_s = 600
    window_start = now // window_s * window_s
    row = conn.execute(
        "SELECT count FROM rate_limits WHERE key='tkfail:all' AND window_start=?", (window_start,)
    ).fetchone()
    count = int(row["count"]) if row else 0
    old = conn.execute("SELECT status FROM health_state WHERE component='token_guessing'").fetchone()
    active = count >= cfg.TOKEN_GLOBAL_FAIL_MAX
    status = "degraded" if active else "ok"
    if active and (old is None or old["status"] != "degraded"):
        audit.log(conn, "token.guessing_suspected", "token", None,
                  {"failures_per_10_min": count, "action": cfg.TOKEN_GLOBAL_FAIL_ACTION})
    elif not active and old is not None and old["status"] == "degraded":
        audit.log(conn, "token.guessing_recovered", "token", None,
                  {"window_seconds": window_s, "action": cfg.TOKEN_GLOBAL_FAIL_ACTION})
    health.set_state(conn, "token_guessing", status,
                     {"failures_in_window": count, "threshold": cfg.TOKEN_GLOBAL_FAIL_MAX,
                      "action": cfg.TOKEN_GLOBAL_FAIL_ACTION, "window_seconds": window_s})
    return {"status": status, "failures": count}


def redeem_token(conn, cfg, code, account=None):
    """Apply the global token guessing brake. Warn mode alerts but never pauses café-wide redemption."""
    refresh_token_brake(conn, cfg)
    if cfg.TOKEN_GLOBAL_FAIL_ACTION == "block" and security.rate_blocked(
        conn, "tkfail:all", cfg.TOKEN_GLOBAL_FAIL_MAX, 600
    ):
        raise OrderError("busy")
    try:
        return _redeem_token(conn, cfg, code, account)
    except OrderError as e:
        if str(e) in ("invalid", "used", "expired", "revoked"):
            security.increment_rate_limit(conn, "tkfail:all", 600)
            refresh_token_brake(conn, cfg)
        raise

def _redeem_token(conn, cfg, code, account=None):
    """Atomically consume a token. With an account: credits it. Without: creates/returns the voucher account (token = login credential).
    Returns (account_id, grant_id). Raises OrderError('invalid'|...)."""
    h = util.token_hash(cfg.SECRET_KEY, code)
    expired_id = None
    with tx(conn):
        t = conn.execute("SELECT * FROM tokens WHERE code_hash=?", (h,)).fetchone()
        if not t:
            raise OrderError("invalid")
        if t["status"] != "unused":
            raise OrderError("used" if t["status"] == "redeemed" else t["status"])
        if t["redeem_by"] and util.parse(t["redeem_by"]) <= util.now():
            # Flip AFTER this transaction: raising here would roll the UPDATE back with the
            # transaction, leaving the token 'unused' (re-checked, and re-flipped, forever).
            expired_id = t["id"]
        else:
            snap = json.loads(t["plan_snapshot"])
            if account is None:
                cur = conn.execute(
                    "INSERT INTO accounts(kind,name,login_code_hash,branch_id,created_at) VALUES('voucher',?,?,?,?)",
                    ("Voucher " + t["public_no"], h, t["branch_id"], util.iso())
                )
                account_id = cur.lastrowid
            else:
                account_id = account["id"]
            n = conn.execute(
                "UPDATE tokens SET status='redeemed',account_id=?,redeemed_at=? WHERE id=? AND status='unused'",
                (account_id, util.iso(), t["id"])
            ).rowcount
            if n != 1:
                raise OrderError("used")
            gid = credits.create_grant(
                conn,
                account_id,
                snap,
                source="token",
                token_id=t["id"],
                order_id=t["order_id"],
                branch_id=t["branch_id"],
                price_paid=0
            )
            audit.log(
                conn, "token.redeemed", "token", t["id"], {"public_no": t["public_no"], "account_id": account_id}
            )
            return account_id, gid
    # Reached only when the token had expired: commit the flip in its OWN transaction (the
    # CAS keeps it harmless if a concurrent redeem/expire got there first), then report.
    with tx(conn):
        conn.execute("UPDATE tokens SET status='expired' WHERE id=? AND status='unused'", (expired_id,))
    raise OrderError("expired")

def revoke_token(conn, token_id, reason, staff=None):
    """Revoke a token that is still unused (audited); any other token is refused."""
    with tx(conn):
        t = conn.execute("SELECT * FROM tokens WHERE id=?", (token_id,)).fetchone()
        if (
            not t or t["status"] != "unused"
            or (staff and staff["branch_id"] is not None and t["branch_id"] != staff["branch_id"])
        ):
            raise OrderError("only unused tokens can be revoked")
        conn.execute("UPDATE tokens SET status='revoked' WHERE id=?", (token_id,))
        audit.log(conn, "token.revoked", "token", token_id, {"reason": reason})

def expire_stale(conn):
    """Mark unused tokens past their redeem-by date as expired; returns how many."""
    return conn.execute(
        "UPDATE tokens SET status='expired' WHERE status='unused' AND redeem_by IS NOT NULL AND redeem_by<=?",
        (util.iso(),)
    ).rowcount

# ---------------- refunds ----------------
def pay_from_wallet(conn, cfg, account, *, plan_id, quantity=1, discount_code=None, idem_key=None):
    """A signed-in customer pays an ONLINE plan purchase from their credit: no gateway, the credit is granted at once. Returns (order, delivered, newly_paid).
    The order stays payment_method='gateway' (an online order) with paid_from='wallet'; the ledger uses up the liability (2120) instead of gateway clearing."""
    from . import wallet
    if not wallet.enabled(conn):
        raise OrderError("اعتبار پولی فعلاً فعال نیست.")
    with tx(conn):
        order, created = create_order(
            conn, cfg, channel="online", plan_id=plan_id,
            account_id=account["id"], quantity=quantity, payment_method="gateway",
            discount_code=discount_code, idem_scope=f"wallet:{account['id']}",
            idem_key=idem_key, branch_id=account["branch_id"]
        )
        # double tap / refresh: never charge twice
        if not created or order["status"] != "awaiting_payment":
            return order, None, False
        if order["amount"] > 0:
            try:
                wallet.spend(
                    conn,
                    account["id"],
                    order["amount"],
                    "spend_plan",
                    "order",
                    order["id"],
                    note=order["public_id"],
                    branch_id=order["branch_id"]
                )
            except wallet.WalletError as e:
                raise OrderError(str(e))
        conn.execute("UPDATE orders SET paid_from='wallet' WHERE id=?", (order["id"],))
        o, did, delivered = fulfil(conn, cfg, order["id"])
    return o, delivered, True

def refund_order(conn, order_id, amount, reason, method, staff, revoke_credit=True, cfg=None):
    """Partial or full refund. Optionally revokes the (remaining) credit and unused tokens of that order. Returns (refund_id, affected_account_ids)."""
    if not reason or not reason.strip():
        raise OrderError("reason required")
    with tx(conn):
        o = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if not o or o["status"] not in ("paid", "partially_refunded"):
            raise OrderError("order is not refundable")
        if staff and staff["branch_id"] is not None and o["branch_id"] != staff["branch_id"]:
            raise OrderError("order is not available at this branch")
        left = o["amount"] - o["refunded_amount"]
        if amount is None:
            amount = left
        if amount <= 0 or amount > left:
            raise OrderError("invalid refund amount")
        # paid with credit -> goes back to the credit
        m = "wallet" if o["paid_from"] == "wallet" else (
            method or ("gateway" if o["payment_method"] == "gateway" else o["payment_method"])
        )
        # money paid out of the drawer needs the open shift
        if staff:
            shifts.require_open(conn, cfg, staff, m, OrderError)
        # A gateway refund is returned by hand in the gateway panel, so it stays owed ('due') until staff
        # record
        # it with refund_done(); every other method is handed over at once.
        due = m == "gateway"
        now = util.iso()
        sid = staff["id"] if staff else None
        rid = conn.execute(
            "INSERT INTO refunds(order_id,amount,method,reason,revoke_credit,staff_id,created_at,status,done_at,done_by) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (order_id, amount, m, reason.strip(), 1 if revoke_credit else 0, sid, now,
             "due" if due else "done", None if due else now, None if due else sid)
        ).lastrowid
        total = o["refunded_amount"] + amount
        conn.execute(
            "UPDATE orders SET refunded_amount=?,status=? WHERE id=?",
            (total, "refunded" if total >= o["amount"] else "partially_refunded", order_id)
        )
        if due:
            ledger.post_order_refund_due(conn, o, rid, amount)
        else:
            ledger.post_refund(conn, o, rid, amount, m)
        if m == "wallet" and o["account_id"]:
            from . import wallet
            wallet.credit_refund(
                conn, o["account_id"], amount, "refund", rid,
                note=f"order {o['public_id']}", branch_id=o["branch_id"]
            )
        accts = set()
        if revoke_credit and total >= o["amount"]:   # credit is only revoked on a full refund
            for g in conn.execute(
                "SELECT account_id FROM credit_grants WHERE order_id=? AND status='active'", (order_id,)
            ):
                accts.add(g["account_id"])
            credits.revoke_grants(conn, order_id=order_id, reason=f"refund #{rid}")
            conn.execute(
                "UPDATE tokens SET status='revoked' WHERE order_id=? AND status='unused'", (order_id,)
            )
            for t in conn.execute(
                "SELECT account_id FROM tokens WHERE order_id=? AND account_id IS NOT NULL", (order_id,)
            ):
                accts.add(t["account_id"])
        audit.log(
            conn,
            "order.refunded",
            "order",
            order_id,
            {
                "refund_id": rid,
                "amount": amount,
                "reason": reason,
                "method": m,
                "revoke_credit": revoke_credit,
                "status": "due" if due else "done"
            }
        )
        events.emit(
            conn,
            "order.refunded",
            {
                "order_id": order_id,
                "public_id": o["public_id"],
                "refund_id": rid,
                "amount": amount,
                "currency": o["currency"],
                "status": "due" if due else "done"
            }
        )
        if due and cfg is not None:
            from .. import telegram
            telegram.enqueue(
                conn,
                cfg,
                f"💸 برگشت وجه لازم: {amount:,} تومان\nسفارش {o['public_id'][:12]}\nعلت: {reason.strip()}\n"
                "(مبلغ را از پنل درگاه برگردانید و در صفحهٔ «فروش‌ها» ثبت کنید)",
                ref=o["public_id"]
            )
    return rid, sorted(accts)

ORDER_REFUND_METHODS = ("gateway", "cash", "pos", "transfer")        # the gateway panel, or handed over in person

@atomic
def refund_done(conn, refund_id, staff, method="gateway", cfg=None):
    """Record that a due refund of an internet sale was paid out with `method` and post it in the ledger;
    refuses an unknown method, a refund that is not due, and cash paid out without an open shift."""
    if method not in ORDER_REFUND_METHODS:
        raise OrderError("روش برگشت وجه نامعتبر است.")
    if staff:
        shifts.require_open(conn, cfg, staff, method, OrderError)
    with tx(conn):
        rf = conn.execute("SELECT * FROM refunds WHERE id=?", (refund_id,)).fetchone()
        if not rf or rf["status"] != "due":
            raise OrderError("این برگشت وجه قبلاً انجام شده یا وجود ندارد.")
        o = conn.execute("SELECT * FROM orders WHERE id=?", (rf["order_id"],)).fetchone()
        if not o:
            raise OrderError("سفارش بازپرداخت پیدا نشد.")
        if staff and staff["branch_id"] is not None and o["branch_id"] != staff["branch_id"]:
            raise OrderError("بازپرداخت متعلق به شعبهٔ دیگری است.")
        # compare-and-set on 'due': two people pressing the button cannot both pay it out
        n = conn.execute(
            "UPDATE refunds SET status='done',done_at=?,done_by=?,method=? WHERE id=? AND status='due'",
            (util.iso(), staff["id"] if staff else None, method, refund_id)
        ).rowcount
        if n != 1:
            raise OrderError("این برگشت وجه قبلاً انجام شده یا وجود ندارد.")
        ledger.post_order_refund_done(conn, o, refund_id, rf["amount"], method)
        audit.log(
            conn,
            "order.refund_done",
            "order",
            o["id"],
            {"amount": rf["amount"], "refund_id": refund_id, "method": method}
        )
        events.emit(
            conn,
            "order.refund_done",
            {
                "order_id": o["id"],
                "public_id": o["public_id"],
                "refund_id": refund_id,
                "amount": rf["amount"],
                "method": method
            }
        )
    return rf

# ---------------- correcting a mistaken sale ----------------
def credit_is_unused(conn, order):
    """True only when nothing of what the order sold has been consumed, expired or revoked."""
    if conn.execute("SELECT 1 FROM tokens WHERE order_id=? AND status NOT IN ('unused','redeemed')",
                    (order["id"],)).fetchone():
        return False
    for g in conn.execute("SELECT * FROM credit_grants WHERE order_id=?", (order["id"],)):
        if (g["status"] != "active" or g["activated_at"] or g["time_left_s"] != g["time_total_s"]
                or g["data_left_b"] != g["data_total_b"]):
            return False
        # a pack without time or data limit never counts down, so any connection since the sale counts
        if g["time_total_s"] is None and g["data_total_b"] is None and conn.execute(
                "SELECT 1 FROM sessions WHERE account_id=? AND started_at>=?",
                (g["account_id"], order["created_at"])).fetchone():
            return False
    return True


def wallet_account(conn, order):
    """The registered account whose credit can receive this order's money, or None."""
    if not order["account_id"]:
        return None
    return conn.execute("SELECT * FROM accounts WHERE id=? AND kind='registered'",
                        (order["account_id"],)).fetchone()


def _may_correct(conn, staff, order):
    """Owner, developer and managers correct any sale; cashiers are limited to their own current-shift sales."""
    if not rbac.can(staff["role"], "sales.correct"):
        return False
    if staff["role"] in ("owner", "developer", "manager"):
        return True
    shift = shifts.get_open(conn, shifts.drawer_of(staff))
    return bool(
        shift
        and order["staff_id"] == staff["id"]
        and (order["paid_at"] or "") >= shift["opened_at"]
    )


def correct_sale(conn, cfg, order_id, reason, staff, new_plan_id=None):
    """Undo a completely unused sale. A registered customer gets the money as credit; without an account the
    pass is only exchanged for another one (the price difference is settled at the counter)."""
    with tx(conn):
        o = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if not o or o["status"] != "paid":
            raise OrderError("این فروش قابل اصلاح نیست.")
        if staff and staff["branch_id"] is not None and o["branch_id"] != staff["branch_id"]:
            raise OrderError("این فروش متعلق به شعبهٔ دیگری است.")
        if not _may_correct(conn, staff, o):
            raise OrderError("فقط فروش خودتان در همین شیفت را می‌توانید اصلاح کنید؛ بقیه با مدیر است.")
        if not credit_is_unused(conn, o):
            raise OrderError("از این اعتبار استفاده شده است و قابل برگشت نیست.")
        account = wallet_account(conn, o)
        if account is None and (new_plan_id is None or o["channel"] != "cashier"):
            raise OrderError("بدون کیف پول بازپرداخت نداریم؛ فقط تعویض بسته در صندوق ممکن است.")
        accounts_hit = set()
        if o["amount"]:
            method = "wallet" if account else o["payment_method"]
            _, hit = refund_order(conn, o["id"], None, reason, method, staff, True, cfg)
            accounts_hit.update(hit)
        else:
            credits.revoke_grants(conn, order_id=o["id"], reason="sale corrected")
            conn.execute(
                "UPDATE tokens SET status='revoked' WHERE order_id=? AND status='unused'", (o["id"],)
            )
            conn.execute("UPDATE orders SET status='refunded' WHERE id=?", (o["id"],))
        result = {"order": None, "tokens": [], "accounts": sorted(accounts_hit)}
        if account is None:
            new, delivered, _ = sell_at_cashier(
                conn, cfg, staff, plan_id=new_plan_id, payment_method=o["payment_method"], kind="token",
                quantity=o["quantity"], idem_key=f"correct-{o['id']}", note=f"replaces {o['public_id']}")
            result.update(order=new, tokens=delivered["tokens"])
    return result
