"""Online payment orchestration.

Flow: start -> callback -> verify -> fulfil, with idempotent callbacks and reconciliation of stuck payments.

Life of one row in `payments` (the `status` column):

  initiated       the customer was sent to the bank. Until the gateway answers, the authority is the
                  placeholder 'pending:<claim>', so two taps can never open two gateway transactions.
  verifying       one caller (callback, worker or staff) holds the compare-and-set and asks the gateway.
  verify_pending  the gateway could not answer (network, temporary error): reconcile() retries it later
                  with a growing delay.
  verified        the gateway proved the money arrived; the subject (order, reservation, food order,
                  top-up) is fulfilled in the same write transaction, exactly once.
  failed          a definitive "not paid" answer, a staff rejection ('manual: ...') or our own timer
                  (last_error = 'expired unpaid'). An expired payment is still re-asked a few times,
                  because a customer may pay a minute before the page expires. A start whose gateway answer was
                  lost is also 'failed' (last_error = UNKNOWN_INITIATION), flagged and kept, never deleted: the
                  customer was never given that transaction's address, so nobody can pay it, and reconcile()
                  watches the gateway's paid-but-unverified list for it.

Rules that explain the code below:
  * The browser's Status=OK/NOK is only a hint. Only the gateway's verify answer moves money states,
    and the amount sent to verify always comes from our database.
  * An amount mismatch (code -50), or a payment that kept failing to verify, is never "failed"
    automatically: it is flagged `needs_review` and a person decides in /admin/payments/review.
  * A verified payment for a subject that was already paid is a duplicate: it stays verified and is
    flagged for a refund.
  * Every state change is a compare-and-set on the old status, so a stale gateway answer can never
    overwrite a newer decision.
"""
import logging
from datetime import timedelta
from .. import util, audit
from ..db import tx
from ..services import orders, prepay, food, wallet, guest
from ..services import reservations as resv
from .base import GatewayUnavailable, GatewayRejected
log = logging.getLogger("wifiyar.payments")

class PaymentError(Exception):
    pass
DEFINITIVE_REFUSALS = {-51, -54}           # payment failed / invalid authority: the money did not arrive for this order
# the bank holds a payment whose amount differs from ours: money MAY have moved - never "failed",
# always a human decides
AMOUNT_MISMATCH = -50

_SUBJECTS = {"order_id": "orders", "food_order_id": "food_orders", "wallet_topup_id": "wallet_topups"}   # fixed whitelist: used to build SQL identifiers
LIVE = ("initiated", "verify_pending", "verifying")
PLACEHOLDER = "pending:"          # authority of a start that is still talking to the gateway
EXPIRED_UNPAID = "expired unpaid"
# A start whose gateway answer never came back (timeout, dropped connection, worker stopped). The gateway
# MAY hold a transaction we never saw, but the customer was never given its address, so nobody can pay
# it. The row is kept (never deleted) as a failed, flagged record; it does not block a new attempt.
UNKNOWN_INITIATION = "gateway outcome unknown at start"
UNVERIFIED_LIST_LIMIT = 100        # the gateway returns at most the last 100 unverified payments: a full list may be cut off
UNKNOWN_CLOSE_AFTER_H = 6          # a flagged unknown start is closed after this long when the gateway's unverified list stays clean
BANK_SAID_UNPAID = "bank said unpaid (NOK callback while a check was running)"      # left on a payment that was being verified when the customer came back from the bank unpaid
# reconcile re-asks the gateway about an expired payment this many times (RECHECK_EVERY_MIN apart); a
# customer's own late callback always asks
EXPIRED_RECHECKS = 4
RECHECK_EVERY_MIN = 30
REVIEW_AFTER_ATTEMPTS = 20        # automatic attempts before a payment is handed to a human
STALE_VERIFYING_S = 90             # a payment 'verifying' for longer than this lost its worker (crash / restart): it goes back to verify_pending
REVIEW_RETRY_H = 6                # a payment flagged for review is still re-asked this often
def _claim_ttl(gw):
    """How long a start claim may live: the gateway's real timeout (connect + read can each take that long) plus a safety margin."""
    return int(2 * float(getattr(gw, "timeout", 12) or 12)) + 30

def _ask(gw, pay):
    """Ask the gateway about a payment. -> ("paid"|"unpaid"|"mismatch"|"unknown", vr|None).
    unpaid = a definitive refusal code only; mismatch = -50 (amount differs: money may have moved); a network error or any other code is "unknown"."""
    try:
        vr = gw.verify(pay["authority"], pay["amount"])
    except GatewayUnavailable:
        return "unknown", None
    if vr.ok:
        return "paid", vr
    if vr.code == AMOUNT_MISMATCH:
        return "mismatch", vr
    return ("unpaid" if vr.code in DEFINITIVE_REFUSALS else "unknown"), vr

# 30 s, 1 m, 2 m, 4 m, 8 m, then 10 m
def _backoff_s(attempts):
    """Retry delay in seconds: 30 doubling with each attempt, capped at 600 (10 minutes)."""
    return min(30 * 2 ** max(attempts - 1, 0), 600)
def _later_s(seconds):
    """ISO timestamp `seconds` from now."""
    return util.iso(util.now() + timedelta(seconds=seconds))

def _flag_review(conn, pay, reason, detail=None, next_hours=REVIEW_RETRY_H):
    """Hand a payment to a human: open item (needs_review=1) with a reason. Idempotent for the same reason."""
    with tx(conn):
        cur = conn.execute(
            "SELECT needs_review,review_reason FROM payments WHERE id=?", (pay["id"],)
        ).fetchone()
        # review_since: when it ENTERED the queue (a fresh cycle after a resolve starts again)
        now = util.iso()
        conn.execute(
            "UPDATE payments SET review_since=CASE WHEN needs_review=1 THEN COALESCE(review_since,?) ELSE ? END,needs_review=1,review_reason=?,next_check_at=?,updated_at=? WHERE id=?",
            (now, now, reason, _later(hours=next_hours), now, pay["id"])
        )
        if not (cur["needs_review"] and cur["review_reason"] == reason):
            audit.log(
                conn,
                "payment.needs_review",
                _kind(pay),
                _subject(conn, pay)["id"],
                {"authority": pay["authority"], "reason": reason, **(detail or {})}
            )
            log.error("payment %s needs manual review: %s", pay["id"], reason)

def _later(minutes=0, hours=0):
    """ISO timestamp `minutes` plus `hours` from now."""
    return util.iso(util.now() + timedelta(minutes=minutes, hours=hours))

def mark_unknown_initiation(conn, claim, why):
    """The start claim `claim` never learned what the gateway did. Keep the row as a failed, flagged record
    (never delete it, so a human and reconcile() can still look) and free the subject for a new attempt."""
    with tx(conn):
        pay = conn.execute(
            "SELECT * FROM payments WHERE authority=? AND status='initiated'", (claim,)
        ).fetchone()
        if not pay:
            return False
        now = util.iso()
        reason = f"{UNKNOWN_INITIATION}: {why}"[:300]
        conn.execute(
            "UPDATE payments SET status='failed',last_error=?,needs_review=1,review_reason=?,review_since=?,next_check_at=?,updated_at=? WHERE id=? AND status='initiated'",
            (UNKNOWN_INITIATION, reason, now, _later(minutes=RECHECK_EVERY_MIN), now, pay["id"])
        )
        try:
            audit.log(
                conn, "payment.initiation_unknown", _kind(pay), _subject(conn, pay)["id"], {"reason": reason}
            )
        except Exception:
            log.exception("could not audit the unknown start of payment %s", pay["id"])
        log.error("payment %s: %s", pay["id"], reason)
    return True

def _start(conn, cfg, gw, col, subject, description, mobile):
    """Atomic start. Under ONE write transaction we either find the live transaction of this subject or claim the subject with a placeholder
    payment row; only the claim holder talks to the gateway. Two concurrent requests can therefore never open two gateway transactions."""
    if gw is None:
        raise PaymentError("online payment is not configured")
    table = _SUBJECTS[col]
    claim = PLACEHOLDER + util.public_id("c_")
    now = util.iso()
    with tx(conn):
        cur = conn.execute(f"SELECT status FROM {table} WHERE id=?", (subject["id"],)).fetchone()          # re-read inside the lock: the caller's row may be stale
        if not cur or cur["status"] != "awaiting_payment":
            raise PaymentError("order is not awaiting payment")
        # A claim that is still 'initiated' belongs to a worker that may still be talking to the gateway:
        # never take it over (two live authorities for one subject). reconcile() turns an abandoned claim
        # into a flagged failed record, which no longer blocks a new attempt.
        live = conn.execute(
            f"SELECT * FROM payments WHERE {col}=? AND status IN ('initiated','verify_pending','verifying') ORDER BY id DESC",
            (subject["id"],)
        ).fetchone()
        if live:
            if live["authority"].startswith(PLACEHOLDER):
                raise PaymentError("payment is being started; try again in a moment")
            return gw.redirect_url(live["authority"])           # double-click / refresh: reuse the live transaction
        conn.execute(f"INSERT INTO payments({col},gateway,authority,amount,gateway_amount,status,created_at,updated_at) VALUES(?,?,?,?,?,'initiated',?,?)",
                     (subject["id"], gw.name, claim, subject["amount"],
                      gw.to_gateway_amount(subject["amount"]), now, now))
    try:
        res = gw.request(
            subject["public_id"],
            subject["amount"],
            description,
            f"{cfg.PUBLIC_BASE_URL}/payment/callback/{gw.name}",
            mobile
        )
    except GatewayRejected:
        # A definitive rejection means the gateway did not create an authority.
        with tx(conn):
            conn.execute("DELETE FROM payments WHERE authority=? AND status='initiated'", (claim,))
        raise
    except BaseException as exc:
        # A timeout/disconnect is ambiguous: the gateway may already hold a transaction. The customer was
        # never given its address, so it cannot be paid. Keep a flagged record (reconcile() watches the
        # gateway's list of paid-but-unverified payments for it) and let the customer try again.
        mark_unknown_initiation(conn, claim, str(exc) or type(exc).__name__)
        raise
    with tx(conn):
        n = conn.execute(
            "UPDATE payments SET authority=?,updated_at=? WHERE authority=? AND status='initiated'",
            (res.authority, util.iso(), claim)
        ).rowcount
        # the claim was swept (a gateway slower than expected): the customer is being sent to the bank, so the
        # real transaction MUST be recorded
        if n == 0:
            log.error(
                "start claim %s vanished before the gateway answered: recording authority %s anyway",
                claim,
                res.authority
            )
            conn.execute(f"INSERT INTO payments({col},gateway,authority,amount,gateway_amount,status,created_at,updated_at) VALUES(?,?,?,?,?,'initiated',?,?)",
                         (subject["id"], gw.name, res.authority, subject["amount"],
                          gw.to_gateway_amount(subject["amount"]), util.iso(), util.iso()))
        audit.log(
            conn,
            "payment.initiated",
            col[:-3],
            subject["id"],
            {"gateway": gw.name, "authority": res.authority, "amount": subject["amount"]}
        )
    return res.redirect_url

def start(conn, cfg, gw, order, mobile=None):
    """Create the gateway transaction for an awaiting_payment order. Returns redirect URL."""
    return _start(conn, cfg, gw, "order_id", order, f"WifiYar order {order['public_id']}", mobile)

def start_food(conn, cfg, gw, fo, mobile=None):
    """Gateway transaction for a café order awaiting payment. Returns the redirect URL (reuses a live transaction on refresh / double tap)."""
    return _start(conn, cfg, gw, "food_order_id", fo, f"Cafe order {fo['public_id']}", mobile)

def start_wallet(conn, cfg, gw, topup, mobile=None):
    """Gateway transaction for an online credit top-up."""
    return _start(conn, cfg, gw, "wallet_topup_id", topup, f"Credit top-up {topup['public_id']}", mobile)

def _kind(pay):
    """What a payment pays for: 'order', 'reservation', 'food_order', or 'wallet_topup' when none of the
    others is set."""
    return "order" if pay["order_id"] else "reservation" if pay[
        "reservation_id"
    ] else "food_order" if pay["food_order_id"] else "wallet_topup"
def _fail_subject(conn, pay, cfg=None, release_reservation=False):
    """Mark what a failed payment was paying for as failed; a held reservation is released only on a
    manager's reject (release_reservation), not on a gateway refusal."""
    if pay["reservation_id"]:
        # A manager's reject releases the held slot at once (he checked the bank panel: nothing arrived). A
        # gateway refusal does NOT: the customer who cancelled or
        # mistyped at the bank retries from the same booking inside the hold window, and pay_by / the sweep
        # close it if he never does.
        if not release_reservation:
            return
        # Same shape as a TTL expiry (note 'expired_payment'): if the bank later proves "paid", prepay.fulfil
        # reinstates it when the slot is still free.
        # Not while another payment of this booking is still in play (a second attempt, or money
        # already verified).
        r = conn.execute(
            "SELECT id,status,awaiting_payment FROM reservations WHERE id=?", (pay["reservation_id"],)
        ).fetchone()
        other = conn.execute(
            "SELECT 1 FROM payments WHERE reservation_id=? AND id!=? AND status IN ('initiated','verifying','verify_pending','verified')",
            (pay["reservation_id"], pay["id"])
        ).fetchone()
        if r and r["status"] == "pending" and r["awaiting_payment"] and not other and cfg is not None:
            resv.decide(
                conn,
                cfg,
                r["id"],
                "cancel",
                via="system",
                actor_name="سیستم (پرداخت ناموفق)",
                note="expired_payment"
            )
    elif pay["order_id"]:
        conn.execute(
            "UPDATE orders SET status='failed' WHERE id=? AND status='awaiting_payment'", (pay["order_id"],)
        )
    elif pay["food_order_id"]:
        conn.execute(
            "UPDATE food_orders SET status='failed' WHERE id=? AND status='awaiting_payment'",
            (pay["food_order_id"],)
        )
    elif pay["wallet_topup_id"]:
        conn.execute(
            "UPDATE wallet_topups SET status='failed' WHERE id=? AND status='awaiting_payment'",
            (pay["wallet_topup_id"],)
        )

def _revive_subject(conn, pay):
    """Undo a premature 'failed'/'expired' (legacy callback_failed rows, payments that arrive after the page expired) so a payment the gateway confirms can still be fulfilled.
    A reservation is deliberately NOT touched here: prepay.fulfil reinstates a booking cancelled as 'expired_payment' itself, and only when its slot is still free
    (reviving it here would skip that check and could double-book the slot)."""
    if pay["order_id"]:
        conn.execute(
            "UPDATE orders SET status='awaiting_payment' WHERE id=? AND status IN ('failed','expired')",
            (pay["order_id"],)
        )
    elif pay["food_order_id"]:
        conn.execute(
            "UPDATE food_orders SET status='awaiting_payment' WHERE id=? AND status IN ('failed','expired')",
            (pay["food_order_id"],)
        )
    elif pay["wallet_topup_id"]:
        conn.execute(
            "UPDATE wallet_topups SET status='awaiting_payment' WHERE id=? AND status IN ('failed','expired')",
            (pay["wallet_topup_id"],)
        )

def handle_callback(conn, cfg, gw, args):
    """Idempotent. Returns (state, order_row|None, newly_fulfilled) with state in success|failed|pending|unknown."""
    authority, flag = gw.parse_callback(args)
    pay = conn.execute(
        "SELECT * FROM payments WHERE gateway=? AND authority=?", (gw.name, authority)
    ).fetchone() if authority else None
    if not pay:
        return "unknown", None, False
    order = _subject(conn, pay)
    # replayed callback
    if pay["status"] == "verified":
        return "success", order, False
    if pay["status"] == "failed":
        # failed only because we gave up waiting: the bank may still say "paid"
        if pay["last_error"] == EXPIRED_UNPAID:
            return _recheck_expired(conn, cfg, gw, pay)
        if (pay["last_error"] or "").startswith("manual:"):
            # a human said "not paid". If the BANK now proves "paid" the proof wins (a wrongly rejected -50 or
            # a reject that raced the money); anything else stays rejected.
            kind, vr = _ask(gw, pay)
            if kind == "paid":
                return _verify_and_fulfil(conn, cfg, gw, pay, proof=vr)
        return "failed", order, False
    if not flag:
        # Status=NOK is only a hint carried in a browser URL (customer cancelled, or anyone can craft it):
        # never a final verdict.
        # Ask the gateway. Only a verified payment or a definitive refusal changes any state; otherwise
        # nothing is written
        # and reconcile()/TTL expiry decides later.
        log.info(
            "callback for payment %s carried Status=%r: confirming with gateway",
            pay["id"],
            args.get("Status")
        )
        kind, _vr = _ask(gw, pay)
        # the answer we already hold IS the verification: no second ask, no window for a racing reject
        if kind == "paid":
            return _verify_and_fulfil(conn, cfg, gw, pay, proof=_vr)
        # flags it for review (never "failed")
        if kind == "mismatch":
            return _verify_and_fulfil(conn, cfg, gw, pay)
        # Only a definitive "not paid" is shown as failed; a gateway that merely could not answer must not
        # tell a customer who may have paid that it failed.
        if kind == "unpaid":
            if not _park_unpaid(conn, pay, order):
                # A check of this payment is running right now: it keeps the final word (it may still find
                # money), so the customer is told "pending". But the bank has just said
                # "not paid", so leave a mark: if that running check ends without a verdict, _retry_later
                # closes the dead Authority instead of keeping it alive.
                with tx(conn):
                    conn.execute(
                        "UPDATE payments SET last_error=? WHERE id=? AND status='verifying'",
                        (BANK_SAID_UNPAID, pay["id"])
                    )
                # a concurrent verification / a manager owns this payment now: report what it really is, not
                # our stale answer
                return _settled(conn, pay)
            return "failed", order, False
        return "pending", order, False
    return _verify_and_fulfil(conn, cfg, gw, pay)

def _settled(conn, pay):
    """What really happened to this payment while we were talking to the gateway: a stale gateway answer must never overwrite a newer decision
    (a manager's accept/reject, a concurrent verification). -> (state, subject, False)."""
    cur = conn.execute("SELECT status FROM payments WHERE id=?", (pay["id"],)).fetchone()["status"]
    return (
        "success" if cur == "verified" else "failed" if cur == "failed" else "pending"
    ), _subject(conn, pay), False

def _park_unpaid(conn, pay, order):
    """The bank said "not paid" to a Status=NOK callback (customer cancelled at the bank). Close THIS gateway transaction so a new purchase gets a fresh
    Authority instead of the dead one, but exactly like a TTL expiry: it stays re-checkable (a late or forged-NOK-while-paying case still gets found by
    _recheck_expired) and the order is NOT failed - the customer may try again from the same order."""
    with tx(conn):
        # verify_pending too: an earlier transient error parked it there, and a dead Authority must not keep
        # coming back until the attempts run out.
        # A payment waiting for a human is closed as well (the bank now says definitively "not paid");
        # needs_review is cleared because nothing is left to decide.
        n = conn.execute("UPDATE payments SET status='failed',last_error=?,next_check_at=?,needs_review=0,review_reason=NULL,updated_at=? WHERE id=? AND status IN ('initiated','callback_failed','verify_pending')",
                         (EXPIRED_UNPAID, _later(minutes=RECHECK_EVERY_MIN), util.iso(), pay["id"])).rowcount
        if n:
            audit.log(
                conn,
                "payment.cancelled_at_bank",
                _kind(pay),
                order["id"],
                {"authority": pay["authority"], "payment_id": pay["id"]}
            )
    return n

def _subject(conn, pay):
    """The thing being paid for: an order (internet/credit sale) or a reservation (prepayment)."""
    if pay["reservation_id"]:
        return conn.execute("SELECT * FROM reservations WHERE id=?", (pay["reservation_id"],)).fetchone()
    if pay["food_order_id"]:
        return conn.execute("SELECT * FROM food_orders WHERE id=?", (pay["food_order_id"],)).fetchone()
    if pay["wallet_topup_id"]:
        return conn.execute("SELECT * FROM wallet_topups WHERE id=?", (pay["wallet_topup_id"],)).fetchone()
    return conn.execute("SELECT * FROM orders WHERE id=?", (pay["order_id"],)).fetchone()

def _retry_later(conn, pay, error, scheduled):
    """Transient trouble: keep the payment retryable and (for worker checks) record WHEN the next try is due, so a gateway outage is not hammered every tick.
    Compare-and-set on 'verifying': if a manager decided meanwhile (or another worker finished), the old gateway answer changes nothing. -> rows changed."""
    cur = conn.execute("SELECT attempts,last_error FROM payments WHERE id=?", (pay["id"],)).fetchone()
    att = cur["attempts"]
    # the bank itself said "not paid" a moment ago and this check got no verdict: close it like a TTL expiry
    # (still re-checkable)
    if cur["last_error"] == BANK_SAID_UNPAID:
        with tx(conn):
            n = conn.execute(
                "UPDATE payments SET status='failed',last_error=?,next_check_at=?,needs_review=0,review_reason=NULL,updated_at=? WHERE id=? AND status='verifying'",
                (EXPIRED_UNPAID, _later(minutes=RECHECK_EVERY_MIN), util.iso(), pay["id"])
            ).rowcount
            if n:
                audit.log(
                    conn,
                    "payment.cancelled_at_bank",
                    _kind(pay),
                    (_subject(conn, pay) or {"id": None})["id"],
                    {"authority": pay["authority"], "payment_id": pay["id"]}
                )
        return n
    nxt = _later_s(_backoff_s(att)) if scheduled else None
    if nxt:
        return conn.execute(
            "UPDATE payments SET status='verify_pending',last_error=?,updated_at=?,next_check_at=? WHERE id=? AND status='verifying'",
            (error, util.iso(), nxt, pay["id"])
        ).rowcount
    return conn.execute(
        "UPDATE payments SET status='verify_pending',last_error=?,updated_at=? WHERE id=? AND status='verifying'",
        (error, util.iso(), pay["id"])
    ).rowcount

def _verify_and_fulfil(conn, cfg, gw, pay, scheduled=False, proof=None):
    """Verify one payment (compare-and-set so only one caller verifies at a time) and fulfil it; returns
    (outcome, subject, flag) with outcome 'success', 'pending' or 'failed'."""
    # compare-and-set so concurrent callbacks/reconcilers never verify twice at the same time.
    # Only the worker's scheduled checks consume the automatic-attempt budget; a customer reloading the return
    # page never does.
    with tx(conn):
        n = conn.execute(
            "UPDATE payments SET status='verifying',attempts=attempts+?,updated_at=? WHERE id=? AND status IN ('initiated','verify_pending','callback_failed')",
            (1 if scheduled else 0, util.iso(), pay["id"])
        ).rowcount
        if n and pay["status"] == "callback_failed":
            _revive_subject(conn, pay)
        if not n and proof is not None:
            # The gateway has ALREADY answered "paid" (the caller passes that answer as `proof`). If a
            # manager's reject landed between that answer
            # and now, the money is real: proof wins over the human belief - never lose a verified payment to
            # the order of two writes.
            n = conn.execute(
                "UPDATE payments SET status='verifying',updated_at=? WHERE id=? AND status='failed' AND last_error LIKE 'manual:%'",
                (util.iso(), pay["id"])
            ).rowcount
            if n:
                _revive_subject(conn, pay)
                audit.log(
                    conn,
                    "payment.proof_over_reject",
                    _kind(pay),
                    _subject(conn, pay)["id"],
                    {"authority": pay["authority"], "payment_id": pay["id"]}
                )
    order = _subject(conn, pay)
    if n == 0:
        cur = conn.execute("SELECT status FROM payments WHERE id=?", (pay["id"],)).fetchone()["status"]
        return ("success" if cur == "verified" else "pending"), order, False
    try:
        vr = proof if proof is not None else gw.verify(pay["authority"], pay["amount"])   # amount comes from OUR database, never from the callback URL
    except GatewayUnavailable as e:
        if not _retry_later(conn, pay, str(e), scheduled):
            return _settled(conn, pay)
        return "pending", order, False
    if not vr.ok and vr.code == AMOUNT_MISMATCH:
        with tx(conn):
            n = conn.execute(
                "UPDATE payments SET status='verify_pending',last_error=?,updated_at=? WHERE id=? AND status='verifying'",
                (f"{vr.code}: {vr.message}", util.iso(), pay["id"])
            ).rowcount
            if n:
                _flag_review(
                    conn,
                    pay,
                    f"amount mismatch at the gateway ({vr.code}): check the bank panel, then accept or reject",
                    {"code": vr.code, "message": vr.message, "our_amount": pay["amount"]}
                )
        return ("pending", order, False) if n else _settled(conn, pay)
    if not vr.ok and vr.code not in DEFINITIVE_REFUSALS:
        # anything else (merchant/IP/validation/rate-limit/unexpected errors) says nothing about whether the
        # customer paid: keep it
        # retryable (verify is idempotent at the gateway). A paid customer must never be turned into 'failed'
        # by a transient error.
        if not _retry_later(conn, pay, f"{vr.code}: {vr.message}", scheduled):
            return _settled(conn, pay)
        log.warning("verify of payment %s answered %s (%s): will retry", pay["id"], vr.code, vr.message)
        return "pending", order, False
    if not vr.ok:
        with tx(conn):
            n = conn.execute(
                "UPDATE payments SET status='failed',last_error=?,updated_at=?,needs_review=0,review_reason=NULL,next_check_at=NULL WHERE id=? AND status='verifying'",
                (f"{vr.code}: {vr.message}", util.iso(), pay["id"])
            ).rowcount
            # only if nobody decided meanwhile: a manager's accepted payment must never be turned into
            # 'failed' by an old gateway answer
            if n:
                _fail_subject(conn, pay, cfg)
                audit.log(
                    conn,
                    "payment.verify_failed",
                    _kind(pay),
                    order["id"],
                    {"authority": pay["authority"], "code": vr.code, "message": vr.message}
                )
        return ("failed", _subject(conn, pay), False) if n else _settled(conn, pay)
    return _finish_paid(conn, cfg, pay, order, vr.ref_id, vr.card_pan, vr.already_verified)

def _finish_paid(conn, cfg, pay, order, ref_id, card_pan, already_verified=False, manual=None):
    """The money is confirmed (by the gateway, or by a staff member who checked the bank panel: `manual`). Mark verified and fulfil the subject.
    If the subject was already paid some other way, this payment is a duplicate: it stays verified but is handed to a human to refund."""
    with tx(conn):
        prev = conn.execute("SELECT status FROM payments WHERE id=?", (pay["id"],)).fetchone()      # re-read INSIDE the write lock: `pay` may be a stale copy
        # a worker / a second click already settled it: never fulfil (or post the ledger) twice
        if prev and prev["status"] == "verified":
            return "success", _subject(conn, pay), False
        # a reject raced a gateway-confirmed payment: the money is real, the gateway proof wins
        if prev and prev["status"] == "failed":
            _revive_subject(conn, pay)
        try:
            n = conn.execute("UPDATE payments SET status='verified',transaction_id=?,card_pan=?,verified_at=?,updated_at=?,last_error=NULL,needs_review=0,review_reason=NULL,next_check_at=NULL WHERE id=? AND status!='verified'",
                             (ref_id, card_pan, util.iso(), util.iso(), pay["id"])).rowcount
        except Exception as e:
            if "UNIQUE" in str(e):
                raise PaymentError("duplicate gateway transaction id") from e
            raise
        if n == 0:
            return "success", _subject(conn, pay), False
        if pay["reservation_id"]:
            o = prepay.fulfil(
                conn, cfg, conn.execute("SELECT * FROM payments WHERE id=?", (pay["id"],)).fetchone()
            )
            did = True
        elif pay["food_order_id"]:
            o, did = food.fulfil(
                conn, cfg, conn.execute("SELECT * FROM payments WHERE id=?", (pay["id"],)).fetchone()
            )
        elif pay["wallet_topup_id"]:
            o, did = wallet.fulfil_topup(
                conn, cfg, conn.execute("SELECT * FROM payments WHERE id=?", (pay["id"],)).fetchone()
            )
        else:
            o, did, delivered = orders.fulfil(conn, cfg, order["id"])
            # a guest purchase: keep the code (encrypted) for the paying device
            if did and o["kind"] == "token" and o["channel"] == "online":
                guest.stash_code(conn, cfg, o, delivered)
        detail = {
            "authority": pay["authority"],
            "transaction_id": ref_id,
            "fulfilled_now": did,
            "already_verified": already_verified
        }
        if manual:
            detail["manual"] = manual
        audit.log(conn, "payment.verified", _kind(pay), order["id"], detail)
        if not did:      # money arrived for something that was already paid: a duplicate payment
            conn.execute(
                "UPDATE payments SET review_since=CASE WHEN needs_review=1 THEN COALESCE(review_since,?) ELSE ? END,needs_review=1,review_reason=?,next_check_at=NULL WHERE id=?",
                (
                    util.iso(),
                    util.iso(),
                    "duplicate payment: the order was already paid - refund this one at the gateway, then mark it handled",
                    pay["id"]
                )
            )
            audit.log(
                conn,
                "payment.duplicate",
                _kind(pay),
                order["id"],
                {"authority": pay["authority"], "amount": pay["amount"], "transaction_id": ref_id}
            )
            log.error(
                "payment %s is a DUPLICATE for %s %s: needs a refund", pay["id"], _kind(pay), order["id"]
            )
    return "success", o, did

def reconcile(conn, cfg, gw):
    """Re-verify payments stuck in verifying/verify_pending, and old 'initiated' ones whose callback never arrived (verify is idempotent
    at the gateway, so a paid-but-lost callback still gets fulfilled). Expire what is definitively unpaid; re-ask about payments that were only
    expired by our own timer; flag payments the gateway cannot settle for a human. Returns counts."""
    now = util.now()
    out = {"verified": 0, "failed": 0, "retry": 0, "needs_review": 0}
    stale_verifying = util.iso(now - timedelta(seconds=STALE_VERIFYING_S))
    for stale in conn.execute(
        "SELECT authority FROM payments WHERE gateway=? AND status='initiated' AND authority LIKE 'pending:%' AND created_at<?",
        (gw.name, util.iso(now - timedelta(seconds=_claim_ttl(gw))))
    ).fetchall():
        mark_unknown_initiation(
            conn, stale["authority"], "the start was abandoned before the gateway answered"
        )
    # out of automatic attempts: keep it OUT of silence - flag it (health shows it, the order is not expired
    # while the money is in doubt)
    with tx(conn):
        for p in conn.execute(
            "SELECT * FROM payments WHERE gateway=? AND needs_review=0 AND attempts>=? AND status IN ('verify_pending','verifying')",
            (gw.name, REVIEW_AFTER_ATTEMPTS)
        ).fetchall():
            conn.execute("UPDATE payments SET status='verify_pending' WHERE id=?", (p["id"],))
            _flag_review(
                conn,
                p,
                "out of automatic attempts",
                {"attempts": p["attempts"], "last_error": p["last_error"]}
            )
            out["needs_review"] += 1
    rows = conn.execute("""SELECT * FROM payments WHERE gateway=? AND authority NOT LIKE 'pending:%' AND (
        (needs_review=0 AND attempts<? AND (
            (status='verify_pending' AND (next_check_at IS NULL OR next_check_at<=?))
            OR (status='verifying' AND updated_at<?)
            OR (status IN ('initiated','callback_failed') AND created_at<? AND (next_check_at IS NULL OR next_check_at<=?))))
        OR (needs_review=1 AND ((status='verify_pending' AND (next_check_at IS NULL OR next_check_at<=?)) OR (status='verifying' AND updated_at<?))))""",
        (gw.name, REVIEW_AFTER_ATTEMPTS, util.iso(now), stale_verifying,
         util.iso(now - timedelta(minutes=3)), util.iso(now), util.iso(now), stale_verifying)).fetchall()
    for p in rows:
        if p["status"] == "verifying":
            conn.execute(
                "UPDATE payments SET status='verify_pending' WHERE id=? AND status='verifying'", (p["id"],)
            )
        try:
            state, o, did = _verify_and_fulfil_soft(
                conn,
                cfg,
                gw,
                conn.execute("SELECT * FROM payments WHERE id=?", (p["id"],)).fetchone(),
                scheduled=True
            )
        except Exception:
            log.exception("reconcile failed for payment %s", p["id"])
            out["retry"] += 1
            continue
        if p["needs_review"]:
            conn.execute(
                "UPDATE payments SET next_check_at=? WHERE id=? AND needs_review=1 AND status='verify_pending'",
                (_later(hours=REVIEW_RETRY_H), p["id"])
            )
        out["verified" if state == "success" else "failed" if state == "failed" else "retry"] += 1
    _check_unknown_initiations(conn, cfg, gw, now)
    expired = conn.execute("""SELECT * FROM payments WHERE gateway=? AND status='failed' AND last_error=? AND next_check_at IS NOT NULL AND next_check_at<=?
                              AND (needs_review=1 OR created_at>?)""", (gw.name, EXPIRED_UNPAID, util.iso(now), util.iso(now - timedelta(hours=24)))).fetchall()
    for p in expired:
        try:
            state, o, did = _recheck_expired(conn, cfg, gw, p, scheduled=True)
        except Exception:
            log.exception("expired re-check failed for payment %s", p["id"])
            out["retry"] += 1
            continue
        if state == "success":
            out["verified"] += 1
    ttl = util.iso(now - timedelta(minutes=cfg.PAYMENT_PENDING_TTL_MIN))
    with tx(conn):
        conn.execute(
            "UPDATE orders SET status='expired' WHERE status='awaiting_payment' AND created_at<? AND id NOT IN (SELECT order_id FROM payments WHERE order_id IS NOT NULL AND status IN ('verifying','verify_pending','verified'))",
            (ttl,)
        )
        conn.execute(
            "UPDATE food_orders SET status='expired' WHERE status='awaiting_payment' AND created_at<? AND id NOT IN (SELECT food_order_id FROM payments WHERE food_order_id IS NOT NULL AND status IN ('verifying','verify_pending','verified'))",
            (ttl,)
        )
        conn.execute(
            "UPDATE wallet_topups SET status='expired' WHERE status='awaiting_payment' AND created_at<? AND id NOT IN (SELECT wallet_topup_id FROM payments WHERE wallet_topup_id IS NOT NULL AND status IN ('verifying','verify_pending','verified'))",
            (ttl,)
        )
        conn.execute(
            "UPDATE payments SET status='failed',last_error=?,updated_at=?,next_check_at=? WHERE status IN ('initiated','callback_failed') AND created_at<?",
            (EXPIRED_UNPAID, util.iso(), _later(minutes=RECHECK_EVERY_MIN), ttl)
        )
    try:
        resv.expire_unpaid(conn, cfg)      # the same single rule as the worker's sweep (money in doubt keeps the hold)
    except Exception:
        log.exception("could not expire the unpaid reservations")
    return out

def _check_unknown_initiations(conn, cfg, gw, now):
    """Safety net for starts whose answer was lost. Ask the gateway for its paid-but-unverified payments:
      * an authority we have no row for, with exactly one open unknown start of the same amount and OUR callback URL,
        is that start: the row takes the authority and the normal late-payment check verifies and fulfils it;
      * any other unknown paid authority that could be one of our starts is handed to a human (never guessed);
      * an unknown start that stays clean for UNKNOWN_CLOSE_AFTER_H hours is closed (nothing can ever pay it).
    The list is only fetched while an unknown start is waiting, and an unreachable gateway never closes anything."""
    due = conn.execute(
        "SELECT * FROM payments WHERE gateway=? AND status='failed' AND last_error=? AND needs_review=1 AND next_check_at IS NOT NULL AND next_check_at<=?",
        (gw.name, UNKNOWN_INITIATION, util.iso(now))
    ).fetchall()
    if not due:
        return
    try:
        listed = gw.unverified()
    except GatewayUnavailable:
        listed = False                         # cannot look: ask again soon, close nothing
    except Exception:
        log.exception("could not read the gateway's unverified payments")
        listed = False
    if listed is False:
        with tx(conn):
            for p in due:
                conn.execute(
                    "UPDATE payments SET next_check_at=? WHERE id=?",
                    (_later(minutes=RECHECK_EVERY_MIN), p["id"])
                )
        return
    handled = set()
    callback = f"{cfg.PUBLIC_BASE_URL}/payment/callback/{gw.name}".rstrip("/")
    for item in listed or []:
        authority = item.get("authority")
        if not authority or conn.execute("SELECT 1 FROM payments WHERE authority=?", (authority,)).fetchone():
            continue
        same_amount = [p for p in due if p["gateway_amount"] == item.get("amount")]
        if not same_amount:
            log.warning(
                "unverified gateway payment %s matches no unknown start (not ours, or already settled)",
                authority
            )
            continue
        if len(same_amount) == 1 and (item.get("callback_url") or "").rstrip("/") == callback:
            p = same_amount[0]
            with tx(conn):
                n = conn.execute(
                    "UPDATE payments SET authority=?,last_error=?,review_reason=?,next_check_at=?,updated_at=? WHERE id=? AND status='failed' AND last_error=? AND authority=?",
                    (authority, EXPIRED_UNPAID, "a paid authority was found for a start whose answer was lost: verifying",
                     util.iso(now), util.iso(), p["id"], UNKNOWN_INITIATION, p["authority"])
                ).rowcount
                if n:
                    audit.log(
                        conn,
                        "payment.initiation_found",
                        _kind(p),
                        _subject(conn, p)["id"],
                        {"authority": authority, "payment_id": p["id"]}
                    )
                    log.error(
                        "payment %s: its lost start was found at the gateway as %s, paid", p["id"], authority
                    )
            handled.add(p["id"])
        else:
            for p in same_amount:
                _flag_review(
                    conn,
                    p,
                    f"the gateway lists a paid, unverified payment {authority} of this amount; it may belong to this lost start: check the bank panel",
                    {"unknown_authority": authority}
                )
                handled.add(p["id"])
    with tx(conn):
        for p in due:
            if p["id"] in handled:
                continue
            age = now - util.parse(p["created_at"])
            if age >= timedelta(hours=UNKNOWN_CLOSE_AFTER_H) and len(listed or []) < UNVERIFIED_LIST_LIMIT:
                conn.execute(
                    "UPDATE payments SET needs_review=0,review_reason=NULL,review_since=NULL,next_check_at=NULL,updated_at=? WHERE id=? AND last_error=?",
                    (util.iso(), p["id"], UNKNOWN_INITIATION)
                )
                audit.log(
                    conn, "payment.initiation_closed", _kind(p), _subject(conn, p)["id"], {"payment_id": p["id"]}
                )
            else:
                conn.execute(
                    "UPDATE payments SET next_check_at=? WHERE id=?",
                    (_later(minutes=RECHECK_EVERY_MIN), p["id"])
                )

def _recheck_expired(conn, cfg, gw, pay, scheduled=False):
    """A payment we marked failed only because the page expired. Ask the gateway again: if the customer did pay (late), revive the payment and its
    subject and fulfil. Only the worker's scheduled checks touch the retry bookkeeping (a customer's own callback must not burn attempts); after
    EXPIRED_RECHECKS answers that were not a definitive "unpaid" the payment is flagged for a human (needs_review) and re-asked every REVIEW_RETRY_H."""
    kind, vr = _ask(gw, pay)
    if kind == "paid":
        with tx(conn):
            n = conn.execute("UPDATE payments SET status='verify_pending',last_error='late payment found after expiry',needs_review=0,review_since=NULL,next_check_at=NULL,updated_at=? WHERE id=? AND status='failed' AND last_error=?",
                             (util.iso(), pay["id"], EXPIRED_UNPAID)).rowcount
            if n:
                _revive_subject(conn, pay)
        return _verify_and_fulfil(
            conn,
            cfg,
            gw,
            conn.execute("SELECT * FROM payments WHERE id=?", (pay["id"],)).fetchone(),
            proof=vr
        )
    # the bank holds a payment of a different amount for this authority: money may have moved,
    # so a human decides
    if kind == "mismatch":
        _flag_review(
            conn,
            pay,
            f"late payment with an amount mismatch ({vr.code}): check the bank panel, then accept or reject",
            {"code": vr.code, "our_amount": pay["amount"]}
        )
        return "pending", _subject(conn, pay), False
    if scheduled:
        with tx(conn):
            cur = conn.execute(
                "SELECT attempts,needs_review FROM payments WHERE id=?", (pay["id"],)
            ).fetchone()
            att = cur["attempts"] + 1
            review = cur["needs_review"]
            if kind == "unpaid":      # the bank says it was not paid
                if att >= EXPIRED_RECHECKS or review:
                    nxt, review = None, 0           # settled: stop asking, nothing to review
                    conn.execute("UPDATE payments SET review_reason=NULL WHERE id=?", (pay["id"],))
                else:
                    nxt = _later(minutes=RECHECK_EVERY_MIN)
            else:                     # no usable answer (bank unreachable / temporary error code): never conclude "unpaid" from it
                if review:
                    nxt = _later(hours=REVIEW_RETRY_H)
                elif att >= EXPIRED_RECHECKS:
                    review, nxt = 1, _later(hours=REVIEW_RETRY_H)
                    conn.execute(
                        "UPDATE payments SET review_reason=? WHERE id=?",
                        (f"expired payment: {att} checks without a verdict from the gateway", pay["id"])
                    )
                    audit.log(
                        conn,
                        "payment.needs_review",
                        _kind(pay),
                        _subject(conn, pay)["id"],
                        {
                            "authority": pay["authority"],
                            "attempts": att,
                            "answer": (vr.code if vr else "gateway unreachable"),
                            "expired": True
                        }
                    )
                    log.error(
                        "expired payment %s needs manual review: %s answers without a verdict", pay["id"], att
                    )
                else:
                    nxt = _later(minutes=RECHECK_EVERY_MIN)
            # review_since: when it ENTERED the queue. This path flags payments too, so it must set the clock
            # (health's "waiting for a human" alarm reads it;
            # updated_at is refreshed by every re-check and would hide the waiting time forever).
            conn.execute(
                "UPDATE payments SET attempts=?,needs_review=?,next_check_at=?,updated_at=?,review_since=CASE WHEN ?=1 THEN COALESCE(review_since,?) ELSE NULL END WHERE id=?",
                (att, review, nxt, util.iso(), review, util.iso(), pay["id"])
            )
    elif kind != "paid":
        # a manager's manual re-check cleared next_check_at; without a verdict nothing must be left
        # unscheduled or the worker never looks at it again
        with tx(conn):
            conn.execute("UPDATE payments SET next_check_at=?,updated_at=? WHERE id=? AND status='failed' AND last_error=? AND needs_review=1 AND next_check_at IS NULL",
                         (_later(hours=REVIEW_RETRY_H) if kind != "unpaid" else _later(minutes=RECHECK_EVERY_MIN),
                          util.iso(), pay["id"], EXPIRED_UNPAID))
    return ("failed" if kind == "unpaid" else "pending"), _subject(conn, pay), False

def _verify_and_fulfil_soft(conn, cfg, gw, pay, scheduled=False):
    """Like _verify_and_fulfil, but a gateway refusal on an *initiated* (maybe never paid) payment is not final yet."""
    if pay["status"] in ("initiated", "callback_failed"):
        kind, vr = _ask(gw, pay)
        if kind == "mismatch":
            # same as the customer-callback path: out of 'initiated' so the TTL sweep cannot fail it nor
            # expire its order, and the review queue keeps re-asking
            with tx(conn):
                conn.execute(
                    "UPDATE payments SET status='verify_pending',last_error=?,updated_at=? WHERE id=? AND status IN ('initiated','callback_failed')",
                    (f"{vr.code}: {vr.message}", util.iso(), pay["id"])
                )
                _flag_review(
                    conn,
                    pay,
                    f"amount mismatch at the gateway ({vr.code}): check the bank panel, then accept or reject",
                    {"code": vr.code, "message": vr.message, "our_amount": pay["amount"]}
                )
            return "pending", None, False
        if kind != "paid":      # not paid (yet) or no usable answer; TTL expiry closes it. Do not ask again every tick.
            if scheduled:
                conn.execute(
                    "UPDATE payments SET next_check_at=? WHERE id=?",
                    (_later(minutes=2) if kind == "unpaid" else _later_s(60), pay["id"])
                )
            return "pending", None, False
    return _verify_and_fulfil(conn, cfg, gw, pay, scheduled)


# ---------------------------------------------------------------- staff: payments waiting for a human
def review_list(conn):
    """Open items: payments with needs_review=1, newest first, with the subject's public id."""
    rows = conn.execute("SELECT * FROM payments WHERE needs_review=1 ORDER BY id DESC").fetchall()
    out = []
    for p in rows:
        try:
            sub = _subject(conn, p)
        except Exception:
            sub = None
        out.append({"id": p["id"], "kind": _kind(p), "subject_id": sub["id"] if sub else None,
            "subject": (sub["public_id"] if sub and "public_id" in sub.keys() else None),
            "subject_status": (sub["status"] if sub and "status" in sub.keys() else None),
                    "amount": p["amount"], "status": p["status"], "reason": p["review_reason"],
                    "last_error": p["last_error"], "attempts": p["attempts"],
                    "authority": p["authority"], "transaction_id": p["transaction_id"],
                    "created_at": p["created_at"], "next_check_at": p["next_check_at"]})
    return out

def review_resolve(conn, cfg, gw, pid, action, note):
    """A human decides. Every action needs a written note and is audited with the staff member (audit.log picks up the request's actor).
    retry   - ask the gateway again right now
    accept  - staff checked the bank panel and the money arrived: record it as paid and fulfil (no gateway proof, hence the note)
    reject  - staff checked the bank panel and nothing arrived: close the payment as failed
    handled - (verified duplicates) the extra payment was refunded at the gateway: close the item
    Returns a short result string."""
    note = (note or "").strip()
    if action not in ("retry", "accept", "reject", "handled"):
        raise PaymentError("unknown action")
    if action != "retry" and len(note) < 3:
        raise PaymentError("a note is required")
    if action == "retry":      # talks to the gateway, so it cannot hold the write lock; every state change below it is a compare-and-set
        pay = conn.execute("SELECT * FROM payments WHERE id=? AND needs_review=1", (pid,)).fetchone()
        if not pay:
            raise PaymentError("this payment is not waiting for review")
        if pay["status"] == "verified":
            raise PaymentError(
                "this payment is already verified; use 'handled' once the duplicate is refunded"
            )
        if gw is None:
            raise PaymentError("online payment is not configured")
        order = _subject(conn, pay)
        if pay["status"] == "failed" and pay["last_error"] == UNKNOWN_INITIATION:
            # A lost start has no gateway authority to verify (its 'pending:' claim was never a real
            # one): ask the gateway's unverified list right now and keep the record scheduled, so the
            # automatic check goes on.
            with tx(conn):
                conn.execute(
                    "UPDATE payments SET next_check_at=? WHERE id=? AND status='failed' AND last_error=?",
                    (util.iso(), pid, UNKNOWN_INITIATION)
                )
                audit.log(
                    conn, "payment.review_retry", _kind(pay), order["id"], {"payment_id": pid, "note": note}
                )
            _check_unknown_initiations(conn, cfg, gw, util.now())
            return "pending"
        with tx(conn):
            conn.execute("UPDATE payments SET next_check_at=NULL WHERE id=?", (pid,))
            # 'verifying' that nobody has touched for a while = its worker died mid-call: put it back so the
            # check below can really run (compare-and-set on time)
            conn.execute(
                "UPDATE payments SET status='verify_pending' WHERE id=? AND status='verifying' AND updated_at<?",
                (pid, util.iso(util.now() - timedelta(seconds=STALE_VERIFYING_S)))
            )
        pay = conn.execute("SELECT * FROM payments WHERE id=?", (pid,)).fetchone()
        if pay["status"] == "verifying":      # another check is running right now: not a second one on top of it
            wait = max(
                1, STALE_VERIFYING_S - int((util.now() - util.parse(pay["updated_at"])).total_seconds())
            )
            raise PaymentError(
                f"یک استعلام برای این پرداخت هم‌اکنون در حال انجام است؛ حدود {wait} ثانیه دیگر دوباره امتحان کنید."
            )
        audit.log(conn, "payment.review_retry", _kind(pay), order["id"], {"payment_id": pid, "note": note})
        if pay["status"] == "failed":
            state, _o, _d = _recheck_expired(conn, cfg, gw, pay)
        else:
            state, _o, _d = _verify_and_fulfil(conn, cfg, gw, pay)
        return state
    # read, decide and write under ONE lock: two clicks, or a click racing the worker, can never both act on
    # the same open item
    with tx(conn):
        pay = conn.execute("SELECT * FROM payments WHERE id=? AND needs_review=1", (pid,)).fetchone()
        if not pay:
            raise PaymentError("this payment is not waiting for review (it may have just been handled)")
        order = _subject(conn, pay)
        if action == "handled":
            if pay["status"] != "verified":
                raise PaymentError("only verified (duplicate) payments are closed this way")
            conn.execute("UPDATE payments SET needs_review=0,review_reason=NULL WHERE id=?", (pid,))
            audit.log(
                conn, "payment.review_handled", _kind(pay), order["id"], {"payment_id": pid, "note": note}
            )
            return "closed"
        if pay["status"] == "verified":
            raise PaymentError(
                "this payment is already verified; use 'handled' once the duplicate is refunded"
            )
        if action == "reject":
            n = conn.execute(
                "UPDATE payments SET status='failed',last_error=?,needs_review=0,review_reason=NULL,next_check_at=NULL,updated_at=? WHERE id=? AND needs_review=1 AND status!='verified'",
                (f"manual: not paid - {note}"[:300], util.iso(), pid)
            ).rowcount
            if not n:
                raise PaymentError("this payment changed while you were deciding; reload the page")
            _fail_subject(conn, pay, cfg, release_reservation=True)
            audit.log(
                conn, "payment.review_rejected", _kind(pay), order["id"], {"payment_id": pid, "note": note}
            )
            return "rejected"
        # accept: the bank panel shows the money. Bring a failed/expired subject back so it can be fulfilled,
        # then fulfil exactly like a verified payment.
        n = conn.execute(
            "UPDATE payments SET status='verifying',updated_at=? WHERE id=? AND needs_review=1 AND status IN ('verify_pending','verifying','failed','initiated','callback_failed')",
            (util.iso(), pid)
        ).rowcount
        if not n:
            raise PaymentError("this payment changed while you were deciding; reload the page")
        _revive_subject(conn, pay)
        audit.log(
            conn,
            "payment.review_accepted",
            _kind(pay),
            order["id"],
            {"payment_id": pid, "note": note, "amount": pay["amount"]}
        )
        state, _o, did = _finish_paid(conn, cfg, pay, order, None, None, False, manual=note)
    return "accepted" if did else "accepted (duplicate: already paid)"
