"""Customer-facing network actions: connect a device (portal login), list/replace devices, kick sessions."""
import secrets
from .. import util, audit
from datetime import timedelta
from ..db import tx
from ..routeros.api import RouterOSError, RouterOSTrap, RouterOSConnectionError
from ..sync import reconcile, queue
from . import credits

class ConnectError(Exception):
    def __init__(self, code, message, extra=None):
        """Keep a machine-readable code, a message and optional extra data."""
        super().__init__(message)
        self.code, self.message, self.extra = code, message, extra or {}

MESSAGES = {"login_url_invalid": "آدرس ورود هات‌اسپات معتبر نیست؛ دوباره به وای‌فای وصل شوید یا به صندوق اطلاع دهید.",
    "no_credit": "اعتبار فعالی برای این شعبه ندارید.",
    "device_limit": "تعداد دستگاه‌های مجاز شما پر شده است. اگر تازه تنظیم وای‌فای گوشی را عوض کرده‌اید، چند دقیقه صبر کنید یا یکی از دستگاه‌های قبلی را قطع کنید.",
    "blocked": "این دستگاه مسدود شده است.",
            "host_mismatch": "اتصال شما به شبکه وای‌فای تأیید نشد؛ دوباره به شبکه وصل شوید.", "router_down": "شبکه موقتاً در دسترس نیست؛ چند لحظه بعد تلاش کنید.",
            "suspended": "حساب شما مسدود است.", "router_error": "خطا در فعال‌سازی اینترنت؛ با پشتیبانی تماس بگیرید.",
            "reservation_router": "این رزرو قبلاً به روتر دیگری متصل شده است؛ برای جابه‌جایی با پشتیبانی تماس بگیرید.",
            "connect_busy": "درخواست اتصال شما در حال پردازش است؛ چند لحظه بعد دوباره تلاش کنید."}

def note_waiting(conn, adapter, router, account_id, mac, ip, reason="no_credit"):
    """The signed-in customer's device could not be connected yet (no credit, or the device limit is full). Remember it: when credit arrives it is connected
    by itself, no button to press. Only a device the router really sees on the guest network and that is not logged in yet is remembered."""
    mac = util.norm_mac(mac)
    if not mac or not ip:
        return False
    try:
        host = adapter.find_host(mac=mac)
    except RouterOSError:
        return False
    if not host or host["ip"] != ip or host["authorized"]:
        return False
    now = util.iso()
    with tx(conn):
        conn.execute(
            "DELETE FROM waiting_devices WHERE updated_at<?", (util.iso(util.now() - timedelta(days=1)),)
        )
        conn.execute("""INSERT INTO waiting_devices(account_id,router_id,mac,ip,reason,created_at,updated_at) VALUES(?,?,?,?,?,?,?)
                        ON CONFLICT(account_id,router_id,mac) DO UPDATE SET ip=excluded.ip, reason=excluded.reason, updated_at=excluded.updated_at""", (account_id, router["id"], mac, ip, reason, now, now))
    return True

def is_waiting(conn, cfg, account_id, router_id, mac):
    """True when this device was recorded as waiting to connect within the last WAITING_DEVICE_MIN minutes."""
    cut = util.iso(util.now() - timedelta(minutes=cfg.WAITING_DEVICE_MIN))
    return conn.execute(
        "SELECT 1 FROM waiting_devices WHERE account_id=? AND router_id=? AND mac=? AND updated_at>=?",
        (account_id, router_id, util.norm_mac(mac), cut)
    ).fetchone() is not None

PERMANENT_REFUSALS = ("suspended", "blocked")
TRANSIENT_REFUSALS = ("router_error", "host_mismatch")

def connect_waiting(conn, cfg, adapter, router, account_id, reasons=None, raise_transient=True):
    """Try this account's waiting devices that are still on the guest Wi-Fi and still not logged in. Returns how many were connected.
    (Only in api login mode: in form mode the customer's browser has to submit the login itself.)
    Waiting for credit / a free slot is not a failure: the record stays and an event (credit, kick, a session that ended) wakes it again.
    A transient failure (router error, address changed) raises at the END of the loop, after the other devices were tried, so the queue retries the job with backoff."""
    if router["login_mode"] != "api":
        return 0
    cut = util.iso(util.now() - timedelta(minutes=cfg.WAITING_DEVICE_MIN))
    n = 0
    transient = set()
    acct = conn.execute("SELECT * FROM accounts WHERE id=?", (account_id,)).fetchone()
    for w in conn.execute(
        "SELECT * FROM waiting_devices WHERE account_id=? AND router_id=? AND updated_at>=? ORDER BY id",
        (account_id, router["id"], cut)
    ).fetchall():
        if reasons and w["reason"] not in reasons:
            continue
        try:
            host = adapter.find_host(mac=w["mac"])
        # the router is unreachable: let the queue retry the WHOLE job later (backoff), do not report it as
        # done
        except RouterOSConnectionError:
            raise
        # a problem with this one device only: go on with the next, retry the job afterwards
        except RouterOSError:
            transient.add("router_error")
            continue
        if not host or host["authorized"]:
            # gone, or connected some other way
            conn.execute("DELETE FROM waiting_devices WHERE id=?", (w["id"],))
            continue
        # remember=False: our own tries must not keep the record alive past its time
        try:
            connect_device(conn, cfg, adapter, router, acct, w["mac"], host["ip"], remember=False)
        except ConnectError as e:
            # the router went away in the middle: retry the job later
            if e.code == "router_down":
                raise RouterOSConnectionError(e.message) from e
            # suspended / blocked: waiting is pointless
            if e.code in PERMANENT_REFUSALS:
                conn.execute("DELETE FROM waiting_devices WHERE id=?", (w["id"],))
            elif e.code in TRANSIENT_REFUSALS:
                transient.add(e.code)
            continue
        audit.log(
            conn, "device.auto_connected", "account", account_id, {"router": router["code"], "mac": w["mac"]}
        )
        n += 1
    if transient and raise_transient:
        raise RouterOSError(
            "a waiting device could not be connected yet (" + ", ".join(sorted(transient)) + "); will retry"
        )
    return n

def connect_waiting_sweep(conn, cfg, adapter, router):
    """Called by the worker's regular poll. Devices that wait for a FREE SLOT can come in without any event (the old session just got idle long enough to be
    replaced), so they are tried on every poll. Devices that wait for credit are woken by the credit itself."""
    if router["login_mode"] != "api":
        return 0
    cut = util.iso(util.now() - timedelta(minutes=cfg.WAITING_DEVICE_MIN))
    n = 0
    for r in conn.execute(
        "SELECT DISTINCT account_id FROM waiting_devices WHERE router_id=? AND reason='device_limit' AND updated_at>=?",
        (router["id"], cut)
    ).fetchall():
        n += connect_waiting(
            conn, cfg, adapter, router, r["account_id"], reasons=("device_limit",), raise_transient=False
        )
    return n

def _free_idle_sessions(conn, cfg, adapter, router, account_id, live, mac, in_use, allowed):
    """The device limit is full, but the same signed-in person comes from a NEW address (a phone's rotating "private Wi-Fi address"). Free the sessions of this
    account that have been idle for SESSION_REPLACE_IDLE_MIN minutes. All or nothing: never disconnect a session that is still carrying traffic."""
    limit = cfg.SESSION_REPLACE_IDLE_MIN * 60
    if limit <= 0:
        return set()
    need = len(in_use - {mac}) - allowed + 1
    idle = sorted(
        (a for a in live if a["mac"] != mac and a.get("idle_s", 0) >= limit), key=lambda a: -a["idle_s"]
    )
    if need <= 0 or len(idle) < need:
        return set()
    freed = set()
    for a in idle[:need]:
        adapter.kick(mac=a["mac"])                              # by MAC only: kick(user=...) would disconnect every device of the account
        audit.log(
            conn,
            "device.replaced",
            "account",
            account_id,
            {"router": router["code"], "old_mac": a["mac"], "new_mac": mac, "idle_s": a["idle_s"]}
        )
        freed.add(a["mac"])
    return freed

def connect_device(conn, cfg, adapter, router, account, mac, ip, remember=True):
    """Authorise this device on the router. Real effects: hotspot user is (re)written with current limits/profile, then the device is logged in.
    Returns {'mode': 'api'|'form', 'hs_user', 'password'(form mode only), 'already': bool}."""
    mac = util.norm_mac(mac)
    if not mac or not ip:
        raise ConnectError("host_mismatch", MESSAGES["host_mismatch"])
    if account["status"] != "active":
        raise ConnectError("suspended", MESSAGES["suspended"])
    dev = conn.execute("SELECT * FROM devices WHERE account_id=? AND mac=?", (account["id"], mac)).fetchone()
    if dev and dev["blocked"]:
        raise ConnectError("blocked", MESSAGES["blocked"])
    gs = credits.usable_grants(conn, account["id"], router["branch_id"])
    if not gs:
        if remember:
            note_waiting(conn, adapter, router, account["id"], mac, ip, "no_credit")
        raise ConnectError("no_credit", MESSAGES["no_credit"])
    hs = reconcile.hs_name(router, account["id"])
    try:
        host = adapter.find_host(mac=mac)                       # anti-spoofing: the MAC/IP pair must really be a hotspot host right now
        if not host or host["ip"] != ip:
            raise ConnectError("host_mismatch", MESSAGES["host_mismatch"])
        live = [a for a in adapter.list_active(router["user_prefix"]) if a["user"] == hs]
        if any(a["mac"] == mac for a in live):
            conn.execute(
                "DELETE FROM waiting_devices WHERE account_id=? AND router_id=? AND mac=?",
                (account["id"], router["id"], mac)
            )
            return {"mode": "api", "hs_user": hs, "already": True}
        allowed = gs[0]["devices"]
        other = {
            r["mac"] for r in conn.execute(
                "SELECT mac FROM sessions WHERE account_id=? AND router_id<>? "
                "AND reservation_id IS NULL AND ended_at IS NULL",
                (account["id"], router["id"])
            )
        }
        in_use = {a["mac"] for a in live} | other
        if len(in_use - {mac}) >= allowed:
            freed = _free_idle_sessions(conn, cfg, adapter, router, account["id"], live, mac, in_use, allowed)
            if freed:
                live = [a for a in live if a["mac"] not in freed]
                in_use = {a["mac"] for a in live} | other
        if len(in_use - {mac}) >= allowed:
            if remember:
                note_waiting(conn, adapter, router, account["id"], mac, ip, "device_limit")
            raise ConnectError(
                "device_limit", MESSAGES["device_limit"], {"devices": sorted(in_use), "allowed": allowed}
            )
        pw = secrets.token_urlsafe(12)                          # one-time hotspot password, rotated on every login, never stored
        reconcile.reconcile_account(conn, cfg, adapter, router, account["id"], password=pw, create=True)
        if router["login_mode"] == "api":
            adapter.login(hs, pw, ip, mac)
            reconcile.sync_sessions(conn, router, adapter.list_active(router["user_prefix"]))
    except ConnectError:
        raise
    except RouterOSConnectionError as e:
        raise ConnectError("router_down", MESSAGES["router_down"]) from e
    except RouterOSTrap as e:
        audit.log(
            conn,
            "connect.router_trap",
            "account",
            account["id"],
            {"router": router["code"], "message": e.message}
        )
        raise ConnectError("router_error", MESSAGES["router_error"], {"detail": e.message}) from e
    with tx(conn):
        reconcile.touch_device(conn, account["id"], mac, ip)
        conn.execute(
            "DELETE FROM waiting_devices WHERE account_id=? AND router_id=? AND mac=?",
            (account["id"], router["id"], mac)
        )
        audit.log(
            conn,
            "device.connected",
            "account",
            account["id"],
            {"router": router["code"], "mac": mac, "ip": ip}
        )
    return {
        "mode": router["login_mode"],
        "hs_user": hs,
        "password": pw if router["login_mode"] == "form" else None,
        "already": False
    }

def connect_reservation_device(conn, cfg, adapter, router, account, reservation, mac, ip):
    """Connect using the reservation identity without holding SQLite's writer lock over RouterOS I/O."""
    mac = util.norm_mac(mac)
    if not mac or not ip:
        raise ConnectError("host_mismatch", MESSAGES["host_mismatch"])

    reservation_id = reservation["id"]
    lock_token = secrets.token_urlsafe(24)
    lock_seconds = max(180, min(600, int(getattr(cfg, "ROUTER_TIMEOUT", 6)) * 20))
    now = util.now()
    now_iso = util.iso(now)
    lock_expiry = util.iso(now + timedelta(seconds=lock_seconds))
    lock_acquired = False

    try:
        # Validate and claim the reservation in one short transaction. The lease serializes
        # concurrent connect attempts across web processes without spanning network calls.
        with tx(conn):
            booking = conn.execute(
                """SELECT r.id,r.account_id,r.status,r.ends_at,a.status account_status,
                          a.branch_id account_branch,s.branch_id resource_branch
                   FROM reservations r
                   JOIN accounts a ON a.id=r.account_id
                   JOIN resources s ON s.id=r.resource_id
                   WHERE r.id=? AND r.account_id=?""",
                (reservation_id, account["id"])
            ).fetchone()
            if (
                not booking
                or booking["status"] not in ("confirmed", "checked_in")
                or util.parse(booking["ends_at"]) <= now
            ):
                raise ConnectError("no_credit", MESSAGES["no_credit"])
            if booking["account_status"] != "active" or account["status"] != "active":
                raise ConnectError("suspended", MESSAGES["suspended"])
            if (
                (booking["account_branch"] is not None and booking["account_branch"] != router["branch_id"])
                or (booking["resource_branch"] is not None and booking["resource_branch"] != router["branch_id"])
            ):
                raise ConnectError("host_mismatch", MESSAGES["host_mismatch"])
            grants = credits.usable_grants_for_reservation(
                conn, booking["account_id"], booking["id"], router["branch_id"]
            )
            if not grants:
                raise ConnectError("no_credit", MESSAGES["no_credit"])
            device = conn.execute(
                "SELECT blocked FROM devices WHERE account_id=? AND mac=?",
                (booking["account_id"], mac)
            ).fetchone()
            if device and device["blocked"]:
                raise ConnectError("blocked", MESSAGES["blocked"])
            claimed = conn.execute(
                """INSERT INTO reservation_connect_locks(
                       reservation_id,token,expires_at,created_at
                   ) VALUES(?,?,?,?)
                   ON CONFLICT(reservation_id) DO UPDATE SET
                       token=excluded.token,
                       expires_at=excluded.expires_at,
                       created_at=excluded.created_at
                   WHERE reservation_connect_locks.expires_at<=?""",
                (booking["id"], lock_token, lock_expiry, now_iso, now_iso)
            )
            if claimed.rowcount != 1:
                raise ConnectError("connect_busy", MESSAGES["connect_busy"])
            lock_acquired = True

        # No BEGIN IMMEDIATE transaction is open below this point. RouterOS API calls can
        # take seconds or time out without blocking POS, payments, reservations or worker writes.
        host = adapter.find_host(mac=mac)
        if not host or host["ip"] != ip:
            raise ConnectError("host_mismatch", MESSAGES["host_mismatch"])

        try:
            rra = reconcile.ensure_rra(conn, router, booking["id"], booking["account_id"])
        except ValueError as exc:
            if "another router" in str(exc) or "account mismatch" in str(exc):
                raise ConnectError(
                    "reservation_router", MESSAGES["reservation_router"]
                ) from exc
            raise
        hs = rra["hs_user"]
        live = [
            item for item in adapter.list_active(router["user_prefix"])
            if item["user"] == hs
        ]
        if any(item["mac"] == mac for item in live):
            return {
                "mode": router["login_mode"],
                "hs_user": hs,
                "password": None,
                "already": True
            }
        if host["authorized"]:
            raise ConnectError("host_mismatch", MESSAGES["host_mismatch"])
        allowed = grants[0]["devices"]
        if len({item["mac"] for item in live}) >= allowed:
            raise ConnectError("device_limit", MESSAGES["device_limit"])

        password = secrets.token_urlsafe(12)
        state = reconcile.reconcile_reservation(
            conn, cfg, adapter, router, booking["id"], password=password, create=True
        )
        if state["state"] != "enabled":
            raise ConnectError("no_credit", MESSAGES["no_credit"])

        if router["login_mode"] == "api":
            adapter.login(hs, password, ip, mac)
            active = adapter.list_active(router["user_prefix"])
            reconcile.sync_sessions(conn, router, active)

        # Re-read the booking, entitlement and device block after the external side effect.
        # A concurrent cancellation/revocation must not leave the hotspot session authorized.
        failure = None
        with tx(conn):
            latest = conn.execute(
                """SELECT r.id,r.account_id,r.status,r.ends_at,a.status account_status,
                          a.branch_id account_branch,s.branch_id resource_branch
                   FROM reservations r
                   JOIN accounts a ON a.id=r.account_id
                   JOIN resources s ON s.id=r.resource_id
                   WHERE r.id=? AND r.account_id=?""",
                (booking["id"], booking["account_id"])
            ).fetchone()
            if (
                not latest
                or latest["status"] not in ("confirmed", "checked_in")
                or util.parse(latest["ends_at"]) <= util.now()
            ):
                failure = ConnectError("no_credit", MESSAGES["no_credit"])
            elif latest["account_status"] != "active":
                failure = ConnectError("suspended", MESSAGES["suspended"])
            elif (
                (latest["account_branch"] is not None and latest["account_branch"] != router["branch_id"])
                or (latest["resource_branch"] is not None and latest["resource_branch"] != router["branch_id"])
            ):
                failure = ConnectError("host_mismatch", MESSAGES["host_mismatch"])
            elif not credits.usable_grants_for_reservation(
                conn, latest["account_id"], latest["id"], router["branch_id"]
            ):
                failure = ConnectError("no_credit", MESSAGES["no_credit"])
            else:
                current_device = conn.execute(
                    "SELECT blocked FROM devices WHERE account_id=? AND mac=?",
                    (latest["account_id"], mac)
                ).fetchone()
                if current_device and current_device["blocked"]:
                    failure = ConnectError("blocked", MESSAGES["blocked"])
            if failure is None:
                reconcile.touch_device(conn, latest["account_id"], mac, ip)
                conn.execute(
                    "DELETE FROM waiting_devices WHERE account_id=? AND router_id=? AND mac=?",
                    (latest["account_id"], router["id"], mac)
                )
                audit.log(
                    conn, "reservation.device_connected", "reservation", latest["id"],
                    {"router": router["code"], "mac": mac}
                )

        if failure is not None:
            # Compensate outside the writer transaction. A full_sync is queued if the router
            # became unreachable while trying to revoke the just-created authorization.
            try:
                if failure.code == "blocked":
                    adapter.kick(mac=mac)
                else:
                    adapter.kick(user=hs)
                    adapter.remove_user(hs)
                if router["login_mode"] == "api":
                    reconcile.sync_sessions(
                        conn, router, adapter.list_active(router["user_prefix"])
                    )
            except RouterOSError:
                queue.enqueue(conn, router["id"], "full_sync")
            raise failure

        return {
            "mode": router["login_mode"],
            "hs_user": hs,
            "password": password if router["login_mode"] == "form" else None,
            "already": False
        }
    except ConnectError:
        raise
    except RouterOSConnectionError as exc:
        raise ConnectError("router_down", MESSAGES["router_down"]) from exc
    except RouterOSTrap as exc:
        audit.log(
            conn, "reservation.connect_router_trap", "reservation", reservation_id,
            {"router": router["code"], "message": exc.message}
        )
        raise ConnectError(
            "router_error", MESSAGES["router_error"], {"detail": exc.message}
        ) from exc
    finally:
        if lock_acquired:
            with tx(conn):
                conn.execute(
                    "DELETE FROM reservation_connect_locks WHERE reservation_id=? AND token=?",
                    (reservation_id, lock_token)
                )


def kick(conn, cfg, pool, account_id, mac=None, reason="kicked", router_id=None, branch_id=None):
    """Disconnect within an optional router/branch scope and leave durable commands for unavailable routers."""
    sql = (
        "SELECT ra.* FROM router_accounts ra JOIN routers r ON r.id=ra.router_id "
        "JOIN accounts a ON a.id=ra.account_id WHERE ra.account_id=?"
    )
    params = [account_id]
    if router_id is not None:
        sql += " AND ra.router_id=?"
        params.append(router_id)
    if branch_id is not None:
        sql += " AND r.branch_id=? AND (a.branch_id IS NULL OR a.branch_id=?)"
        params.extend((branch_id, branch_id))
    for ra in conn.execute(sql, params).fetchall():
        router = conn.execute("SELECT * FROM routers WHERE id=?", (ra["router_id"],)).fetchone()
        done = False
        try:
            if router["enabled"]:
                pool.get(router).kick(user=ra["hs_user"], mac=mac)
                done = True
        except RouterOSError:
            pool.drop(router)
        conn.execute("UPDATE sessions SET ended_at=?,end_reason=? WHERE router_id=? AND account_id=? AND reservation_id IS NULL AND ended_at IS NULL" + (" AND mac=?" if mac else ""),
                     (util.iso(), reason, router["id"], account_id, *([mac] if mac else [])))
        if not done:
            queue.enqueue(conn, router["id"], "kick", account_id, {"mac": mac})
        queue.wake_waiting(conn, account_id, router["id"])                    # a slot was freed: a device waiting because the limit was full may come in now
    audit.log(conn, "session.kicked", "account", account_id, {"mac": mac, "reason": reason})

DEVICE_RECENT_DAYS = 30
_ONLINE = "(SELECT COUNT(*) FROM sessions s WHERE s.device_id=d.id AND s.reservation_id IS NULL AND s.ended_at IS NULL)"
DEVICES_SQL = f"""SELECT d.*, {_ONLINE} online FROM devices d
    WHERE d.account_id=:acc AND (:all=1 OR d.last_seen_at>=:cut OR d.blocked=1 OR EXISTS(SELECT 1 FROM sessions s WHERE s.device_id=d.id AND s.reservation_id IS NULL AND s.ended_at IS NULL))
    ORDER BY d.last_seen_at DESC"""
HIDDEN_SQL = """SELECT COUNT(*) n FROM devices d WHERE d.account_id=:acc AND d.last_seen_at<:cut AND d.blocked=0
    AND NOT EXISTS(SELECT 1 FROM sessions s WHERE s.device_id=d.id AND s.reservation_id IS NULL AND s.ended_at IS NULL)"""
def _cut():
    """ISO cutoff for 'recently seen' devices: DEVICE_RECENT_DAYS days ago."""
    return util.iso(util.now() - timedelta(days=DEVICE_RECENT_DAYS))

def account_devices(conn, account_id, all_=False, branch_id=None):
    """Devices for a customer, optionally limited to those seen on a router in one branch."""
    online_sql = _ONLINE
    if branch_id is not None:
        online_sql = (
            "(SELECT COUNT(*) FROM sessions s JOIN routers r ON r.id=s.router_id "
            "WHERE s.device_id=d.id AND s.reservation_id IS NULL AND s.ended_at IS NULL AND r.branch_id=:branch)"
        )
    sql = f"SELECT d.*, {online_sql} online FROM devices d WHERE d.account_id=:acc"
    params = {"acc": account_id}
    if branch_id is not None:
        sql += (
            " AND EXISTS (SELECT 1 FROM sessions s JOIN routers r ON r.id=s.router_id "
            "WHERE s.device_id=d.id AND s.reservation_id IS NULL AND r.branch_id=:branch)"
        )
        params["branch"] = branch_id
    sql += (
        " AND (:all=1 OR d.last_seen_at>=:cut OR d.blocked=1 "
        "OR EXISTS(SELECT 1 FROM sessions s WHERE s.device_id=d.id AND s.reservation_id IS NULL AND s.ended_at IS NULL)) "
        "ORDER BY d.last_seen_at DESC"
    )
    params.update({"all": 1 if all_ else 0, "cut": _cut()})
    return conn.execute(sql, params).fetchall()


def hidden_device_count(conn, account_id, branch_id=None):
    """Old idle devices hidden from a customer/branch device list."""
    sql = (
        "SELECT COUNT(*) n FROM devices d WHERE d.account_id=:acc AND d.last_seen_at<:cut "
        "AND d.blocked=0 AND NOT EXISTS (SELECT 1 FROM sessions s "
        "WHERE s.device_id=d.id AND s.reservation_id IS NULL AND s.ended_at IS NULL)"
    )
    params = {"acc": account_id, "cut": _cut()}
    if branch_id is not None:
        sql += (
            " AND EXISTS (SELECT 1 FROM sessions s JOIN routers r ON r.id=s.router_id "
            "WHERE s.device_id=d.id AND s.reservation_id IS NULL AND r.branch_id=:branch)"
        )
        params["branch"] = branch_id
    return conn.execute(sql, params).fetchone()["n"]
