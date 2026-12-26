"""Active alerts: a problem that lasts longer than ALERT_DELAY_S is pushed to Telegram-compatible bots and/or a JSON webhook; recovery is announced.
Short flaps are suppressed. Failed deliveries are retried on the next worker tick (up to 1 hour)."""
import json, logging, requests
from datetime import timedelta
from . import util

log = logging.getLogger("wifiyar.alerts")
LABELS = {
    "database": "دیتابیس",
    "worker": "سرویس پایش (Worker)",
    "web": "سرویس وب (Gunicorn)",
    "internet": "اینترنت سرور",
    "queue": "صف دستورهای روتر",
    "payments": "پرداخت‌ها",
    "backup": "پشتیبان‌گیری",
    "backup_offsite": "کپی پشتیبان بیرون از سرور",
    "token_guessing": "تلاش حدس‌زدن توکن‌های اینترنت"
}
def _label(c):
    """Persian label of a health component; 'router:<name>' becomes the router's name."""
    return f"روتر {c.split(':', 1)[1]}" if c.startswith("router:") else LABELS.get(c, c)

def configured(cfg):
    """True when a Telegram chat or a webhook is set up for alerts."""
    return bool((cfg.ALERT_TELEGRAM_TOKEN and cfg.ALERT_TELEGRAM_CHAT_ID) or cfg.ALERT_WEBHOOK_URL)

def send(cfg, text):
    """Send an alert text through Telegram and/or the webhook; returns an ok flag."""
    ok = False
    try:
        if cfg.ALERT_TELEGRAM_TOKEN and cfg.ALERT_TELEGRAM_CHAT_ID:
            r = requests.post(
                f"{cfg.ALERT_TELEGRAM_API_BASE}/bot{cfg.ALERT_TELEGRAM_TOKEN}/sendMessage",
                json={"chat_id": cfg.ALERT_TELEGRAM_CHAT_ID, "text": text},
                timeout=(3, 8)
            )
            ok = r.status_code == 200
        if cfg.ALERT_WEBHOOK_URL:
            r = requests.post(
                cfg.ALERT_WEBHOOK_URL,
                json={"text": text, "source": "wifiyar"},
                timeout=(3, 8),
                allow_redirects=False
            )
            ok = ok or 200 <= r.status_code < 300
    except requests.RequestException as e:
        log.warning("alert delivery failed: %s", type(e).__name__)
    return ok

def process(conn, cfg):
    """Called every worker tick. Returns number of alerts sent."""
    if not configured(cfg):
        conn.execute("UPDATE health_events SET notified=2 WHERE notified=0")
        return 0
    now = util.now()
    sent = 0
    rows = conn.execute(
        "SELECT * FROM health_events WHERE notified=0 AND ts<=? ORDER BY id",
        (util.iso(now - timedelta(seconds=cfg.ALERT_DELAY_S)),)
    ).fetchall()
    for ev in rows:
        # "no copy outside this server" is explained by remind_offsite() once a day instead of this one-line
        # message
        if ev["component"] == "backup_offsite" and _detail(ev).get("result") == "none":
            conn.execute("UPDATE health_events SET notified=2 WHERE id=?", (ev["id"],))
            continue
        cur = conn.execute("SELECT status FROM health_state WHERE component=?", (ev["component"],)).fetchone()
        too_old = util.parse(ev["ts"]) < now - timedelta(hours=1)
        if ev["to_status"] != "ok":
            # already changed: transient
            if cur is None or cur["status"] != ev["to_status"]:
                conn.execute("UPDATE health_events SET notified=2 WHERE id=?", (ev["id"],))
                continue
            text = f"{'🔴' if ev['to_status'] == 'down' else '🟠'} {cfg.BRAND}: {_label(ev['component'])} {'از کار افتاده' if ev['to_status'] == 'down' else 'مشکل دارد'}."
        else:
            prior = conn.execute(
                "SELECT 1 FROM health_events WHERE component=? AND id<? AND notified=1 AND to_status<>'ok' AND NOT EXISTS(SELECT 1 FROM health_events r WHERE r.component=health_events.component AND r.id>health_events.id AND r.id<? AND r.notified=1 AND r.to_status='ok')",
                (ev["component"], ev["id"], ev["id"])
            ).fetchone()
            if not prior:
                conn.execute("UPDATE health_events SET notified=2 WHERE id=?", (ev["id"],))
                continue
            text = f"🟢 {cfg.BRAND}: {_label(ev['component'])} دوباره سالم شد."
        if send(cfg, text):
            conn.execute("UPDATE health_events SET notified=1 WHERE id=?", (ev["id"],))
            sent += 1
        else:
            if too_old:
                conn.execute("UPDATE health_events SET notified=2 WHERE id=?", (ev["id"],))
            # the channel is down: the other events would wait for the same timeout; they are retried on the
            # next tick, in order
            break
    return sent

def _detail(ev):
    """The JSON detail of a health event as a dict ({} when it cannot be read)."""
    try:
        d = json.loads(ev["detail"] or "{}")
    except ValueError:
        return {}
    return d if isinstance(d, dict) else {}

# ---- the missing copy of the backups outside this server
# --------------------------------------------------------
OFFSITE_EVERY_S = 24 * 3600
_LAST, _SNOOZE = "offsite_reminder_at", "offsite_snooze_until"

def offsite_missing(cfg):
    """True when neither BACKUP_COPY_DIR nor BACKUP_COPY_CMD is set."""
    return not (cfg.BACKUP_COPY_DIR or cfg.BACKUP_COPY_CMD)

def _kv(conn, key):
    """A bookkeeping value (an ISO time) or None."""
    row = conn.execute("SELECT value FROM kv_state WHERE key=?", (key,)).fetchone()
    return util.parse(row["value"]) if row else None

def _kv_set(conn, key, when):
    """Store a bookkeeping time."""
    conn.execute(
        "INSERT INTO kv_state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, util.iso(when))
    )

def offsite_next_at(conn):
    """When the next reminder is due: a day after the last one, never before the snooze ends (now when none)."""
    last, snooze = _kv(conn, _LAST), _kv(conn, _SNOOZE)
    due = last + timedelta(seconds=OFFSITE_EVERY_S) if last else util.now()
    return max(due, snooze) if snooze else due

def offsite_text(cfg):
    """The full explanation of how to set up an outside copy of the backups (also shown on the health page)."""
    return (
        f"⚠️ {cfg.BRAND}: پشتیبان‌ها فقط روی همین سرور هستند\n\n"
        f"الان هر {cfg.BACKUP_INTERVAL_HOURS} ساعت یک پشتیبان در «{cfg.BACKUP_DIR}» ساخته می‌شود "
        f"({cfg.BACKUP_KEEP} تای آخر نگه داشته می‌شود)، ولی هیچ نسخه‌ای بیرون از این سرور نیست. "
        "اگر دیسک یا کل سرور از بین برود، پشتیبان‌ها هم با آن می‌روند.\n\n"
        "چه کار کنیم؟ یکی از این دو راه را انجام دهید:\n\n"
        "راه ۱ — پوشه یا دیسک دیگر روی همین سرور (ساده‌تر؛ اگر خود سرور از بین برود کافی نیست):\n"
        "• فایل تنظیمات (معمولاً /etc/wifiyar/wifiyar.env) را باز کنید: sudo nano /etc/wifiyar/wifiyar.env\n"
        "• خط BACKUP_COPY_DIR= را از حالت کامنت (#) دربیاورید و مسیر را بنویسید، مثلاً "
        "BACKUP_COPY_DIR=/mnt/backup-disk/wifiyar\n\n"
        "راه ۲ — سرور یا فضای دیگر (بهتر؛ اگر این سرور از بین برود نسخه سالم می‌ماند):\n"
        "• در همان فایل خط BACKUP_COPY_CMD= را فعال کنید و دستور کپی را بنویسید؛ به‌جای {file} "
        "برنامه خودش مسیر پشتیبان تازه را می‌گذارد. نمونه با scp:\n"
        "BACKUP_COPY_CMD=scp -i /etc/wifiyar/backup_key {file} backup@SERVER2:/backups/wifiyar/\n"
        "نمونه با rclone: BACKUP_COPY_CMD=rclone copy {file} remote:wifiyar-backups\n"
        "• دستور بدون shell اجرا می‌شود و با کاربر سرویس (wifiyar) کار می‌کند؛ کلید یا تنظیمات آن "
        "باید برای همین کاربر قابل‌خواندن باشد.\n\n"
        "بعد از ذخیرهٔ فایل: sudo systemctl restart wifiyar-web wifiyar-worker\n\n"
        "بررسی: در پنل صفحهٔ «پشتیبان» (فقط مالک) دکمهٔ «ساخت پشتیبان همین حالا» را بزنید. در صفحهٔ «سلامت» "
        "ردیف backup_offsite باید ok شود؛ اگر degraded ماند، دلیلش در ستون جزئیات نوشته است.\n\n"
        "یادتان باشد: خط‌های MASTER_KEY و SECRET_KEY همان فایل را هم جدا و بیرون از سرور نگه دارید. "
        "بدون آن‌ها پشتیبان به‌تنهایی کامل بازیابی نمی‌شود (رمز روترها خوانده نمی‌شود و توکن‌های فروخته‌نشده کار نمی‌کنند).\n\n"
        "این پیام هر ۲۴ ساعت تکرار می‌شود تا نسخهٔ بیرونی تنظیم شود. برای یک روز دیرتر شدن: "
        "پنل ← سلامت ← «تمدید ۲۴ ساعته» (فقط مالک)."
    )

def remind_offsite(conn, cfg):
    """Send the full explanation when no outside copy is set, at most once every 24 h and not before a snooze ends.
    Goes through the alert channel, or the staff bot when there is none; nothing is recorded when nothing could be
    delivered, so it is sent as soon as a channel exists. Returns the number of messages sent."""
    if not offsite_missing(cfg):
        return 0
    if util.now() < offsite_next_at(conn):
        return 0
    text = offsite_text(cfg)
    if configured(cfg):
        delivered = send(cfg, text)
    else:
        from . import telegram
        delivered = telegram.enqueue(conn, cfg, text, ref="backup_offsite") is not None
    if not delivered:
        return 0
    _kv_set(conn, _LAST, util.now())
    return 1

def snooze_offsite(conn):
    """Push the next reminder one full day further than it is now planned; returns the new time (an aware datetime)."""
    until = offsite_next_at(conn) + timedelta(seconds=OFFSITE_EVERY_S)
    _kv_set(conn, _SNOOZE, until)
    return until
