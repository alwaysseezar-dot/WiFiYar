"""Staff and customer account management + authentication primitives (lockout, timing-safe checks)."""
from datetime import timedelta
import re, sqlite3, unicodedata
from .. import util, security, audit, rbac
from ..db import tx

class AccountError(ValueError):
    pass


def normalize_customer_username(value):
    """Canonical ASCII/Latin customer username; legacy Unicode usernames remain login-compatible."""
    if not isinstance(value, str) or not value.isascii():
        raise AccountError("نام کاربری فقط باید با حروف انگلیسی و اعداد لاتین نوشته شود.")
    username = value.strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{1,30}[a-z0-9]", username) or not any(
        ch.isalpha() for ch in username
    ):
        raise AccountError("نام کاربری باید ۳ تا ۳۲ نویسهٔ انگلیسی، عدد، نقطه، خط تیره یا زیرخط باشد.")
    return username


def customer_password_problem(password, cfg):
    """Validate a new customer password while preserving existing password hashes for login."""
    if not isinstance(password, str) or any(ord(ch) < 32 or ord(ch) > 126 for ch in password):
        return "رمز عبور جدید فقط می‌تواند شامل حروف انگلیسی، اعداد و نمادهای معمول صفحه‌کلید باشد."
    return security.password_problem(
        password, cfg.CUSTOMER_MIN_PASSWORD, getattr(cfg, "CUSTOMER_MAX_PASSWORD", 128)
    )


def find_by_phone(conn, phone, *, registered_only=False, username_null_only=False):
    """Resolve phone formats canonically; refuse ambiguity across all eligible customer accounts."""
    canonical = util.norm_phone(phone)
    if not util.valid_phone(canonical):
        return None
    sql = (
        "SELECT * FROM accounts WHERE phone IS NOT NULL AND phone<>'' "
        "AND wifiyar_norm_phone(phone)=?"
    )
    params = [canonical]
    if registered_only:
        sql += " AND kind='registered'"
    matches = conn.execute(sql + " LIMIT 2", params).fetchall()
    if len(matches) > 1:
        raise AccountError(
            "این شماره در حساب‌های قدیمی تکراری است؛ برای جلوگیری از ورود اشتباه با پشتیبانی تماس بگیرید."
        )
    if not matches:
        return None
    if username_null_only and matches[0]["username"] is not None:
        return None
    return matches[0]


def audit_customer_credentials(conn):
    """Return a privacy-safe count-only audit before tightening customer credential/phone rules."""
    rows = conn.execute(
        "SELECT id,username,phone FROM accounts WHERE kind='registered'"
    ).fetchall()
    non_ascii_usernames = sum(
        1 for row in rows if row["username"] and not row["username"].isascii()
    )
    invalid_phones = sum(
        1 for row in rows if row["phone"] and not util.valid_phone(util.norm_phone(row["phone"]))
    )
    by_phone = {}
    for row in rows:
        phone = util.norm_phone(row["phone"] or "")
        if util.valid_phone(phone):
            by_phone.setdefault(phone, []).append(row["id"])
    duplicate_groups = [ids for ids in by_phone.values() if len(ids) > 1]
    return {
        "registered_accounts": len(rows),
        "legacy_non_ascii_usernames": non_ascii_usernames,
        "non_iranian_or_invalid_phone_records": invalid_phones,
        "canonical_phone_collision_groups": len(duplicate_groups),
        "accounts_in_canonical_phone_collisions": sum(len(ids) for ids in duplicate_groups)
    }


# ---------- staff ----------

# ---------- staff ----------
def create_staff(conn, cfg, username, name, role, password, branch_id=None, must_change=True):
    """Create a staff account after validating the role, the username and the password policy."""
    if role not in rbac.ROLES:
        raise AccountError("invalid role")
    if not isinstance(username, str) or not isinstance(name, str):
        raise AccountError("username and name must be text")
    username = username.strip().lower()
    if not username or len(username) > 40 or not __import__("re").fullmatch(r"[a-z0-9_.\-]+", username):
        raise AccountError("invalid username")
    p = security.password_problem(password, cfg.STAFF_MIN_PASSWORD)
    if p:
        raise AccountError(p)
    try:
        cur = conn.execute("INSERT INTO staff(username,name,role,password_hash,must_change_password,branch_id,created_at) VALUES(?,?,?,?,?,?,?)",
                           (username, name.strip()[:100], role, security.hash_password(password),
                            1 if must_change else 0, branch_id, util.iso()))
    except Exception as e:
        if "UNIQUE" in str(e):
            raise AccountError("username already exists")
        raise
    return cur.lastrowid

def _check_credentials(conn, cfg, table, row, password):
    """Check a password. Hard lockouts are intentionally not account-wide; request-level IP/identifier
    throttling is applied by the web boundary so one attacker cannot lock the account for every network.
    Returns 'ok' | 'bad' | 'inactive'.
    """
    if row is None:
        security.dummy_verify(password)
        return "bad"
    ok, rehash = security.verify_password(password, row["password_hash"] or "x$y")
    if not ok:
        conn.execute(
            f"UPDATE {table} SET failed_attempts=MIN(failed_attempts+1,1000) WHERE id=?",
            (row["id"],)
        )
        return "bad"
    if rehash:
        conn.execute(
            f"UPDATE {table} SET password_hash=? WHERE id=?", (security.hash_password(password), row["id"])
        )
    conn.execute(
        f"UPDATE {table} SET failed_attempts=0,last_login_at=? WHERE id=?",
        (util.iso(), row["id"])
    )
    return "ok"

def _claim_totp_step(conn, staff_id, step):
    """Advance the accepted TOTP step atomically; False when a concurrent sign-in already used it."""
    return conn.execute(
        "UPDATE staff SET totp_last_step=? WHERE id=? AND (totp_last_step IS NULL OR totp_last_step<?)",
        (step, staff_id, step),
    ).rowcount == 1

def staff_login(conn, cfg, username, password, totp=None):
    """Check a staff login (password, plus the TOTP code when two-step sign-in is on); returns (result,
    row)."""
    row = conn.execute("SELECT * FROM staff WHERE username=?", (username.strip().lower(),)).fetchone()
    r = _check_credentials(conn, cfg, "staff", row, password)
    if r == "ok" and not row["active"]:
        return "inactive", None
    if r == "ok" and row["totp_enabled"]:
        from .. import secrets_store
        if not row["totp_secret"]:
            audit.log(conn, "staff.totp_secret_unavailable", "staff", row["id"], {})
            return "bad", None
        try:
            secret = secrets_store.resolve(cfg.MASTER_KEY, row["totp_secret"])
        except secrets_store.SecretError:
            # A broken MASTER_KEY/env must fail closed and cleanly, never as a 500.
            audit.log(conn, "staff.totp_secret_unavailable", "staff", row["id"], {})
            return "bad", None
        step = security.totp_verify(secret, totp, row["totp_last_step"])
        # A failed TOTP is a failed authentication attempt, but never reinstates an account-wide lockout.
        if step is None:
            conn.execute(
                "UPDATE staff SET failed_attempts=MIN(failed_attempts+1,1000) WHERE id=?",
                (row["id"],)
            )
            return "bad", None
        if not _claim_totp_step(conn, row["id"], step):
            return "bad", None
    return r, row if r == "ok" else None

def totp_begin(conn, cfg, staff_id):
    """Generate a pending TOTP secret and store it encrypted; refuses when two-step sign-in is already on."""
    from .. import secrets_store
    row = conn.execute("SELECT * FROM staff WHERE id=?", (staff_id,)).fetchone()
    if row["totp_enabled"]:
        raise AccountError("ورود دو مرحله‌ای از قبل فعال است.")
    secret = security.totp_new_secret()
    conn.execute(
        "UPDATE staff SET totp_secret=? WHERE id=?", (secrets_store.encrypt(cfg.MASTER_KEY, secret), staff_id)
    )
    return secret

def totp_pending_secret(conn, cfg, staff_id):
    """The pending (not yet confirmed) TOTP secret, decrypted, or None."""
    from .. import secrets_store
    row = conn.execute("SELECT totp_secret,totp_enabled FROM staff WHERE id=?", (staff_id,)).fetchone()
    if not row["totp_secret"] or row["totp_enabled"]:
        return None
    try:
        return secrets_store.resolve(cfg.MASTER_KEY, row["totp_secret"])
    except secrets_store.SecretError:
        audit.log(conn, "staff.totp_secret_unavailable", "staff", staff_id, {})
        return None

def totp_enable(conn, cfg, staff_id, code):
    """Confirm the first code and switch two-step sign-in on (audited)."""
    secret = totp_pending_secret(conn, cfg, staff_id)
    step = security.totp_verify(secret, code, 0) if secret else None
    if step is None:
        raise AccountError("کد وارد‌شده درست نیست. ساعت گوشی باید درست باشد.")
    with tx(conn):
        conn.execute("UPDATE staff SET totp_enabled=1,totp_last_step=? WHERE id=?", (step, staff_id))
        audit.log(conn, "staff.2fa_enabled", "staff", staff_id)

def totp_disable(conn, cfg, staff_id, password, code):
    """Switch two-step sign-in off; needs both the password and a valid code."""
    from .. import secrets_store
    row = conn.execute("SELECT * FROM staff WHERE id=?", (staff_id,)).fetchone()
    if not security.verify_password(password, row["password_hash"])[0]:
        raise AccountError("رمز یا کد نادرست است.")
    if not row["totp_secret"]:
        audit.log(conn, "staff.totp_secret_unavailable", "staff", staff_id, {})
        raise AccountError("رمز یا کد نادرست است.")
    try:
        secret = secrets_store.resolve(cfg.MASTER_KEY, row["totp_secret"])
    except secrets_store.SecretError:
        audit.log(conn, "staff.totp_secret_unavailable", "staff", staff_id, {})
        raise AccountError("رمز یا کد نادرست است.")
    step = security.totp_verify(secret, code, row["totp_last_step"])
    if step is None:
        raise AccountError("رمز یا کد نادرست است.")
    with tx(conn):
        # claim inside the same transaction: a failed disable must not consume the step
        if not _claim_totp_step(conn, staff_id, step):
            raise AccountError("رمز یا کد نادرست است.")
        # Retain the consumed step even after disabling TOTP; otherwise a concurrent
        # disable request could claim the same code again after the counter is reset to zero.
        conn.execute(
            "UPDATE staff SET totp_enabled=0,totp_secret=NULL,totp_last_step=? WHERE id=?", (step, staff_id)
        )
        audit.log(conn, "staff.2fa_disabled", "staff", staff_id)

def totp_admin_reset(conn, staff_id):
    """Owner recovers a colleague who lost the phone."""
    with tx(conn):
        conn.execute(
            "UPDATE staff SET totp_enabled=0,totp_secret=NULL,totp_last_step=0 WHERE id=?", (staff_id,)
        )
        security.revoke_subject_sessions(conn, "staff", staff_id)
        audit.log(conn, "staff.2fa_reset", "staff", staff_id)

def change_staff_password(conn, cfg, staff_id, old, new):
    """Change a staff member's own password after checking the old one and the policy; the new one must
    differ."""
    row = conn.execute("SELECT * FROM staff WHERE id=?", (staff_id,)).fetchone()
    if not security.verify_password(old, row["password_hash"])[0]:
        raise AccountError("رمز فعلی نادرست است.")
    p = security.password_problem(new, cfg.STAFF_MIN_PASSWORD)
    if p:
        raise AccountError(p)
    if old == new:
        raise AccountError("رمز جدید باید با رمز فعلی متفاوت باشد.")
    hashed = security.hash_password(new)
    with tx(conn):
        conn.execute(
            "UPDATE staff SET password_hash=?,must_change_password=0 WHERE id=?",
            (hashed, staff_id)
        )
        security.revoke_subject_sessions(conn, "staff", staff_id)   # sign out everywhere
        audit.log(conn, "staff.password_changed", "staff", staff_id)

def set_staff_active(conn, staff_id, active, branch_id=None):
    """Activate or deactivate staff; a scoped caller may change only staff in their own branch."""
    with tx(conn):
        row = conn.execute("SELECT branch_id FROM staff WHERE id=?", (staff_id,)).fetchone()
        if not row:
            raise AccountError("staff not found")
        if branch_id is not None and row["branch_id"] != branch_id:
            raise AccountError("staff not found")
        conn.execute("UPDATE staff SET active=? WHERE id=?", (1 if active else 0, staff_id))
        if not active:
            security.revoke_subject_sessions(conn, "staff", staff_id)
        audit.log(conn, "staff.activated" if active else "staff.deactivated", "staff", staff_id)

def reset_staff_password(conn, cfg, staff_id, new_password):
    """Admin reset: set a new password, force a change at the next login and revoke sessions."""
    p = security.password_problem(new_password, cfg.STAFF_MIN_PASSWORD)
    if p:
        raise AccountError(p)
    hashed = security.hash_password(new_password)
    with tx(conn):
        conn.execute(
            "UPDATE staff SET password_hash=?,must_change_password=1,failed_attempts=0 WHERE id=?",
            (hashed, staff_id)
        )
        security.revoke_subject_sessions(conn, "staff", staff_id)
        audit.log(conn, "staff.password_reset", "staff", staff_id)

# ---------- customers ----------
def register_customer(conn, cfg, name, phone, password, branch_id=None, username=None):
    """Create a registered customer using an atomic canonical-phone duplicate check.

    username=None is retained for trusted internal/legacy account creation; public self-registration
    routes require an explicitly chosen username.
    """
    name = (name or "").strip()
    if not name or len(name) > 100:
        raise AccountError("نام معتبر نیست.")
    if phone is not None and not isinstance(phone, str):
        raise AccountError("شماره تلفن معتبر نیست.")
    raw_phone = (phone or "").strip()
    phone = util.norm_phone(raw_phone) if raw_phone else None
    if phone and not util.valid_phone(phone):
        raise AccountError("شماره تلفن معتبر نیست.")
    username = normalize_customer_username(username) if username not in (None, "") else None
    password_error = customer_password_problem(password, cfg)
    if password_error:
        raise AccountError(password_error)
    # Avoid a costly scrypt for obvious duplicates, but repeat every check under the
    # writer transaction below so concurrent registrations remain race-safe.
    duplicate_message = "این شماره تلفن یا نام کاربری قبلاً ثبت شده است."
    if phone and find_by_phone(conn, phone):
        raise AccountError(duplicate_message)
    if username and conn.execute(
        "SELECT 1 FROM accounts WHERE username=? COLLATE NOCASE", (username,)
    ).fetchone():
        raise AccountError(duplicate_message)
    # Hash BEFORE BEGIN IMMEDIATE: scrypt takes ~0.1-0.3 s and holding the write lock
    # that long serializes every registration behind a single request.
    hashed = security.hash_password(password)
    try:
        with tx(conn):
            # Repeat both duplicate checks under BEGIN IMMEDIATE to close races.
            if username and conn.execute(
                "SELECT 1 FROM accounts WHERE username=? COLLATE NOCASE", (username,)
            ).fetchone():
                raise AccountError(duplicate_message)
            if phone and find_by_phone(conn, phone):
                raise AccountError(duplicate_message)
            cur = conn.execute(
                "INSERT INTO accounts(kind,username,phone,name,password_hash,branch_id,created_at) "
                "VALUES('registered',?,?,?,?,?,?)",
                (username, phone, name, hashed, branch_id, util.iso())
            )
        return cur.lastrowid
    except sqlite3.IntegrityError:
        if username and conn.execute(
            "SELECT 1 FROM accounts WHERE username=? COLLATE NOCASE", (username,)
        ).fetchone():
            raise AccountError("این شماره تلفن یا نام کاربری قبلاً ثبت شده است.")
        if phone and find_by_phone(conn, phone):
            raise AccountError("این شماره تلفن یا نام کاربری قبلاً ثبت شده است.")
        raise          # neither duplicate explains it: surface the real integrity error loudly


def create_walkin(conn, name, phone, branch_id=None):
    """Create or find a cashier customer under the same atomic Iranian-phone policy."""
    phone = util.norm_phone(phone)
    if not util.valid_phone(phone):
        raise AccountError("شماره تلفن معتبر نیست.")
    with tx(conn):
        existing = find_by_phone(conn, phone)
        if existing:
            return existing["id"], False
        cur = conn.execute(
            "INSERT INTO accounts(kind,phone,name,branch_id,created_at) VALUES('registered',?,?,?,?)",
            (phone, (name or phone)[:100], branch_id, util.iso())
        )
        return cur.lastrowid, True


def customer_login(conn, cfg, identifier, password):
    """Authenticate by username; phone remains a temporary alias only for accounts not yet migrated."""
    value = str(identifier or "").strip()
    username = unicodedata.normalize("NFKC", value).casefold()
    row = conn.execute(
        "SELECT * FROM accounts WHERE username=? COLLATE NOCASE AND kind='registered'", (username,)
    ).fetchone() if username else None
    if row is None:
        # Legacy accounts keep phone + password login until the customer chooses a username.
        phone = util.norm_phone(value)
        if util.valid_phone(phone):
            try:
                row = find_by_phone(conn, phone, registered_only=True, username_null_only=True)
            except AccountError:
                return "bad", None
    if row is not None and not row["password_hash"]:
        security.dummy_verify(password)
        return "bad", None
    r = _check_credentials(conn, cfg, "accounts", row, password)
    if r == "ok" and row["status"] != "active":
        return "suspended", None
    return r, row if r == "ok" else None


def set_customer_username(conn, account_id, value, password):
    """Set or change a username after re-checking the customer's current password."""
    row = conn.execute(
        "SELECT kind,username,password_hash FROM accounts WHERE id=?", (account_id,)
    ).fetchone()
    if (
        row is None or row["kind"] != "registered" or not row["password_hash"]
        or not security.verify_password(password, row["password_hash"])[0]
    ):
        raise AccountError("رمز عبور فعلی نادرست است.")
    username = normalize_customer_username(value)
    try:
        with tx(conn):
            conflict = conn.execute(
                "SELECT 1 FROM accounts WHERE username=? COLLATE NOCASE AND id<>?",
                (username, account_id)
            ).fetchone()
            if conflict:
                raise AccountError("این نام کاربری قبلاً انتخاب شده است.")
            conn.execute("UPDATE accounts SET username=? WHERE id=?", (username, account_id))
            audit.log(
                conn, "customer.username_changed" if row["username"] else "customer.username_set",
                "account", account_id, {"username": username}
            )
    except sqlite3.IntegrityError:
        raise AccountError("این نام کاربری قبلاً انتخاب شده است.")
    return username

def voucher_login(conn, cfg, code):
    """Log in with a voucher code (matched by its keyed hash); returns (result, row)."""
    row = conn.execute(
        "SELECT * FROM accounts WHERE login_code_hash=? AND kind='voucher'",
        (util.token_hash(cfg.SECRET_KEY, code),)
    ).fetchone()
    if not row:
        return "bad", None
    if row["status"] != "active":
        return "suspended", None
    # Keep voucher authentication read-only. Updating last_login_at here can hold a
    # SQLite write lock while another concurrent claimant is authenticating the same code.
    return "ok", row

def set_customer_status(conn, account_id, status, branch_id=None):
    """Suspend or reactivate a customer; a scoped caller may change only a branch-owned account."""
    if status not in ("active", "suspended"):
        raise AccountError("invalid status")
    from . import credits
    with tx(conn):
        cur = conn.execute(
            "SELECT status,branch_id FROM accounts WHERE id=?", (account_id,)
        ).fetchone()
        if cur is None or (branch_id is not None and cur["branch_id"] != branch_id):
            raise AccountError("customer not found")
        if cur["status"] != status:
            # validity + continuous time stop counting
            if status == "suspended":
                credits.suspend_clock(conn, account_id)
            # ... and resume with deadlines shifted
            else:
                credits.resume_clock(conn, account_id)
        conn.execute("UPDATE accounts SET status=? WHERE id=?", (status, account_id))
        if status == "suspended":
            security.revoke_customer_sessions(conn, account_id)
        audit.log(conn, f"customer.{status}", "account", account_id)

def reset_customer_password(conn, cfg, account_id, new_password, branch_id=None):
    """Staff-assisted recovery; a scoped caller may reset only a customer in their branch."""
    row = conn.execute(
        "SELECT kind,branch_id FROM accounts WHERE id=?", (account_id,)
    ).fetchone()
    if (
        not row or row["kind"] != "registered"
        or (branch_id is not None and row["branch_id"] != branch_id)
    ):
        raise AccountError("این حساب رمز عبور ندارد.")
    p = customer_password_problem(new_password, cfg)
    if p:
        raise AccountError(p)
    hashed = security.hash_password(new_password)
    with tx(conn):
        conn.execute(
            "UPDATE accounts SET password_hash=?,failed_attempts=0,pw_reset_pending=1 WHERE id=?",
            (hashed, account_id)
        )
        security.revoke_customer_sessions(conn, account_id)
        audit.log(conn, "customer.password_reset", "account", account_id)


def change_customer_password(conn, cfg, account_id, old, new, keep_session_token=None):
    """Change a registered customer's own password after checking the old one and the policy. Every other device
    is signed out; the session in `keep_session_token` (the one making the change) stays."""
    row = conn.execute("SELECT * FROM accounts WHERE id=?", (account_id,)).fetchone()
    if (
        row["kind"] != "registered"
        or not row["password_hash"]
        or not security.verify_password(old, row["password_hash"])[0]
    ):
        raise AccountError("رمز فعلی نادرست است.")
    p = customer_password_problem(new, cfg)
    if p:
        raise AccountError(p)
    hashed = security.hash_password(new)
    with tx(conn):
        conn.execute(
            "UPDATE accounts SET password_hash=?,pw_reset_pending=0 WHERE id=?",
            (hashed, account_id)
        )
        # A password change signs out every OTHER browser/API session; the one making the change stays.
        security.revoke_customer_sessions(conn, account_id, keep_token=keep_session_token)
        audit.log(conn, "customer.password_changed", "account", account_id)


def adjust_credit(conn, account_id, snap, note, staff_id=None, branch_id=None):
    """Manual goodwill/correction grant, owned by the operator's branch when one is assigned."""
    from . import credits
    with tx(conn):
        account = conn.execute(
            "SELECT branch_id FROM accounts WHERE id=?", (account_id,)
        ).fetchone()
        if (
            account is None
            or (branch_id is not None and account["branch_id"] not in (None, branch_id))
        ):
            raise AccountError("customer not found")
        gid = credits.create_grant(
            conn, account_id, snap, source="adjustment", price_paid=0, note=note, branch_id=branch_id
        )
        audit.log(
            conn,
            "credit.adjusted",
            "account",
            account_id,
            {"grant_id": gid, "note": note, "plan": snap["name"]}
        )
    return gid

def upsert_external(conn, cfg, name, phone, password=None, source="site", branch_id=None, ext_ref=None):
    """Create or find an external customer with an atomic canonical-phone duplicate check."""
    from . import events
    phone = util.norm_phone(phone)
    if not util.valid_phone(phone):
        raise AccountError("شماره تلفن معتبر نیست.")
    password_hash = None
    if password:
        password_error = customer_password_problem(password, cfg)
        if password_error:
            raise AccountError(password_error)
        password_hash = security.hash_password(password)
    try:
        with tx(conn):
            existing = find_by_phone(conn, phone)
            if existing:
                return existing["id"], False
            cur = conn.execute(
                "INSERT INTO accounts(kind,phone,name,password_hash,branch_id,source,ext_ref,created_at) "
                "VALUES('registered',?,?,?,?,?,?,?)",
                (phone, (name or phone).strip()[:100], password_hash, branch_id, source, ext_ref, util.iso())
            )
            audit.log(conn, "customer.created", "account", cur.lastrowid, {"source": source})
            events.emit(
                conn,
                "customer.created",
                {"account_id": cur.lastrowid, "phone": phone, "name": name, "source": source}
            )
        return cur.lastrowid, True
    except sqlite3.IntegrityError:
        existing = find_by_phone(conn, phone)
        if existing:
            return existing["id"], False
        raise
