"""Credentials and web security helpers: password hashing, server-side sessions, CSRF tokens, DB-backed
rate limits, API keys and TOTP."""
import base64, hashlib, hmac, json, secrets, sqlite3, time, unicodedata
from datetime import timedelta
from . import util
from .db import tx

# ---------- passwords (scrypt, self-describing; legacy pbkdf2 from v3 still verifies and gets rehashed)
# ----------
# The stored hash carries its own parameters, so the cost can be raised later and old hashes are upgraded at
# the next successful sign-in (verify_password reports needs_rehash).
_N, _R, _P = 2 ** 14, 8, 1
def hash_password(pw):
    """Hash a password with scrypt and a random salt; the result names its own algorithm, cost, salt and
    hash."""
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(pw.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32, maxmem=64 * 1024 * 1024)
    return f"scrypt${_N}${_R}${_P}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"
def verify_password(pw, stored):
    """-> (ok, needs_rehash)"""
    try:
        if stored.startswith("scrypt$"):
            _, n, r, p, s, h = stored.split("$")
            dk = hashlib.scrypt(
                pw.encode(),
                salt=base64.b64decode(s),
                n=int(n),
                r=int(r),
                p=int(p),
                dklen=32,
                maxmem=64 * 1024 * 1024
            )
            return hmac.compare_digest(dk, base64.b64decode(h)), (int(n), int(r), int(p)) != (_N, _R, _P)
        salt, h = stored.split("$", 1)  # v3 legacy: hex salt $ hex pbkdf2-sha256(310000)
        ok = hmac.compare_digest(
            hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 310000).hex(), h
        )
        return ok, ok
    except Exception:
        return False, False
_DUMMY = None
def dummy_verify(pw):
    """Equalise timing for unknown users."""
    global _DUMMY
    if _DUMMY is None:
        _DUMMY = hash_password("dummy-password-for-timing")
    verify_password(pw, _DUMMY)
def password_problem(pw, minlen, maxlen=256):
    """Return a Persian message when a password is outside policy or obviously weak."""
    if not isinstance(pw, str):
        return "رمز عبور معتبر نیست."
    if len(pw) < minlen:
        return f"رمز عبور باید حداقل {minlen} کاراکتر باشد."
    if len(pw) > maxlen:
        return f"رمز عبور نباید بیش از {maxlen} کاراکتر باشد."
    if not pw.isascii() or any(ord(ch) < 32 or ord(ch) > 126 for ch in pw):
        return "رمز عبور باید فقط از نویسه‌های انگلیسی و نمادهای استاندارد استفاده کند."
    common = {
        "password", "password123456", "12345678", "123456789012",
        "1234567890123", "qwertyuiopas", "qwerty123456",
        "letmein123456", "welcome123456", "iloveyou1234"
    }
    if pw.casefold() in common or len(set(pw)) < 4:
        return "رمز عبور بسیار ساده است."
    return None

# ---------- server-side web sessions ----------
def _h(token):
    """SHA-256 hex digest of a string; tokens and secrets are stored only as such hashes."""
    return hashlib.sha256(token.encode()).hexdigest()
def create_session(conn, kind, subject_id, ip, ua, ttl_seconds, data=None):
    """Store a server-side session and return its random token (only the hash is saved); it expires after
    `ttl_seconds`."""
    # Only the SHA-256 of the token is stored: a copy of the database cannot be used to sign in as anyone.
    token = secrets.token_urlsafe(32)
    now = util.now()
    conn.execute("INSERT INTO web_sessions(id_hash,kind,subject_id,data,created_at,last_seen_at,expires_at,ip,ua_hash) VALUES(?,?,?,?,?,?,?,?,?)",
                 (_h(token), kind, subject_id, json.dumps(data or {}), util.iso(now), util.iso(now),
                  util.iso(now + timedelta(seconds=ttl_seconds)), ip, _h(ua or "")[:16]))
    return token
def load_session(conn, token, kind, idle_seconds=None):
    """Return the live session row for `token` and `kind`, or None if unknown, revoked, expired or idle too
    long; last_seen is refreshed at most every 30 s."""
    if not token:
        return None
    r = conn.execute(
        "SELECT * FROM web_sessions WHERE id_hash=? AND kind=? AND revoked_at IS NULL", (_h(token), kind)
    ).fetchone()
    if not r:
        return None
    now = util.now()
    if util.parse(r["expires_at"]) <= now:
        return None
    if idle_seconds and (now - util.parse(r["last_seen_at"])).total_seconds() > idle_seconds:
        return None
    # At most one write per 30 s per session: touching last_seen on every request would take SQLite's single
    # write lock each time.
    if (now - util.parse(r["last_seen_at"])).total_seconds() >= 30:
        conn.execute("UPDATE web_sessions SET last_seen_at=? WHERE id_hash=?", (util.iso(now), r["id_hash"]))
    return r
def update_session(conn, token, **fields):
    """Update columns of a session row from keyword arguments (`data` is stored as JSON)."""
    sets = []
    vals = []
    for k, v in fields.items():
        sets.append(f"{k}=?")
        vals.append(json.dumps(v) if k == "data" else v)
    conn.execute(f"UPDATE web_sessions SET {','.join(sets)} WHERE id_hash=?", (*vals, _h(token)))
def destroy_session(conn, token):
    """Revoke one session (logout)."""
    if token:
        conn.execute("UPDATE web_sessions SET revoked_at=? WHERE id_hash=?", (util.iso(), _h(token)))
def revoke_subject_sessions(conn, kind, subject_id, keep_token=None):
    """Revoke every live session of one subject, e.g. after a password change or deactivation. `keep_token` is
    the session of the person who is doing the change: it stays signed in, every other device is signed out."""
    if keep_token:
        conn.execute(
            "UPDATE web_sessions SET revoked_at=? WHERE kind=? AND subject_id=? AND revoked_at IS NULL AND id_hash!=?",
            (util.iso(), kind, subject_id, _h(keep_token))
        )
        return
    conn.execute(
        "UPDATE web_sessions SET revoked_at=? WHERE kind=? AND subject_id=? AND revoked_at IS NULL",
        (util.iso(), kind, subject_id)
    )
def revoke_customer_sessions(conn, subject_id, keep_token=None):
    """Revoke every live session of one customer: the portal's cookie sessions ('customer') and the website's
    Bearer sessions ('customer_api'). `keep_token` (the session making the change) stays."""
    for kind in ("customer", "customer_api"):
        revoke_subject_sessions(conn, kind, subject_id, keep_token=keep_token)
def session_hash(token):
    """Hash of a session token, or an empty string when there is no token."""
    return _h(token) if token else ""

# ---------- CSRF: HMAC(secret, anon-cookie | session) ----------
def csrf_token(secret_key, anon, session_token):
    """HMAC CSRF token bound to the browser's anonymous id and to the session, so it is useless in another
    session."""
    return hmac.new(
        secret_key.encode(),
        f"csrf|{anon}|{_h(session_token) if session_token else ''}".encode(),
        hashlib.sha256
    ).hexdigest()
def csrf_ok(secret_key, anon, session_token, supplied):
    """Constant-time check of a submitted CSRF token; False when the anonymous id or the token is missing."""
    return bool(anon and supplied) and hmac.compare_digest(
        csrf_token(secret_key, anon, session_token), supplied
    )

# ---------- DB-backed fixed-window rate limiter (works across processes) ----------
# SQLite 3.35 added RETURNING: use it to avoid a second SELECT while holding the write lock.
_SQLITE_HAS_RETURNING = sqlite3.sqlite_version_info >= (3, 35, 0)

def _increment_rate_limit(conn, key, window_start):
    """Atomically increment one fixed-window counter and return its new value."""
    if _SQLITE_HAS_RETURNING:
        row = conn.execute(
            "INSERT INTO rate_limits(key,window_start,count) VALUES(?,?,1) "
            "ON CONFLICT(key,window_start) DO UPDATE SET count=count+1 RETURNING count",
            (key, window_start)
        ).fetchone()
        return row["count"]
    # Compatibility for older SQLite builds without RETURNING.
    conn.execute(
        "INSERT INTO rate_limits(key,window_start,count) VALUES(?,?,1) "
        "ON CONFLICT(key,window_start) DO UPDATE SET count=count+1",
        (key, window_start)
    )
    return conn.execute(
        "SELECT count FROM rate_limits WHERE key=? AND window_start=?", (key, window_start)
    ).fetchone()["count"]

def rate_limit(conn, key, limit, window_s):
    """True if the call is allowed (and counted)."""
    # Fixed windows kept in the database, so every gunicorn process shares one counter. A burst across a
    # window edge can reach twice the limit; that is accepted in exchange for the simplicity.
    ws = int(util.now().timestamp()) // window_s * window_s
    with tx(conn):
        count = _increment_rate_limit(conn, key, ws)
    return count <= limit

def increment_rate_limit(conn, key, window_s):
    """Atomically increment one fixed-window counter and return the resulting count."""
    ws = int(util.now().timestamp()) // window_s * window_s
    with tx(conn):
        return _increment_rate_limit(conn, key, ws)


def rate_limits(conn, checks):
    """Count several fixed-window limits under one write lock; stop at the first rejection."""
    now = int(util.now().timestamp())
    with tx(conn):
        for key, limit, window_s in checks:
            ws = now // window_s * window_s
            if _increment_rate_limit(conn, key, ws) > limit:
                return False
    return True


def rate_blocked(conn, key, limit, window_s):
    """True if the budget of the current window is already used up. Reads only; does not count."""
    ws = int(util.now().timestamp()) // window_s * window_s
    r = conn.execute("SELECT count FROM rate_limits WHERE key=? AND window_start=?", (key, ws)).fetchone()
    return bool(r and r["count"] >= limit)
def _login_counter_key(cfg, kind, value):
    """Opaque, bounded-size key for login counters; raw IPs/phones/usernames never enter rate_limits."""
    raw = str(value or "")[:160].strip().lower()
    digest = hmac.new(
        cfg.SECRET_KEY.encode(), ("wifiyar-login|" + kind + "|" + raw).encode(), hashlib.sha256
    ).hexdigest()
    return "auth:" + kind + ":" + digest[:40]


def _login_count(conn, key, window_s):
    """Return the current fixed-window login counter without incrementing it."""
    ws = int(util.now().timestamp()) // window_s * window_s
    row = conn.execute("SELECT count FROM rate_limits WHERE key=? AND window_start=?", (key, ws)).fetchone()
    return int(row["count"]) if row else 0


def _canonical_login_identifier(kind, identifier):
    """Match the identifier normalization used by the corresponding authentication lookup."""
    raw = str(identifier or "").strip()
    if kind in ("customer", "reservation"):
        normalized = unicodedata.normalize("NFKC", raw).casefold()
        phone = util.norm_phone(raw)
        if util.valid_phone(phone):
            return "phone:" + phone
        return "username:" + normalized
    return raw.lower()[:80]


def login_throttle(conn, cfg, ip, identifier, kind="staff"):
    """Return (pair_blocked, delay_seconds). The hard limit is per (IP, identifier) only.

    Shared-IP and global-identifier counters can add a small capped delay, but never block a whole NAT
    or a username across networks. Customer identifiers use the same NFKC/casefold and phone
    canonicalization as account lookup, so equivalent spellings share one throttle budget.
    """
    ident = _canonical_login_identifier(kind, identifier)[:80]
    pair_key = _login_counter_key(cfg, "pair", f"{kind}|{ip}|{ident}")
    ident_key = _login_counter_key(cfg, "ident", f"{kind}|{ident}")
    ip_key = _login_counter_key(cfg, "ip", f"{kind}|{ip}")
    pair_limit, window_s = cfg.LOGIN_RATE
    pair_blocked = rate_blocked(conn, pair_key, pair_limit, window_s)
    ip_count = _login_count(conn, ip_key, cfg.LOGIN_IP_RATE[1])
    ident_count = _login_count(conn, ident_key, cfg.LOGIN_RATE[1])
    delay = min(0.20, max(0, ip_count - 20) * 0.001 + max(0, ident_count - 5) * 0.005)
    return pair_blocked, delay


def login_failed(conn, cfg, ip, identifier, kind="staff"):
    """Count a failed credential attempt uniformly, without consulting whether the identifier exists."""
    ident = _canonical_login_identifier(kind, identifier)[:80]
    pair_key = _login_counter_key(cfg, "pair", f"{kind}|{ip}|{ident}")
    ident_key = _login_counter_key(cfg, "ident", f"{kind}|{ident}")
    ip_key = _login_counter_key(cfg, "ip", f"{kind}|{ip}")
    now = int(util.now().timestamp())
    with tx(conn):
        _increment_rate_limit(conn, pair_key, now // cfg.LOGIN_RATE[1] * cfg.LOGIN_RATE[1])
        _increment_rate_limit(conn, ident_key, now // cfg.LOGIN_RATE[1] * cfg.LOGIN_RATE[1])
        _increment_rate_limit(conn, ip_key, now // cfg.LOGIN_IP_RATE[1] * cfg.LOGIN_IP_RATE[1])
        # Bound attacker-controlled identifier cardinality without scanning the table on every failure.
        maintenance = _increment_rate_limit(conn, "auth:maintenance", now // 300 * 300)
        if maintenance % 100 == 0:
            conn.execute(
                "DELETE FROM rate_limits WHERE key LIKE 'auth:%' AND key<>'auth:maintenance' AND window_start < ?",
                (now - 600,)
            )
            auth_rows = conn.execute(
                "SELECT COUNT(*) n FROM rate_limits WHERE key LIKE 'auth:%'"
            ).fetchone()["n"]
            if auth_rows > 100000:
                conn.execute(
                    "DELETE FROM rate_limits WHERE rowid IN (SELECT rowid FROM rate_limits WHERE key LIKE 'auth:%' AND key<>'auth:maintenance' ORDER BY window_start ASC LIMIT ?)",
                    (auth_rows - 90000,)
                )


def login_delay(delay_seconds):
    """Apply a bounded post-authentication delay after account work has completed, never inside a DB transaction."""
    if delay_seconds > 0:
        time.sleep(min(0.20, max(0.0, float(delay_seconds))))


def login_audit_allowed(conn, cfg, ip, kind="staff"):
    """Avoid an attacker turning invalid-login audit rows into an unbounded write-amplification path."""
    key = _login_counter_key(cfg, "ip", f"{kind}|{ip}")
    count = _login_count(conn, key, cfg.LOGIN_IP_RATE[1])
    return count <= cfg.LOGIN_IP_RATE[0] or count % 25 == 0


def login_audit_ref(cfg, identifier, kind="staff"):
    """Stable non-reversible audit reference instead of storing a raw username or phone number."""
    return _login_counter_key(cfg, "audit", f"{kind}|{identifier}")


def login_blocked(conn, cfg, ip, username):
    """Compatibility wrapper: only the IP/identifier pair can be hard limited."""
    return login_throttle(conn, cfg, ip, username, "staff")[0]


def login_flooded(conn, cfg, ip, username):
    """Deprecated compatibility wrapper; global and IP pressure never skip hashes based on account existence."""
    return False


def flooded_login_delay():
    """Deprecated no-op retained for older internal callers."""
    return None


def _key_mark(secret_key):
    """A short fingerprint of SECRET_KEY (an HMAC of a fixed text), safe to keep in the database."""
    return hmac.new(secret_key.encode(), b"wifiyar-key-fingerprint", hashlib.sha256).hexdigest()[:16]


def check_key_fingerprint(conn, secret_key):
    """Remember a fingerprint of SECRET_KEY; ('degraded', note) when a different key is now in use, because
    tokens and login codes hashed with the old key no longer work. `accept_key_fingerprint` ends the warning
    after a change made on purpose."""
    mark = _key_mark(secret_key)
    conn.execute("INSERT OR IGNORE INTO app_meta(key,value) VALUES('secret_fp',?)", (mark,))
    stored = conn.execute("SELECT value FROM app_meta WHERE key='secret_fp'").fetchone()["value"]
    if stored == mark:
        return "ok", {}
    return "degraded", {"note": "SECRET_KEY changed: unused tokens and codes sold before no longer work. If this was on "
                                "purpose run: python -m wifiyar.cli accept-key --yes"}


def accept_key_fingerprint(conn, secret_key):
    """The owner changed SECRET_KEY on purpose: remember the fingerprint of the key now in use. Returns True when
    it differed from the one remembered before (False when nothing had to change)."""
    mark = _key_mark(secret_key)
    row = conn.execute("SELECT value FROM app_meta WHERE key='secret_fp'").fetchone()
    conn.execute("INSERT OR REPLACE INTO app_meta(key,value) VALUES('secret_fp',?)", (mark,))
    return not row or row["value"] != mark


def purge_rate_limits(conn):
    """Delete rate-limit counters older than two hours."""
    conn.execute("DELETE FROM rate_limits WHERE window_start < ?", (int(util.now().timestamp()) - 7200,))

# ---------- API keys ----------
def create_api_key(conn, name, scopes, created_by, per_minute=120, expires_at=None):
    """Create an API key and return its full secret 'wyk_<id>.<secret>' once; only a hash of the secret is
    stored."""
    key_id = secrets.token_hex(5)
    secret = secrets.token_urlsafe(32)
    conn.execute("INSERT INTO api_keys(name,key_id,secret_hash,scopes,per_minute,created_by,created_at,expires_at) VALUES(?,?,?,?,?,?,?,?)",
                 (name, key_id, hashlib.sha256(secret.encode()).hexdigest(), json.dumps(sorted(scopes)),
                  per_minute, created_by, util.iso(), expires_at))
    return f"wyk_{key_id}.{secret}"   # shown once
def authenticate_api_key(conn, bearer):
    """Return the key row for a 'wyk_' bearer string, or None when malformed, unknown, revoked, wrong or
    expired."""
    try:
        if not bearer.startswith("wyk_"):
            return None
        key_id, secret = bearer[4:].split(".", 1)
    except ValueError:
        return None
    r = conn.execute("SELECT * FROM api_keys WHERE key_id=? AND revoked_at IS NULL", (key_id,)).fetchone()
    if not r or not hmac.compare_digest(r["secret_hash"], hashlib.sha256(secret.encode()).hexdigest()):
        return None
    if r["expires_at"]:
        # keys created before expiry was validated may hold unreadable text: such a key is refused, not a
        # crash
        try:
            if util.parse(r["expires_at"]) <= util.now():
                return None
        except (ValueError, TypeError):
            return None
    return r


# ---------- TOTP (RFC 6238, SHA-1, 6 digits, 30 s) - compatible with Google Authenticator, Aegis, Authy ...
# ----------
def totp_new_secret():
    """New random 160-bit TOTP secret, base32 without padding."""
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")
def totp_code(secret_b32, step, digits=6):
    """The `digits`-digit TOTP code for time step `step` (RFC 6238, HMAC-SHA1)."""
    key = base64.b32decode(secret_b32 + "=" * (-len(secret_b32) % 8))
    h = hmac.new(key, int(step).to_bytes(8, "big"), "sha1").digest()
    o = h[-1] & 15
    return str((int.from_bytes(h[o:o + 4], "big") & 0x7FFFFFFF) % 10 ** digits).zfill(digits)
def totp_verify(secret_b32, code, last_step=0, window=1):
    """-> accepted time-step (int) or None. A step that was already used is rejected (replay protection)."""
    code = (code or "").strip().replace(" ", "")
    if not (code.isdigit() and len(code) == 6):
        return None
    now = int(util.now().timestamp()) // 30
    for st in range(now - window, now + window + 1):
        if st > last_step and hmac.compare_digest(totp_code(secret_b32, st), code):
            return st
    return None
def totp_uri(secret_b32, account, issuer): 
    """The otpauth:// URI that adds the secret to an authenticator app (6 digits, 30 s)."""
    from urllib.parse import quote
    return f"otpauth://totp/{quote(issuer)}:{quote(account)}?secret={secret_b32}&issuer={quote(issuer)}&digits=6&period=30"
