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

class DuplicateGatewayTransactionError(PaymentError):
    """Gateway transaction reference is already assigned to a different payment."""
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
# A start whose answer was lost is kept as a record for hours but is NOT a decision for the manager: the
# customer never saw its
# address, so nobody can have paid it. It joins the manager's queue / the health count only once something
# else flags it (for
# example a paid transaction the gateway lists). QUIET_START_SQL selects those quiet rows; its two parameters
# are both UNKNOWN_INITIATION.
QUIET_START_SQL = "(last_error=? AND review_reason LIKE ? || '%')"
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

__all__ = [name for name in globals() if not name.startswith('__')]
