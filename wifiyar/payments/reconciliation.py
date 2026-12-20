"""Scheduled reconciliation of pending and ambiguous payments."""
from .common import *
from .initiation import mark_unknown_initiation
from .verification import _verify_and_fulfil, _verify_and_fulfil_soft, _recheck_expired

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

__all__ = [name for name in globals() if not name.startswith('__')]
