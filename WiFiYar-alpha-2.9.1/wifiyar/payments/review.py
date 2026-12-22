"""Human review queue and manual payment resolution."""
from .common import *
from .common import PaymentError
from .verification import _verify_and_fulfil, _finish_paid, _recheck_expired
from .reconciliation import _check_unknown_initiations

def review_list(conn):
    """Open items: payments with needs_review=1, newest first, with the subject's public id. Lost-response starts nobody could have paid
    are kept but not listed until something else flags them (see QUIET_START_SQL)."""
    rows = conn.execute(
        f"SELECT * FROM payments WHERE needs_review=1 AND NOT {QUIET_START_SQL} ORDER BY id DESC",
        (UNKNOWN_INITIATION, UNKNOWN_INITIATION)
    ).fetchall()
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

__all__ = [name for name in globals() if not name.startswith('__')]
