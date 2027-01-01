"""Configuration. Every secret comes from the environment (or a file referenced by it), never from the frontend."""
import base64, hashlib, logging, os, re, secrets, time

# Keys whose values are free-form secrets: a ' #' inside one is part of the secret, never the
# start of a trailing comment, so g() must not strip it. (A Fernet MASTER_KEY with a pasted
# comment now fails the format check at boot instead of being silently mutilated; the example
# env file and the installer both write secret lines without trailing comments. Fixed-format
# identifiers like ZARINPAL_MERCHANT_ID / telegram tokens cannot contain ' #' and keep the
# usual comment stripping, so commented lines keep working for them.)
SECRET_ENV_KEYS = frozenset({"SECRET_KEY", "MASTER_KEY"})

def _b(v, default=False):
    """Read a boolean setting (1, true, yes or on in any case); `default` when it is unset."""
    if v is None:
        return default
    return str(v).strip().lower() in ("1", "true", "yes", "on")

class Config:
    def _dev_secret(self):
        """Development only: ONE key shared by every process (web, worker, CLI). A random key per process made router passwords written by the panel
        undecryptable by the worker and tokens sold by the worker unusable in the panel."""
        if self.DB_PATH == ":memory:":
            return "dev-" + secrets.token_hex(32)
        path = os.path.join(os.path.dirname(os.path.abspath(self.DB_PATH)), ".dev_secret_key")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        for _ in range(50):
            try:
                key = open(path, encoding="utf-8").read().strip()
                # somebody (possibly a moment ago) already made it
                if key:
                    return key
            except OSError:
                pass
            key = "dev-" + secrets.token_hex(32)
            tmp = f"{path}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
            try:
                # private from the first byte
                with os.fdopen(
                    os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8"
                ) as f:
                    f.write(key)
                # atomic and complete: a reader never sees a half-written file
                try:
                    os.link(tmp, path)
                    return key
                # another process won the race: read ITS key on the next turn
                except FileExistsError:
                    pass
                except OSError:                                                  # no hard links here: exclusive create instead
                    try:
                        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                        with os.fdopen(fd, "w", encoding="utf-8") as f:
                            f.write(key)
                        return key
                    except FileExistsError:
                        pass
            finally:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
            time.sleep(0.02)
        raise RuntimeError(f"could not create or read {path}")

    def __init__(self, env=None, **overrides):
        """Read every setting from the environment (or `env`), with keyword overrides for tests."""
        e = dict(os.environ if env is None else env)
        e.update({k.upper(): v for k, v in overrides.items()})
        def g(k, d=None):
            """One setting: the environment value with an inline '# comment' removed, or the default."""
            v = e.get(k, d)
            if isinstance(v, str) and k in e:
                if k in SECRET_ENV_KEYS:
                    return v.strip()          # trim accidental outer whitespace, keep an inner ' #'
                return re.sub(r"\s+#.*$", "", v).strip()          # "8   # comment" -> "8"
            return v
        self.APP_ENV = g("APP_ENV", "development").lower()
        self.PRODUCTION = self.APP_ENV == "production"
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.DB_PATH = g("DB_PATH", os.path.join(root, "data", "wifiyar.db"))
        self.BACKUP_DIR = g("BACKUP_DIR", os.path.join(os.path.dirname(self.DB_PATH), "backups"))
        self.BACKUP_KEEP = int(g("BACKUP_KEEP", 14))
        self.BACKUP_INTERVAL_HOURS = int(g("BACKUP_INTERVAL_HOURS", 24))
        self.BACKUP_RETRY_MINUTES = int(g("BACKUP_RETRY_MINUTES", 30))      # after a FAILED scheduled backup, try again this often (not after a whole interval)
        self.WORKER_LOCK_REQUIRED = _b(g("WORKER_LOCK_REQUIRED"), False)      # 1 = refuse to start when the single-instance lock cannot be taken at all
        # 1 = webhook URLs may point to private / loopback / link-local addresses (an accounting program
        # inside your own network)
        # lifetime of the session that only carries the hotspot context before anybody signs in
        self.PORTAL_ANON_SESSION_HOURS = max(1, min(168, int(g("PORTAL_ANON_SESSION_HOURS", 6))))
        self.WEBHOOK_ALLOW_PRIVATE = _b(g("WEBHOOK_ALLOW_PRIVATE"), False)  # legacy migration flag; never bypasses the allowlist
        self.WEBHOOK_PRIVATE_ALLOWLIST = [
            item.strip().lower() for item in g("WEBHOOK_PRIVATE_ALLOWLIST", "").split(",") if item.strip()
        ]
        self.ROUTER_USER_KEEP_DAYS = int(g("ROUTER_USER_KEEP_DAYS", 14))   # finished hotspot users older than this are removed from the router (0 = never)
        sk = g("SECRET_KEY")
        if not sk:
            if self.PRODUCTION:
                raise RuntimeError("SECRET_KEY must be set in production")
            sk = self._dev_secret()
        if self.PRODUCTION and sk.startswith("dev-"):
            raise RuntimeError("SECRET_KEY cannot use a development key in production")
        if self.PRODUCTION and len(sk) < 32:
            raise RuntimeError("SECRET_KEY must be >= 32 chars")
        self.SECRET_KEY = sk
        mk = g("MASTER_KEY")  # Fernet key used to encrypt router/webhook secrets stored in DB
        if not mk:
            if self.PRODUCTION:
                raise RuntimeError("MASTER_KEY must be set in production")
            mk = base64.urlsafe_b64encode(hashlib.sha256(("mk:" + sk).encode()).digest()).decode()
        mk_text = str(mk).strip()
        try:
            # tolerate a key whose trailing '=' padding was lost in copy/paste (Fernet does)
            raw_key = base64.b64decode(mk_text + "=" * (-len(mk_text) % 4), altchars=b"-_", validate=True)
        except ValueError:
            raw_key = b""
        if len(raw_key) != 32:
            # Fail fast: a malformed key otherwise boots fine and only explodes at the first
            # encrypt/decrypt, turning unrelated pages into 500s (see secrets_store.SecretError).
            raise RuntimeError(
                "MASTER_KEY is not a valid Fernet key (urlsafe base64 of 32 bytes); regenerate it"
            )
        # Store canonical padding as well as validating it: Fernet requires the padded URL-safe form.
        self.MASTER_KEY = base64.urlsafe_b64encode(raw_key).decode("ascii")
        cookie_secure_value = g("COOKIE_SECURE")
        self.COOKIE_SECURE = _b(cookie_secure_value, self.PRODUCTION)
        if self.PRODUCTION and cookie_secure_value is not None and not self.COOKIE_SECURE:
            raise RuntimeError("COOKIE_SECURE cannot be disabled in production")
        self.TRUSTED_PROXY_HOPS = int(g("TRUSTED_PROXY_HOPS", 0))
        self.PUBLIC_BASE_URL = g("PUBLIC_BASE_URL", "http://127.0.0.1:5000").rstrip("/")
        self.TIMEZONE = g("TIMEZONE", "Asia/Tehran")
        self.CURRENCY = g("CURRENCY", "IRT")            # IRT = Toman
        self.CURRENCY_LABEL = g("CURRENCY_LABEL", "تومان")
        self.BRAND = g("BRAND", "کافه پای")
        # payments
        self.PAYMENT_GATEWAY = g("PAYMENT_GATEWAY", "")  # '' = online sales disabled (never fakes a payment)
        self.ZARINPAL_MERCHANT_ID = g("ZARINPAL_MERCHANT_ID", "")
        self.ZARINPAL_API_BASE = g("ZARINPAL_API_BASE", "https://payment.zarinpal.com").rstrip("/")
        self.ZARINPAL_STARTPAY_BASE = g("ZARINPAL_STARTPAY_BASE", self.ZARINPAL_API_BASE).rstrip("/")
        # extra hosts (for ALL routers) the hotspot login form may be posted to; a router's own host and its
        # per-router "login origins" are always allowed. Private IP addresses are NOT trusted just for being
        # private.
        self.HOTSPOT_LOGIN_HOSTS = [
            h.strip().lower() for h in g("HOTSPOT_LOGIN_HOSTS", "").split(",") if h.strip()
        ]
        # ports a login URL without an explicit "host:port" entry may use
        self.HOTSPOT_LOGIN_PORTS = {
            int(x) for x in g("HOTSPOT_LOGIN_PORTS", "80,443,8080,8443").split(",") if x.strip().isdigit()
        }
        self.GATEWAY_TIMEOUT = float(g("GATEWAY_TIMEOUT", 12))
        self.MIN_ONLINE_AMOUNT = int(g("MIN_ONLINE_AMOUNT", 1000))
        self.TOKEN_CODE_LENGTH = max(6, min(16, int(g("TOKEN_CODE_LENGTH", 8))))                # characters of a newly sold token (old 12-character tokens keep working)
        self.TOKEN_CODE_DIGITS_ONLY = g("TOKEN_CODE_DIGITS_ONLY", "0") not in ("0", "false", "no", "")   # 1 = digits only (easier to type, but a much smaller code space)
        self.TOKEN_GLOBAL_FAIL_MAX = int(g("TOKEN_GLOBAL_FAIL_MAX", 60))                        # failed code entries per 10 minutes from ALL clients
        # a device that signed in without credit is connected by itself if credit arrives within this many
        # minutes
        self.WAITING_DEVICE_MIN = int(g("WAITING_DEVICE_MIN", 30))
        self.SESSION_REPLACE_IDLE_MIN = int(g("SESSION_REPLACE_IDLE_MIN", 3))                    # device limit full + same signed-in person on a NEW MAC: free sessions idle this long (0 = off)
        self.TOKEN_GLOBAL_FAIL_ACTION = g("TOKEN_GLOBAL_FAIL_ACTION", "warn").lower()            # warn = only log when TOKEN_GLOBAL_FAIL_MAX is reached; block = also pause code entry
        if self.TOKEN_GLOBAL_FAIL_ACTION not in ("warn", "block"):
            raise RuntimeError("TOKEN_GLOBAL_FAIL_ACTION must be 'warn' or 'block'")
        if self.TOKEN_CODE_DIGITS_ONLY and self.TOKEN_GLOBAL_FAIL_ACTION == "warn":
            logging.getLogger("wifiyar.config").warning(
                "TOKEN_CODE_DIGITS_ONLY is enabled while TOKEN_GLOBAL_FAIL_ACTION=warn; global guessing is alert-only"
            )
        self.SHIFT_REQUIRED = g("SHIFT_REQUIRED", "1") not in ("0", "false", "no", "")   # counter money needs an open cash shift
        self.SHIFT_WARN_HOURS = int(g("SHIFT_WARN_HOURS", 12))                            # an open shift older than this is flagged
        self.SHIFT_DIFF_TOLERANCE = int(g("SHIFT_DIFF_TOLERANCE", 0))                    # |cash difference| above this needs the manager's review
        self.PAYMENT_PENDING_TTL_MIN = int(g("PAYMENT_PENDING_TTL_MIN", 60))
        # sessions / security
        self.STAFF_IDLE_MIN = int(g("STAFF_IDLE_MIN", 30))
        self.STAFF_ABSOLUTE_H = int(g("STAFF_ABSOLUTE_H", 12))
        self.CUSTOMER_SESSION_DAYS = int(g("CUSTOMER_SESSION_DAYS", 7))
        self.STAFF_MIN_PASSWORD = 12
        self.CUSTOMER_MIN_PASSWORD = min(128, max(12, int(g("CUSTOMER_MIN_PASSWORD", 12))))
        self.CUSTOMER_MAX_PASSWORD = 128
        self.LOGIN_RATE = (int(g("LOGIN_RATE_MAX", 10)), 300)    # hard ceiling per (source IP, submitted identifier)
        self.LOGIN_IP_RATE = (int(g("LOGIN_IP_RATE_MAX", 100)), 300)  # delay-only shared-IP budget; never blocks a whole café
        self.LOGIN_UNKNOWN_RATE = self.LOGIN_IP_RATE  # backward-compatible alias; username existence is never consulted
        self.TOKEN_RATE = (int(g("TOKEN_RATE_MAX", 10)), 600)
        self.API_DEFAULT_PER_MIN = 120
        self.REQUIRE_2FA_ROLES = [r.strip() for r in g("REQUIRE_2FA_ROLES", "").split(",") if r.strip()]   # e.g. "owner,manager"
        # Note: there is deliberately no account-wide lockout — pair throttling above
        # (LOGIN_RATE per IP+identifier) is the brute-force defence, so one attacker
        # cannot lock a victim out of their own account.
        # alerts (Telegram-compatible bot API and/or a generic JSON webhook) and off-site backups
        self.ALERT_TELEGRAM_TOKEN = g("ALERT_TELEGRAM_TOKEN", "")
        self.ALERT_TELEGRAM_CHAT_ID = g("ALERT_TELEGRAM_CHAT_ID", "")
        self.ALERT_TELEGRAM_API_BASE = g("ALERT_TELEGRAM_API_BASE", "https://api.telegram.org").rstrip("/")
        # Bot used for staff notifications (new reservations with confirm/reject buttons) - defaults to the
        # alert bot so one bot is enough
        self.TELEGRAM_TOKEN = g("TELEGRAM_TOKEN", self.ALERT_TELEGRAM_TOKEN)
        self.TELEGRAM_API_BASE = g("TELEGRAM_API_BASE", self.ALERT_TELEGRAM_API_BASE).rstrip("/")
        self.TELEGRAM_CHAT_IDS = [
            c.strip() for c in g("TELEGRAM_CHAT_IDS", self.ALERT_TELEGRAM_CHAT_ID).split(",") if c.strip()
        ]
        # ...and the other way round: health alerts (router down, payments stuck, backup problems) fall back
        # to the staff bot and its first chat,
        # so setting only TELEGRAM_TOKEN / TELEGRAM_CHAT_IDS is enough to be warned.
        if not self.ALERT_TELEGRAM_TOKEN and self.TELEGRAM_TOKEN:
            self.ALERT_TELEGRAM_TOKEN = self.TELEGRAM_TOKEN
            self.ALERT_TELEGRAM_API_BASE = self.TELEGRAM_API_BASE
        if not self.ALERT_TELEGRAM_CHAT_ID and self.TELEGRAM_CHAT_IDS:
            self.ALERT_TELEGRAM_CHAT_ID = self.TELEGRAM_CHAT_IDS[0]
        # Telegram numeric user ID -> existing staff database ID, e.g. 123456789:1,987654321:2
        # Origins of the public website (e.g. https://cafepi.example) allowed to call /api/v1/public/* from a
        # browser. Empty = same-origin only.
        self.SITE_ORIGINS = [o.strip().rstrip("/") for o in g("SITE_ORIGINS", "").split(",") if o.strip()]
        self.TELEGRAM_STAFF_MAP = g("TELEGRAM_STAFF_MAP", "")
        # Selling (/sell, /token) from Telegram puts token codes into chat history, so it is OFF unless the
        # owner enables it on purpose.
        self.TELEGRAM_ALLOW_SALES = _b(g("TELEGRAM_ALLOW_SALES"), False)
        self.ALERT_WEBHOOK_URL = g("ALERT_WEBHOOK_URL", "")
        self.ALERT_DELAY_S = int(g("ALERT_DELAY_S", 45))
        # e.g. "rclone copy {file} remote:wifiyar"
        self.BACKUP_COPY_DIR = g("BACKUP_COPY_DIR", "")
        self.BACKUP_COPY_CMD = g("BACKUP_COPY_CMD", "")
        # worker
        self.POLL_INTERVAL = int(g("POLL_INTERVAL", 15))
        self.INTERNET_PROBES = [
            p for p in g("INTERNET_PROBES", "1.1.1.1:443,8.8.8.8:53").split(",") if p.strip()
        ]
        self.ROUTER_TIMEOUT = float(g("ROUTER_TIMEOUT", 6))
        self.WARN_SECONDS = int(g("WARN_SECONDS", 300))
        self.WARN_BYTES = int(g("WARN_BYTES", 50 * 1024 * 1024))
        self.STALE_UNUSED_USER_DAYS = int(g("STALE_UNUSED_USER_DAYS", 30))
