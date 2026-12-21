"""Sales / usage / liability reports. Money is integer. Days are grouped in the configured local timezone."""
import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from .. import util
from . import credits

def day_range(cfg, start=None, end=None, default_days=30):
    """Turn optional start/end dates (YYYY-MM-DD, default: the last `default_days`) into UTC bounds and
    local dates; ValueError when end is before start or the range exceeds 800 days."""
    tz = ZoneInfo(cfg.TIMEZONE)
    today = util.now().astimezone(tz).date()
    s = datetime.strptime(start, "%Y-%m-%d").date() if start else today - timedelta(days=default_days - 1)
    e = datetime.strptime(end, "%Y-%m-%d").date() if end else today
    if e < s:
        raise ValueError("end before start")
    if (e - s).days > 800:
        raise ValueError("range too large")
    lo = datetime(s.year, s.month, s.day, tzinfo=tz).astimezone(timezone.utc)
    hi = datetime(e.year, e.month, e.day, tzinfo=tz).astimezone(timezone.utc) + timedelta(days=1)
    return util.iso(lo), util.iso(hi), s.isoformat(), e.isoformat()

def _local_day(cfg, iso_s):
    """ISO UTC time as a local 'YYYY-MM-DD'."""
    return util.parse(iso_s).astimezone(ZoneInfo(cfg.TIMEZONE)).date().isoformat()
def _bf(branch_id, col="branch_id"):
    """SQL branch filter on column `col` and its parameters; empty without a branch."""
    return (f" AND {col}=?", [branch_id]) if branch_id is not None else ("", [])

def sales(conn, cfg, start=None, end=None, branch_id=None, staff_id=None):
    """Sales report for a date range: totals and groupings of paid orders with their refunds, filterable by
    branch and staff member."""
    lo, hi, s, e = day_range(cfg, start, end)
    bq, bp = _bf(branch_id)
    sq, sp = (" AND staff_id=?", [staff_id]) if staff_id else ("", [])
    rows = conn.execute(
        f"SELECT * FROM orders WHERE paid_at>=? AND paid_at<? AND status IN ('paid','partially_refunded','refunded'){bq}{sq}",
        [lo, hi, *bp, *sp]
    ).fetchall()
    rf = conn.execute(
        f"SELECT r.*,o.channel,o.branch_id,o.payment_method,o.staff_id FROM refunds r JOIN orders o ON o.id=r.order_id WHERE r.created_at>=? AND r.created_at<?{bq.replace('branch_id','o.branch_id')}{sq.replace('staff_id','o.staff_id')}",
        [lo, hi, *bp, *sp]
    ).fetchall()
    def grp(key):
        """Group the orders by `key` with counts and amounts (gross, discounts, paid, refunds)."""
        d = {}
        for o in rows:
            k = key(o)
            x = d.setdefault(k, {"orders": 0, "gross": 0, "discounts": 0, "paid": 0, "refunds": 0})
            x["orders"] += 1
            x["gross"] += o["list_amount"]
            x["discounts"] += o["discount_amount"]
            x["paid"] += o["amount"]
        return d
    by_channel = grp(lambda o: o["channel"])
    by_method = grp(lambda o: o["paid_from"] or o["payment_method"])
    by_plan = grp(lambda o: json.loads(o["plan_snapshot"])["name"])
    by_staff = grp(lambda o: str(o["staff_id"] or "online"))
    by_day = grp(lambda o: _local_day(cfg, o["paid_at"]))
    for r in rf:
        for d, k in (
            (by_channel, r["channel"]),
            (by_method, r["method"]),
            (by_staff, str(r["staff_id"] or "online")),
            (by_day, _local_day(cfg, r["created_at"]))
        ):
            d.setdefault(
                k, {"orders": 0, "gross": 0, "discounts": 0, "paid": 0, "refunds": 0}
            )["refunds"] += r["amount"]
    tot = {"orders": len(rows), "gross": sum(o["list_amount"] for o in rows),
        "discounts": sum(o["discount_amount"] for o in rows), "paid": sum(o["amount"] for o in rows),
           "refunds": sum(r["amount"] for r in rf)}
    tot["net"] = tot["paid"] - tot["refunds"]
    for d in (by_channel, by_method, by_plan, by_staff, by_day):
        for x in d.values():
            x["net"] = x["paid"] - x["refunds"]
    return {"start": s, "end": e, "currency": cfg.CURRENCY, "totals": tot, "by_channel": by_channel,
        "by_method": by_method, "by_plan": by_plan,
            "by_staff": by_staff, "by_day": dict(sorted(by_day.items()))}

def usage(conn, cfg, start=None, end=None, branch_id=None):
    """Usage report: credit sold in the range against usage recorded, filterable by branch."""
    lo, hi, s, e = day_range(cfg, start, end)
    bq, bp = _bf(branch_id, "g.branch_id")
    sold = conn.execute(f"""SELECT COALESCE(SUM(time_total_s),0) t, COALESCE(SUM(data_total_b),0) d, COUNT(*) n FROM credit_grants g
        WHERE created_at>=? AND created_at<? AND source<>'adjustment'{bq}""", [lo, hi, *bp]).fetchone()
    ub = _bf(branch_id, "r.branch_id")
    used = conn.execute(f"""SELECT COALESCE(SUM(u.seconds),0) t, COALESCE(SUM(u.bytes_in+u.bytes_out),0) d FROM usage_records u JOIN routers r ON r.id=u.router_id
        WHERE u.recorded_at>=? AND u.recorded_at<? AND u.grant_id IS NOT NULL{ub[0]}""", [lo, hi, *ub[1]]).fetchone()
    over = conn.execute(f"""SELECT COALESCE(SUM(u.seconds),0) t, COALESCE(SUM(u.bytes_in+u.bytes_out),0) d FROM usage_records u JOIN routers r ON r.id=u.router_id
        WHERE u.recorded_at>=? AND u.recorded_at<? AND u.grant_id IS NULL{ub[0]}""", [lo, hi, *ub[1]]).fetchone()
    lost = conn.execute(
        f"""SELECT COALESCE(SUM(time_left_s),0) t, COALESCE(SUM(data_left_b),0) d, COUNT(*) n FROM credit_grants g WHERE status='expired' AND closed_at>=? AND closed_at<?{bq}""",
        [lo, hi, *bp]
    ).fetchone()
    by_day = {}
    for u in conn.execute(
        f"SELECT u.recorded_at,u.seconds,u.bytes_in,u.bytes_out FROM usage_records u JOIN routers r ON r.id=u.router_id WHERE u.recorded_at>=? AND u.recorded_at<?{ub[0]}",
        [lo, hi, *ub[1]]
    ):
        x = by_day.setdefault(_local_day(cfg, u["recorded_at"]), {"seconds": 0, "bytes": 0})
        x["seconds"] += u["seconds"]
        x["bytes"] += u["bytes_in"] + u["bytes_out"]
    sess = conn.execute(
        f"SELECT COUNT(*) n, COUNT(DISTINCT account_id) c FROM sessions s JOIN routers r ON r.id=s.router_id WHERE s.started_at>=? AND s.started_at<?{ub[0]}",
        [lo, hi, *ub[1]]
    ).fetchone()
    return {"start": s, "end": e, "time_sold_s": sold["t"], "data_sold_b": sold["d"],
        "packs_sold": sold["n"], "time_used_s": used["t"], "data_used_b": used["d"],
            "overrun_time_s": over["t"], "overrun_data_b": over["d"], "expired_unused_time_s": lost["t"],
            "expired_unused_data_b": lost["d"], "expired_packs": lost["n"],
            "sessions": sess["n"], "unique_customers": sess["c"], "by_day": dict(sorted(by_day.items()))}

def liability(conn, cfg, branch_id=None):
    """Outstanding customer credit (time/data and its estimated money value), plus sold-but-unredeemed tokens."""
    bq, bp = _bf(branch_id)
    t = d = 0
    value = 0.0
    n = 0
    for g in conn.execute(f"SELECT * FROM credit_grants WHERE status='active'{bq}", bp):
        fr = []
        if g["time_total_s"]:
            fr.append(credits.time_left(g) / g["time_total_s"])
        if g["data_total_b"]:
            fr.append(g["data_left_b"] / g["data_total_b"])
        value += g["price_paid"] * (min(fr) if fr else 1)
        n += 1
        t += credits.time_left(g) or 0
        d += g["data_left_b"] or 0
    tk = conn.execute(
        f"SELECT COUNT(*) n, COALESCE(SUM(json_extract(plan_snapshot,'$.time_seconds')),0) t, COALESCE(SUM(json_extract(plan_snapshot,'$.data_bytes')),0) d FROM tokens WHERE status='unused'{bq}",
        bp
    ).fetchone()
    tv = 0
    for o in conn.execute(
        f"SELECT o.amount,o.quantity,(SELECT COUNT(*) FROM tokens t WHERE t.order_id=o.id AND t.status='unused') un FROM orders o WHERE o.kind='token' AND o.status IN ('paid','partially_refunded'){bq.replace('branch_id','o.branch_id')}",
        bp
    ):
        tv += (o["amount"] // o["quantity"]) * o["un"]
    dep_sql = (
        "SELECT COALESCE(SUM(b.paid_amount+b.excess_amount-b.applied_amount-b.fee_amount-b.refunded_amount),0) d "
        "FROM reservations b JOIN resources r ON r.id=b.resource_id "
        "JOIN accounts a ON a.id=b.account_id"
    )
    refund_res_sql = (
        "SELECT COALESCE(SUM(f.amount),0) d FROM reservation_refunds f "
        "JOIN reservations b ON b.id=f.reservation_id JOIN resources r ON r.id=b.resource_id "
        "WHERE f.status='due'"
    )
    refund_order_sql = (
        "SELECT COALESCE(SUM(f.amount),0) d FROM refunds f "
        "JOIN orders o ON o.id=f.order_id WHERE f.status='due'"
    )
    refund_food_sql = (
        "SELECT COALESCE(SUM(f.amount),0) d FROM food_refunds f "
        "JOIN food_orders o ON o.id=f.food_order_id WHERE f.status='due'"
    )
    dep_params = []
    refund_res_params = []
    refund_order_params = []
    refund_food_params = []
    if branch_id is not None:
        dep_sql += (
            " WHERE (r.branch_id IS NULL OR r.branch_id=?) "
            "AND (a.branch_id IS NULL OR a.branch_id=?)"
        )
        dep_params.extend((branch_id, branch_id))
        refund_res_sql += (
            " AND (r.branch_id IS NULL OR r.branch_id=?) "
            "AND (a.branch_id IS NULL OR a.branch_id=?)"
        )
        refund_res_params.extend((branch_id, branch_id))
        refund_order_sql += " AND (o.branch_id IS NULL OR o.branch_id=?)"
        refund_order_params.append(branch_id)
        refund_food_sql += " AND (o.branch_id IS NULL OR o.branch_id=?)"
        refund_food_params.append(branch_id)
    dep = conn.execute(dep_sql, dep_params).fetchone()["d"]
    due = sum((
        conn.execute(refund_res_sql, refund_res_params).fetchone()["d"],
        conn.execute(refund_order_sql, refund_order_params).fetchone()["d"],
        conn.execute(refund_food_sql, refund_food_params).fetchone()["d"]
    ))
    return {
        "deposits_held": dep,
        "refunds_due": due,
        "active_packs": n,
        "time_left_s": t,
        "data_left_b": d,
        "estimated_value": round(value),
        "unredeemed_tokens": tk["n"],
        "unredeemed_token_value": tv,
        "currency": cfg.CURRENCY
    }

def dashboard(conn, cfg, branch_id=None):
    """Dashboard figures: today's sales totals, online sessions and customers, liability and the customer
    count."""
    today = _today(cfg)
    s = sales(conn, cfg, today, today, branch_id)
    live_sql = (
        "SELECT COUNT(*) n, COUNT(DISTINCT s.account_id) c "
        "FROM sessions s JOIN routers r ON r.id=s.router_id WHERE s.ended_at IS NULL"
    )
    live_params = []
    customer_sql = "SELECT COUNT(*) n FROM accounts"
    customer_params = []
    if branch_id is not None:
        live_sql += " AND r.branch_id=?"
        live_params.append(branch_id)
        customer_sql += " WHERE branch_id=?"
        customer_params.append(branch_id)
    live = conn.execute(live_sql, live_params).fetchone()
    customer_count = conn.execute(customer_sql, customer_params).fetchone()["n"]
    return {
        "today": s["totals"],
        "online_now_sessions": live["n"],
        "online_now_customers": live["c"],
        "liability": liability(conn, cfg, branch_id),
        "customers": customer_count
    }
def _today(cfg):
    """Today's local date as 'YYYY-MM-DD'."""
    return util.now().astimezone(ZoneInfo(cfg.TIMEZONE)).date().isoformat()


def peak_hours(conn, cfg, start=None, end=None, branch_id=None):
    """When do customers arrive? Count of session starts per local hour of day (0-23) and per weekday (0=Mon)."""
    lo, hi, s, e = day_range(cfg, start, end)
    rb = _bf(branch_id, "r.branch_id")
    tz = ZoneInfo(cfg.TIMEZONE)
    hours = {h: 0 for h in range(24)}
    days = {d: 0 for d in range(7)}
    for r in conn.execute(
        f"SELECT s.started_at FROM sessions s JOIN routers r ON r.id=s.router_id WHERE s.started_at>=? AND s.started_at<?{rb[0]}",
        [lo, hi, *rb[1]]
    ):
        d = util.parse(r["started_at"]).astimezone(tz)
        hours[d.hour] += 1
        days[d.weekday()] += 1
    best = max(hours, key=hours.get) if any(hours.values()) else None
    return {"start": s, "end": e, "by_hour": hours, "by_weekday": days, "busiest_hour": best}
