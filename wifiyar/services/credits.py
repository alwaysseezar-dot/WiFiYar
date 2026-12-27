"""Credit wallet: grants (purchased/redeemed packs), FIFO consumption from router counters, expiry, activation, suspension pause,
and the effective limits pushed to the router.

Time semantics per grant (chosen per plan, no code change needed):
  time_mode  connected  -> time_left_s is debited by router uptime (device-time)
             continuous -> wall-clock countdown from ACTIVATION (first connect / first usage); keeps running while offline
  start_mode purchase   -> expires_at = purchase + validity
             first_use  -> expires_at = activation + validity
Suspension pauses both clocks; on resume the deadlines are shifted by the suspended duration."""
from datetime import timedelta
from .. import util
from ..db import tx

def _order_by():
    """Spending order of grants: those expiring soonest first, never-expiring ones last, then oldest."""
    return "ORDER BY (expires_at IS NULL), expires_at, id"

def create_grant(
    conn,
    account_id,
    snap,
    *,
    source,
    order_id=None,
    token_id=None,
    branch_id=None,
    price_paid=0,
    note=None,
    at=None
):
    """Create a credit grant for an account from a plan snapshot and its source; the expiry starts at
    purchase unless the plan starts at first use; returns the grant id."""
    now = at or util.now()
    validity = int(snap.get("validity_seconds") or 0)
    start_mode = snap.get("start_mode", "purchase")
    time_mode = snap.get("time_mode", "connected")
    exp = util.iso(now + timedelta(seconds=validity)) if (validity and start_mode == "purchase") else None
    t = snap["time_seconds"] or None
    d = snap["data_bytes"] or None
    if time_mode == "continuous" and not t:
        raise ValueError("continuous time mode needs a time limit")
    cur = conn.execute("""INSERT INTO credit_grants(account_id,order_id,token_id,source,plan_id,plan_name,time_total_s,time_left_s,data_total_b,data_left_b,
        down_kbps,up_kbps,devices,branch_id,price_paid,created_at,expires_at,note,time_mode,start_mode,validity_s) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                       (account_id, order_id, token_id, source, snap.get("id"), snap["name"], t, t, d, d,
                        snap["down_kbps"], snap["up_kbps"], snap["devices"],
                        branch_id if branch_id is not None else snap.get("branch_id"), price_paid, util.iso(now), exp,
                        note, time_mode, start_mode, validity))
    return cur.lastrowid

def _usable_grants(conn, account_id, branch_id=None, reservation_id=None):
    """Return grants from exactly one entitlement scope."""
    now = util.iso()
    q = "SELECT * FROM credit_grants WHERE account_id=? AND status='active' AND (expires_at IS NULL OR expires_at>?) AND (time_deadline IS NULL OR time_deadline>?) AND (valid_from IS NULL OR valid_from<=?)"
    p = [account_id, now, now, now]
    if reservation_id is None:
        q += " AND reservation_id IS NULL"
    else:
        q += " AND reservation_id=?"
        p.append(reservation_id)
    if branch_id is not None:
        q += " AND (branch_id IS NULL OR branch_id=?)"
        p.append(branch_id)
    return conn.execute(q + " " + _order_by(), p).fetchall()


def usable_grants(conn, account_id, branch_id=None):
    """Account-wallet grants only; reservation grants never enter this pool."""
    return _usable_grants(conn, account_id, branch_id)


def usable_grants_for_reservation(conn, account_id, reservation_id, branch_id=None):
    """Only the grant attached to this exact reservation; no account-wallet fallback."""
    return _usable_grants(conn, account_id, branch_id, reservation_id)

def time_left(g, now=None):
    """Remaining seconds of one grant (None = unlimited). Continuous grants count down by wall-clock once activated."""
    if g["time_left_s"] is None:
        return None
    if g["time_mode"] == "continuous" and g["time_deadline"]:
        return max(0, int((util.parse(g["time_deadline"]) - (now or util.now())).total_seconds()))
    return g["time_left_s"]

def _activate_grant_head(conn, grants):
    """Activate the first grant in one explicit entitlement scope."""
    for g in grants[:1]:
        if g["activated_at"] or (g["time_mode"] != "continuous" and g["start_mode"] != "first_use"):
            return False
        now = util.now()
        sets = ["activated_at=?"]
        p = [util.iso(now)]
        if g["time_mode"] == "continuous":
            sets.append("time_deadline=?")
            p.append(util.iso(now + timedelta(seconds=g["time_total_s"])))
        if g["start_mode"] == "first_use" and g["validity_s"]:
            sets.append("expires_at=?")
            p.append(util.iso(now + timedelta(seconds=g["validity_s"])))
        conn.execute(f"UPDATE credit_grants SET {','.join(sets)} WHERE id=?", (*p, g["id"]))
        return True
    return False


def activate_head(conn, account_id, branch_id=None):
    """Activate the account-wallet head grant only."""
    return _activate_grant_head(conn, usable_grants(conn, account_id, branch_id))


def activate_reservation_head(conn, account_id, reservation_id, branch_id=None):
    """Activate the head grant of one reservation only."""
    return _activate_grant_head(
        conn, usable_grants_for_reservation(conn, account_id, reservation_id, branch_id)
    )

def expire_due(conn):
    """Close grants past expires_at (expired) or past a continuous deadline (exhausted). Suspended accounts are frozen. Returns affected account ids."""
    now = util.iso()
    where = """status='active' AND account_id NOT IN (SELECT id FROM accounts WHERE status='suspended')
               AND ((expires_at IS NOT NULL AND expires_at<=?) OR (time_deadline IS NOT NULL AND time_deadline<=?))"""
    rows = conn.execute(f"SELECT id,account_id FROM credit_grants WHERE {where}", (now, now)).fetchall()
    if rows:
        with tx(conn):
            conn.execute(
                f"""UPDATE credit_grants SET closed_at=?, status=CASE WHEN expires_at IS NOT NULL AND expires_at<=? THEN 'expired' ELSE 'exhausted' END WHERE {where}""",
                (now, now, now, now)
            )
    return sorted({r["account_id"] for r in rows})

def suspend_clock(conn, account_id):
    """Start the suspension clock of an account (kept when already set) so validity and time stop counting."""
    conn.execute(
        "UPDATE accounts SET suspended_at=COALESCE(suspended_at,?) WHERE id=?", (util.iso(), account_id)
    )

def resume_clock(conn, account_id):
    """Shift every running deadline by the time spent suspended, so the customer never loses paid time to a suspension."""
    a = conn.execute("SELECT suspended_at FROM accounts WHERE id=?", (account_id,)).fetchone()
    if not a or not a["suspended_at"]:
        return 0
    shift = timedelta(seconds=max(0, int((util.now() - util.parse(a["suspended_at"])).total_seconds())))
    n = 0
    for g in conn.execute(
        "SELECT id,expires_at,time_deadline FROM credit_grants "
        "WHERE account_id=? AND status='active' AND reservation_id IS NULL",
        (account_id,)
    ).fetchall():
        e = util.iso(util.parse(g["expires_at"]) + shift) if g["expires_at"] else None
        d = util.iso(util.parse(g["time_deadline"]) + shift) if g["time_deadline"] else None
        conn.execute("UPDATE credit_grants SET expires_at=?,time_deadline=? WHERE id=?", (e, d, g["id"]))
        n += 1
    conn.execute("UPDATE accounts SET suspended_at=NULL WHERE id=?", (account_id,))
    return n

def allocate_usage(
    conn, account_id, router_id, seconds, b_in, b_out, branch_id=None, reservation_id=None
):
    """Debit usage from one scope only; NULL reservation_id means the account wallet.

    Uncovered usage is recorded as overrun in the same scope and is never charged
    to a different reservation or the account wallet.
    """
    if seconds <= 0 and b_in <= 0 and b_out <= 0:
        return {"overrun_seconds": 0, "overrun_bytes": 0}
    now = util.iso()
    rs, ri, ro = seconds, b_in, b_out
    with tx(conn):
        for g in _usable_grants(conn, account_id, branch_id, reservation_id):
            if rs <= 0 and ri <= 0 and ro <= 0:
                break
            cont = g["time_mode"] == "continuous"
            tleft = None if cont else g["time_left_s"]
            tb = ri + ro
            fracs = [1.0]
            if tleft is not None and rs > 0:
                fracs.append(tleft / rs)
            if g["data_left_b"] is not None and tb > 0:
                fracs.append(g["data_left_b"] / tb)
            f = max(0.0, min(fracs))
            full = f >= 1.0
            ts = rs if full else min(rs, int(round(rs * f)))
            ti = ri if full else int(ri * f)
            to = ro if full else int(ro * f)
            if not full:  # make the limiting dimension land exactly on zero
                if tleft is not None and rs > 0 and tleft / rs <= f + 1e-12:
                    ts = min(rs, tleft)
                if g["data_left_b"] is not None and tb > 0 and g["data_left_b"] / tb <= f + 1e-12:
                    cap = g["data_left_b"]
                    ti = min(ri, int(round(ri * cap / tb)))
                    to = min(ro, cap - ti)
            nt = g["time_left_s"] if cont else (None if tleft is None else max(0, tleft - ts))
            nd = None if g["data_left_b"] is None else max(0, g["data_left_b"] - ti - to)
            exhausted = (
                not cont and nt == 0 and g["time_total_s"] is not None
            ) or (nd == 0 and g["data_total_b"] is not None)
            conn.execute(
                "UPDATE credit_grants SET time_left_s=?,data_left_b=?,status=?,closed_at=? WHERE id=?",
                (nt, nd, "exhausted" if exhausted else "active", now if exhausted else None, g["id"])
            )
            conn.execute(
                "INSERT INTO usage_records(account_id,router_id,grant_id,seconds,bytes_in,bytes_out,recorded_at,reservation_id) VALUES(?,?,?,?,?,?,?,?)",
                (account_id, router_id, g["id"], ts, ti, to, now, reservation_id)
            )
            rs -= ts
            ri -= ti
            ro -= to
            # defensive; cannot happen
            if not exhausted and not full:
                break
        if rs > 0 or ri > 0 or ro > 0:
            conn.execute(
                "INSERT INTO usage_records(account_id,router_id,grant_id,seconds,bytes_in,bytes_out,recorded_at,reservation_id) VALUES(?,?,NULL,?,?,?,?,?)",
                (account_id, router_id, max(rs, 0), max(ri, 0), max(ro, 0), now, reservation_id)
            )
    return {"overrun_seconds": max(rs, 0), "overrun_bytes": max(ri, 0) + max(ro, 0)}

def _summary(grants):
    """Summarize grants already filtered to a single entitlement scope."""
    now = util.now()
    tl = [time_left(g, now) for g in grants]
    return {"count": len(grants), "usable": bool(grants),
            "time_left_s": sum(t for t in tl if t is not None), "time_unlimited": any(t is None for t in tl),
            "data_left_b": sum(g["data_left_b"] for g in grants if g["data_left_b"] is not None),
            "data_unlimited": any(g["data_left_b"] is None for g in grants),
            "expires_at": min([g["expires_at"] for g in grants if g["expires_at"]] or [None]),
            "devices": grants[0]["devices"] if grants else 0,
            "pending_activation": any(
                not g["activated_at"] and (g["time_mode"] == "continuous" or g["start_mode"] == "first_use")
                for g in grants
            )}


def summary(conn, account_id, branch_id=None):
    """Summary of account-wallet grants only."""
    return _summary(usable_grants(conn, account_id, branch_id))


def summary_for_reservation(conn, account_id, reservation_id, branch_id=None):
    """Summary of only the grant attached to this booking."""
    return _summary(
        usable_grants_for_reservation(conn, account_id, reservation_id, branch_id)
    )

def effective_limits(grants):
    """Router-side limits for the pack being consumed, plus the consecutive packs sharing speed/devices/time-mode, so back-to-back identical
    packs never cut the user off between packs. TIME and DATA both ADD UP across merged packs (each pack is consumed in turn; the router ceiling
    must never be below what the ledger still allows). None = unlimited in that dimension.
    A continuous pack is never merged; its router time-limit is the remaining wall-clock for 1-device plans (exact) and None for multi-device
    plans (uptime would run N times faster than the wall-clock) - the worker enforces the deadline within one poll interval."""
    if not grants:
        return None
    h = grants[0]
    key = (h["down_kbps"], h["up_kbps"], h["devices"], h["time_mode"])
    now = util.now()
    if h["time_mode"] == "continuous":
        run = [h]
    else:
        run = []
        for g in grants:
            if (g["down_kbps"], g["up_kbps"], g["devices"], g["time_mode"]) != key:
                break
            run.append(g)
    if h["time_mode"] == "continuous":
        tl = max(1, time_left(h, now)) if (h["devices"] == 1 and h["time_deadline"]) else None
    else:
        tl = None if any(g["time_left_s"] is None for g in run) else sum(g["time_left_s"] for g in run)
    dl = None if any(g["data_left_b"] is None for g in run) else sum(g["data_left_b"] for g in run)
    return {"down_kbps": key[0], "up_kbps": key[1], "devices": key[2], "time_s": tl, "data_b": dl,
        "continuous": h["time_mode"] == "continuous",
            "profile": f"wy_{key[0]}k_{key[1]}k_d{key[2]}"}

def revoke_grants(conn, account_id=None, order_id=None, grant_id=None, reason="revoked"):
    """Revoke the active grants of an account, an order or one grant id, appending the reason to the note."""
    q = "UPDATE credit_grants SET status='revoked',closed_at=?,note=COALESCE(note||' | ','')||? WHERE status='active'"
    p = [util.iso(), reason]
    if account_id is not None:
        q += " AND account_id=?"
        p.append(account_id)
    if order_id is not None:
        q += " AND order_id=?"
        p.append(order_id)
    if grant_id is not None:
        q += " AND id=?"
        p.append(grant_id)
    return conn.execute(q, p).rowcount
