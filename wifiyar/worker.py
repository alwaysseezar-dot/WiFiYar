"""Background worker: usage polling/enforcement, command queue, expiry, payment reconciliation, webhooks, health, backups.
Run exactly one instance:  python -m wifiyar.worker"""
import errno, json, logging, os, signal, sys, time
from datetime import timedelta
from . import util, db, health, backup, audit, security, systemd_notify
from .routeros.api import RouterOSError
from .services import credits, orders, reservations, rsv_internet, guest
from . import telegram
from .sync import queue, reconcile
from .routers import AdapterPool
from . import webhooks, alerts
from .payments import service as pay

log = logging.getLogger("wifiyar.worker")

class Worker:
    def __init__(self, cfg, conn, pool=None, gateway=None):
        """Keep the config, connection, router adapter pool and gateway; start the backup and cleanup
        clocks."""
        self.cfg, self.conn, self.pool, self.gateway = cfg, conn, pool or AdapterPool(cfg), gateway
        self._last = {"backup": self._backup_clock(), "cleanup": util.now()}
        self._progress_marker_last_mono = 0.0
    def _backup_clock(self):
        """When the last scheduled-backup interval started. NOT "now" at every start: a worker that is restarted more often than the interval (a deploy, an OOM kill)
        would otherwise never reach its first backup. The newest backup file wins; with none yet, the time of the very first start of the worker counts."""
        if self.cfg.DB_PATH == ":memory:":
            return util.now()
        try:
            return backup.last_backup_at(self.cfg) or backup.first_start_marker(self.cfg)
        except Exception:
            log.exception("could not work out the last backup time")
            return util.now()
    def _backup_due(self):
        """Due once a whole interval has passed since the last SUCCESSFUL backup. After a failed attempt (disk full, no permission) it is tried again every
        BACKUP_RETRY_MINUTES, not only after another full interval."""
        now = util.now()
        if (now - self._last["backup"]).total_seconds() < self.cfg.BACKUP_INTERVAL_HOURS * 3600:
            return False
        tried = getattr(self, "_backup_tried", None)
        if tried and (now - tried).total_seconds() < self.cfg.BACKUP_RETRY_MINUTES * 60:
            return False
        self._backup_tried = now
        return True

    def _scheduled_backup(self):
        """Make a scheduled backup and reset the backup clock; when it fails the clock stays, so it is
        retried soon."""
        result = backup.create(
            self.cfg, "scheduled", self.conn, progress=lambda: self._progress("backup", persist=False)
        )  # An exception leaves the clock unchanged; the guard logs it for retry.
        self._last["backup"] = util.now()
        self._backup_tried = None
        return result

    def _due(self, key, every_s, force):
        """True when `every_s` seconds passed since `key` last ran (or `force`); marks it as run now."""
        now = util.now()
        if force or key not in self._last or (now - self._last[key]).total_seconds() >= every_s:
            self._last[key] = now
            return True
        return False
    def _write_progress_marker(self, step, force=False):
        """Atomically persist a secret-free marker, throttled during long SQLite operations."""
        if self.cfg.DB_PATH == ":memory:":
            return
        now_mono = time.monotonic()
        if not force and now_mono - self._progress_marker_last_mono < 10:
            return
        directory = os.path.dirname(os.path.realpath(self.cfg.DB_PATH))
        path = os.path.join(directory, ".wifiyar-worker-progress.json")
        temporary = path + ".%s.tmp" % os.getpid()
        try:
            os.makedirs(directory, exist_ok=True)
            with open(temporary, "w", encoding="utf-8") as stream:
                json.dump({"at": util.iso(), "step": step, "pid": os.getpid()}, stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(temporary, 0o600)
            os.replace(temporary, path)
            self._progress_marker_last_mono = now_mono
        except OSError:
            log.exception("worker progress marker could not be written")
            try:
                os.unlink(temporary)
            except OSError:
                pass

    def _progress(self, step, persist=True):
        """Feed systemd after progress; optionally persist the DB heartbeat outside long SQLite operations."""
        if persist:
            try:
                health.heartbeat(self.conn, {"interval": self.cfg.POLL_INTERVAL, "step": step})
            except Exception:
                log.exception("worker heartbeat write failed during %s", step)
                return
        self._write_progress_marker(step, force=persist)
        systemd_notify.notify("WATCHDOG=1")

    def _guard(self, name, fn, out):
        """Run one worker step and store its result in `out`; a failure is logged and stored as {error} so
        the other steps still run."""
        try:
            out[name] = fn()
        except Exception as e:
            log.exception("worker step %s failed", name)
            out[name] = {"error": str(e)[:200]}
        finally:
            self._progress(name)

    def tick(self, force=False):
        """One worker cycle: run each step (expiry, router command queue, router polling and the other
        timed jobs) under its own guard; returns each step's result."""
        c, cfg, out = self.conn, self.cfg, {}
        def expiry():
            """Expire due credit (queueing a router sync for each account) and stale tokens."""
            accts = credits.expire_due(c)
            for a in accts:
                queue.enqueue_account_sync(c, a)
            return {"expired_accounts": accts, "tokens_expired": orders.expire_stale(c)}
        self._guard("expiry", expiry, out)
        self._guard("queue", lambda: queue.run_due(c, cfg, self.pool), out)
        self._guard("polls", self.poll_all, out)
        if self.gateway and self._due("payments", 30, force):
            self._guard("payments", lambda: pay.reconcile(c, cfg, self.gateway), out)
        if self._due("alerts", 15, force):
            self._guard("alerts", lambda: alerts.process(c, cfg) + alerts.remind_offsite(c, cfg), out)
        if self._due("audit_incremental", 30, force):
            self._guard("audit_incremental", self._verify_audit_incremental, out)
        if self._due("token_brake", 30, force):
            self._guard("token_brake", lambda: orders.refresh_token_brake(c, cfg), out)
        if self._due("health", 30, force):
            self._guard("health", lambda: health.run_checks(c, cfg), out)
        if self._backup_due():
            self._guard("backup", self._scheduled_backup, out)
        if self._due("cleanup", 3600, False):
            self._guard("cleanup", self.cleanup, out)
        if self._due("reservations", 30, force):
            self._guard("reservations", lambda: reservations.sweep(c, cfg), out)
        if self._due("guest_purge", 3600, False):
            self._guard("guest_purge", lambda: guest.purge(c), out)
        if self._due("rsv_internet", 30, force):
            self._guard("rsv_internet", lambda: rsv_internet.sync(c, cfg), out)
        self._guard("telegram", self.fast_tick, out)
        self._guard("config", self.config_watch, out)
        # Deliver webhooks last, with one short request per cycle, so an unavailable endpoint
        # cannot delay expiry, router polling, payment reconciliation, reservations or health checks.
        if self._due("webhooks", 10, force):
            self._guard("webhooks", lambda: webhooks.deliver_due(
                c, cfg, timeout=3, limit=1, on_progress=lambda: self._progress("webhooks")
            ), out)
        health.heartbeat(c, {"interval": cfg.POLL_INTERVAL})
        return out

    def fast_tick(self):
        """Cheap, called every ~2s by run_forever: bot button presses + queued notifications."""
        return {"polled": telegram.poll(self.conn, self.cfg), **telegram.deliver_due(self.conn, self.cfg)}

    def config_watch(self):
        """Pricing/policy changed (by anyone, through any path): tell subscribers once. The version is bumped by DB triggers."""
        from . import settings
        from .services import events
        v = settings.version(self.conn)
        row = self.conn.execute("SELECT value FROM kv_state WHERE key='announced_config'").fetchone()
        last = int(row["value"]) if row else None
        if last is None or v != last:
            with __import__("wifiyar.db", fromlist=["tx"]).tx(self.conn):
                if last is not None:
                    events.emit(self.conn, "config.changed", {"version": v})
                self.conn.execute(
                    "INSERT INTO kv_state(key,value) VALUES('announced_config',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (str(v),)
                )
            return {"version": v, "announced": last is not None}
        return {"version": v}

    def poll_all(self):
        """Poll every enabled router; the failure of one router is recorded and does not stop the others."""
        res = {}
        for r in self.conn.execute("SELECT * FROM routers WHERE enabled=1").fetchall():
            try:
                res[r["code"]] = reconcile.poll_router(self.conn, self.cfg, self.pool.get(r), r)
            except RouterOSError as e:
                res[r["code"]] = self._router_failed(r, str(e))
            except Exception as e:
                # anything else going wrong with ONE router (a bug, a malformed answer, a socket error that
                # was not wrapped) must not stop the polling of the others
                log.exception("polling router %s failed", r["code"])
                res[r["code"]] = self._router_failed(r, "internal error: %s: %s" % (type(e).__name__, e))
            finally:
                self._progress("router:" + r["code"])
        return res

    def _router_failed(self, r, text):
        """Mark a router down with the error text (audited once, when the status changes) and drop its
        cached adapter."""
        self.pool.drop(r)
        was = r["status"]
        self.conn.execute(
            "UPDATE routers SET status='down',last_error=?,last_poll_at=? WHERE id=?", (text[:300], util.iso(), r["id"])
        )
        if was != "down":
            audit.log(self.conn, "router.down", "router", r["id"], {"error": text[:200]})
        return {"error": text[:120]}

    def _verify_audit_incremental(self):
        """Verify new audit rows since the last checkpoint and update integrity health."""
        good, info = audit.verify_incremental(
            self.conn, on_progress=lambda: self._progress("audit_incremental", persist=False)
        )
        health.set_state(self.conn, "audit_integrity", "ok" if good else "degraded",
                         {"mode": "incremental", "verified_through": info if good else None,
                          "first_bad_id": None if good else info})
        return {"ok": good, "verified_through": info if good else None}

    def cleanup(self):
        """Housekeeping plus periodic FULL audit-chain verification; audit rows are never pruned."""
        good, info = audit.full_verify_and_checkpoint(
            self.conn, on_progress=lambda: self._progress("audit_full_verify", persist=False)
        )
        health.set_state(self.conn, "audit_integrity", "ok" if good else "degraded",
                         {"mode": "full", "rows": info if good else None,
                          "first_bad_id": None if good else info})
        security.purge_rate_limits(self.conn)
        self.conn.execute(
            "DELETE FROM web_sessions WHERE expires_at<? OR revoked_at<?",
            (util.iso(), util.iso(util.now() - timedelta(days=7)))
        )
        self.conn.execute(
            "DELETE FROM router_commands WHERE status='done' AND updated_at<?",
            (util.iso(util.now() - timedelta(days=3)),)
        )
        self.conn.execute(
            "DELETE FROM notifications WHERE seen_at IS NOT NULL AND seen_at<?",
            (util.iso(util.now() - timedelta(days=30)),)
        )
        self.conn.execute(      # a notification nobody ever opened does not live for ever either
            "DELETE FROM notifications WHERE seen_at IS NULL AND created_at<?", (util.iso(util.now() - timedelta(days=90)),)
        )
        return {"ok": good, "audit_rows": info if good else None, "first_bad_id": None if good else info}

# the systemd unit lists the exit codes below in RestartPreventExitStatus so a refused copy does not restart
# in a loop
EXIT_ALREADY_RUNNING = 3
EXIT_LOCK_UNAVAILABLE = 4     # WORKER_LOCK_REQUIRED=1 and no lock could be taken
LOCK_BUSY_ERRNOS = {errno.EAGAIN, errno.EWOULDBLOCK, errno.EACCES, errno.EDEADLK}      # "somebody else holds it" (EACCES: Windows)


class InstanceLock:
    """state: held (we own it), busy (another worker owns it), unavailable (the file system cannot lock: see reason), none (in-memory database, nothing to lock)."""

    def __init__(self, state, handle=None, reason=""):
        """Keep the lock state (for example 'busy'), its file handle and a reason."""
        self.state, self.handle, self.reason = state, handle, reason

    def release(self):
        """Close the lock file so another worker may start."""
        if self.handle:
            self.handle.close()
            self.handle = None


def single_instance(cfg):
    """Exclusive lock on <real path of the database>.worker.lock for the life of the process. The path is resolved (symlinks) and its folder created first, so two
    workers cannot end up with different lock files for the same database, and a first start in a not-yet-existing folder is protected too."""
    if cfg.DB_PATH == ":memory:":
        return InstanceLock("none")
    path = os.path.realpath(cfg.DB_PATH) + ".worker.lock"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fh = open(path, "a+")
    except OSError as e:
        return InstanceLock("unavailable", reason="cannot create %s: %s" % (path, e))
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as e:
        fh.close()
        if e.errno in LOCK_BUSY_ERRNOS or isinstance(e, BlockingIOError):
            return InstanceLock("busy")
        return InstanceLock(
            "unavailable",
            reason="the file system does not support locking (%s): %s" % (
                errno.errorcode.get(e.errno, e.errno), e
            )
        )
    try:
        fh.seek(0)
        fh.truncate()
        fh.write(str(os.getpid()))
        fh.flush()
    except OSError:
        pass
    return InstanceLock("held", fh)


def run_forever(cfg, gateway=None):
    """Run the worker until stopped: exit when another worker holds the database lock, otherwise tick
    repeatedly."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    lock = single_instance(cfg)
    if lock.state == "busy":
        log.error(
            "another WifiYar worker is already running on this database (%s); exiting. Two workers would poll the routers, the payments and the Telegram bot twice.",
            cfg.DB_PATH
        )
        return EXIT_ALREADY_RUNNING
    if lock.state == "unavailable":
        if cfg.WORKER_LOCK_REQUIRED:
            log.error(
                "the single-instance lock is not available (%s) and WORKER_LOCK_REQUIRED is set; exiting.",
                lock.reason
            )
            return EXIT_LOCK_UNAVAILABLE
        log.warning(
            "STARTING WITHOUT THE SINGLE-INSTANCE LOCK (%s). Make sure only ONE worker runs; set WORKER_LOCK_REQUIRED=1 to refuse instead.",
            lock.reason
        )
    conn = db.connect(cfg.DB_PATH)
    db.migrate(conn)
    health.set_state(
        conn,
        "worker_lock",
        "degraded" if lock.state == "unavailable" else "ok",
        {"lock": lock.state, "reason": lock.reason}
    )
    w = Worker(cfg, conn, gateway=gateway)
    # Do not refresh the durable heartbeat merely because the process started.
    # A process that repeatedly hangs after startup must remain stale for the
    # independent watchdog until it completes a real Worker step.
    stop = []
    signal.signal(signal.SIGTERM, lambda *a: stop.append(1))
    signal.signal(signal.SIGINT, lambda *a: stop.append(1))
    log.info("worker started (poll every %ss)", cfg.POLL_INTERVAL)
    systemd_notify.notify("READY=1\nWATCHDOG=1\nSTATUS=WifiYar worker ready")
    next_full = 0
    while not stop:
        if time.time() >= next_full:
            t = time.time()
            next_full = t + cfg.POLL_INTERVAL
            # a failure outside the guarded steps (e.g. the heartbeat write) must not kill the worker
            try:
                w.tick()
            except Exception:
                log.exception("worker tick failed")
        else:
            # bot buttons answer within ~2 s instead of waiting for the next full cycle
            try:
                w.fast_tick()
            except Exception:
                log.exception("fast tick failed")
            finally:
                w._progress("fast_tick")
        time.sleep(2)
    systemd_notify.notify("STOPPING=1")
    w.pool.close()
    log.info("worker stopped")
    lock.release()
