"""Alert when the background worker stops. The worker sends every other alert, so this runs on its own
(deploy/wifiyar-watchdog.timer, once a minute)."""
import requests

from . import alerts, util, health

MIN_SILENCE_S = health.WORKER_STALE_MIN_S  # includes the systemd watchdog restart window
_KEY = "watchdog_worker_down"


def check(conn, cfg):
    """Send one alert when the worker heartbeat is stale and one when it returns; returns what happened.
    Nothing is recorded unless the message was delivered, so a failed delivery is tried again."""
    row = conn.execute("SELECT checked_at FROM health_state WHERE component='worker'").fetchone()
    limit = health.worker_stale_after(cfg)
    down = row is None or (util.now() - util.parse(row["checked_at"])).total_seconds() > limit
    reported = conn.execute("SELECT 1 FROM kv_state WHERE key=?", (_KEY,)).fetchone() is not None
    if down == reported:
        return "still-down" if down else "ok"
    if not alerts.configured(cfg):
        return "no-channel"
    state = "از کار افتاده" if down else "دوباره سالم شد"
    if not alerts.send(cfg, f"{'🔴' if down else '🟢'} {cfg.BRAND}: {alerts.LABELS['worker']} {state}."):
        return "send-failed"
    if down:
        conn.execute("INSERT INTO kv_state(key,value) VALUES(?,?)", (_KEY, util.iso()))
        return "alerted"
    conn.execute("DELETE FROM kv_state WHERE key=?", (_KEY,))
    return "recovered"


_WEB_KEY = "watchdog_web_down"
_WEB_SINCE_KEY = "watchdog_web_since"
_WEB_LIVE_URL = "http://127.0.0.1:8000/live"


def _web_is_live():
    """Probe the Gunicorn liveness endpoint without depending on Worker health."""
    try:
        response = requests.get(_WEB_LIVE_URL, timeout=(1, 3), allow_redirects=False)
        return response.status_code == 200
    except requests.RequestException:
        return False


def check_web(conn, cfg, probe=None):
    """Alert on a persistent local web outage and announce recovery once."""
    live = (probe or _web_is_live)()
    down = not live
    reported = conn.execute("SELECT 1 FROM kv_state WHERE key=?", (_WEB_KEY,)).fetchone() is not None
    since_row = conn.execute("SELECT value FROM kv_state WHERE key=?", (_WEB_SINCE_KEY,)).fetchone()

    if not down:
        if reported:
            if not alerts.configured(cfg):
                return "no-channel"
            if not alerts.send(cfg, f"🟢 {cfg.BRAND}: {alerts.LABELS['web']} دوباره سالم شد."):
                return "send-failed"
            conn.execute("DELETE FROM kv_state WHERE key IN (?,?)", (_WEB_KEY, _WEB_SINCE_KEY))
            return "recovered"
        if since_row:
            conn.execute("DELETE FROM kv_state WHERE key=?", (_WEB_SINCE_KEY,))
            return "recovered-before-alert"
        return "ok"

    if reported:
        return "still-down"

    if since_row:
        try:
            age = (util.now() - util.parse(since_row["value"])).total_seconds()
        except (TypeError, ValueError):
            age = 0
    else:
        age = 0
        conn.execute(
            "INSERT INTO kv_state(key,value) VALUES(?,?)",
            (_WEB_SINCE_KEY, util.iso())
        )

    delay = max(60, int(cfg.ALERT_DELAY_S))
    if age < delay:
        return "confirming-down"
    if not alerts.configured(cfg):
        return "no-channel"
    if not alerts.send(cfg, f"🔴 {cfg.BRAND}: {alerts.LABELS['web']} از کار افتاده است."):
        return "send-failed"
    conn.execute(
        "INSERT INTO kv_state(key,value) VALUES(?,?)",
        (_WEB_KEY, util.iso())
    )
    conn.execute("DELETE FROM kv_state WHERE key=?", (_WEB_SINCE_KEY,))
    return "alerted"
