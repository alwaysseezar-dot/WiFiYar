"""Online prepayment of reservations (up to the full price). Money received is a LIABILITY (2100) until the visit happens:
check-in applies it to the visit's charge, a late cancellation / no-show keeps the policy fee, everything else becomes a refund
(recorded here; the money itself is returned from the gateway panel, exactly like order refunds)."""
import math
from datetime import timedelta
from .. import util, audit, settings
from ..db import tx, atomic
from . import ledger, tab, events, shifts

class PrepayError(ValueError):
    pass
# another click is right now opening the gateway transaction: retry in a moment (not a gateway fault)
class PrepayBusy(PrepayError):
    pass
ACTIVE = ("pending", "confirmed", "checked_in")

# excess_amount: money that arrived beyond the price (it is refunded via refunded_amount, so it must be
# counted as received)
def held(r):
    """Money the café still holds for a reservation: paid plus excess, minus applied, fee and refunded
    amounts."""
    return r["paid_amount"] + r["excess_amount"] - r["applied_amount"] - r["fee_amount"] - r[
        "refunded_amount"
    ]

def plan(conn, cfg, gw, amount):
    """What the website should ask for: {'mode': 0|1|2, 'required': bool, 'due': int}. Without a configured gateway nothing is ever required."""
    pol = settings.get_all(conn)
    mode = pol["prepay_mode"] if gw is not None else 0
    if mode == 0 or amount < cfg.MIN_ONLINE_AMOUNT:
        return {"mode": 0, "required": False, "due": 0}
    due = min(amount, max(cfg.MIN_ONLINE_AMOUNT, math.ceil(amount * pol["deposit_percent"] / 100)))
    return {"mode": mode, "required": mode == 2, "due": due}

def remaining_due(conn, cfg, gw, r):
    """Deposit still to be paid for this reservation (0 if none/complete/not payable)."""
    if r["status"] not in ACTIVE:
        return 0
    # what the booking owed when it was made, whatever the percentage is today
    if r["awaiting_payment"] and r["required_amount"] > 0:
        return max(0, r["required_amount"] - r["paid_amount"])
    p = plan(conn, cfg, gw, r["amount"])
    return max(0, p["due"] - r["paid_amount"]) if p["mode"] else 0

PLACEHOLDER = "pending:"          # authority of a start that is still talking to the gateway (same convention as payments.service)
def start(conn, cfg, gw, r, amount, return_url=None, mobile=None):
    """Same as start_ex, returning only the URL."""
    return start_ex(conn, cfg, gw, r, amount, return_url, mobile)[0]

def start_ex(conn, cfg, gw, r, amount, return_url=None, mobile=None):
    """Open (or reuse) a gateway transaction for `amount` of this reservation. Returns (gateway redirect URL, the amount that transaction REALLY asks for -
    show the customer that number, never the amount that was requested).
    Atomic like payments.service._start: under ONE write transaction we either find the live transaction or claim the slot with a placeholder row;
    only the claim holder talks to the gateway, so two simultaneous clicks can never open two real Authorities."""
    if gw is None:
        raise PrepayError("پرداخت آنلاین فعال نیست.")
    claim = PLACEHOLDER + util.public_id("c_")
    now = util.iso()
    with tx(conn):
        r = conn.execute("SELECT * FROM reservations WHERE id=?", (r["id"],)).fetchone()          # re-read inside the lock: the caller's row may be stale
        if not r or r["status"] not in ACTIVE:
            raise PrepayError("این رزرو دیگر فعال نیست.")
        if amount <= 0 or amount > r["amount"] - r["paid_amount"]:
            raise PrepayError("مبلغ پرداخت نامعتبر است.")
        # An abandoned claim ('pending:' and older than the gateway timeout) is not taken over here:
        # reconcile() turns it into a flagged failed record, exactly like for orders, and only then is the
        # way free again.
        # One live transaction per reservation, independent of the amount. No age window: a gateway
        # transaction stays payable far longer than any fixed number of minutes (initiated: until the
        # reconcile TTL closes it; verify_pending: until it is settled). Whatever is still live is reused,
        # exactly like orders and café orders - a second Authority beside it would be payable too and turn
        # into a manual refund.
        live = conn.execute("SELECT * FROM payments WHERE reservation_id=? AND status IN ('initiated','verify_pending','verifying') ORDER BY id DESC",
                            # whatever its amount: fulfil() turns a smaller one into a partial
                            # payment and a larger one into a refund, a second payable Authority
                            # would only add a manual refund
                            (r["id"],)).fetchone()
        if live:                                                      # double click / refresh: one live transaction per reservation
            if live["authority"].startswith(PLACEHOLDER):
                raise PrepayBusy("پرداخت در حال آغاز است؛ چند لحظه بعد دوباره امتحان کنید.")
            if live["amount"] != amount and live["status"] == "initiated":
                # The amount owed changed (a part was paid another way, ...) and nothing was verified on this
                # Authority yet: close it exactly like an expiry
                # (a late payment on it is still found and settled by the re-check) and open a fresh one for
                # the right amount - never show the customer a bank page for another amount.
                # 'expired unpaid' == payments.service.EXPIRED_UNPAID
                conn.execute(
                    "UPDATE payments SET status='failed',last_error='expired unpaid',next_check_at=?,updated_at=? WHERE id=? AND status='initiated'",
                    (util.iso(util.now() + timedelta(minutes=30)), now, live["id"])
                )
                audit.log(
                    conn,
                    "payment.superseded",
                    "reservation",
                    r["id"],
                    {"payment_id": live["id"], "old_amount": live["amount"], "new_amount": amount}
                )
            else:
                if return_url and not live["return_url"]:
                    conn.execute("UPDATE payments SET return_url=? WHERE id=?", (return_url, live["id"]))
                return gw.redirect_url(live["authority"]), live["amount"]      # (verify_pending / verifying: money may have moved - reuse it and report ITS amount)
        conn.execute("INSERT INTO payments(reservation_id,gateway,authority,amount,gateway_amount,status,return_url,created_at,updated_at) VALUES(?,?,?,?,?,'initiated',?,?,?)",
                     (r["id"], gw.name, claim, amount, gw.to_gateway_amount(amount), return_url, now, now))
    try:
        res = gw.request(
            r["public_id"],
            amount,
            f"Reservation {r['public_id']}",
            f"{cfg.PUBLIC_BASE_URL}/payment/callback/{gw.name}",
            mobile
        )
    except BaseException as exc:
        from ..payments import base as _gwbase, service as _pay
        if isinstance(exc, _gwbase.GatewayRejected):
            # a definitive refusal: the gateway created nothing, so the claim is simply released
            with tx(conn):
                conn.execute("DELETE FROM payments WHERE authority=? AND status='initiated'", (claim,))
        else:
            # timeout / dropped connection: the gateway may hold a transaction nobody was given the
            # address of. Keep a flagged record (same rule as orders), let the customer try again.
            _pay.mark_unknown_initiation(conn, claim, str(exc) or type(exc).__name__)
        raise
    with tx(conn):
        n = conn.execute(
            "UPDATE payments SET authority=?,updated_at=? WHERE authority=? AND status='initiated'",
            (res.authority, util.iso(), claim)
        ).rowcount
        # the claim was swept (a slow gateway): the customer is being sent to the bank, so the real
        # transaction MUST be recorded
        if n == 0:
            conn.execute("INSERT INTO payments(reservation_id,gateway,authority,amount,gateway_amount,status,return_url,created_at,updated_at) VALUES(?,?,?,?,?,'initiated',?,?,?)",
                         (r["id"], gw.name, res.authority, amount, gw.to_gateway_amount(amount), return_url,
                          util.iso(), util.iso()))
        audit.log(
            conn,
            "payment.initiated",
            "reservation",
            r["id"],
            {"gateway": gw.name, "authority": res.authority, "amount": amount}
        )
    return res.redirect_url, amount

def pay_with_wallet(conn, cfg, r, account_id):
    """The signed-in customer pays the WHOLE rest of the booking from their credit: no gateway, the booking is confirmed (or sent for approval) at once, exactly like an online payment.
    A refund of a booking paid this way goes straight back to the credit. Returns the updated reservation."""
    from . import wallet
    if not wallet.enabled(conn):
        raise PrepayError("اعتبار پولی فعلاً فعال نیست.")
    with tx(conn):
        r = conn.execute("SELECT * FROM reservations WHERE id=?", (r["id"],)).fetchone()
        if not r or r["account_id"] != account_id:
            raise PrepayError("رزرو پیدا نشد.")
        if r["status"] not in ACTIVE:
            raise PrepayError("این رزرو دیگر فعال نیست.")
        branch_owner = conn.execute(
            "SELECT COALESCE(x.branch_id,a.branch_id) branch_id "
            "FROM reservations b JOIN resources x ON x.id=b.resource_id "
            "JOIN accounts a ON a.id=b.account_id WHERE b.id=?",
            (r["id"],)
        ).fetchone()
        reservation_branch = branch_owner["branch_id"] if branch_owner else None
        amount = r["amount"] - r["paid_amount"]
        if amount <= 0:
            raise PrepayError("پرداختی باقی نمانده است.")
        if r["paid_amount"] and r["paid_from"] != "wallet":
            raise PrepayError(
                "این رزرو قبلاً بخشی از مبلغ را به‌صورت آنلاین پرداخته؛ باقی‌مانده را با درگاه بپردازید."
            )
        try:
            e = wallet.spend(
                conn, account_id, amount, "spend_reservation", "reservation", r["id"],
                note=r["public_id"], branch_id=reservation_branch
            )
        except wallet.WalletError as ex:
            raise PrepayError(str(ex))
        conn.execute("UPDATE reservations SET paid_from='wallet' WHERE id=?", (r["id"],))
        return fulfil(conn, cfg, {"id": e["id"], "reservation_id": r["id"], "amount": amount}, via="wallet")

def fulfil(conn, cfg, pay, via="gateway"):
    """Called INSIDE the transaction that marks the payment verified (so it runs exactly once). Credits the deposit, confirms the booking,
    and turns late/duplicate/excess payments into refunds instead of losing or double-counting money."""
    from . import reservations as resv
    r = conn.execute("SELECT * FROM reservations WHERE id=?", (pay["reservation_id"],)).fetchone()
    amount = pay["amount"]
    # this payment's deposit is already booked: never twice
    if conn.execute(
        "SELECT 1 FROM ledger_transactions WHERE kind='deposit' AND ref_type=? AND ref_id=?",
        ("wallet_entry" if via == "wallet" else "payment", pay["id"])
    ).fetchone():
        return r
    ledger.post_deposit(conn, r, pay["id"], amount, via)   # the money DID arrive
    reinstated = False
    if r["status"] == "cancelled" and r["decision_note"] == "expired_payment":                            # paid a minute after the hold expired: keep the booking if the slot is still free
        res = conn.execute("SELECT * FROM resources WHERE id=?", (r["resource_id"],)).fetchone()
        s, e = util.parse(r["starts_at"]), util.parse(r["ends_at"])
        chairs = [x["seat_no"] for x in conn.execute(
            "SELECT seat_no FROM reservation_seats WHERE reservation_id=?", (r["id"],))]
        if (
            s > util.now() and resv.is_free(conn, res, s, e, r["people"], settings.get(conn, "slot_minutes"))
            and resv._seat_selection_free(conn, res, s, e, chairs, exclude=r["id"])
        ):
            conn.execute(
                "UPDATE reservations SET status='pending',decision_note=NULL,decided_at=NULL,decided_via=NULL WHERE id=?",
                (r["id"],)
            )
            r = conn.execute("SELECT * FROM reservations WHERE id=?", (r["id"],)).fetchone()
            reinstated = True
    if r["status"] in ACTIVE:
        accept = min(amount, max(0, r["amount"] - r["paid_amount"]))
    else:
        accept = 0
    excess = amount - accept
    if accept:
        conn.execute("UPDATE reservations SET paid_amount=paid_amount+? WHERE id=?", (accept, r["id"]))
    r = conn.execute("SELECT * FROM reservations WHERE id=?", (r["id"],)).fetchone()
    if excess:
        conn.execute("UPDATE reservations SET excess_amount=excess_amount+? WHERE id=?", (excess, r["id"]))
        r = conn.execute("SELECT * FROM reservations WHERE id=?", (r["id"],)).fetchone()
        _refund(conn, cfg, r, excess, "پرداخت بیش از مبلغ / رزرو دیگر فعال نیست")
    confirmed = False
    # a partial payment below what the booking owed does not release the hold
    if (
        accept
        and r["awaiting_payment"]
        and (r["required_amount"] <= 0 or r["paid_amount"] >= r["required_amount"])
    ):
        to = "confirmed"      # a paid booking does not wait for the manager
        conn.execute(
            "UPDATE reservations SET awaiting_payment=0,pay_by=NULL,status=?,decided_via=?,decided_at=? WHERE id=?",
            (to, "payment", util.iso(), r["id"])
        )
        confirmed = True
        r = conn.execute("SELECT * FROM reservations WHERE id=?", (r["id"],)).fetchone()
        resv._notify(
            conn,
            cfg,
            r,
            new=True,
            text=(
                "💳 پرداخت از اعتبار انجام شد" if via == "wallet" else "💳 پرداخت آنلاین انجام شد"
            ) + (" — رزرو قطعی شد" if confirmed else " — منتظر تأیید شما")
        )
    elif accept:
        resv._notify(conn, cfg, r, text=f"💳 پرداخت آنلاین {accept:,} تومان")
    if accept and r["status"] == "checked_in":
        ch = conn.execute(
            "SELECT * FROM charges WHERE ref_type='reservation' AND ref_id=? AND kind='reservation' AND status='open'",
            (r["id"],)
        ).fetchone()
        if ch:
            apply_deposit(conn, cfg, r, ch)
    audit.log(
        conn,
        "reservation.paid",
        "reservation",
        r["id"],
        {
            "amount": amount,
            "accepted": accept,
            "excess": excess,
            "confirmed": confirmed,
            "reinstated": reinstated,
            "payment_id": pay["id"],
            "via": via
        }
    )
    events.emit(
        conn,
        "reservation.paid",
        {
            "reservation_id": r["id"],
            "public_id": r["public_id"],
            "amount": amount,
            "accepted": accept,
            "status": r["status"]
        }
    )
    return r

def apply_deposit(conn, cfg, r, charge):
    """Check-in: the prepaid money settles (part of) the visit's charge. Returns the amount applied."""
    r = conn.execute("SELECT * FROM reservations WHERE id=?", (r["id"],)).fetchone()
    charge = conn.execute("SELECT * FROM charges WHERE id=?", (charge["id"],)).fetchone()
    take = min(held(r), charge["amount"] - charge["paid_amount"])
    if take <= 0:
        return 0
    pid = conn.execute(
        "INSERT INTO charge_payments(charge_id,amount,method,staff_id,receipt_id,created_at) VALUES(?,?,'deposit',NULL,?,?)",
        (charge["id"], take, util.public_id("dep_"), util.iso())
    ).lastrowid
    conn.execute(
        "UPDATE charges SET paid_amount=paid_amount+?, status=CASE WHEN paid_amount+?>=amount THEN 'paid' ELSE 'open' END WHERE id=?",
        (take, take, charge["id"])
    )
    conn.execute("UPDATE reservations SET applied_amount=applied_amount+? WHERE id=?", (take, r["id"]))
    ledger.post_collection(conn, charge, pid, "deposit", take)
    audit.log(conn, "deposit.applied", "reservation", r["id"], {"amount": take, "charge_id": charge["id"]})
    return take

def settle(conn, cfg, r, fee, why):
    """The visit will not happen (reject / cancel / no-show): keep the policy fee from the deposit first (rest of the fee goes on the tab), give the remaining deposit back."""
    r = conn.execute("SELECT * FROM reservations WHERE id=?", (r["id"],)).fetchone()
    h = held(r)
    from_dep = min(fee, h) if fee > 0 else 0
    if from_dep:
        conn.execute("UPDATE reservations SET fee_amount=fee_amount+? WHERE id=?", (from_dep, r["id"]))
        ledger.post_deposit_fee(conn, r, from_dep)
        h -= from_dep
    if fee - from_dep > 0:
        tab.create_charge(
            conn,
            cfg,
            account_id=r["account_id"],
            amount=fee - from_dep,
            description=f"جریمه ({why}) {r['public_id']}",
            kind="reservation",
            ref=("reservation_fee", r["id"]),
            allow_over_limit=True
        )
    if h > 0:
        _refund(
            conn, cfg, conn.execute("SELECT * FROM reservations WHERE id=?", (r["id"],)).fetchone(), h, why
        )
    return {"fee_from_deposit": from_dep, "refund": max(h, 0)}

def _refund(conn, cfg, r, amount, reason):
    """Record a refund of part of what the customer paid: back to their credit at once if they paid with credit, otherwise queued as due."""
    rid = conn.execute(
        "INSERT INTO reservation_refunds(reservation_id,amount,reason,created_at) VALUES(?,?,?,?)",
        (r["id"], amount, reason, util.iso())
    ).lastrowid
    conn.execute("UPDATE reservations SET refunded_amount=refunded_amount+? WHERE id=?", (amount, r["id"]))
    ledger.post_refund_due(conn, r, rid, amount)
    from .. import telegram
    if r["paid_from"] == "wallet":                                       # it was paid with credit: it goes back to the credit AT ONCE, nobody has to hand anything over
        refund_done(conn, rid, None, "wallet")
        telegram.enqueue(
            conn,
            cfg,
            f"↩️ {amount:,} تومان به اعتبار مشتری برگشت.\nرزرو {r['public_id']}\nعلت: {reason}",
            ref=r["public_id"]
        )
        return rid
    telegram.enqueue(
        conn,
        cfg,
        f"💸 برگشت وجه لازم: {amount:,} تومان\nرزرو {r['public_id']}\nعلت: {reason}\n(مدیر پول را حضوری یا از پنل درگاه برگرداند و در پنل «رزروها» ثبت کند)",
        ref=r["public_id"]
    )
    audit.log(
        conn,
        "deposit.refund_due",
        "reservation",
        r["id"],
        {"amount": amount, "reason": reason, "refund_id": rid}
    )
    events.emit(
        conn,
        "reservation.refund_due",
        {"reservation_id": r["id"], "public_id": r["public_id"], "amount": amount, "refund_id": rid}
    )
    return rid

REFUND_METHODS = ("cash", "pos", "transfer", "gateway", "wallet")        # in person (cash / card reader / transfer) or through the gateway panel

@atomic
def refund_done(conn, refund_id, staff, method="gateway", cfg=None):
    """Mark a queued refund as returned (reference and note) and post it in the ledger."""
    if method not in REFUND_METHODS:
        raise PrepayError("روش برگشت وجه نامعتبر است.")
    if staff:
        shifts.require_open(conn, cfg, staff, method, PrepayError)
    with tx(conn):
        rf = conn.execute("SELECT * FROM reservation_refunds WHERE id=?", (refund_id,)).fetchone()
        if not rf or rf["status"] != "due":
            raise PrepayError("این برگشت وجه قبلاً انجام شده یا وجود ندارد.")
        r = conn.execute("SELECT * FROM reservations WHERE id=?", (rf["reservation_id"],)).fetchone()
        if not r:
            raise PrepayError("رزرو بازپرداخت پیدا نشد.")
        owner = conn.execute(
            "SELECT x.branch_id AS resource_branch,a.branch_id AS account_branch "
            "FROM reservations b JOIN resources x ON x.id=b.resource_id "
            "JOIN accounts a ON a.id=b.account_id WHERE b.id=?",
            (r["id"],)
        ).fetchone()
        if staff and staff["branch_id"] is not None:
            branch_id = staff["branch_id"]
            if (
                owner is None
                or owner["resource_branch"] not in (None, branch_id)
                or owner["account_branch"] not in (None, branch_id)
            ):
                raise PrepayError("این بازپرداخت متعلق به شعبهٔ دیگری است.")
        if method == "wallet":                                                  # given back as credit on the customer's own account instead of money
            from . import wallet
            wallet.credit_refund(
                conn,
                r["account_id"],
                rf["amount"],
                "reservation_refund",
                refund_id,
                note=f"reservation {r['public_id']}",
                branch_id=(
                    owner["resource_branch"] if owner and owner["resource_branch"] is not None
                    else owner["account_branch"] if owner else None
                )
            )
        conn.execute(
            "UPDATE reservation_refunds SET status='done',done_at=?,done_by=?,method=? WHERE id=?",
            (util.iso(), staff["id"] if staff else None, method, refund_id)
        )
        ledger.post_refund_done(conn, r, refund_id, rf["amount"], method)
        audit.log(
            conn,
            "deposit.refund_done",
            "reservation",
            r["id"],
            {"amount": rf["amount"], "refund_id": refund_id, "method": method}
        )
    return rf
