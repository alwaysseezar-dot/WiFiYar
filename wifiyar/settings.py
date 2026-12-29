"""Business policies as DATA. Editable by the manager in the panel AND by the website through the API; both write the same rows,
and DB triggers bump config_meta.version so every consumer (site cache, bots, accounting) can detect the change."""
import re
from . import util, audit
from .db import tx

class SettingsError(ValueError):
    pass

def _int(lo, hi):
    """Validator factory: an integer between `lo` and `hi`."""
    def f(v):
        """Parse and range-check the value; SettingsError otherwise."""
        if isinstance(v, bool) or not isinstance(v, (int, float, str)) or (
            isinstance(v, float) and not v.is_integer()
        ):
            raise SettingsError("باید عدد صحیح باشد")
        try:
            v = int(v)
        except (ValueError, OverflowError):
            raise SettingsError("باید عدد باشد")
        if not lo <= v <= hi:
            raise SettingsError(f"باید بین {lo} و {hi} باشد")
        return v
    return f
def _bool(v):
    """1 or 0 from a boolean, 0/1 or their usual spellings; anything else is refused, never read as "off"."""
    if isinstance(v, (bool, int, str)):
        t = str(v).strip().lower()
        if t in ("1", "true", "yes", "on"):
            return 1
        if t in ("0", "false", "no", "off", ""):
            return 0
    raise SettingsError("باید روشن یا خاموش (true / false) باشد")
def _time(v):
    """Validate an 'HH:MM' time."""
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(v)):
        raise SettingsError("ساعت باید به شکل HH:MM باشد")
    return str(v)
def _time_close(v):
    """The closing time may be 24:00 (the café is open until midnight; a booking may end exactly then)."""
    return "24:00" if str(v) == "24:00" else _time(v)

def _shift_time(value, minutes):
    """Shift a validated café HH:MM clock value, wrapping across midnight."""
    if value == "24:00":
        total = 24 * 60
    else:
        hour, minute = map(int, value.split(":"))
        total = hour * 60 + minute
    total = (total + int(minutes)) % (24 * 60)
    return f"{total // 60:02d}:{total % 60:02d}"


def _derived_food_times(open_time, close_time):
    """Food ordering starts and ends 30 minutes before the configured café hours."""
    if open_time == "00:00" and close_time == "24:00":
        return "00:00", "24:00"
    return _shift_time(open_time, -30), _shift_time(close_time, -30)
def _text(n):
    """Validator factory: stripped text cut to `n` characters; anything but text is refused."""
    def f(v):
        """Return the cleaned text; SettingsError for numbers, objects, lists and null."""
        if not isinstance(v, str):
            raise SettingsError("باید متن باشد")
        return v.strip()[:n]
    return f

# key: (default, validator, public?, group, label)
SPEC = {
 "reservation_enabled":     (1, _bool, True, "reservation", "رزرو آنلاین فعال باشد"),
 "open_time":               ("10:00", _time, True, "reservation", "ساعت شروع کار"),
 "close_time":              ("22:30", _time_close, True, "reservation", "ساعت پایان کار"),
 "slot_minutes":            (30, _int(10, 240), True, "reservation", "طول هر بازهٔ رزرو (دقیقه)"),
 "min_slots":               (2, _int(1, 48), True, "reservation", "حداقل تعداد بازه در هر رزرو"),
 "max_hours":               (8, _int(1, 24), True, "reservation", "حداکثر ساعت هر رزرو"),
 "reservation_warn_minutes": (15, _int(0, 120), True, "reservation", "هشدار به صندوقدار چند دقیقه پیش از رزروِ جای اشغال‌شده (۰ = خاموش)"),
 "chair_booking_enabled":   (0, _bool, True, "reservation", "رزرو تک‌صندلی میز وسط (خاموش = فقط کل میز)"),
 "min_notice_minutes":      (60, _int(0, 1440), True, "reservation", "رزرو آنلاین دست‌کم چند دقیقه پیش از شروع"),
 "max_days_ahead":          (30, _int(0, 365), True, "reservation", "تا چند روز آینده قابل رزرو باشد"),
 "auto_confirm":            (0, _bool, True, "reservation", "رزرو بدون تأیید صندوقدار قطعی شود"),
 "hold_minutes":            (60, _int(5, 1440), True, "reservation", "مهلت تأیید رزرو (دقیقه)؛ بعد از آن خودکار لغو می‌شود"),
 "checkin_early_minutes":   (60, _int(0, 100000), False, "reservation", "چک‌این از چند دقیقه قبل از شروع رزرو ممکن باشد (عدد بزرگ = بدون محدودیت)"),
 "max_active_reservations": (5, _int(0, 100), False, "reservation", "حداکثر رزرو فعال هر مشتری در یک زمان (۰ = بدون سقف؛ صندوق مستثنی است)"),
 "prepay_mode":             (2, _int(0, 2), True, "payment", "پرداخت آنلاین رزرو: ۰ = فقط در کافه، ۱ = اختیاری، ۲ = اجباری (فقط وقتی درگاه تنظیم باشد)"),
 "deposit_percent":         (100, _int(1, 100), True, "payment", "چند درصد مبلغ رزرو هنگام رزرو آنلاین پرداخت شود (۱۰۰ = پرداخت کامل)"),
 "pay_hold_minutes":        (15, _int(5, 120), True, "payment", "تا چند دقیقه جای رزرو برای پرداخت نگه داشته شود"),
 "cancel_free_minutes":     (120, _int(0, 10080), True, "cancel", "لغو رایگان تا چند دقیقه قبل از شروع"),
 "cancel_late_fee_percent": (0, _int(0, 100), True, "cancel", "جریمهٔ لغو دیرهنگام (درصد مبلغ رزرو)"),
 "noshow_grace_minutes":    (20, _int(0, 240), True, "cancel", "مهلت تأخیر مشتری قبل از «عدم حضور» (دقیقه)"),
 "refund_text":             ("برگشت وجه به‌صورت حضوری و با هماهنگی مدیر کافه انجام می‌شود.", _text(200), True, "cancel", "توضیح روش برگشت وجه (نمایش در بلیت و فرم رزرو)"),
 "noshow_fee_percent":      (0, _int(0, 100), True, "cancel", "جریمهٔ عدم حضور (درصد مبلغ رزرو)"),
 "food_orders_enabled":     (1, _bool, False, "food", "سفارش آنلاین کافه (فود کورت) فعال باشد؛ فقط وقتی درگاه پرداخت تنظیم باشد"),
 "food_open_time":          ("08:00", _time, False, "food", "شروع سفارش آنلاین"),
 "food_close_time":         ("23:00", _time, False, "food", "پایان سفارش آنلاین"),
 "food_max_open":           (30, _int(1, 500), False, "food", "حداکثر سفارش‌های در انتظار آماده‌سازی؛ بیشتر از آن سفارش جدید پذیرفته نمی‌شود"),
 "food_prep_minutes":       (10, _int(1, 180), False, "food", "زمان تقریبی آماده‌سازی که به مشتری نشان داده می‌شود (دقیقه)"),
 "rsv_internet_enabled":    (0, _bool, True, "rsvnet", "رزرو اتاق/میز شامل اینترنت باشد (حساب رزروکننده فقط در ساعت رزرو اینترنت دارد). پیش‌فرض خاموش: اینترنت جدا خریده می‌شود"),
 "rsv_internet_early_min":  (10, _int(0, 120), False, "rsvnet", "اینترنت چند دقیقه قبل از شروع رزرو فعال شود"),
 "rsv_internet_down_kbps":  (8192, _int(128, 1000000), False, "rsvnet", "سرعت دانلود اینترنت رزرو (kbps)"),
 "rsv_internet_up_kbps":    (4096, _int(128, 1000000), False, "rsvnet", "سرعت آپلود اینترنت رزرو (kbps)"),
 "rsv_internet_data_gb":    (0, _int(0, 10000), False, "rsvnet", "سقف حجم اینترنت هر رزرو (گیگابایت)؛ ۰ = نامحدود"),
 "wallet_enabled":          (1, _bool, False, "wallet", "اعتبار پولی مشتری (کیف پول) فعال باشد"),
 "wallet_min_topup":        (10000, _int(1, 100000000), False, "wallet", "حداقل مبلغ شارژ اعتبار"),
 "wallet_max_topup":        (5000000, _int(1, 1000000000), False, "wallet", "حداکثر مبلغ هر بار شارژ اعتبار"),
 "wallet_max_balance":      (10000000, _int(1, 1000000000), False, "wallet", "حداکثر موجودی اعتبار هر مشتری"),
 "guest_internet_enabled":  (1, _bool, False, "guest", "خرید اینترنت بدون ساخت حساب (فقط با شمارهٔ موبایل) فعال باشد"),
 "guest_phone_required":    (1, _bool, False, "guest", "در خرید بدون حساب، شمارهٔ موبایل اجباری باشد. همان شماره هنگام «اتصال با خرید قبلی» (وقتی مرورگر از بانک برنگشته) برای اثبات خریدار لازم است؛ اگر خاموش باشد، آن اتصال فقط با آدرس دستگاه انجام می‌شود"),
 "seat_free_minutes":       (10, _int(0, 120), False, "seat", "دقایق اول نشستن که رایگان است (اگر مشتری زودتر برود هزینه‌ای ندارد)"),
 "seat_min_minutes":        (60, _int(1, 600), False, "seat", "حداقل مدتی که حساب می‌شود (پیش‌فرض یک ساعت)"),
 "seat_grace_minutes":      (10, _int(0, 120), False, "seat", "خردهٔ بعد از هر ساعتِ کامل: تا این‌قدر دقیقه رایگان است (۲ ساعت و ۱۰ دقیقه = ۲ ساعت)"),
 "seat_step_limit_minutes": (30, _int(0, 300), False, "seat", "خردهٔ بعد از هر ساعتِ کامل: تا این‌قدر دقیقه فقط «یک پله» اضافه می‌شود (۲ ساعت و ۳۰ دقیقه = ۲ ساعت و ۱۵ دقیقه)؛ بیشتر از آن دقیقاً به‌اندازهٔ مدت ماندن حساب می‌شود (۳ ساعت و ۴۵ دقیقه = ۳ ساعت و ۴۵ دقیقه)"),
 "seat_round_minutes":      (15, _int(1, 60), False, "seat", "اندازهٔ «یک پله» به دقیقه (پیش‌فرض ۱۵)"),
 "seat_block_minutes":      (60, _int(0, 600), False, "seat", "نشستن حاضرین در اتاق/میز قابل رزرو، از همین لحظه تا این‌قدر دقیقه بعد آن را برای رزرو آنلاین پر می‌کند (۰ = پر نکند)"),
 "seat_round_amount":       (1000, _int(1, 1000000), False, "seat", "مبلغ نهایی به بالا تا مضرب این عدد رُند می‌شود (۱ = بدون رُند)"),
 "tab_limit":               (0, _int(0, 10 ** 10), False, "tab", "سقف بدهی هر مشتری (۰ = بدون سقف؛ مدیر می‌تواند عبور دهد)"),
 "support_phone":           ("", _text(30), True, "info", "تلفن پشتیبانی (نمایش در سایت)"),
 "site_address":            ("", _text(200), True, "info", "نشانی کافه (نمایش در سایت)"),
 "site_instagram":          ("", _text(40), True, "info", "شناسهٔ اینستاگرام (بدون آدرس کامل)"),
 "site_map_url":            ("", _text(300), True, "info", "لینک مسیریابی (با https)"),
 "welcome_text":            ("", _text(300), True, "info", "پیام خوش‌آمدگویی (نمایش در سایت)"),
}
GROUPS = [
    ("reservation", "رزرو"),
    ("payment", "پرداخت آنلاین رزرو"),
    ("cancel", "لغو و عدم حضور"),
    ("tab", "بدهی مشتریان"),
    ("food", "سفارش آنلاین کافه"),
    ("rsvnet", "اینترنت همراه رزرو"),
    ("wallet", "اعتبار پولی مشتری"),
    ("guest", "اینترنت بدون حساب"),
    ("seat", "ثبت حضور و هزینهٔ نشستن"),
    ("info", "اطلاعات سایت")
]

def get_all(conn):
    """All settings with their defaults; an unreadable stored value falls back to its default."""
    out = {k: v[0] for k, v in SPEC.items()}
    for r in conn.execute("SELECT key,value FROM settings"):
        if r["key"] in SPEC:
            try:
                out[r["key"]] = SPEC[r["key"]][1](r["value"])
            # a bad stored value never breaks the app: fall back to the default
            except SettingsError:
                pass
    # These retained keys are display-only for old installations. Their stored values
    # are ignored so every channel derives the ordering window from the café hours.
    out["food_open_time"], out["food_close_time"] = _derived_food_times(
        out["open_time"], out["close_time"]
    )
    return out
def get(conn, key):
    """One setting's value."""
    return get_all(conn)[key]
def public(conn):
    """Only the settings marked public."""
    s = get_all(conn)
    return {k: s[k] for k, v in SPEC.items() if v[2]}

def set_many(conn, changes, who="system"):
    """Validate everything first, then write atomically. Returns {key: (old, new)} for keys that actually changed."""
    clean = {}
    for k, v in changes.items():
        if k in ("food_open_time", "food_close_time"):
            raise SettingsError("ساعات سفارش آنلاین به‌صورت خودکار از ساعات کاری کافه محاسبه می‌شوند.")
        if k not in SPEC:
            raise SettingsError(f"تنظیم ناشناخته: {k}")
        try:
            clean[k] = SPEC[k][1](v)
        except SettingsError as e:
            raise SettingsError(f"{SPEC[k][4]}: {e}")
    cur = get_all(conn)
    merged = {**cur, **clean}
    if merged["open_time"] >= merged["close_time"]:
        raise SettingsError("ساعت شروع باید قبل از ساعت پایان باشد")
    if merged["max_hours"] * 60 < merged["min_slots"] * merged["slot_minutes"]:
        raise SettingsError("حداکثر ساعت از حداقل مدت رزرو کمتر است")
    diff = {k: (cur[k], v) for k, v in clean.items() if cur[k] != v}
    if diff:
        with tx(conn):
            for k, (_, new) in diff.items():
                conn.execute(
                    "INSERT INTO settings(key,value,updated_at,updated_by) VALUES(?,?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value,updated_at=excluded.updated_at,updated_by=excluded.updated_by",
                    (k, str(new), util.iso(), who)
                )
            audit.log(
                conn,
                "settings.changed",
                "settings",
                None,
                {k: {"from": o, "to": n} for k, (o, n) in diff.items()}
            )
    return diff

def version(conn):
    """The stored settings version number."""
    return conn.execute("SELECT version FROM config_meta WHERE id=1").fetchone()["version"]

def public_config(conn, cfg):
    """Everything a website/mobile app needs to render prices + rules; `version` changes whenever ANY of it changes (use as ETag)."""
    from .services import plans
    pl = [
        {
            k: p[k] for k in (
                "id",
                "code",
                "name",
                "description",
                "price",
                "time_seconds",
                "data_bytes",
                "validity_seconds",
                "down_kbps",
                "up_kbps",
                "devices",
                "time_mode",
                "start_mode"
            )
        } for p in plans.list_sellable(conn, "online")
    ]
    res = [
        {
            k: r[k] for k in (
                "id",
                "code",
                "name",
                "kind",
                "capacity",
                "price_per_hour",
                "per_person",
                "description",
                "whole_only",
                "needs_approval",
                "map_x",
                "map_y"
            )
        } for r in conn.execute("SELECT * FROM resources WHERE active=1 AND walkin_only=0 ORDER BY sort_order,id")
    ]
    menu = [
        {k: m[k] for k in ("id", "name", "category", "price")} for m in conn.execute(
            "SELECT * FROM menu_items WHERE active=1 ORDER BY sort_order,category,id"
        )
    ]
    from .services import pricing
    names = {r["id"]: r["name"] for r in conn.execute("SELECT id,name FROM resources")}
    # Public booking prices include active rules for reservable resources.
    # The cashier-only mid-seat resource is the one intentional exception:
    # reservations for individual s7 chairs use its per-person tariff.
    # Keep mid-table (walk-in occupancy only) out of the public tariff feed;
    # the cashier prices that occupancy resource from canonical s7 instead.
    rules = [
        {
            "id": q["id"], "resource_id": q["resource_id"], "text": pricing.describe(q, names)
        } for q in conn.execute(
            """
            SELECT pr.*
            FROM price_rules pr
            LEFT JOIN resources r ON r.id=pr.resource_id
            WHERE pr.active=1
              AND (
                  pr.resource_id IS NULL
                  OR (r.active=1 AND (r.walkin_only=0 OR r.code='mid-seat'))
              )
            ORDER BY pr.resource_id IS NOT NULL, pr.id
            """
        )
    ]
    return {
        "price_rules": rules,
        "version": version(conn),
        "currency": cfg.CURRENCY,
        "timezone": cfg.TIMEZONE,
        "policies": public(conn),
        "plans": pl,
        "resources": res,
        "menu": menu
    }
