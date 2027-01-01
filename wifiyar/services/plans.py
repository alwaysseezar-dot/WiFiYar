"""Plans and pricing rules are DATA (DB rows) - new packages need no code change."""
import json, sqlite3
from .. import util
from ..db import tx

FIELDS = ("code", "name", "description", "price", "time_seconds", "data_bytes", "validity_seconds",
    "down_kbps", "up_kbps", "devices",
          "sell_online", "sell_cashier", "branch_id", "active", "sort_order", "time_mode", "start_mode")

class PlanError(ValueError):
    pass

def validate(d, partial=False):
    """Check and clean a plan dict (required fields unless `partial`, numeric ranges); raises PlanError."""
    out = {}
    for k in FIELDS:
        if k in d and d[k] is not None and d[k] != "":
            out[k] = d[k]
        elif not partial and k in ("code", "name", "price", "down_kbps", "up_kbps"):
            raise PlanError(f"{k} is required")
    for k in (
        "price",
        "time_seconds",
        "data_bytes",
        "validity_seconds",
        "down_kbps",
        "up_kbps",
        "devices",
        "sell_online",
        "sell_cashier",
        "active",
        "sort_order",
        "branch_id"
    ):
        if k in out:
            try:
                out[k] = int(out[k])
            except (TypeError, ValueError):
                raise PlanError(f"{k} must be an integer")
    for k in ("price", "time_seconds", "data_bytes", "validity_seconds"):
        if out.get(k, 0) < 0:
            raise PlanError(f"{k} must be >= 0")
    for k in ("down_kbps", "up_kbps", "devices"):
        if k in out and out[k] < 1:
            raise PlanError(f"{k} must be >= 1")
    if not partial and not (out.get("time_seconds", 0) or out.get("data_bytes", 0)):
        raise PlanError("plan needs a time and/or data limit")
    if "code" in out and not __import__("re").fullmatch(r"[a-z0-9_\-]{2,40}", str(out["code"])):
        raise PlanError("code must be lowercase letters/digits/_/-")
    if "name" in out:
        out["name"] = str(out["name"]).strip()[:100]
    if out.get("time_mode", "connected") not in ("connected", "continuous"):
        raise PlanError("time_mode must be connected or continuous")
    if out.get("start_mode", "purchase") not in ("purchase", "first_use"):
        raise PlanError("start_mode must be purchase or first_use")
    if out.get("time_mode") == "continuous" and not partial and not out.get("time_seconds"):
        raise PlanError("continuous time mode needs a time limit")
    return out

def create(conn, d):
    """Create a plan after validation, filling the defaults."""
    v = validate(d)
    v.setdefault("description", "")
    v.setdefault("devices", 1)
    v.setdefault("sell_online", 1)
    v.setdefault("sell_cashier", 1)
    v.setdefault("time_seconds", 0)
    v.setdefault("data_bytes", 0)
    v.setdefault("validity_seconds", 0)
    v.setdefault("active", 1)
    v.setdefault("sort_order", 100)
    v.setdefault("branch_id", None)
    v.setdefault("time_mode", "connected")
    v.setdefault("start_mode", "purchase")
    now = util.iso()
    cols = list(v) + ["created_at", "updated_at"]
    try:
        cur = conn.execute(
            f"INSERT INTO plans({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
            (*v.values(), now, now)
        )
    except Exception as e:
        raise PlanError(str(e))
    return cur.lastrowid

def update(conn, pid, d):
    """Update a plan: validate the changes, merge them with the stored plan and require time or data."""
    v = validate(d, partial=True)
    if not v:
        return
    cur = conn.execute("SELECT * FROM plans WHERE id=?", (pid,)).fetchone()
    if not cur:
        raise PlanError("plan not found")
    merged = {**dict(cur), **v}
    if not (merged["time_seconds"] or merged["data_bytes"]):
        raise PlanError("plan needs a time and/or data limit")
    if merged["time_mode"] == "continuous" and not merged["time_seconds"]:
        raise PlanError("continuous time mode needs a time limit")
    # Existing orders/grants/tokens carry a snapshot, so editing a plan never rewrites history.
    sets = ",".join(f"{k}=?" for k in v) + ",updated_at=?"
    try:
        conn.execute(f"UPDATE plans SET {sets} WHERE id=?", (*v.values(), util.iso(), pid))
    except sqlite3.IntegrityError:
        raise PlanError("a value refers to something that does not exist")

def snapshot(plan):
    """The plan fields copied onto an order or credit grant so later plan edits do not change past sales."""
    return {
        k: plan[k] for k in (
            "id",
            "code",
            "name",
            "price",
            "time_seconds",
            "data_bytes",
            "validity_seconds",
            "down_kbps",
            "up_kbps",
            "devices",
            "branch_id",
            "time_mode",
            "start_mode"
        )
    }

def list_sellable(conn, channel, branch_id=None):
    """Active plans sold through a channel ('online' or cashier), optionally limited to a branch, in
    display order."""
    col = "sell_online" if channel == "online" else "sell_cashier"
    q = f"SELECT * FROM plans WHERE active=1 AND {col}=1"
    p = []
    if branch_id is not None:
        q += " AND (branch_id IS NULL OR branch_id=?)"
        p.append(branch_id)
    return conn.execute(q + " ORDER BY sort_order, price", p).fetchall()

# ---- discounts ----
def create_discount(conn, d):
    """Create a discount (percent up to 100, or a fixed amount) with an optional upper-cased code, plan and
    channel."""
    kind = d.get("kind")
    try:
        value = int(d.get("value", 0))
    except (TypeError, ValueError):
        raise PlanError("value must be a whole number")
    if kind not in ("percent", "fixed") or value <= 0 or (kind == "percent" and value > 100):
        raise PlanError("invalid discount")
    code = (d.get("code") or None)
    code = code.strip().upper() if code else None
    raw_plan_id = d.get("plan_id")
    plan_id = None
    if raw_plan_id not in (None, ""):
        try:
            plan_id = int(raw_plan_id)
        except (TypeError, ValueError):
            raise PlanError("plan_id must be a valid plan id")
        if plan_id < 1 or not conn.execute("SELECT 1 FROM plans WHERE id=?", (plan_id,)).fetchone():
            raise PlanError("plan not found")
    cur = conn.execute("INSERT INTO discounts(name,code,kind,value,plan_id,channel,starts_at,ends_at,active,created_at) VALUES(?,?,?,?,?,?,?,?,1,?)",
                       (d["name"], code, kind, value, plan_id, d.get("channel") or None,
                        d.get("starts_at") or None, d.get("ends_at") or None, util.iso()))
    return cur.lastrowid

def best_discount(conn, plan, channel, total, code=None):
    """The best matching discount for a plan, channel and total (plan, channel, dates and code are
    checked); returns (amount off, discount id)."""
    now = util.iso()
    best = (0, None)
    for dsc in conn.execute("SELECT * FROM discounts WHERE active=1").fetchall():
        if dsc["plan_id"] and dsc["plan_id"] != plan["id"]:
            continue
        if dsc["channel"] and dsc["channel"] != channel:
            continue
        if dsc["starts_at"] and dsc["starts_at"] > now:
            continue
        if dsc["ends_at"] and dsc["ends_at"] <= now:
            continue
        if dsc["code"] and (not code or code.strip().upper() != dsc["code"]):
            continue
        amt = total * dsc["value"] // 100 if dsc["kind"] == "percent" else min(dsc["value"], total)
        if amt > best[0]:
            best = (amt, dsc["id"])
    return best
