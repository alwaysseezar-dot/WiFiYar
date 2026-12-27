"""Durable router command queue: survives restarts, backs off exponentially, dedupes, dead-letters after max attempts."""
import json, logging
from datetime import timedelta
from .. import util, audit
from ..db import tx
from ..routeros.api import RouterOSConnectionError, RouterOSError
from . import reconcile

log = logging.getLogger("wifiyar.queue")

def enqueue(conn, router_id, kind, account_id=None, payload=None, delay=0):
    """Queue a router command of `kind`; identical pending commands merge by a dedupe key (kicks never
    merge because each carries a MAC)."""
    key = f"{kind}:{router_id}:{account_id or 0}" if kind != "kick" else None   # kicks carry a MAC; never merge them
    now = util.now()
    try:
        conn.execute("INSERT INTO router_commands(router_id,kind,account_id,payload,dedupe_key,next_attempt_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                     (router_id, kind, account_id, json.dumps(payload or {}), key,
                      util.iso(now + timedelta(seconds=delay)), util.iso(now), util.iso(now)))
    except Exception as e:
        # already queued -> fine, handler reads desired state at run time
        if "UNIQUE" not in str(e):
            raise

def wake_waiting(conn, account_id, router_id=None):
    """Something happened that may let a waiting device in (credit arrived, a slot was freed, ...): ask the worker to try this account's waiting devices."""
    q = "SELECT DISTINCT w.router_id FROM waiting_devices w JOIN routers r ON r.id=w.router_id WHERE w.account_id=? AND r.enabled=1" + (
        " AND w.router_id=?" if router_id else ""
    )
    for w in conn.execute(q, (account_id, *([router_id] if router_id else []))).fetchall():
        enqueue(conn, w["router_id"], "connect_waiting", account_id)

def enqueue_account_sync(conn, account_id):
    """Sync the account-wallet principal and each separate reservation principal."""
    n = 0
    for ra in conn.execute(
        "SELECT ra.router_id FROM router_accounts ra JOIN routers r ON r.id=ra.router_id WHERE ra.account_id=? AND r.enabled=1",
        (account_id,)
    ):
        enqueue(conn, ra["router_id"], "sync_account", account_id)
        n += 1
    for ra in conn.execute(
        "SELECT DISTINCT rr.router_id FROM reservation_router_accounts rr "
        "JOIN routers r ON r.id=rr.router_id WHERE rr.account_id=? AND r.enabled=1",
        (account_id,)
    ):
        enqueue(conn, ra["router_id"], "full_sync")
        n += 1
    wake_waiting(conn, account_id)                                                          # account-wallet waiting devices only
    return n

def _backoff(attempts):
    """Retry delay in seconds: 5 doubling per attempt, capped at 300."""
    # A router that is down is not hammered, yet it is still tried at least every five minutes once it is
    # back.
    return min(300, 5 * (2 ** min(attempts, 6)))

def run_due(conn, cfg, pool, limit=100):
    """Run due commands and recover expired worker leases without bypassing max_attempts."""
    now = util.now()
    stats = {"done": 0, "retry": 0, "dead": 0, "deferred": 0, "recovered": 0}
    stale_before = util.iso(now - timedelta(minutes=5))
    # A worker may have performed a RouterOS side effect before it crashed. Count the lease
    # expiration as an attempt and back off before another desired-state reconciliation.
    with tx(conn):
        stale = conn.execute(
            "SELECT * FROM router_commands WHERE status='running' AND updated_at<? ORDER BY id",
            (stale_before,)
        ).fetchall()
        for command in stale:
            attempts = command["attempts"] + 1
            dead = attempts >= command["max_attempts"]
            error = "worker lease expired; command outcome may be unknown"
            changed = conn.execute(
                "UPDATE router_commands SET status=?,attempts=?,last_error=?,next_attempt_at=?,updated_at=? "
                "WHERE id=? AND status='running' AND updated_at=?",
                ("dead" if dead else "pending", attempts, error,
                 util.iso(now + timedelta(seconds=_backoff(attempts))), util.iso(now),
                 command["id"], command["updated_at"])
            ).rowcount
            if not changed:
                continue
            if dead:
                stats["dead"] += 1
                audit.log(
                    conn, "router.command_dead", "router", command["router_id"],
                    {"kind": command["kind"], "account_id": command["account_id"],
                     "error": error, "attempts": attempts}
                )
            else:
                stats["recovered"] += 1
    rows = conn.execute(
        "SELECT * FROM router_commands WHERE status='pending' AND next_attempt_at<=? ORDER BY id LIMIT ?",
        (util.iso(now), limit)
    ).fetchall()
    down = set()
    for c in rows:
        router = conn.execute("SELECT * FROM routers WHERE id=?", (c["router_id"],)).fetchone()
        if router["id"] in down:
            # A previous command may have spent seconds talking to a failing router.
            # Start this command's deferral from the actual defer time, not the batch start.
            deferred_at = util.now()
            deferred_at_iso = util.iso(deferred_at)
            conn.execute(
                "UPDATE router_commands SET next_attempt_at=?,updated_at=? WHERE id=?",
                (util.iso(deferred_at + timedelta(seconds=10)), deferred_at_iso, c["id"])
            )
            stats["deferred"] += 1
            continue
        if conn.execute(
            "UPDATE router_commands SET status='running',updated_at=? WHERE id=? AND status='pending'",
            (util.iso(), c["id"])     # the lease starts NOW, not when this run began: a long run must not look stale to another worker
        ).rowcount != 1:
            continue
        try:
            _execute(conn, cfg, pool, router, c)
            conn.execute(
                "UPDATE router_commands SET status='done',updated_at=?,last_error=NULL WHERE id=?",
                (util.iso(), c["id"])
            )
            stats["done"] += 1
        except Exception as e:
            conn_err = isinstance(e, RouterOSConnectionError)
            if conn_err:
                down.add(router["id"])
                pool.drop(router)
            att = c["attempts"] + 1
            dead = att >= c["max_attempts"]
            # A RouterOS request can block until its socket timeout. Exponential backoff
            # must begin when the failure is observed, not when this batch was selected.
            failed_at = util.now()
            failed_at_iso = util.iso(failed_at)
            conn.execute("UPDATE router_commands SET status=?,attempts=?,last_error=?,next_attempt_at=?,updated_at=? WHERE id=?",
                         ("dead" if dead else "pending", att, str(e)[:300],
                          util.iso(failed_at + timedelta(seconds=_backoff(att))), failed_at_iso, c["id"]))
            if dead:
                audit.log(
                    conn,
                    "router.command_dead",
                    "router",
                    router["id"],
                    {"kind": c["kind"], "account_id": c["account_id"], "error": str(e)[:200]}
                )
            stats["dead" if dead else "retry"] += 1
            if not conn_err:
                log.warning("command %s failed: %s", c["id"], e)
    return stats

def _execute(conn, cfg, pool, router, c):
    """Run one queued command on its router (account sync, kick and so on); a disabled router is skipped."""
    if not router["enabled"]:
        return
    adapter = pool.get(router)
    payload = json.loads(c["payload"])
    if c["kind"] == "sync_account":
        reconcile.reconcile_account(conn, cfg, adapter, router, c["account_id"])
    elif c["kind"] == "kick":
        ra = reconcile.get_ra(conn, router, c["account_id"])
        if ra:
            adapter.kick(user=ra["hs_user"], mac=payload.get("mac"))
    elif c["kind"] == "connect_waiting":
        from ..services import network                      # (network imports this module)
        network.connect_waiting(conn, cfg, adapter, router, c["account_id"])
    elif c["kind"] == "full_sync":
        reconcile.poll_router(conn, cfg, adapter, router)
    else:
        raise RouterOSError(f"unknown command {c['kind']}")
