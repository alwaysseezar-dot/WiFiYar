"""Internet bought online WITHOUT an account. The purchase is an ordinary online order of kind 'token' (the same thing a cashier sells on paper): when the payment is
verified a token exists, and the device that paid CLAIMS it - redeem -> anonymous voucher account -> signed in -> connected. Nobody has to make an account or remember a
password. The token code stays encrypted for a while so the customer can sign in again later (another device, cleared browser); only a phone number is asked, for support."""
import hashlib, hmac, re, secrets
from datetime import timedelta
from .. import util, audit, settings, secrets_store
from ..db import tx
from . import accounts, orders

CLAIM_HOURS = 24          # how long a paid-but-unclaimed purchase waits for its device
KEEP_DAYS = 30            # how long the encrypted code is kept

class GuestError(ValueError):
    pass

def enabled(conn):
    """True when guest internet purchase is switched on in the settings."""
    return bool(settings.get(conn, "guest_internet_enabled"))

def clean_phone(conn, raw):
    """A mobile number is only asked for (support / tracing a payment), never verified. Returns '' when it is optional and left blank."""
    p = util.norm_phone(raw or "")
    if not p:
        if settings.get(conn, "guest_phone_required"):
            raise GuestError("شمارهٔ موبایل را وارد کنید.")
        return ""
    if not re.fullmatch(r"09\d{9}", p):
        raise GuestError("شمارهٔ موبایل درست نیست (مثل ۰۹۱۲۱۲۳۴۵۶۷).")
    return p

KEY_RE = re.compile(r"[0-9a-f]{24}")
CLAIM_KEY_PREFIX_LEN = 68  # "v2." + 64 lowercase hex chars + "."

def new_key():
    """A random secret handed to the BUYING browser only (cookie): the MAC address is visible on open Wi-Fi and can be typed into the portal URL, this cannot."""
    return secrets.token_hex(12)

def keys_from_cookie(value):
    """The keys a browser presents (a cookie holds the last few purchases); anything that is not a key is dropped."""
    return [k for k in (value or "").split(",") if KEY_RE.fullmatch(k)][-3:]

def _claim_key_prefix(key):
    """Deterministic lookup prefix; the raw bearer key is never stored in new rows."""
    digest = hashlib.sha256(key.encode("ascii")).hexdigest()
    return "v2." + digest + "."

def _stored_claim_key(cfg, key):
    """Store a one-way lookup fingerprint and an encrypted recovery copy in the existing TEXT column."""
    if not key or not KEY_RE.fullmatch(key):
        return None
    return _claim_key_prefix(key) + secrets_store.encrypt(cfg.MASTER_KEY, key)

def claim_key_for_cookie(cfg, row):
    """Recover a new encrypted claim key, or return a legacy plaintext key for compatibility."""
    stored = row["claim_key"]
    if not stored:
        return None
    if KEY_RE.fullmatch(stored):
        return stored
    parts = stored.split(".", 2)
    if len(parts) != 3 or parts[0] != "v2" or not re.fullmatch(r"[0-9a-f]{64}", parts[1]):
        return None
    try:
        key = secrets_store.resolve(cfg.MASTER_KEY, parts[2])
    except secrets_store.SecretError:
        return None
    if not isinstance(key, str) or not KEY_RE.fullmatch(key):
        return None
    return key if hmac.compare_digest(_claim_key_prefix(key), "v2." + parts[1] + ".") else None

def record(conn, cfg, order, *, mac, ip, router_id, phone, claim_key=None):
    """Record a guest order with a hashed claim-key lookup and encrypted recovery copy; existing rows are left alone."""
    stored_key = _stored_claim_key(cfg, claim_key)
    conn.execute(
        "INSERT OR IGNORE INTO guest_orders(order_id,mac,ip,router_id,phone,created_at,claim_key) VALUES(?,?,?,?,?,?,?)",
        (order["id"], mac, ip, router_id, phone or None, util.iso(), stored_key)
    )

def pending_for_device(conn, mac, keys=()):
    """A paid purchase is offered to the buying browser's claim key; legacy keyless rows with phone retain the old fallback."""
    if not mac:
        return None
    since = util.iso(util.now() - timedelta(hours=CLAIM_HOURS))
    keys = [k for k in keys if KEY_RE.fullmatch(k)]
    prefixes = [_claim_key_prefix(k) for k in keys]
    conditions, params = [], [mac, since]
    if keys:
        conditions.append("claim_key IN (%s)" % ",".join("?" for _ in keys))
        params.extend(keys)  # legacy plaintext claim keys
    if prefixes:
        conditions.append("substr(claim_key,1,?) IN (%s)" % ",".join("?" for _ in prefixes))
        params.append(CLAIM_KEY_PREFIX_LEN)
        params.extend(prefixes)
    key_match = "(" + " OR ".join(conditions) + ")" if conditions else "0"
    return conn.execute(
        "SELECT * FROM guest_orders WHERE mac=? AND code_enc IS NOT NULL AND claimed_at IS NULL AND created_at>? "
        "AND (" + key_match + " OR (claim_key IS NULL AND phone IS NOT NULL)) "
        "ORDER BY created_at DESC LIMIT 1",
        params
    ).fetchone()
def stash_code(conn, cfg, order, delivered):
    """Runs inside the transaction that verifies the payment: keep the one and only copy of the token code, encrypted."""
    if not delivered["tokens"]:
        return
    conn.execute(
        "UPDATE guest_orders SET code_enc=? WHERE order_id=?",
        (secrets_store.encrypt(cfg.MASTER_KEY, delivered["tokens"][0]["code"]), order["id"])
    )

def pending_for_device(conn, mac, keys=()):
    """A paid purchase of THIS device that has not been claimed yet (the browser never came back from the bank, or the person left the page).
    Proof of purchase is the claim key in the buying browser's cookie: the MAC is visible on open Wi-Fi (and
    typed into the portal entry URL it is attacker-chosen) and a phone number is at best a second factor,
    checked again by the caller. Only legacy rows recorded before claim keys existed (claim_key IS NULL,
    none are created any more) may fall back to the phone number."""
    if not mac:
        return None
    since = util.iso(util.now() - timedelta(hours=CLAIM_HOURS))
    keys = [k for k in keys if KEY_RE.fullmatch(k)]
    return conn.execute(
        "SELECT * FROM guest_orders WHERE mac=? AND code_enc IS NOT NULL AND claimed_at IS NULL AND created_at>? "
        "AND (claim_key IN (%s) OR (claim_key IS NULL AND phone IS NOT NULL)) ORDER BY created_at DESC LIMIT 1" % ",".join("?" * len(keys) or "0"),
        (mac, since, *keys)
    ).fetchone()

def row_for_order(conn, order_id):
    """The guest order row of an order, or None."""
    return conn.execute("SELECT * FROM guest_orders WHERE order_id=?", (order_id,)).fetchone()

def claim(conn, cfg, row):
    """Redeem the purchase for the paying device. Returns the voucher account. Same rules as signing in with a paper token; repeating it just signs in again."""
    try:
        code = secrets_store.resolve(cfg.MASTER_KEY, row["code_enc"])
    except secrets_store.SecretError:
        raise GuestError("کد این خرید دیگر در دسترس نیست؛ با صندوق تماس بگیرید.")
    st, acc = accounts.voucher_login(conn, cfg, code)
    if st != "ok":
        if st == "suspended":
            raise GuestError("حساب شما مسدود است.")
        try:
            aid, _ = orders.redeem_token(conn, cfg, code)
        except orders.OrderError as e:
            # Another request may have redeemed this same voucher between voucher_login()
            # and redeem_token(). Resolve the race by logging into the account it just created.
            # The token redemption transaction has completed (or another claimant won).
            # Read the voucher account directly instead of re-entering voucher_login: a
            # second login attempt is not needed and can duplicate login-side effects.
            acc2 = conn.execute(
                "SELECT * FROM accounts WHERE login_code_hash=? AND kind='voucher'",
                (util.token_hash(cfg.SECRET_KEY, code),)
            ).fetchone()
            if acc2 is not None and acc2["status"] == "active":
                acc = acc2
            else:
                raise GuestError(
                    {
                        "busy": "تلاش‌های ناموفق زیاد بوده؛ چند دقیقه بعد دوباره امتحان کنید.",
                        "used": "این خرید قبلاً استفاده شده است.",
                        "expired": "مهلت استفاده پایان یافته است.",
                        "revoked": "این خرید باطل شده است."
                    }.get(str(e), "خرید معتبر نیست.")
                )
        else:
            acc = conn.execute("SELECT * FROM accounts WHERE id=?", (aid,)).fetchone()
    with tx(conn):
        conn.execute(
            "UPDATE guest_orders SET claimed_at=COALESCE(claimed_at,?) WHERE order_id=?",
            (util.iso(), row["order_id"])
        )
        audit.log(conn, "guest.claimed", "order", row["order_id"], {"account_id": acc["id"]})
    return acc

def code_for_account(conn, cfg, account_id):
    """The sign-in code of a guest purchase, for showing to the person who is signed in with it (so they can come back on another device)."""
    r = conn.execute(
        "SELECT g.code_enc FROM guest_orders g JOIN tokens t ON t.order_id=g.order_id WHERE t.account_id=? AND g.code_enc IS NOT NULL ORDER BY g.created_at DESC LIMIT 1",
        (account_id,)
    ).fetchone()
    if not r:
        return None
    try:
        return secrets_store.resolve(cfg.MASTER_KEY, r["code_enc"])
    except secrets_store.SecretError:
        return None

def purge(conn):
    """Erase the stored encrypted token codes of guest orders older than KEEP_DAYS; returns how many."""
    return conn.execute(
        "UPDATE guest_orders SET code_enc=NULL WHERE code_enc IS NOT NULL AND created_at<?",
        (util.iso(util.now() - timedelta(days=KEEP_DAYS)),)
    ).rowcount
