"""Alert when the background worker stops. The worker sends every other alert, so this runs on its own
(deploy/wifiyar-watchdog.timer, once a minute)."""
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
