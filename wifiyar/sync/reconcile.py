"""Desired-state reconciliation between the credit ledger (DB) and a MikroTik hotspot.
Router-side limits are ABSOLUTE (counter + remaining credit), so even if this server or the link dies the router cuts the user
off by itself at the right moment. Usage is booked from router counters (delta since last observation; counter resets are detected)."""
import logging, secrets
from datetime import timedelta
from .. import util, audit
from ..db import tx
from ..routeros.api import RouterOSError, RouterOSTrap
from ..services import credits

log = logging.getLogger("wifiyar.sync")
UNSET = object()

def hs_name(router, account_id):
    """Hotspot user name of an account on a router: the router's prefix plus the account id."""
    return f"{router['user_prefix']}{account_id}"

def get_ra(conn, router, account_id):
    """The router_accounts row of an account on a router, or None."""
    return conn.execute(
        "SELECT * FROM router_accounts WHERE router_id=? AND account_id=?", (router["id"], account_id)
    ).fetchone()

def ensure_ra(conn, router, account_id, last=(0, 0, 0)):
    """Get or create the router_accounts row (the hotspot user's state), seeded with the last counters."""
    conn.execute("INSERT OR IGNORE INTO router_accounts(router_id,account_id,hs_user,state,last_uptime_s,last_bytes_in,last_bytes_out,updated_at) VALUES(?,?,?,'absent',?,?,?,?)",
                 (router["id"], account_id, hs_name(router, account_id), *last, util.iso()))
    return get_ra(conn, router, account_id)


def get_rra(conn, router, reservation_id):
    """Return the one RouterOS principal bound to this reservation and router."""
    return conn.execute(
        "SELECT * FROM reservation_router_accounts WHERE reservation_id=? AND router_id=?",
        (reservation_id, router["id"])
    ).fetchone()


def ensure_rra(conn, router, reservation_id, account_id, last=(0, 0, 0)):
    """Create one random, single-router hotspot identity per reservation."""
    with tx(conn):
        existing = conn.execute(
            "SELECT * FROM reservation_router_accounts WHERE reservation_id=?",
            (reservation_id,)
        ).fetchone()
        if existing:
            if existing["account_id"] != account_id:
                raise ValueError("reservation identity account mismatch")
            if existing["router_id"] != router["id"]:
                raise ValueError("reservation already bound to another router")
            return existing
        hs = f"{router['user_prefix']}rsv{secrets.token_hex(16)}"
        conn.execute(
            """INSERT INTO reservation_router_accounts(
                   reservation_id,account_id,router_id,hs_user,state,last_uptime_s,
                   last_bytes_in,last_bytes_out,updated_at
               ) VALUES(?,?,?,?,'absent',?,?,?,?)""",
            (reservation_id, account_id, router["id"], hs, *last, util.iso())
        )
    return get_rra(conn, router, reservation_id)


def book_usage(conn, router, ra, ru):
    """Move account-wallet counter deltas into the account credit ledger."""
    with tx(conn):
        current = get_ra(conn, router, ra["account_id"])
        if current is None:
            raise RuntimeError("router account disappeared while booking usage")
        ds = (
            ru["uptime_s"] - current["last_uptime_s"]
            if ru["uptime_s"] >= current["last_uptime_s"]
            else ru["uptime_s"]
        )
        di = (
            ru["bytes_in"] - current["last_bytes_in"]
            if ru["bytes_in"] >= current["last_bytes_in"]
            else ru["bytes_in"]
        )
        do = (
            ru["bytes_out"] - current["last_bytes_out"]
            if ru["bytes_out"] >= current["last_bytes_out"]
            else ru["bytes_out"]
        )
        res = credits.allocate_usage(
            conn, current["account_id"], router["id"], ds, di, do, router["branch_id"]
        ) if (ds or di or do) else {}
        conn.execute(
            "UPDATE router_accounts SET last_uptime_s=?,last_bytes_in=?,last_bytes_out=?,updated_at=? "
            "WHERE router_id=? AND account_id=?",
            (ru["uptime_s"], ru["bytes_in"], ru["bytes_out"], util.iso(),
             router["id"], current["account_id"])
        )
    if res.get("overrun_seconds") or res.get("overrun_bytes"):
        audit.log(
            conn, "usage.overrun", "account", current["account_id"],
            {"router": router["code"], **res}
        )
    return ds, di + do


def book_reservation_usage(conn, router, rra, ru):
    """Book a RouterOS counter delta only against the grant of its own reservation."""
    with tx(conn):
        current = conn.execute(
            "SELECT * FROM reservation_router_accounts WHERE reservation_id=? AND router_id=?",
            (rra["reservation_id"], router["id"])
        ).fetchone()
        if current is None:
            raise RuntimeError("reservation router account disappeared while booking usage")
        ds = (
            ru["uptime_s"] - current["last_uptime_s"]
            if ru["uptime_s"] >= current["last_uptime_s"]
            else ru["uptime_s"]
        )
        di = (
            ru["bytes_in"] - current["last_bytes_in"]
            if ru["bytes_in"] >= current["last_bytes_in"]
            else ru["bytes_in"]
        )
        do = (
            ru["bytes_out"] - current["last_bytes_out"]
            if ru["bytes_out"] >= current["last_bytes_out"]
            else ru["bytes_out"]
        )
        res = credits.allocate_usage(
            conn, current["account_id"], router["id"], ds, di, do,
            router["branch_id"], reservation_id=current["reservation_id"]
        ) if (ds or di or do) else {}
        conn.execute(
            """UPDATE reservation_router_accounts
               SET last_uptime_s=?,last_bytes_in=?,last_bytes_out=?,updated_at=?
               WHERE reservation_id=? AND router_id=?""",
            (ru["uptime_s"], ru["bytes_in"], ru["bytes_out"], util.iso(),
             current["reservation_id"], router["id"])
        )
    if res.get("overrun_seconds") or res.get("overrun_bytes"):
        audit.log(
            conn, "usage.overrun", "reservation", current["reservation_id"],
            {"account_id": current["account_id"], "router": router["code"], **res}
        )
    return ds, di + do


def reconcile_account(
    conn, cfg, adapter, router, account_id, *, ru=UNSET, active=UNSET, password=None, create=False
):
    """Make the router match the DB for one account. Returns dict(state, kicked, profile, limit_uptime_s, limit_bytes)."""
    acc = conn.execute("SELECT * FROM accounts WHERE id=?", (account_id,)).fetchone()
    if (
        acc is None
        or (
            acc["branch_id"] is not None
            and acc["branch_id"] != router["branch_id"]
        )
    ):
        return {"state": "skipped", "reason": "branch_mismatch"}
    ra = get_ra(conn, router, account_id)
    if ra is None and not create:
        return {"state": "skipped"}
    hs = hs_name(router, account_id)
    if ru is UNSET:
        ru = adapter.get_user(hs)
    if ra is None:
        ra = ensure_ra(
            conn, router, account_id, (ru["uptime_s"], ru["bytes_in"], ru["bytes_out"]) if ru else (0, 0, 0)
        )
    used = False
    if ru is not None:
        ds, nbytes = book_usage(conn, router, ra, ru)
        used = bool(ds or nbytes)
        ra = get_ra(conn, router, account_id)
    else:
        conn.execute(
            "UPDATE router_accounts SET last_uptime_s=0,last_bytes_in=0,last_bytes_out=0 WHERE router_id=? AND account_id=?",
            (router["id"], account_id)
        )
        ra = get_ra(conn, router, account_id)
    # start first-use / continuous clocks
    if (password is not None or used) and acc["status"] == "active":
        credits.activate_head(conn, account_id, router["branch_id"])
    cur = ru or {
        "uptime_s": 0,
        "bytes_in": 0,
        "bytes_out": 0,
        "profile": None,
        "disabled": True,
        "limit_uptime_s": None,
        "limit_bytes_total": None
    }
    lim = credits.effective_limits(
        credits.usable_grants(conn, account_id, router["branch_id"])
    ) if acc["status"] == "active" else None
    kicked = 0
    if lim is None:                                   # no usable credit (or suspended): disable + disconnect
        if ru is not None and (not ru["disabled"] or password is not None):
            adapter.upsert_user(
                hs, ru["profile"] or "default", ru["limit_uptime_s"], ru["limit_bytes_total"], True
            )
        # with a fresh active list: no router call for idle users
        if ru is not None and (active is UNSET or hs in active):
            kicked = adapter.kick(user=hs)
        _end_sessions(
            conn, router, account_id, "credit_exhausted" if acc["status"] == "active" else "suspended"
        )
        state, profile, lu, lb = "disabled", ru["profile"] if ru else None, None, None
    else:
        adapter.ensure_profile(lim["profile"], lim["down_kbps"], lim["up_kbps"], lim["devices"])
        lu = cur["uptime_s"] + lim["time_s"] if lim["time_s"] is not None else None
        lb = cur["bytes_in"] + cur["bytes_out"] + lim["data_b"] if lim["data_b"] is not None else None
        if lim["continuous"] and ru is not None and lu is not None and ru["limit_uptime_s"] is not None:
            # wall-clock limit drifts every second: only re-push when the router would be >60s too generous or
            # too strict
            time_same = 0 <= ru["limit_uptime_s"] - lu <= 60
        else:
            time_same = ru is not None and ru["limit_uptime_s"] == lu
        same = ru is not None and not ru["disabled"] and ru["profile"] == lim["profile"] and time_same and ru[
            "limit_bytes_total"
        ] == lb and password is None
        if not same:
            if ru is not None and ru["profile"] != lim["profile"]:   # new speed/device profile applies to new logins only -> force re-login
                kicked = adapter.kick(user=hs)
            pw = password or (secrets.token_urlsafe(12) if ru is None else None)
            try:
                adapter.upsert_user(hs, lim["profile"], lu, lb, False, password=pw)
            except RouterOSTrap as e:
                if "profile" not in e.message.lower():
                    raise
                # profile vanished behind the cache: heal and retry once
                adapter.invalidate_profiles()
                adapter.ensure_profile(lim["profile"], lim["down_kbps"], lim["up_kbps"], lim["devices"])
                adapter.upsert_user(hs, lim["profile"], lu, lb, False, password=pw)
        state, profile = "enabled", lim["profile"]
    conn.execute("UPDATE router_accounts SET state=?,profile=?,pushed_limit_uptime_s=?,pushed_limit_bytes=?,updated_at=?,"
                 "disabled_since=CASE WHEN ?='disabled' THEN COALESCE(disabled_since,?) ELSE NULL END WHERE router_id=? AND account_id=?",
                 (state, profile, lu, lb, util.iso(), state, util.iso(), router["id"], account_id))
    _warn(conn, cfg, account_id, router)
    return {"state": state, "kicked": kicked, "profile": profile, "limit_uptime_s": lu, "limit_bytes": lb}

def reconcile_reservation(
    conn, cfg, adapter, router, reservation_id, *, ru=UNSET, active=UNSET, password=None, create=False
):
    """Reconcile one reservation's RouterOS identity without consulting account-wallet grants."""
    booking = conn.execute(
        """SELECT r.id,r.account_id,r.status,r.ends_at,a.status account_status,
                  a.branch_id account_branch,s.branch_id resource_branch
           FROM reservations r
           JOIN accounts a ON a.id=r.account_id
           JOIN resources s ON s.id=r.resource_id
           WHERE r.id=?""",
        (reservation_id,)
    ).fetchone()
    if booking is None:
        return {"state": "skipped", "reason": "reservation_missing"}
    rra = conn.execute(
        "SELECT * FROM reservation_router_accounts WHERE reservation_id=?",
        (reservation_id,)
    ).fetchone()
    if rra is None and not create:
        return {"state": "skipped"}
    if rra is None:
        rra = ensure_rra(conn, router, reservation_id, booking["account_id"])
    if rra["router_id"] != router["id"] or rra["account_id"] != booking["account_id"]:
        return {"state": "skipped", "reason": "reservation_router_mismatch"}
    hs = rra["hs_user"]
    if ru is UNSET:
        ru = adapter.get_user(hs)
    used = False
    if ru is not None:
        ds, nbytes = book_reservation_usage(conn, router, rra, ru)
        used = bool(ds or nbytes)
    else:
        with tx(conn):
            conn.execute(
                """UPDATE reservation_router_accounts
                   SET last_uptime_s=0,last_bytes_in=0,last_bytes_out=0,updated_at=?
                   WHERE reservation_id=? AND router_id=?""",
                (util.iso(), reservation_id, router["id"])
            )

    now = util.now()
    terminal = (
        booking["status"] in ("cancelled", "rejected", "no_show", "completed")
        or util.parse(booking["ends_at"]) <= now
    )
    if terminal:
        if active is UNSET or hs in active:
            adapter.kick(user=hs)
        if ru is not None:
            adapter.remove_user(hs)
        with tx(conn):
            _end_reservation_sessions(conn, router, reservation_id, "reservation_ended")
            conn.execute(
                """UPDATE reservation_router_accounts
                   SET state='purged',profile=NULL,pushed_limit_uptime_s=NULL,pushed_limit_bytes=NULL,
                       disabled_since=COALESCE(disabled_since,?),updated_at=?
                   WHERE reservation_id=? AND router_id=?""",
                (util.iso(now), util.iso(now), reservation_id, router["id"])
            )
        return {"state": "purged", "kicked": 1}

    branch_mismatch = (
        booking["account_branch"] is not None and booking["account_branch"] != router["branch_id"]
    ) or (
        booking["resource_branch"] is not None and booking["resource_branch"] != router["branch_id"]
    )
    suspended = booking["account_status"] != "active"
    if branch_mismatch or suspended or booking["status"] not in ("confirmed", "checked_in"):
        if ru is not None and not ru["disabled"]:
            adapter.upsert_user(
                hs, ru["profile"] or "default", ru["limit_uptime_s"], ru["limit_bytes_total"], True
            )
        if active is UNSET or hs in active:
            adapter.kick(user=hs)
        with tx(conn):
            _end_reservation_sessions(
                conn, router, reservation_id, "suspended" if suspended else "reservation_inactive"
            )
            conn.execute(
                """UPDATE reservation_router_accounts
                   SET state='disabled',disabled_since=COALESCE(disabled_since,?),updated_at=?
                   WHERE reservation_id=? AND router_id=?""",
                (util.iso(now), util.iso(now), reservation_id, router["id"])
            )
        return {"state": "disabled", "kicked": 1}

    grants = credits.usable_grants_for_reservation(
        conn, booking["account_id"], reservation_id, router["branch_id"]
    )
    if not grants:
        if ru is not None and not ru["disabled"]:
            adapter.upsert_user(
                hs, ru["profile"] or "default", ru["limit_uptime_s"], ru["limit_bytes_total"], True
            )
        if active is UNSET or hs in active:
            adapter.kick(user=hs)
        with tx(conn):
            _end_reservation_sessions(conn, router, reservation_id, "credit_exhausted")
            conn.execute(
                """UPDATE reservation_router_accounts
                   SET state='disabled',disabled_since=COALESCE(disabled_since,?),updated_at=?
                   WHERE reservation_id=? AND router_id=?""",
                (util.iso(now), util.iso(now), reservation_id, router["id"])
            )
        return {"state": "disabled", "kicked": 1}

    if password is not None or used:
        with tx(conn):
            credits.activate_reservation_head(
                conn, booking["account_id"], reservation_id, router["branch_id"]
            )
        grants = credits.usable_grants_for_reservation(
            conn, booking["account_id"], reservation_id, router["branch_id"]
        )
    lim = credits.effective_limits(grants)
    cur = ru or {
        "uptime_s": 0, "bytes_in": 0, "bytes_out": 0, "profile": None,
        "disabled": True, "limit_uptime_s": None, "limit_bytes_total": None
    }
    lu = cur["uptime_s"] + lim["time_s"] if lim["time_s"] is not None else None
    lb = cur["bytes_in"] + cur["bytes_out"] + lim["data_b"] if lim["data_b"] is not None else None
    if ru is not None and lim["continuous"] and lu is not None and ru["limit_uptime_s"] is not None:
        time_same = 0 <= ru["limit_uptime_s"] - lu <= 60
    else:
        time_same = ru is not None and ru["limit_uptime_s"] == lu
    same = (
        ru is not None and not ru["disabled"] and ru["profile"] == lim["profile"]
        and time_same and ru["limit_bytes_total"] == lb and password is None
    )
    kicked = 0
    if not same:
        if ru is not None and ru["profile"] != lim["profile"]:
            kicked = adapter.kick(user=hs)
        pw = password or (secrets.token_urlsafe(12) if ru is None else None)
        try:
            adapter.ensure_profile(lim["profile"], lim["down_kbps"], lim["up_kbps"], lim["devices"])
            adapter.upsert_user(hs, lim["profile"], lu, lb, False, password=pw)
        except RouterOSTrap as e:
            if "profile" not in e.message.lower():
                raise
            adapter.invalidate_profiles()
            adapter.ensure_profile(lim["profile"], lim["down_kbps"], lim["up_kbps"], lim["devices"])
            adapter.upsert_user(hs, lim["profile"], lu, lb, False, password=pw)
    with tx(conn):
        conn.execute(
            """UPDATE reservation_router_accounts
               SET state='enabled',profile=?,pushed_limit_uptime_s=?,pushed_limit_bytes=?,
                   disabled_since=NULL,updated_at=?
               WHERE reservation_id=? AND router_id=?""",
            (lim["profile"], lu, lb, util.iso(), reservation_id, router["id"])
        )
    return {"state": "enabled", "kicked": kicked, "profile": lim["profile"],
            "limit_uptime_s": lu, "limit_bytes": lb}


def _warn(conn, cfg, account_id, router):
    """Notify the customer when the remaining credit falls under the warning limits."""
    gs = credits.usable_grants(conn, account_id, router["branch_id"])
    if not gs:
        return
    s = credits.summary(conn, account_id, router["branch_id"])
    head = gs[0]
    if not s["time_unlimited"] and 0 < s["time_left_s"] <= cfg.WARN_SECONDS:
        _notify(
            conn,
            account_id,
            "time_low",
            f"کمتر از {max(1, s['time_left_s'] // 60)} دقیقه از زمان شما باقی مانده است.",
            f"time_low:{head['id']}"
        )
    if not s["data_unlimited"] and 0 < s["data_left_b"] <= cfg.WARN_BYTES:
        _notify(
            conn,
            account_id,
            "data_low",
            f"کمتر از {s['data_left_b'] // (1024 * 1024) + 1} مگابایت از حجم شما باقی مانده است.",
            f"data_low:{head['id']}"
        )

def _notify(conn, account_id, kind, msg, key):
    """Add a notification; ignored when its dedupe key already exists."""
    conn.execute(
        "INSERT OR IGNORE INTO notifications(account_id,kind,message,dedupe_key,created_at) VALUES(?,?,?,?,?)",
        (account_id, kind, msg, key, util.iso())
    )

def _end_sessions(conn, router, account_id, reason):
    """End account-wallet sessions only; reservation sessions have their own lifecycle."""
    conn.execute(
        "UPDATE sessions SET ended_at=?,end_reason=? WHERE router_id=? AND account_id=? AND reservation_id IS NULL AND ended_at IS NULL",
        (util.iso(), reason, router["id"], account_id)
    )


def _end_reservation_sessions(conn, router, reservation_id, reason):
    """End only open sessions belonging to the matching reservation."""
    conn.execute(
        "UPDATE sessions SET ended_at=?,end_reason=? WHERE router_id=? AND reservation_id=? AND ended_at IS NULL",
        (util.iso(), reason, router["id"], reservation_id)
    )

# ---------------- sessions & devices ----------------
def touch_device(conn, account_id, mac, ip):
    """Record or refresh a device (account and MAC) with its IP and seen time; returns its id, or None
    without a MAC."""
    if not mac:
        return None
    now = util.iso()
    conn.execute("INSERT INTO devices(account_id,mac,first_seen_at,last_seen_at,last_ip) VALUES(?,?,?,?,?) ON CONFLICT(account_id,mac) DO UPDATE SET last_seen_at=excluded.last_seen_at,last_ip=excluded.last_ip",
                 (account_id, mac, now, now, ip))
    return conn.execute(
        "SELECT id FROM devices WHERE account_id=? AND mac=?", (account_id, mac)
    ).fetchone()["id"]

def sync_sessions(conn, router, active, restarted=False):
    """Persist RouterOS sessions with explicit account-wallet or reservation ownership."""
    now = util.now()
    ended = set()
    with tx(conn):
        if restarted:
            conn.execute(
                "UPDATE sessions SET ended_at=?,end_reason='router_restart' "
                "WHERE router_id=? AND ended_at IS NULL",
                (util.iso(now), router["id"])
            )
        principals = {
            r["hs_user"]: (r["account_id"], None) for r in conn.execute(
                "SELECT ra.hs_user,ra.account_id FROM router_accounts ra "
                "JOIN accounts a ON a.id=ra.account_id JOIN routers ro ON ro.id=ra.router_id "
                "WHERE ra.router_id=? AND (a.branch_id IS NULL OR a.branch_id=ro.branch_id)",
                (router["id"],)
            )
        }
        for r in conn.execute(
            """SELECT rr.hs_user,rr.account_id,rr.reservation_id
               FROM reservation_router_accounts rr
               JOIN accounts a ON a.id=rr.account_id
               JOIN reservations rv ON rv.id=rr.reservation_id
               JOIN resources rs ON rs.id=rv.resource_id
               JOIN routers ro ON ro.id=rr.router_id
               WHERE rr.router_id=?
                 AND (a.branch_id IS NULL OR a.branch_id=ro.branch_id)
                 AND (rs.branch_id IS NULL OR rs.branch_id=ro.branch_id)""",
            (router["id"],)
        ):
            principals[r["hs_user"]] = (r["account_id"], r["reservation_id"])

        open_rows = conn.execute(
            "SELECT * FROM sessions WHERE router_id=? AND ended_at IS NULL ORDER BY id",
            (router["id"],)
        ).fetchall()
        by_key = {}
        for row in open_rows:
            key = (row["router_session_id"], row["mac"])
            if key in by_key:
                conn.execute(
                    "UPDATE sessions SET ended_at=?,end_reason='duplicate_recovered' WHERE id=?",
                    (util.iso(now), row["id"])
                )
            else:
                by_key[key] = row
        seen = set()
        for item in active:
            principal = principals.get(item["user"])
            if principal is None:
                continue
            account_id, reservation_id = principal
            session_id = item.get("id") or f"fallback:{item['user']}:{item['mac']}"
            key = (session_id, item["mac"])
            seen.add(key)
            if key in by_key:
                conn.execute(
                    "UPDATE sessions SET last_seen_at=?,bytes_in=?,bytes_out=?,uptime_s=?,ip=?,reservation_id=? WHERE id=?",
                    (util.iso(now), item["bytes_in"], item["bytes_out"], item["uptime_s"], item["ip"],
                     reservation_id, by_key[key]["id"])
                )
            else:
                device_id = touch_device(conn, account_id, item["mac"], item["ip"])
                conn.execute(
                    """INSERT INTO sessions(
                           account_id,device_id,router_id,hs_user,router_session_id,mac,ip,
                           started_at,last_seen_at,bytes_in,bytes_out,uptime_s,reservation_id
                       ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (account_id, device_id, router["id"], item["user"], session_id, item["mac"], item["ip"],
                     util.iso(now), util.iso(now), item["bytes_in"], item["bytes_out"], item["uptime_s"],
                     reservation_id)
                )
        for key, row in by_key.items():
            if key not in seen:
                summary = (
                    credits.summary_for_reservation(
                        conn, row["account_id"], row["reservation_id"], router["branch_id"]
                    ) if row["reservation_id"] is not None
                    else credits.summary(conn, row["account_id"], router["branch_id"])
                )
                if row["reservation_id"] is None:
                    ended.add(row["account_id"])
                conn.execute(
                    "UPDATE sessions SET ended_at=?,end_reason=? WHERE id=?",
                    (util.iso(now), "credit_exhausted" if not summary["usable"] else "router_closed", row["id"])
                )
    from . import queue
    if restarted:
        ended |= {
            w["account_id"] for w in conn.execute(
                "SELECT DISTINCT account_id FROM waiting_devices WHERE router_id=?", (router["id"],)
            )
        }
    for acct in ended:
        queue.wake_waiting(conn, acct, router["id"])


def enforce_device_limits(conn, adapter, router, active):
    """Enforce device ceilings independently for each account or reservation principal."""
    principals = {
        r["hs_user"]: (r["account_id"], None) for r in conn.execute(
            "SELECT ra.hs_user,ra.account_id FROM router_accounts ra "
            "JOIN accounts a ON a.id=ra.account_id JOIN routers ro ON ro.id=ra.router_id "
            "WHERE ra.router_id=? AND (a.branch_id IS NULL OR a.branch_id=ro.branch_id)",
            (router["id"],)
        )
    }
    for r in conn.execute(
        "SELECT hs_user,account_id,reservation_id FROM reservation_router_accounts WHERE router_id=?",
        (router["id"],)
    ):
        principals[r["hs_user"]] = (r["account_id"], r["reservation_id"])
    by_user = {}
    for item in active:
        if item["user"] in principals:
            by_user.setdefault(item["user"], []).append(item)
    kicked = []
    for hs_user, sessions in by_user.items():
        account_id, reservation_id = principals[hs_user]
        grants = (
            credits.usable_grants_for_reservation(
                conn, account_id, reservation_id, router["branch_id"]
            ) if reservation_id is not None
            else credits.usable_grants(conn, account_id, router["branch_id"])
        )
        allowed = grants[0]["devices"] if grants else (0 if reservation_id is not None else 1)
        macs = {a["mac"] for a in sessions}
        blocked = {
            r["mac"] for r in conn.execute(
                "SELECT mac FROM devices WHERE account_id=? AND blocked=1", (account_id,)
            )
        }
        for item in sessions:
            if item["mac"] in blocked:
                adapter.kick(mac=item["mac"], user=item["user"])
                kicked.append(item["mac"])
        if len(macs - blocked) > allowed:
            excess = len(macs - blocked) - allowed
            for item in sorted(
                [x for x in sessions if x["mac"] not in blocked], key=lambda x: x["uptime_s"]
            )[:excess]:
                adapter.kick(mac=item["mac"], user=item["user"])
                kicked.append(item["mac"])
                audit.log(
                    conn, "session.device_limit_kick", "account", account_id,
                    {"mac": item["mac"], "allowed": allowed, "reservation_id": reservation_id}
                )
    return kicked


# ---------------- removing finished users from the router ----------------
PURGE_BATCH = 50

def purge_stale_users(conn, cfg, adapter, router, users, active_users):
    """Delete hotspot users that have had no usable credit for ROUTER_USER_KEEP_DAYS (default 14) from the router, so the user table and every
    poll stay small. The DB rows (accounts, orders, sessions, ledger) are untouched: only router_accounts.state becomes 'purged'.
    If the account later gets credit again, reconcile_account simply re-creates the router user. Never touches a user with a live session."""
    keep = getattr(cfg, "ROUTER_USER_KEEP_DAYS", 14)
    if not keep or keep <= 0:
        return 0
    cutoff = util.iso(util.now() - timedelta(days=keep))
    n = 0
    rows = conn.execute("SELECT * FROM router_accounts WHERE router_id=? AND state='disabled' AND disabled_since IS NOT NULL AND disabled_since<? ORDER BY disabled_since LIMIT ?",
                        (router["id"], cutoff, PURGE_BATCH)).fetchall()
    for ra in rows:
        hs = ra["hs_user"]
        if hs in active_users:
            continue
        if conn.execute(
            "SELECT 1 FROM sessions WHERE router_id=? AND account_id=? AND ended_at IS NULL",
            (router["id"], ra["account_id"])
        ).fetchone():
            continue
        # has credit again: reconcile handles it
        if credits.usable_grants(conn, ra["account_id"], router["branch_id"]):
            continue
        try:
            ru = users.get(hs)
            if ru is not None:
                book_usage(conn, router, ra, ru)        # last counters into the ledger before the router forgets them
                adapter.remove_user(hs)
        except RouterOSTrap as e:
            log.warning("purge %s failed: %s", hs, e.message)
            continue
        conn.execute("UPDATE router_accounts SET state='purged',profile=NULL,pushed_limit_uptime_s=NULL,pushed_limit_bytes=NULL,last_uptime_s=0,last_bytes_in=0,last_bytes_out=0,updated_at=? "
                     "WHERE router_id=? AND account_id=?", (util.iso(), router["id"], ra["account_id"]))
        n += 1
    if n:
        audit.log(conn, "router.users_purged", "router", router["id"], {"count": n, "older_than_days": keep})
    return n

# ---------------- one full poll of a router ----------------
def poll_router(conn, cfg, adapter, router):
    """Poll one router: read its resource, users and active sessions, detect a restart from an uptime drop
    and reconcile each account."""
    res = adapter.system_resource()
    restarted = router["router_uptime_s"] is not None and res["uptime_s"] + 5 < router["router_uptime_s"]
    prefix = router["user_prefix"]
    users = adapter.list_users(prefix)
    active = adapter.list_active(prefix)
    active_users = {a["user"] for a in active}
    errors = []
    for ra in conn.execute(
        "SELECT * FROM router_accounts WHERE router_id=? AND state!='purged'", (router["id"],)
    ).fetchall():
        try:
            reconcile_account(
                conn, cfg, adapter, router, ra["account_id"], ru=users.get(ra["hs_user"]), active=active_users
            )
        except RouterOSTrap as e:
            errors.append((ra["account_id"], e.message))
            log.warning("reconcile %s failed: %s", ra["account_id"], e.message)
    for rra in conn.execute(
        "SELECT * FROM reservation_router_accounts WHERE router_id=? AND state!='purged'",
        (router["id"],)
    ).fetchall():
        try:
            reconcile_reservation(
                conn, cfg, adapter, router, rra["reservation_id"],
                ru=users.get(rra["hs_user"]), active=active_users
            )
        except RouterOSTrap as e:
            errors.append((rra["account_id"], e.message))
            log.warning("reconcile reservation %s failed: %s", rra["reservation_id"], e.message)
    # Only ordinary numeric users are eligible for legacy account adoption.
    known = {
        r["hs_user"] for r in conn.execute(
            "SELECT hs_user FROM router_accounts WHERE router_id=?", (router["id"],)
        )
    }
    known.update(
        r["hs_user"] for r in conn.execute(
            "SELECT hs_user FROM reservation_router_accounts WHERE router_id=?", (router["id"],)
        )
    )
    for name, u in users.items():
        if name in known:
            continue
        suffix = name[len(prefix):] if name.startswith(prefix) else ""
        if suffix.startswith("rsv"):
            adapter.kick(user=name)
            adapter.remove_user(name)
            audit.log(conn, "router.reservation_user_orphaned", "router", router["id"], {"hs_user": name})
            continue
        if not suffix.isdigit():
            continue
        aid = int(suffix)
        if conn.execute("SELECT 1 FROM accounts WHERE id=?", (aid,)).fetchone():
            ensure_ra(conn, router, aid, (u["uptime_s"], u["bytes_in"], u["bytes_out"]))
            audit.log(conn, "router.user_adopted", "router", router["id"], {"hs_user": name})
    purged = purge_stale_users(conn, cfg, adapter, router, users, active_users)
    active = adapter.list_active(prefix)    # re-read: reconcile may have kicked sessions
    sync_sessions(conn, router, active, restarted)
    kicked = enforce_device_limits(conn, adapter, router, active)
    conn.execute(
        "UPDATE routers SET status='up',last_ok_at=?,last_error=NULL,router_uptime_s=?,last_poll_at=? WHERE id=?",
        (util.iso(), res["uptime_s"], util.iso(), router["id"])
    )
    if restarted:
        audit.log(conn, "router.restart_detected", "router", router["id"], {"uptime_s": res["uptime_s"]})
    from ..services import network                                                    # (network imports this module)
    # devices waiting for a free slot: an idle session may have become replaceable
    try:
        network.connect_waiting_sweep(conn, cfg, adapter, router)
    except RouterOSError as e:
        log.warning("waiting-device sweep: %s", e)
    return {
        "restarted": restarted,
        "users": len(users),
        "active": len(active),
        "errors": errors,
        "device_kicks": kicked,
        "purged": purged
    }
