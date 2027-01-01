"""Health monitoring: database, worker heartbeat, every router, internet reachability, command queue and payments."""
import json, os, socket, time
from datetime import timedelta
from . import util, security
from .db import schema_version, latest_version

ORDER = {"ok": 0, "degraded": 1, "down": 2}
WORKER_STALE_MIN_S = 720


def worker_stale_after(cfg):
    """Allow one bounded systemd watchdog/restart window before declaring the worker down."""
    return max(WORKER_STALE_MIN_S, int(cfg.POLL_INTERVAL) * 4 + 30)


def worker_progress_at(conn, cfg):
    """Return the newest durable Worker progress time from its sidecar marker or DB heartbeat."""
    latest = None
    if cfg.DB_PATH != ":memory:":
        marker = os.path.join(os.path.dirname(os.path.realpath(cfg.DB_PATH)), ".wifiyar-worker-progress.json")
        try:
            with open(marker, encoding="utf-8") as stream:
                latest = util.parse(json.load(stream)["at"])
        except (OSError, ValueError, KeyError, TypeError):
            pass
    row = conn.execute(
        "SELECT checked_at FROM health_state WHERE component='worker'"
    ).fetchone()
    if row:
        try:
            database_time = util.parse(row["checked_at"])
            if latest is None or database_time > latest:
                latest = database_time
        except (TypeError, ValueError):
            pass
    return latest

def set_state(conn, component, status, detail=None):
    """Insert or update a component's health row with its status and detail."""
    now = util.iso()
    d = json.dumps(detail or {}, ensure_ascii=False, default=str)
    old = conn.execute("SELECT * FROM health_state WHERE component=?", (component,)).fetchone()
    if old is None:
        conn.execute(
            "INSERT INTO health_state(component,status,detail,checked_at,since) VALUES(?,?,?,?,?)",
            (component, status, d, now, now)
        )
        conn.execute(
            "INSERT INTO health_events(component,from_status,to_status,detail,ts) VALUES(?,?,?,?,?)",
            (component, None, status, d, now)
        )
    elif old["status"] != status:
        conn.execute(
            "UPDATE health_state SET status=?,detail=?,checked_at=?,since=? WHERE component=?",
            (status, d, now, now, component)
        )
        conn.execute(
            "INSERT INTO health_events(component,from_status,to_status,detail,ts) VALUES(?,?,?,?,?)",
            (component, old["status"], status, d, now)
        )
        try:
            from .services import events
            events.emit(conn, "health.changed", {"component": component, "from": old["status"], "to": status})
        except Exception:
            pass
    else:
        conn.execute("UPDATE health_state SET detail=?,checked_at=? WHERE component=?", (d, now, component))

def heartbeat(conn, extra=None):
    """Worker heartbeat: record the worker as ok at the current time."""
    set_state(conn, "worker", "ok", {"beat": util.iso(), **(extra or {})})

def check_database(conn, cfg):
    """Check that the database answers and its schema is the latest; returns (status, detail)."""
    t = time.time()
    try:
        conn.execute("SELECT 1").fetchone()
        v = schema_version(conn)
        size = os.path.getsize(
            cfg.DB_PATH
        ) if cfg.DB_PATH != ":memory:" and os.path.exists(cfg.DB_PATH) else 0
        st = "ok" if v == latest_version() else "degraded"
        return st, {
            "schema_version": v,
            "latest": latest_version(),
            "size_bytes": size,
            "latency_ms": round((time.time() - t) * 1000, 1)
        }
    except Exception as e:
        return "down", {"error": str(e)[:200]}

def check_internet(cfg, timeout=3):
    """Open a TCP connection to each INTERNET_PROBES host:port; returns the connect time in ms per probe."""
    res = {}
    for p in cfg.INTERNET_PROBES:
        host, _, port = p.strip().rpartition(":")
        try:
            t = time.time()
            socket.create_connection((host, int(port)), timeout=timeout).close()
            res[p] = round((time.time() - t) * 1000)
        except OSError:
            res[p] = None
    if not res:
        return "ok", {"note": "no probes configured"}
    up = [k for k, v in res.items() if v is not None]
    return ("ok" if up else "down"), {"probes": res}

def run_checks(conn, cfg, internet=True):
    """Run the health checks (database, worker heartbeat, routers and optionally the internet) and store
    each component's state."""
    st, d = check_database(conn, cfg)
    set_state(conn, "database", st, d)
    set_state(conn, "secret_key", *security.check_key_fingerprint(conn, cfg.SECRET_KEY))
    now = util.now()
    hb = conn.execute("SELECT checked_at FROM health_state WHERE component='worker'").fetchone()
    if hb:
        age = (now - util.parse(hb["checked_at"])).total_seconds()
        # (the worker itself writes 'ok'; the API side downgrades a stale heartbeat when it *reads*: see
        # overall())
    for r in conn.execute("SELECT * FROM routers WHERE enabled=1"):
        age = (now - util.parse(r["last_ok_at"])).total_seconds() if r["last_ok_at"] else None
        stale = age is None or age > max(60, cfg.POLL_INTERVAL * 4)
        set_state(conn, f"router:{r['code']}", "down" if stale else "ok",
                  {"host": r["host"], "last_ok_at": r["last_ok_at"], "last_error": r["last_error"],
                   "tls": bool(r["use_tls"]), "uptime_s": r["router_uptime_s"]})
    if internet:
        st, d = check_internet(cfg)
        set_state(conn, "internet", st, d)
    dead = conn.execute("SELECT COUNT(*) n FROM router_commands WHERE status='dead'").fetchone()["n"]
    old = conn.execute(
        "SELECT COUNT(*) n FROM router_commands WHERE status='pending' AND created_at<?",
        (util.iso(now - timedelta(minutes=10)),)
    ).fetchone()["n"]
    set_state(
        conn, "queue", "degraded" if (dead or old) else "ok", {"dead": dead, "pending_older_than_10min": old}
    )
    last = conn.execute("SELECT MAX(created_at) m FROM backups").fetchone()["m"]
    first = conn.execute("SELECT MIN(created_at) m FROM branches").fetchone()["m"]
    limit = timedelta(hours=cfg.BACKUP_INTERVAL_HOURS * 2)
    age = (now - util.parse(last)) if last else ((now - util.parse(first)) if first else timedelta(0))
    set_state(
        conn,
        "backup",
        "degraded" if age > limit else "ok",
        {"last_backup": last, "age_hours": round(age.total_seconds() / 3600, 1)}
    )
    # No copy outside this server: the backups would die with the disk. Reported as degraded (and explained
    # once a
    # day, see alerts.remind_offsite) until BACKUP_COPY_DIR or BACKUP_COPY_CMD is set. When one is set, the
    # state is
    # written by backup.offsite() after each copy.
    if not (cfg.BACKUP_COPY_DIR or cfg.BACKUP_COPY_CMD):
        set_state(
            conn, "backup_offsite", "degraded", {"result": "none", "note": "no copy outside this server"}
        )
    # "stuck" = a check that should be moving but is not. A payment waiting in the manager's review queue is
    # deliberately parked (its next check may be hours away), so it is NOT stuck.
    stuck = conn.execute(
        "SELECT COUNT(*) n FROM payments WHERE status IN ('verifying','verify_pending') AND updated_at<? AND NOT (needs_review=1 AND next_check_at>?)",
        (util.iso(now - timedelta(minutes=15)), util.iso(now))
    ).fetchone()["n"]
    set_state(
        conn,
        "payments",
        "degraded" if stuck else "ok",
        {"stuck_verifications": stuck, "gateway": cfg.PAYMENT_GATEWAY or "not_configured"}
    )
    from .payments.common import QUIET_START_SQL, UNKNOWN_INITIATION      # imported here: health is loaded very early
    quiet = (UNKNOWN_INITIATION, UNKNOWN_INITIATION)                          # lost-response starts are not manager work (see QUIET_START_SQL)
    review = conn.execute(
        f"SELECT COUNT(*) n FROM payments WHERE needs_review=1 AND NOT {QUIET_START_SQL}", quiet
    ).fetchone()["n"]
    # waiting in the queue for 24 h (not: the payment itself is old)
    old_review = conn.execute(
        f"SELECT COUNT(*) n FROM payments WHERE needs_review=1 AND NOT {QUIET_START_SQL} AND COALESCE(review_since,updated_at)<?",
        (*quiet, util.iso(now - timedelta(hours=24)))
    ).fetchone()["n"]
    set_state(
        conn,
        "payment_review",
        "degraded" if old_review else "ok",
        {"waiting_for_manager": review, "older_than_24h": old_review}
    )

def worker_status(conn, cfg):
    """Return 'down' when the newest durable Worker progress is absent, stale or in the future."""
    progress_at = worker_progress_at(conn, cfg)
    age = (util.now() - progress_at).total_seconds() if progress_at else None
    return "down" if age is None or age < 0 or age >= worker_stale_after(cfg) else "ok"


def overall(conn, cfg):
    """Combine all stored components into (overall status, components); a worker heartbeat older than four
    poll intervals plus 30 s counts as down."""
    comps = {}
    for r in conn.execute("SELECT * FROM health_state ORDER BY component"):
        st = r["status"]
        try:
            detail = json.loads(r["detail"])
            if not isinstance(detail, dict):
                raise ValueError("stored health detail is not an object")
        except (TypeError, ValueError, json.JSONDecodeError):
            detail = {"error": "invalid stored health detail"}
            st = "degraded"
        if st not in ORDER:
            detail = {"error": "invalid stored health status"}
            st = "degraded"
        if r["component"] == "worker":
            heartbeat_status = worker_status(conn, cfg)
            st = "degraded" if detail.get("error") else heartbeat_status
        comps[r["component"]] = {
            "status": st,
            "since": r["since"],
            "checked_at": r["checked_at"],
            "detail": detail
        }
    if "worker" not in comps:
        comps["worker"] = {
            "status": worker_status(conn, cfg),
            "detail": {"note": "worker progress marker or DB heartbeat"}
        }
    comps["api"] = {"status": "ok", "detail": {}}
    worst = max((c["status"] for c in comps.values()), key=lambda s: ORDER[s], default="ok")
    return worst, comps
