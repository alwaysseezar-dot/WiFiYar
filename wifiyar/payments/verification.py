"""Gateway callbacks, verification and fulfilment."""
import sqlite3
from .common import *
from .common import DuplicateGatewayTransactionError
from .. import security

def _ask_current(gw, pay):
    """Use the facade hook so existing callers can instrument payment verification."""
    from . import service
    return service._ask(gw, pay)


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
    # Every path below may ask the gateway (a verify POST that can pin a thread for seconds). The
    # return URL is just a URL: a refresh loop, or anyone who learned an Authority, must not turn
    # into one gateway verify per hit. Bound browser-path asks per payment (keyed by the numeric
    # payment id, never the Authority); the worker's own reconcile schedule does not pass through
    # here and is unaffected, and a terminal failure below still answers without asking.
    may_ask = security.rate_limits(conn, ((f"cb:{pay['id']}", 3, 60),))
    if pay["status"] == "failed":
        # failed only because we gave up waiting: the bank may still say "paid"
        if pay["last_error"] == EXPIRED_UNPAID:
            if not may_ask:
                # DB-only reschedule even when throttled: the worker only re-asks EXPIRED
                # needs_review rows that carry a next_check_at, so a throttled hit must not
                # leave this payment unscheduled (a manager's re-check may have cleared it)
                with tx(conn):
                    conn.execute(
                        "UPDATE payments SET next_check_at=?,updated_at=? WHERE id=? AND status='failed' "
                        "AND last_error=? AND needs_review=1 AND next_check_at IS NULL",
                        (_later(minutes=RECHECK_EVERY_MIN), util.iso(), pay["id"], EXPIRED_UNPAID)
                    )
                return "pending", order, False
            return _recheck_expired(conn, cfg, gw, pay)
        if (pay["last_error"] or "").startswith("manual:"):
            # a human said "not paid". If the BANK now proves "paid" the proof wins (a wrongly rejected -50 or
            # a reject that raced the money); anything else stays rejected.
            if not may_ask:
                return "pending", order, False
            kind, vr = _ask_current(gw, pay)
            if kind == "paid":
                return _verify_and_fulfil(conn, cfg, gw, pay, proof=vr)
        return "failed", order, False
    if not may_ask:
        return "pending", order, False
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
        kind, _vr = _ask_current(gw, pay)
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
    try:
        return _finish_paid(conn, cfg, pay, order, vr.ref_id, vr.card_pan, vr.already_verified)
    except DuplicateGatewayTransactionError as e:
        # The gateway handed us a transaction id another payment already owns (ux_payments_txn):
        # that is a money question for a human, not a 500 on the customer's return page. The
        # fulfil transaction rolled back, leaving this payment 'verifying'; put it back to a
        # re-askable state and flag it (the review queue re-asks hourly, a manager decides).
        with tx(conn):
            restored = conn.execute(
                "UPDATE payments SET status='verify_pending',updated_at=? WHERE id=? AND status='verifying'",
                (util.iso(), pay["id"])
            ).rowcount
            if restored:
                _flag_review(
                    conn,
                    pay,
                    "duplicate gateway transaction id: another payment already owns this transaction - "
                    "check the bank panel, then accept or reject",
                    {"authority": pay["authority"], "transaction_id": vr.ref_id}
                )
        # A manager or another verifier may have won the race after our snapshot. Never
        # attach a stale duplicate-transaction review flag to that newer decision.
        if not restored:
            return _settled(conn, pay)
        return "pending", _subject(conn, pay), False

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
        except sqlite3.IntegrityError as e:
            # The payments table's relevant unique invariant is (gateway, transaction_id).
            # Only that exact collision is a duplicate-money case; unrelated integrity
            # violations must retain their original failure and must never open a false review.
            duplicate = (
                conn.execute(
                    "SELECT 1 FROM payments WHERE gateway=? AND transaction_id=? AND id<>?",
                    (pay["gateway"], ref_id, pay["id"])
                ).fetchone()
                if ref_id is not None else None
            )
            if duplicate:
                raise DuplicateGatewayTransactionError("duplicate gateway transaction id") from e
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

def _recheck_expired(conn, cfg, gw, pay, scheduled=False):
    """A payment we marked failed only because the page expired. Ask the gateway again: if the customer did pay (late), revive the payment and its
    subject and fulfil. Only the worker's scheduled checks touch the retry bookkeeping (a customer's own callback must not burn attempts); after
    EXPIRED_RECHECKS answers that were not a definitive "unpaid" the payment is flagged for a human (needs_review) and re-asked every REVIEW_RETRY_H."""
    kind, vr = _ask_current(gw, pay)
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
        kind, vr = _ask_current(gw, pay)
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

__all__ = [name for name in globals() if not name.startswith('__')]
