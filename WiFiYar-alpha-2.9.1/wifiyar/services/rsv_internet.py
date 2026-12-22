"""Internet that comes with a reservation. Every confirmed booking gets ONE credit grant that is usable only inside the reserved hours
(a few minutes early, until the end). The grant is created / kept in step with the booking by an idempotent sync that the worker runs, so no
code path that confirms, moves or cancels a reservation has to remember it. Outside the window the customer simply has no credit."""
from datetime import timedelta
from .. import util, audit, settings
from ..db import tx
from . import credits

LIVE = ("confirmed", "checked_in")
DEAD = ("cancelled", "rejected", "no_show")

def _from(pol, r):
    """Start of the free internet window: the reservation start minus the early-access minutes."""
    return util.iso(util.parse(r["starts_at"]) - timedelta(minutes=pol["rsv_internet_early_min"]))

def _create(conn, pol, r):
    """Create the free internet credit of a reservation (data cap, speed and device count from the settings
    and the people), valid from `_from` until the reservation ends."""
    devices = min(10, max(2, int(r["people"]) * 2))
    data = pol["rsv_internet_data_gb"] * 1024 ** 3 or None
    conn.execute("""INSERT INTO credit_grants(account_id,source,plan_name,time_total_s,time_left_s,data_total_b,data_left_b,down_kbps,up_kbps,devices,branch_id,price_paid,
                    created_at,expires_at,note,time_mode,start_mode,validity_s,valid_from,reservation_id)
                    VALUES(?,'adjustment',?,NULL,NULL,?,?,?,?,?,?,0,?,?,?,'connected','purchase',0,?,?)""",
                 (r["account_id"], f"اینترنت رزرو {r['rname']}", data, data, pol["rsv_internet_down_kbps"],
                  pol["rsv_internet_up_kbps"], devices, r["rbranch"],
                  util.iso(), r["ends_at"], f"reservation {r['public_id']}", _from(pol, r), r["id"]))
    audit.log(
        conn,
        "reservation.internet_granted",
        "reservation",
        r["id"],
        {"from": _from(pol, r), "until": r["ends_at"], "devices": devices}
    )

def sync(conn, cfg):
    """Create missing windows, move windows of rescheduled bookings, close windows of cancelled ones. Safe to run as often as you like."""
    from ..sync import queue
    pol = settings.get_all(conn)
    now = util.iso()
    out = {"created": 0, "moved": 0, "revoked": 0}
    with tx(conn):
        if pol["rsv_internet_enabled"]:
            for r in conn.execute("""SELECT r.*,s.name rname,s.branch_id rbranch FROM reservations r JOIN resources s ON s.id=r.resource_id
                                     WHERE r.status IN ('confirmed','checked_in') AND r.ends_at>?
                                     AND NOT EXISTS (SELECT 1 FROM credit_grants g WHERE g.reservation_id=r.id)""", (now,)).fetchall():
                _create(conn, pol, r)
                out["created"] += 1
        for g in conn.execute("""SELECT g.id,g.account_id,g.valid_from,g.expires_at,r.status rs,r.starts_at,r.ends_at FROM credit_grants g
                                 JOIN reservations r ON r.id=g.reservation_id WHERE g.status='active'""").fetchall():
            if g["rs"] in DEAD:
                credits.revoke_grants(conn, grant_id=g["id"], reason=f"reservation {g['rs']}")
                queue.enqueue_account_sync(conn, g["account_id"])
                out["revoked"] += 1
            elif g["rs"] in LIVE and (g["valid_from"] != _from(pol, g) or g["expires_at"] != g["ends_at"]):
                conn.execute(
                    "UPDATE credit_grants SET valid_from=?,expires_at=? WHERE id=?",
                    (_from(pol, g), g["ends_at"], g["id"])
                )
                queue.enqueue_account_sync(conn, g["account_id"])
                out["moved"] += 1
    return out

def windows(conn, account_id):
    """Upcoming / running internet windows of this customer, for the portal."""
    return conn.execute("""SELECT g.valid_from,g.expires_at,g.devices,r.public_id,r.starts_at,r.ends_at,s.name resource FROM credit_grants g
                           JOIN reservations r ON r.id=g.reservation_id JOIN resources s ON s.id=r.resource_id
                           WHERE g.account_id=? AND g.status='active' AND g.expires_at>? ORDER BY g.expires_at""", (account_id, util.iso())).fetchall()
