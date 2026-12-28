"""Flexible pricing for reservable spaces: rules by weekday, time window and date range; each rule sets an absolute hourly price or a +/- percent of the base.
The WINNING rule for every 30-minute slot is chosen deterministically (see `_key`), so the same booking always gets the same price and the panel can explain it."""
import re
from datetime import timedelta
from .. import util
from ..db import tx

DAYS = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"]       # Iranian week: index 0 = Saturday
class PricingError(ValueError):
    pass

# Python Monday=0 -> Saturday=0
def iran_day(d):
    """Weekday index with Saturday = 0 and Friday = 6."""
    return (d.weekday() + 2) % 7
def _m(s):
    """'HH:MM' as minutes since midnight."""
    h, m = s.split(":")
    return int(h) * 60 + int(m)
def _time(v):
    """Validate an 'HH:MM' time ('24:00' is allowed as the end of the day); PricingError otherwise."""
    v = str(v)
    if v == "24:00":
        return v
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v):
        raise PricingError("ساعت باید به شکل HH:MM باشد")
    return v
def _date(v):
    """Validate an optional 'YYYY-MM-DD' date; None when empty."""
    if not v:
        return None
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(v)):
        raise PricingError("تاریخ باید به شکل YYYY-MM-DD باشد")
    return str(v)

def validate(b, conn=None):
    """Check and normalise a price rule from a form or the API; raises PricingError with a clear message."""
    days = "".join(sorted({c for c in str(b.get("days", "0123456")) if c in "0123456"}))
    if not days:
        raise PricingError("حداقل یک روز هفته را انتخاب کنید")
    ft, tt = _time(b.get("from_time", "00:00")), _time(b.get("to_time", "24:00"))
    if ft == tt and not (ft == "00:00"):
        raise PricingError("ساعت شروع و پایان نباید یکی باشد")
    df, dt = _date(b.get("date_from")), _date(b.get("date_to"))
    if df and dt and df > dt:
        raise PricingError("تاریخ شروع بعد از تاریخ پایان است")
    if bool(df) != bool(dt):
        raise PricingError("تاریخ شروع و پایان را با هم بدهید")
    mode = b.get("mode")
    if mode not in ("price", "percent"):
        raise PricingError("نوع قانون باید «قیمت مشخص» یا «درصد» باشد")
    try:
        value = int(b.get("value"))
    except (TypeError, ValueError):
        raise PricingError("مقدار باید عدد باشد")
    if mode == "price" and value < 0:
        raise PricingError("قیمت نمی‌تواند منفی باشد")
    if mode == "percent" and not -100 <= value <= 1000:
        raise PricingError("درصد باید بین ‎-۱۰۰ و ۱۰۰۰ باشد")
    rid = b.get("resource_id") or None
    if rid is not None:
        try:
            rid = int(rid)
        except (TypeError, ValueError):
            raise PricingError("فضا نامعتبر است")
        if conn is not None and not conn.execute("SELECT 1 FROM resources WHERE id=?", (rid,)).fetchone():
            raise PricingError("فضا پیدا نشد")
    try:
        prio = int(b.get("priority", 100))
    except (TypeError, ValueError):
        raise PricingError("اولویت باید عدد باشد")
    return {"name": str(b.get("name", "")).strip()[:80], "resource_id": rid, "days": days, "from_time": ft,
        "to_time": tt, "date_from": df, "date_to": dt, "mode": mode, "value": value,
            "priority": prio, "active": 1 if str(b.get("active", 1)) not in ("0", "False", "false") else 0}

def save(conn, b, rule_id=None, branch_id=None):
    """Insert/update a price rule; branch staff may manage only rules for resources in their branch."""
    v = validate(b, conn)
    if v["resource_id"] is not None:
        target = conn.execute(
            "SELECT code FROM resources WHERE id=?", (v["resource_id"],)
        ).fetchone()
        if target and target["code"] == "mid-table":
            raise PricingError(
                "تعرفهٔ میز کامل از منبع آنلاین s7 گرفته می‌شود؛ قانون قیمت را برای s7 ثبت کنید."
            )
    if rule_id:
        previous = conn.execute(
            "SELECT r.code FROM price_rules p LEFT JOIN resources r ON r.id=p.resource_id WHERE p.id=?",
            (rule_id,)
        ).fetchone()
        if previous and previous["code"] == "mid-table":
            raise PricingError(
                "این قانون قدیمی برای منبع قیمت مستقل mid-table است و دیگر قابل ویرایش نیست؛ تعرفهٔ s7 را ویرایش کنید."
            )
    if branch_id is not None:
        if v["resource_id"] is None:
            raise PricingError("کارمند شعبه نمی‌تواند قانون سراسری قیمت را تغییر دهد.")
        resource = conn.execute(
            "SELECT branch_id FROM resources WHERE id=?", (v["resource_id"],)
        ).fetchone()
        if not resource or resource["branch_id"] != branch_id:
            raise PricingError("فضا در این شعبه پیدا نشد.")
        if rule_id:
            current = conn.execute(
                "SELECT p.resource_id,r.branch_id FROM price_rules p "
                "LEFT JOIN resources r ON r.id=p.resource_id WHERE p.id=?",
                (rule_id,)
            ).fetchone()
            if (
                not current or current["resource_id"] is None
                or current["branch_id"] != branch_id
            ):
                raise PricingError("قانون قیمت در این شعبه پیدا نشد.")
    now = util.iso()
    with tx(conn):
        if rule_id:
            if not conn.execute("SELECT 1 FROM price_rules WHERE id=?", (rule_id,)).fetchone():
                raise PricingError("قانون پیدا نشد")
            conn.execute("UPDATE price_rules SET name=?,resource_id=?,days=?,from_time=?,to_time=?,date_from=?,date_to=?,mode=?,value=?,priority=?,active=?,updated_at=? WHERE id=?",
                         (*[v[k] for k in (
                             "name", "resource_id", "days", "from_time", "to_time", "date_from",
                             "date_to", "mode", "value", "priority", "active",
                         )],
                          now, rule_id))
            return rule_id
        return conn.execute("INSERT INTO price_rules(name,resource_id,days,from_time,to_time,date_from,date_to,mode,value,priority,active,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (*[v[k] for k in (
                                "name", "resource_id", "days", "from_time", "to_time", "date_from",
                                "date_to", "mode", "value", "priority", "active",
                            )],
                             now, now)).lastrowid

def load(conn, resource_id):
    """Active price rules for a space, including the rules that apply to every space."""
    return conn.execute(
        "SELECT * FROM price_rules WHERE active=1 AND (resource_id IS NULL OR resource_id=?)", (resource_id,)
    ).fetchall()


def load_many(conn, resource_ids):
    """Load active global and resource-specific rules for many resources in one query."""
    ids = tuple(dict.fromkeys(int(rid) for rid in resource_ids))
    if not ids:
        return {}
    marks = ",".join("?" for _ in ids)
    rows = conn.execute(
        f"SELECT * FROM price_rules WHERE active=1 AND (resource_id IS NULL OR resource_id IN ({marks})) ORDER BY id",
        ids
    ).fetchall()
    shared = [row for row in rows if row["resource_id"] is None]
    specific = {rid: [] for rid in ids}
    for row in rows:
        rid = row["resource_id"]
        if rid is not None:
            specific[rid].append(row)
    return {rid: shared + specific[rid] for rid in ids}

def _applies(rule, local):
    """Does `rule` cover the slot starting at `local` (aware datetime in the café's timezone)? A window that wraps past midnight belongs to the day it STARTED on."""
    a, b = _m(rule["from_time"]), _m(rule["to_time"])
    m = local.hour * 60 + local.minute
    if a < b:
        inside, anchor = a <= m < b, local
    # 00:00-00:00 = the whole day
    elif a == b:
        inside, anchor = True, local
    else:
        inside = m >= a or m < b
        anchor = local if m >= a else local - timedelta(days=1)
    if not inside:
        return False
    if str(iran_day(anchor)) not in rule["days"]:
        return False
    d = anchor.date().isoformat()
    return not (rule["date_from"] and not (rule["date_from"] <= d <= rule["date_to"]))

def _key(rule):
    """Ranking key of a rule: space-specific, then date-bound, then priority, then id."""
    return (1 if rule["resource_id"] else 0, 1 if rule["date_from"] else 0, rule["priority"], rule["id"])

def rate_at(rules, base, local):
    """-> (hourly_rate, winning_rule_row or None)."""
    hits = [r for r in rules if _applies(r, local)]
    if not hits:
        return base, None
    w = max(hits, key=_key)
    return (w["value"] if w["mode"] == "price" else max(0, round(base * (100 + w["value"]) / 100))), w

_FA = str.maketrans("0123456789,", "۰۱۲۳۴۵۶۷۸۹٬")
def fa(text):
    """Turn Latin digits and the thousands comma into Persian ones."""
    return str(text).translate(_FA)

def describe(rule, names=None):
    """Plain-Persian sentence for the panel and the website."""
    days = "همهٔ روزها" if rule["days"] == "0123456" else (" و ".join(DAYS[int(c)] for c in rule["days"]))
    if rule["days"] == "56":
        days = "پنجشنبه و جمعه"
    t = "تمام ساعت‌ها" if (rule["from_time"], rule["to_time"]) in (
        ("00:00", "24:00"), ("00:00", "00:00")
    ) else f"ساعت {rule['from_time']} تا {rule['to_time']}"
    when = f" ({rule['date_from']} تا {rule['date_to']})" if rule["date_from"] else ""
    who = (names or {}).get(rule["resource_id"], "یک فضا") if rule["resource_id"] else "همهٔ فضاها"
    eff = f"{rule['value']:,} تومان در ساعت" if rule["mode"] == "price" else (
        f"{abs(rule['value'])}٪ گران‌تر" if rule[
            "value"
        ] > 0 else f"{abs(rule['value'])}٪ ارزان‌تر" if rule["value"] < 0 else "بدون تغییر"
    )
    return fa(f"{who} · {days} · {t}{when} ← {eff}")
