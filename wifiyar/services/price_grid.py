"""The manager's hour-by-hour price table. It is stored as ordinary price rules (one layer per space and day choice),
so the website, the till and the price checker need nothing new. A dated rule (a holiday) still wins over it."""
from .. import util, settings
from ..db import tx
from . import pricing

NAME = "جدول ساعتی"
ALL = "0123456"


def hours(conn):
    """The hours the café is open, as whole-hour numbers."""
    a, b = pricing._m(settings.get(conn, "open_time")), pricing._m(settings.get(conn, "close_time"))
    return list(range(a // 60, -(-(b if b > a else 24 * 60) // 60)))


def _layer(conn, rid, days):
    """{hour: price} already set through the table for this space and day choice."""
    out = {}
    for r in conn.execute("SELECT * FROM price_rules WHERE name=? AND resource_id=? AND days=? AND date_from IS NULL",
                          (NAME, rid, days)):
        for h in range(pricing._m(r["from_time"]) // 60, pricing._m(r["to_time"]) // 60):
            out[h] = r["value"]
    return out


def shown(conn, resource, days):
    """{hour: price in force} for the chosen day; with all days, None where the days differ."""
    from datetime import datetime, timedelta
    rules = [r for r in pricing.load(conn, resource["id"]) if not r["date_from"]]
    saturday = datetime(2026, 1, 3)        # any Saturday: only the weekday matters for undated rules
    out = {}
    for h in hours(conn):
        got = {pricing.rate_at(rules, resource["price_per_hour"], saturday + timedelta(days=int(d), hours=h))[0]
               for d in days}
        out[h] = got.pop() if len(got) == 1 else None
    return out


def save(conn, resource, days, changes):
    """Apply {hour: price or None (= back to the other rules)} for one space; neighbouring equal hours become one rule."""
    rid, now = resource["id"], util.iso()
    with tx(conn):
        cells = _layer(conn, rid, days)
        for h, v in changes.items():
            if v is None:
                cells.pop(h, None)
            else:
                cells[h] = v
        conn.execute("DELETE FROM price_rules WHERE name=? AND resource_id=? AND days=? AND date_from IS NULL",
                     (NAME, rid, days))
        runs = []
        for h in sorted(cells):
            if runs and runs[-1][1] == h and runs[-1][2] == cells[h]:
                runs[-1][1] = h + 1
            else:
                runs.append([h, h + 1, cells[h]])
        for a, b, v in runs:          # one day beats "all days", which beats the older percent rules
            conn.execute("INSERT INTO price_rules(name,resource_id,days,from_time,to_time,mode,value,priority,"
                         "created_at,updated_at) VALUES(?,?,?,?,?,'price',?,?,?,?)",
                         (NAME, rid, days, f"{a:02d}:00", f"{b:02d}:00", v, 500 if days == ALL else 600, now, now))
