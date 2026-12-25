"""Staff and customer account management + authentication primitives (lockout, timing-safe checks)."""
from datetime import timedelta
import sqlite3
from .. import util, security, audit, rbac
from ..db import tx

class AccountError(ValueError):
    pass

# ---------- staff ----------
def create_staff(conn, cfg, username, name, role, password, branch_id=None, must_change=True):
    """Create a staff account after validating the role, the username and the password policy."""
    if role not in rbac.ROLES:
        raise AccountError("invalid role")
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

def _locked(row):
    """True while the row's lockout (locked_until) is still in the future."""
    return bool(row["locked_until"] and util.parse(row["locked_until"]) > util.now())

def _check_credentials(conn, cfg, table, row, password):
    """-> 'ok' | 'bad' | 'locked' | 'inactive'. Applies lockout counters."""
    if row is None:
        security.dummy_verify(password)
        return "bad"
    if _locked(row):
        return "locked"
    ok, rehash = security.verify_password(password, row["password_hash"] or "x$y")
    if not ok:
        n = row["failed_attempts"] + 1
        lock = util.iso(
            util.now() + timedelta(minutes=cfg.LOCKOUT_MINUTES)
        ) if n >= cfg.LOCKOUT_AFTER else None
        conn.execute(
            f"UPDATE {table} SET failed_attempts=?,locked_until=? WHERE id=?",
            (0 if lock else n, lock, row["id"])
        )
        if lock:
            audit.log(conn, f"{table}.locked", table, row["id"], {"minutes": cfg.LOCKOUT_MINUTES})
        return "bad"
    if rehash:
        conn.execute(
            f"UPDATE {table} SET password_hash=? WHERE id=?", (security.hash_password(password), row["id"])
        )
    conn.execute(
        f"UPDATE {table} SET failed_attempts=0,locked_until=NULL,last_login_at=? WHERE id=?",
        (util.iso(), row["id"])
    )
    return "ok"

def staff_login(conn, cfg, username, password, totp=None):
    """Check a staff login (password, plus the TOTP code when two-step sign-in is on); returns (result,
    row)."""
    row = conn.execute("SELECT * FROM staff WHERE username=?", (username.strip().lower(),)).fetchone()
    r = _check_credentials(conn, cfg, "staff", row, password)
    if r == "ok" and not row["active"]:
        return "inactive", None
    if (
        r == "ok"
        and cfg.REQUIRE_TOTP_ENROLLED_LOGIN
        and row["role"] in cfg.REQUIRE_2FA_ROLES
        and not row["totp_enabled"]
    ):
        # Do not grant a staff session that could be used to enrol an attacker-controlled TOTP secret.
        return "totp_not_enrolled", None
    if r == "ok" and row["totp_enabled"]:
        from .. import secrets_store
        step = security.totp_verify(
            secrets_store.resolve(cfg.MASTER_KEY, row["totp_secret"]), totp, row["totp_last_step"]
        )
        # wrong/missing code counts like a wrong password (lockout applies) and is indistinguishable to the
        # caller
        if step is None:
            n = row["failed_attempts"] + 1
            lock = util.iso(
                util.now() + timedelta(minutes=cfg.LOCKOUT_MINUTES)
            ) if n >= cfg.LOCKOUT_AFTER else None
            conn.execute(
                "UPDATE staff SET failed_attempts=?,locked_until=? WHERE id=?",
                (0 if lock else n, lock, row["id"])
            )
            return "bad", None
        conn.execute("UPDATE staff SET totp_last_step=? WHERE id=?", (step, row["id"]))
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
    return secrets_store.resolve(
        cfg.MASTER_KEY, row["totp_secret"]
    ) if row["totp_secret"] and not row["totp_enabled"] else None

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
    if cfg.REQUIRE_TOTP_ENROLLED_LOGIN and row["role"] in cfg.REQUIRE_2FA_ROLES:
        raise AccountError("در حالت دسترسی عمومی، غیرفعال‌کردن ورود دومرحله‌ای مجاز نیست.")
    if (
        not security.verify_password(password, row["password_hash"])[0]
        or security.totp_verify(
            secrets_store.resolve(cfg.MASTER_KEY, row["totp_secret"]), code, row["totp_last_step"]
        ) is None
    ):
        raise AccountError("رمز یا کد نادرست است.")
    with tx(conn):
        conn.execute(
            "UPDATE staff SET totp_enabled=0,totp_secret=NULL,totp_last_step=0 WHERE id=?", (staff_id,)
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
    with tx(conn):
        conn.execute(
            "UPDATE staff SET password_hash=?,must_change_password=0 WHERE id=?",
            (security.hash_password(new), staff_id)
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
    """Admin reset: set a new password, force a change at the next login, clear the lockout and revoke
    sessions."""
    p = security.password_problem(new_password, cfg.STAFF_MIN_PASSWORD)
    if p:
        raise AccountError(p)
    with tx(conn):
        conn.execute(
            "UPDATE staff SET password_hash=?,must_change_password=1,failed_attempts=0,locked_until=NULL WHERE id=?",
            (security.hash_password(new_password), staff_id)
        )
        security.revoke_subject_sessions(conn, "staff", staff_id)
        audit.log(conn, "staff.password_reset", "staff", staff_id)

# ---------- customers ----------
def register_customer(conn, cfg, name, phone, password, branch_id=None):
    """Create a registered customer from name, phone and password after validating each."""
    phone = util.norm_phone(phone)
    name = (name or "").strip()
    if not name or len(name) > 100:
        raise AccountError("نام معتبر نیست.")
    if not util.valid_phone(phone):
        raise AccountError("شماره تلفن معتبر نیست.")
    p = security.password_problem(password, cfg.CUSTOMER_MIN_PASSWORD)
    if p:
        raise AccountError(p)
    try:
        cur = conn.execute("INSERT INTO accounts(kind,phone,name,password_hash,branch_id,created_at) VALUES('registered',?,?,?,?,?)",
                           (phone, name, security.hash_password(password), branch_id, util.iso()))
    except Exception as e:
        if "UNIQUE" in str(e):
            raise AccountError("این شماره قبلاً ثبت شده است.")
        raise
    return cur.lastrowid

def create_walkin(conn, name, phone, branch_id=None):
    """Cashier-created customer without a password (customer can set one later via 'forgot password' at the cashier)."""
    phone = util.norm_phone(phone)
    if not util.valid_phone(phone):
        raise AccountError("شماره تلفن معتبر نیست.")
    ex = conn.execute("SELECT id FROM accounts WHERE phone=?", (phone,)).fetchone()
    if ex:
        return ex["id"], False
    cur = conn.execute(
        "INSERT INTO accounts(kind,phone,name,branch_id,created_at) VALUES('registered',?,?,?,?)",
        ((phone), (name or phone)[:100], branch_id, util.iso())
    )
    return cur.lastrowid, True

def customer_login(conn, cfg, phone, password):
    """Check a customer's phone and password; returns (result, row), the row only when the result is 'ok'."""
    row = conn.execute(
        "SELECT * FROM accounts WHERE phone=? AND kind='registered'", (util.norm_phone(phone),)
    ).fetchone()
    if row is not None and not row["password_hash"]:
        security.dummy_verify(password)
        return "bad", None
    r = _check_credentials(conn, cfg, "accounts", row, password)
    if r == "ok" and row["status"] != "active":
        return "suspended", None
    return r, row if r == "ok" else None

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
    p = security.password_problem(new_password, cfg.CUSTOMER_MIN_PASSWORD)
    if p:
        raise AccountError(p)
    with tx(conn):
        conn.execute(
            "UPDATE accounts SET password_hash=?,failed_attempts=0,locked_until=NULL,pw_reset_pending=1 WHERE id=?",
            (security.hash_password(new_password), account_id)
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
    p = security.password_problem(new, cfg.CUSTOMER_MIN_PASSWORD)
    if p:
        raise AccountError(p)
    with tx(conn):
        conn.execute(
            "UPDATE accounts SET password_hash=?,pw_reset_pending=0 WHERE id=?",
            (security.hash_password(new), account_id)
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
    """Create (or find by phone) a customer on behalf of the website / mobile app / another system. One person = one account everywhere.
    An existing account is returned untouched (its password is never overwritten by an external system). Returns (id, created)."""
    from . import events
    phone = util.norm_phone(phone)
    if not util.valid_phone(phone):
        raise AccountError("شماره تلفن معتبر نیست.")
    ex = conn.execute("SELECT id FROM accounts WHERE phone=?", (phone,)).fetchone()
    if ex:
        return ex["id"], False
    ph = None
    if password:
        p = security.password_problem(password, cfg.CUSTOMER_MIN_PASSWORD)
        if p:
            raise AccountError(p)
        ph = security.hash_password(password)
    try:
        with tx(conn):
            cur = conn.execute(
                "INSERT INTO accounts(kind,phone,name,password_hash,branch_id,source,ext_ref,created_at) VALUES('registered',?,?,?,?,?,?,?)",
                (phone, (name or phone).strip()[:100], ph, branch_id, source, ext_ref, util.iso())
            )
            audit.log(conn, "customer.created", "account", cur.lastrowid, {"source": source})
            events.emit(
                conn,
                "customer.created",
                {"account_id": cur.lastrowid, "phone": phone, "name": name, "source": source}
            )
        return cur.lastrowid, True
    except sqlite3.IntegrityError:
        # A concurrent request may have inserted the same normalized phone after our first SELECT.
        # Resolve the unique-key race as an ordinary "existing account" result.
        existing = conn.execute("SELECT id FROM accounts WHERE phone=?", (phone,)).fetchone()
        if existing:
            return existing["id"], False
        raise
