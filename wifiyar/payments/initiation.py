"""Transaction initiation and idempotent start claims."""
from .common import *
from .common import PaymentError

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

__all__ = [name for name in globals() if not name.startswith('__')]
