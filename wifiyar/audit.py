"""Tamper-evident audit log: append-only triggers + hash chain (row_hash covers prev_hash)."""
import hashlib, json, logging, re
from . import util
log = logging.getLogger("wifiyar.audit")
SENSITIVE = (
    "password", "secret", "code", "token", "authorization", "pass", "key", "url",
    "phone", "mobile", "msisdn",
)

def customer_actor_name(name, phone, cfg):
    """Keep phone numbers out of long-lived audit display names, even when formatted or embedded."""
    if not phone:
        return name or "customer"
    normalized_phone = util.norm_phone(phone)
    candidate_digits = util.ascii_digits(str(name or ""))
    compact = re.sub(r"[\\s().+\\-]", "", candidate_digits)
    phone_values = re.findall(r"(?<!\\d)(?:(?:0098|98)9\\d{9}|0?9\\d{9})(?!\\d)", compact)
    contains_phone = any(util.norm_phone(value) == normalized_phone for value in phone_values)
    if name and not contains_phone and util.norm_phone(str(name)) != normalized_phone:
        return name
    try:
        from . import security
        return security.login_audit_ref(cfg, phone, "customer") if cfg is not None else "customer"
    except Exception:
        return "customer"


def _progress(callback, count):
    """Call a progress callback every 512 verified audit rows."""
    if callback and count % 512 == 0:
        try:
            callback()
        except Exception:
            log.exception("audit progress callback failed")


def _redact(d):
    """Copy of `d` with the values of sensitive keys (password, secret, token, key ...) replaced by '***',
    recursing into dicts and lists."""
    if isinstance(d, dict):
        return {
            k: (
                "***" if any(s in k.lower() for s in SENSITIVE)
                and k.lower() not in ("token_no", "public_no", "key_id") else _redact(v)
            ) for k,
            v in d.items()
        }
    if isinstance(d, list):
        return [_redact(x) for x in d]
    return d

def _ctx():
    """Who and where the current web request comes from (ip, user agent, request id, staff / API key /
    customer actor); empty outside a request."""
    try:
        from flask import g, request, has_request_context
    except Exception:
        return {}
    if not has_request_context():
        return {}
    a = {
        "ip": request.remote_addr,
        "ua": (request.user_agent.string or "")[:200],
        "request_id": getattr(g, "request_id", None)
    }
    st = getattr(g, "staff", None)
    ak = getattr(g, "api_key", None)
    cu = getattr(g, "customer", None)
    if st:
        a.update(actor_type="staff", actor_id=str(st["id"]), actor_name=st["username"])
    elif ak:
        a.update(actor_type="api_key", actor_id=str(ak["id"]), actor_name=ak["name"])
    elif cu:
        # Never the raw phone number: the audit log is kept for years, long after the number's
        # owner stopped being a customer. The actor id is the join key for staff; the display
        # name is the account name, else a keyed HMAC reference (same as login auditing) that
        # support can recompute from a presented number but nobody can dictionary-attack offline.
        try:
            from .web import wy as _wy
            cfg = _wy().cfg
        except Exception:
            cfg = None
        a.update(
            actor_type="customer",
            actor_id=str(cu["id"]),
            actor_name=customer_actor_name(cu["name"], cu["phone"], cfg)
        )
    return a

def _hash(prev, row):
    """One link of the chain: SHA-256 of the previous row hash plus the canonical JSON of this row."""
    return hashlib.sha256(
        (prev + json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(",", ":"))).encode()
    ).hexdigest()

def log(conn, action, target_type=None, target_id=None, detail=None, actor=None):
    """Append one audit row in a transaction, chained to the previous row's hash; secrets in `detail` are
    redacted."""
    a = _ctx()
    a.update(actor or {})
    row = dict(ts=util.iso(), actor_type=a.get("actor_type", "system"), actor_id=a.get("actor_id"),
        actor_name=a.get("actor_name"),
               action=action, target_type=target_type,
               target_id=None if target_id is None else str(target_id),
               detail=json.dumps(_redact(detail or {}), ensure_ascii=False, sort_keys=True), ip=a.get("ip"),
               ua=a.get("ua"), request_id=a.get("request_id"))
    from .db import tx
    with tx(conn):
        last = conn.execute("SELECT row_hash FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
        prev = last["row_hash"] if last else "0" * 64
        conn.execute("INSERT INTO audit_log(ts,actor_type,actor_id,actor_name,action,target_type,target_id,detail,ip,ua,request_id,prev_hash,row_hash) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (*[row[k] for k in (
                         "ts", "actor_type", "actor_id", "actor_name", "action", "target_type",
                         "target_id", "detail", "ip", "ua", "request_id",
                     )],
                      prev, _hash(prev, row)))

def verify_chain(conn, on_progress=None):
    """Recompute the whole chain; returns (True, row count) or (False, id of the first row that does not
    match)."""
    prev = "0" * 64
    n = 0
    for r in conn.execute("SELECT * FROM audit_log ORDER BY id"):
        row = {
            k: r[k] for k in (
                "ts",
                "actor_type",
                "actor_id",
                "actor_name",
                "action",
                "target_type",
                "target_id",
                "detail",
                "ip",
                "ua",
                "request_id"
            )
        }
        if r["prev_hash"] != prev or r["row_hash"] != _hash(prev, row):
            return False, r["id"]
        prev = r["row_hash"]
        n += 1
        _progress(on_progress, n)
    if on_progress and n % 512:
        _progress(on_progress, 512)
    return True, n


def verify_incremental(conn, on_progress=None):
    """Verify rows appended after the last checkpoint and atomically advance the cursor.

    The checkpoint is a performance cursor only; periodic full verification is the integrity
    mechanism because this metadata shares the database. Returns (True, last_id) or
    (False, first_bad_id).
    """
    from .db import tx
    with tx(conn):
        meta = {r["key"]: r["value"] for r in conn.execute(
            "SELECT key,value FROM app_meta WHERE key IN ('audit_checkpoint_id','audit_checkpoint_hash')"
        )}
        try:
            last_id = int(meta.get("audit_checkpoint_id", "0"))
        except (TypeError, ValueError):
            last_id = 0
        prev = meta.get("audit_checkpoint_hash", "0" * 64) if last_id else "0" * 64
        for r in conn.execute("SELECT * FROM audit_log WHERE id>? ORDER BY id", (last_id,)):
            row = {k: r[k] for k in (
                "ts", "actor_type", "actor_id", "actor_name", "action", "target_type", "target_id",
                "detail", "ip", "ua", "request_id"
            )}
            if r["prev_hash"] != prev or r["row_hash"] != _hash(prev, row):
                return False, r["id"]
            prev = r["row_hash"]
            last_id = r["id"]
            _progress(on_progress, last_id)
        if on_progress and last_id % 512:
            _progress(on_progress, 512)
        conn.execute(
            "INSERT INTO app_meta(key,value) VALUES('audit_checkpoint_id',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (str(last_id),)
        )
        conn.execute(
            "INSERT INTO app_meta(key,value) VALUES('audit_checkpoint_hash',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (prev,)
        )
        return True, last_id


def full_verify_and_checkpoint(conn, on_progress=None):
    """Verify the full chain and checkpoint that exact snapshot under one write lock.

    The same-database checkpoint is only a performance cursor, never an external trust anchor.
    """
    from .db import tx
    with tx(conn):
        good, info = verify_chain(conn, on_progress=on_progress)
        if not good:
            return False, info
        last = conn.execute("SELECT id,row_hash FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
        last_id = last["id"] if last else 0
        last_hash = last["row_hash"] if last else "0" * 64
        values = {
            "audit_checkpoint_id": str(last_id),
            "audit_checkpoint_hash": last_hash,
            "audit_last_full_verify_at": util.iso()
        }
        for key, value in values.items():
            conn.execute(
                "INSERT INTO app_meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value)
            )
        return True, info
