"""Small shared helpers: UTC time with a test clock, ISO timestamps, RouterOS durations, MAC and phone
normalising, ids, CSV safety and Jalali dates."""
import re, secrets, hashlib, hmac
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

_clock = None
def set_clock(fn):  # tests: freeze/advance time
    """Tests only: replace the clock with `fn`; None restores the real clock."""
    global _clock
    _clock = fn
def now():
    """Current UTC time without microseconds, or the test clock's time when one is set."""
    return _clock() if _clock else datetime.now(timezone.utc).replace(microsecond=0)
def iso(dt=None):
    """Format a datetime (default: now) as UTC 'YYYY-MM-DDTHH:MM:SSZ', the format stored in the database."""
    return (dt or now()).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
def parse(s):
    """Parse that ISO format back into an aware UTC datetime; empty input gives None."""
    if not s:
        return None
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
def cafe_timezone(cfg):
    """Return the configured IANA timezone shared by café services."""
    return ZoneInfo(cfg.TIMEZONE)


def add_seconds(s, n):
    """Shift an ISO timestamp by `n` seconds."""
    return iso(parse(s) + timedelta(seconds=n))

# ---- RouterOS value formats ----
_DUR = re.compile(r"(\d+)(w|d|h|ms|m|s)")
def ros_duration(seconds):
    """Seconds to a RouterOS duration string such as '1d2h3m4s' ('0s' for zero)."""
    seconds = int(seconds)
    d, r = divmod(seconds, 86400)
    h, r = divmod(r, 3600)
    m, s = divmod(r, 60)
    return (f"{d}d" if d else "") + (f"{h}h" if h else "") + (f"{m}m" if m else "") + (
        f"{s}s" if s or not (d or h or m) else ""
    )
def parse_ros_duration(v):
    """RouterOS duration ('1w2d3h', plain digits or 'none') to seconds; milliseconds are ignored."""
    if v in (None, "", "none"):
        return 0
    v = str(v)
    if v.isdigit():
        return int(v)
    mult = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
    tot = 0
    for n, u in _DUR.findall(v):
        if u != "ms":
            tot += int(n) * mult[u]
    return tot
def to_int(v, default=0):
    """int(v), or `default` when v is None or not a number."""
    try:
        return int(v)
    except (TypeError, ValueError):
        return default

_MAC = re.compile(r"^[0-9A-Fa-f]{2}([:-]?[0-9A-Fa-f]{2}){5}$")
def norm_mac(m):
    """Normalise a MAC address to upper-case 'AA:BB:CC:DD:EE:FF'; None when it is not a valid MAC."""
    if not m or not _MAC.match(m.strip()):
        return None
    h = re.sub(r"[^0-9A-Fa-f]", "", m).upper()
    return ":".join(h[i:i + 2] for i in range(0, 12, 2))

def ascii_digits(s):
    """Turn Persian and Arabic digits into ASCII digits."""
    return (s or "").translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
def norm_phone(p):
    """Canonical Iranian mobile number: domestic 09xxxxxxxxx (ASCII digits)."""
    p = re.sub(r"[\s()\-]", "", ascii_digits(str(p or "").strip()))
    if p.startswith("0098") and len(p) == 14:
        p = "0" + p[4:]
    elif p.startswith("+98") and len(p) == 13:
        p = "0" + p[3:]
    elif p.startswith("98") and len(p) == 12:
        p = "0" + p[2:]
    elif p.startswith("9") and len(p) == 10:
        p = "0" + p
    return p

def valid_phone(p):
    """True only for a canonical Iranian mobile number (09 followed by nine digits)."""
    return bool(re.fullmatch(r"09[0-9]{9}", str(p or "")))

def phone_aliases(p):
    """Stored legacy representations equivalent to a canonical Iranian mobile number."""
    p = norm_phone(p)
    if not valid_phone(p):
        return ()
    international = p[1:]
    return (p, "+98" + international, "98" + international, "0098" + international)

def public_id(prefix=""):
    """Random unguessable public identifier with an optional prefix."""
    return prefix + secrets.token_urlsafe(12)
_ALPHA = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"        # 31 characters, no look-alikes (0/O, 1/I/L)
def new_token_code(length=12, digits_only=False):
    """A sold token code in groups of 4, e.g. ABCD-EFGH. Codes of any length keep working: the hash ignores dashes and spaces."""
    alpha = "0123456789" if digits_only else _ALPHA
    raw = "".join(secrets.choice(alpha) for _ in range(length))
    return "-".join(raw[i:i + 4] for i in range(0, len(raw), 4))
def token_hash(secret_key, code):
    """HMAC-SHA256 of a normalised token code (case, '-' and spaces ignored); only this hash is stored,
    never the code."""
    # normalised code; ambiguous chars are excluded from the alphabet so O/I/L mapping never collides
    c = ascii_digits(code).upper().replace("-", "").replace(" ", "")
    return hmac.new(secret_key.encode(), ("token:" + c).encode(), hashlib.sha256).hexdigest()
def safe_csv(v):
    """Block spreadsheet formula injection: prefix a quote when a value starts with = + - @ tab or CR."""
    if v is None:
        return ""
    v = str(v)
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v

# ---- Jalali (Persian) calendar ----
def g2j(gy, gm, gd):
    """Convert a Gregorian date to the Jalali (Persian) calendar; returns (year, month, day)."""
    gdm = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    if gy > 1600:
        jy = 979
        gy -= 1600
    else:
        jy = 0
        gy -= 621
    gy2 = gy + 1 if gm > 2 else gy
    days = 365 * gy + (gy2 + 3) // 4 - (gy2 + 99) // 100 + (gy2 + 399) // 400 - 80 + gd + gdm[gm - 1]
    jy += 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm = 1 + days // 31
        jd = 1 + days % 31
    else:
        jm = 7 + (days - 186) // 30
        jd = 1 + (days - 186) % 30
    return jy, jm, jd
def jdate(dt):
    """Format a datetime as a Jalali date 'YYYY/MM/DD'."""
    y, m, d = g2j(dt.year, dt.month, dt.day)
    return f"{y:04d}/{m:02d}/{d:02d}"
