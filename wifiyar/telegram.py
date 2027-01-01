"""Staff Telegram bot: pushes new reservations to the cashier group with ✅/❌ buttons and applies the button presses (long-poll getUpdates;
works behind NAT, no public webhook needed). Messages go through a durable outbox, so a Telegram outage never loses a notification."""
import hashlib
import json, logging, secrets
from datetime import timedelta
import requests
from . import util, audit, rbac, security, secrets_store
from .db import tx

log = logging.getLogger("wifiyar.telegram")

def enabled(cfg):
    """True when outgoing group notifications can be delivered."""
    return bool(getattr(cfg, "TELEGRAM_TOKEN", "") and getattr(cfg, "TELEGRAM_CHAT_IDS", []))

def polling_enabled(cfg):
    """Private staff commands need only a token; a group ID is optional."""
    return bool(getattr(cfg, "TELEGRAM_TOKEN", ""))

class TelegramUnreachable(requests.RequestException):
    """The Telegram (or Bale) server cannot be reached at all (no connection, timeout, 429/5xx). Every other call would fail the same way, so callers stop and pause."""

PAUSE_S = 30            # after a network failure no Telegram call is made for this long
_PAUSE_KEY = "tg_down_until"

def _paused(conn):
    """True while the pause after a network failure is running. A failing Telegram must not hold the single worker loop (router queue, payment checks, expiry)."""
    row = conn.execute("SELECT value FROM kv_state WHERE key=?", (_PAUSE_KEY,)).fetchone()
    try:
        return bool(row and util.parse(row["value"]) > util.now())
    except (ValueError, TypeError):
        return False

def _pause(conn):
    """Pause Telegram delivery for PAUSE_S seconds (stored in kv_state)."""
    conn.execute(
        "INSERT INTO kv_state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (_PAUSE_KEY, util.iso(util.now() + timedelta(seconds=PAUSE_S)))
    )

def _api(cfg, method, **payload):
    """POST one Telegram Bot API method with a 3 s connect timeout (a longer read timeout for long
    polling)."""
    url = f"{cfg.TELEGRAM_API_BASE}/bot{cfg.TELEGRAM_TOKEN}/{method}"
    try:
        # (connect, read): a filtered / blackholed server is given up after 3 s, not after the full read
        # timeout
        r = requests.post(url, json=payload, timeout=(3, 15 if method == "getUpdates" else 10))
        r.raise_for_status()
        j = r.json()
    except (requests.ConnectionError, requests.Timeout) as exc:
        raise TelegramUnreachable(f"Telegram API request failed: {method}") from exc
    except requests.HTTPError as exc:
        code = getattr(exc.response, "status_code", 0) or 0
        err = TelegramUnreachable if (code == 429 or code >= 500) else requests.RequestException
        raise err(f"Telegram API request failed: {method}") from exc
    except (requests.RequestException, ValueError) as exc:
        raise requests.RequestException(f"Telegram API request failed: {method}") from exc
    if not isinstance(j, dict) or not j.get("ok"):
        detail = j.get(
            "description", "invalid Telegram response"
        ) if isinstance(j, dict) else "invalid Telegram response"
        raise requests.RequestException(f"{method}: {detail}")
    return j.get("result")

def enqueue(conn, cfg, text, buttons=None, ref=None):
    """Queue a Telegram message (with optional buttons and a ref) in the notification outbox; None when
    Telegram is off, otherwise the row id."""
    if not enabled(cfg):
        return None
    return conn.execute(
        "INSERT INTO notify_outbox(channel,text,buttons,ref,next_attempt_at,created_at) VALUES('telegram',?,?,?,?,?)",
        (text, json.dumps(buttons) if buttons else None, ref, util.iso(), util.iso())
    ).lastrowid

def deliver_due(conn, cfg, limit=30):
    """Send the queued messages that are due (at most `limit`) unless Telegram is off or paused; returns
    the counts."""
    if not enabled(cfg):
        return {"sent": 0}
    if _paused(conn):
        return {"sent": 0, "paused": True}
    now = util.now()
    sent = retry = 0
    for m in conn.execute(
        "SELECT * FROM notify_outbox WHERE status='pending' AND channel='telegram' AND next_attempt_at<=? ORDER BY id LIMIT ?",
        (util.iso(now), limit)
    ).fetchall():
        kb = {
            "inline_keyboard": [
                [{"text": t, "callback_data": d} for t, d in row] for row in json.loads(m["buttons"])
            ]
        } if m["buttons"] else None
        try:
            for chat in cfg.TELEGRAM_CHAT_IDS:
                _api(cfg, "sendMessage", chat_id=chat, text=m["text"], **({"reply_markup": kb} if kb else {}))
            conn.execute(
                "UPDATE notify_outbox SET status='sent',sent_at=?,attempts=attempts+1 WHERE id=?",
                (util.iso(), m["id"])
            )
            sent += 1
        except (requests.RequestException, ValueError) as e:
            att = m["attempts"] + 1
            dead = att >= 8 or util.parse(m["created_at"]) < now - timedelta(hours=6)
            conn.execute(
                "UPDATE notify_outbox SET status=?,attempts=?,last_error=?,next_attempt_at=? WHERE id=?",
                (
                    "dead" if dead else "pending",
                    att,
                    str(e)[:200],
                    util.iso(now + timedelta(seconds=min(300, 10 * 2 ** att))),
                    m["id"]
                )
            )
            retry += 1
            if isinstance(e, TelegramUnreachable):
                _pause(conn)        # the rest of the queue would fail the same way: stop now, try again after the pause
                break
    return {"sent": sent, "retry": retry}

def _staff_map(cfg):
    """Parse TELEGRAM_STAFF_MAP ('telegram_id:staff_id,...') into a dict; bad items are ignored."""
    out = {}
    for item in str(getattr(cfg, "TELEGRAM_STAFF_MAP", "") or "").split(","):
        if ":" not in item:
            continue
        user_id, staff_id = item.strip().split(":", 1)
        if user_id.strip().isdigit() and staff_id.strip().isdigit():
            out[user_id.strip()] = int(staff_id.strip())
    return out

def _staff_for_update(conn, cfg, update):
    """The active staff member for an update from a private chat of a mapped Telegram id; returns (staff or
    None, telegram id)."""
    msg = update.get("message") or (update.get("callback_query") or {}).get("message") or {}
    user = (update.get("message") or update.get("callback_query") or {}).get("from") or {}
    chat = msg.get("chat") or {}
    uid = str(user.get("id", ""))
    if chat.get("type") != "private" or not uid or uid not in _staff_map(cfg):
        return None, uid
    staff = conn.execute("SELECT * FROM staff WHERE id=? AND active=1", (_staff_map(cfg)[uid],)).fetchone()
    return staff, uid

TELEGRAM_TOTP_SESSION_S = 300


def _requires_telegram_totp(staff, cfg):
    """Require Telegram TOTP for mandatory roles and staff who enabled TOTP."""
    roles = getattr(cfg, "REQUIRE_2FA_ROLES", ())
    if isinstance(roles, str):
        roles = tuple(role.strip() for role in roles.split(",") if role.strip())
    # Web login also challenges staff who enabled TOTP themselves; Telegram must not
    # become a weaker alternative because their role is absent from REQUIRE_2FA_ROLES.
    return bool(staff and (staff["totp_enabled"] or staff["role"] in roles))

def _fingerprint(value):
    """Stable non-secret fingerprint used only to invalidate a short-lived Telegram session."""
    return hashlib.sha256(str(value or "").encode("utf-8")).hexdigest()


def _telegram_session_active(conn, staff, telegram_user_id):
    """Require a fresh, mapping-specific TOTP session bound to the current password and TOTP state."""
    row = conn.execute(
        """SELECT expires_at,totp_last_step,totp_secret_fingerprint,password_fingerprint
           FROM telegram_auth_sessions WHERE staff_id=? AND telegram_user_id=?""",
        (staff["id"], str(telegram_user_id))
    ).fetchone()
    if not row:
        return False
    try:
        if util.parse(row["expires_at"]) <= util.now():
            return False
    except (TypeError, ValueError):
        return False
    return (
        row["totp_last_step"] == staff["totp_last_step"]
        and row["totp_secret_fingerprint"] == _fingerprint(staff["totp_secret"])
        and row["password_fingerprint"] == _fingerprint(staff["password_hash"])
    )


def _staff_gate_reason(conn, cfg, staff, telegram_user_id):
    """Return the outstanding password-change, TOTP-setup, or fresh-TOTP challenge."""
    if not staff:
        return None
    if staff["must_change_password"]:
        return "password_change_required"
    if _requires_telegram_totp(staff, cfg):
        if not staff["totp_enabled"] or not staff["totp_secret"]:
            return "two_factor_setup_required"
        if not _telegram_session_active(conn, staff, telegram_user_id):
            return "totp_verification_required"
    return None


def _complete_telegram_totp(conn, cfg, staff, telegram_user_id, message):
    """Consume one fresh TOTP step and issue a five-minute Telegram authorization session."""
    parts = str(message.get("text", "")).strip().split()
    chat_id = str((message.get("chat") or {}).get("id", ""))
    if (
        len(parts) != 2
        or parts[0].split("@", 1)[0].lower() != "/totp"
        or not (parts[1].isascii() and parts[1].isdigit() and len(parts[1]) == 6)
    ):
        _send_user(cfg, chat_id, "برای تأیید دومرحله‌ای بنویسید: /totp کد_شش_رقمی")
        return False

    throttle_ip = f"telegram:{telegram_user_id}"
    blocked, delay = security.login_throttle(
        conn, cfg, throttle_ip, staff["username"], "staff"
    )
    if blocked:
        _send_user(cfg, chat_id, "به‌دلیل تلاش‌های ناموفق، ورود موقتاً محدود شده است.")
        return False

    current = conn.execute(
        """SELECT username,password_hash,totp_secret,totp_enabled,totp_last_step,
                  active,must_change_password
           FROM staff WHERE id=?""",
        (staff["id"],)
    ).fetchone()
    step = None
    try:
        if (
            current and current["active"] and not current["must_change_password"]
            and current["totp_enabled"] and current["totp_secret"]
        ):
            secret = secrets_store.resolve(cfg.MASTER_KEY, current["totp_secret"])
            step = security.totp_verify(secret, parts[1], current["totp_last_step"])
    except (secrets_store.SecretError, TypeError, ValueError):
        step = None

    if step is None:
        security.login_failed(conn, cfg, throttle_ip, staff["username"], "staff")
        security.login_delay(delay)
        if security.login_audit_allowed(conn, cfg, throttle_ip, "staff"):
            audit.log(
                conn, "telegram.totp_failed", "staff", staff["id"],
                {"telegram_user_id": str(telegram_user_id), "reason": "invalid_or_replayed_code"},
                actor={
                    "actor_type": "staff",
                    "actor_id": str(staff["id"]),
                    "actor_name": staff["username"]
                }
            )
        _send_user(
            cfg, chat_id,
            "کد معتبر نیست یا قبلاً استفاده شده است. کد تازه‌ای از برنامهٔ تأیید هویت بگیرید."
        )
        return False

    now = util.now()
    expiry = util.iso(now + timedelta(seconds=TELEGRAM_TOTP_SESSION_S))
    secret_fingerprint = _fingerprint(current["totp_secret"])
    password_fingerprint = _fingerprint(current["password_hash"])
    with tx(conn):
        updated = conn.execute(
            """UPDATE staff SET totp_last_step=?
               WHERE id=? AND active=1 AND totp_enabled=1
                 AND totp_last_step=? AND totp_secret=? AND password_hash=?""",
            (
                step, staff["id"], current["totp_last_step"],
                current["totp_secret"], current["password_hash"]
            )
        )
        if updated.rowcount != 1:
            step = None
        else:
            conn.execute(
                """INSERT INTO telegram_auth_sessions(
                       staff_id,telegram_user_id,verified_at,expires_at,totp_last_step,
                       totp_secret_fingerprint,password_fingerprint
                   ) VALUES(?,?,?,?,?,?,?)
                   ON CONFLICT(staff_id,telegram_user_id) DO UPDATE SET
                       verified_at=excluded.verified_at,
                       expires_at=excluded.expires_at,
                       totp_last_step=excluded.totp_last_step,
                       totp_secret_fingerprint=excluded.totp_secret_fingerprint,
                       password_fingerprint=excluded.password_fingerprint""",
                (
                    staff["id"], str(telegram_user_id), util.iso(now), expiry,
                    step, secret_fingerprint, password_fingerprint
                )
            )
            audit.log(
                conn, "telegram.totp_verified", "staff", staff["id"],
                {
                    "telegram_user_id": str(telegram_user_id),
                    "session_seconds": TELEGRAM_TOTP_SESSION_S
                },
                actor={
                    "actor_type": "staff",
                    "actor_id": str(staff["id"]),
                    "actor_name": staff["username"]
                }
            )

    if step is None:
        _send_user(cfg, chat_id, "تنظیمات امنیتی هم‌زمان تغییر کرد؛ کد تازه‌ای بگیرید و دوباره تلاش کنید.")
        return False

    # Best-effort removal; the code is never copied into logs, audit details, or the session table.
    try:
        _api(cfg, "deleteMessage", chat_id=chat_id, message_id=message.get("message_id"))
    except requests.RequestException:
        pass
    _send_user(
        cfg, chat_id,
        "تأیید دومرحله‌ای انجام شد؛ دسترسی ربات تا پنج دقیقه فعال است. دستور قبلی را دوباره بفرستید."
    )
    return True



def _send_user(cfg, chat_id, text, keyboard=None):
    """Send a message, optionally with an inline keyboard, to a chat."""
    payload = {"chat_id": chat_id, "text": text}
    if keyboard:
        payload["reply_markup"] = {"inline_keyboard": keyboard}
    _api(cfg, "sendMessage", **payload)

def _money(n):
    """An integer with thousands separators."""
    return f"{int(n or 0):,}"

def _main_keyboard():
    """The manager's main inline keyboard: dashboard, today's sales, online users, reservations, plans,
    health and help."""
    return [
        [
            {"text": "📊 داشبورد", "callback_data": "wy:dashboard"},
            {"text": "💰 فروش امروز", "callback_data": "wy:reports"}
        ],
        [
            {"text": "🌐 کاربران آنلاین", "callback_data": "wy:online"},
            {"text": "📅 رزروها", "callback_data": "wy:reservations"}
        ],
        [
            {"text": "📦 بسته‌ها", "callback_data": "wy:plans"},
            {"text": "🩺 سلامت سیستم", "callback_data": "wy:health"}
        ],
        [{"text": "❔ راهنما", "callback_data": "wy:help"}],
    ]

def _manager_callback(conn, cfg, cq, staff):
    """Handle a manager's button press (callbacks starting with 'wy:') and answer with the matching report;
    False when the callback is not ours."""
    from .services import reports, plans, reservations, orders
    data = str(cq.get("data", ""))
    chat_id = str(((cq.get("message") or {}).get("chat") or {}).get("id", ""))
    role = staff["role"]
    sale_pending = None   # a COMMITTED sale whose confirmation/codes have not been delivered yet
    if not data.startswith("wy:"):
        return False
    try:
        if data == "wy:help":
            _send_user(
                cfg,
                chat_id,
                "دستورها:\n/sell شناسه_بسته شناسه_مشتری [تعداد] — فروش بسته به مشتری با تأیید نهایی\n/token شناسه_بسته [تعداد] — فروش کدهای توکن با تأیید نهایی\n/customer شماره_تلفن_یا_نام — جست‌وجوی مشتری\n\nشناسهٔ بسته را از بخش «بسته‌ها» و شناسهٔ مشتری را از جست‌وجوی مشتری ببینید.",
                _main_keyboard()
            )
        elif data == "wy:dashboard":
            if not rbac.can(role, "dashboard.view"):
                raise PermissionError()
            d = reports.dashboard(conn, cfg, staff["branch_id"])
            t = d["today"]
            _send_user(
                cfg,
                chat_id,
                f"📊 داشبورد وای‌فای‌یار\nفروش خالص امروز: {_money(t['net'])} {cfg.CURRENCY_LABEL}\nتعداد فروش: {t['orders']}\nآنلاین: {d['online_now_customers']} مشتری / {d['online_now_sessions']} نشست\nکل مشتریان: {d['customers']}\nبسته‌های فعال: {d['liability']['active_packs']}",
                _main_keyboard()
            )
        elif data == "wy:reports":
            if not rbac.can(role, "reports.view") and not rbac.can(role, "sales.view"):
                raise PermissionError()
            d = reports.dashboard(conn, cfg, staff["branch_id"])
            t=d["today"]
            _send_user(
                cfg,
                chat_id,
                f"💰 گزارش امروز\nفروش ناخالص: {_money(t['gross'])}\nتخفیف: {_money(t['discounts'])}\nدریافتی: {_money(t['paid'])}\nبازپرداخت: {_money(t['refunds'])}\nخالص: {_money(t['net'])} {cfg.CURRENCY_LABEL}\nتعداد سفارش: {t['orders']}",
                _main_keyboard()
            )
        elif data == "wy:online":
            if not rbac.can(role, "sessions.view"):
                raise PermissionError()
            sql="SELECT s.id,s.started_at,s.mac,s.ip,a.id aid,a.name,a.phone,r.code router FROM sessions s JOIN accounts a ON a.id=s.account_id JOIN routers r ON r.id=s.router_id WHERE s.ended_at IS NULL"
            args=[]
            if staff["branch_id"] is not None:
                sql += " AND r.branch_id=?"
                args.append(staff["branch_id"])
            rows=conn.execute(sql+" ORDER BY s.started_at DESC LIMIT 12",args).fetchall()
            text="🌐 نشست‌های آنلاین\n" + (
                "\n".join(
                    f"#{r['id']} | مشتری #{r['aid']} {r['name'] or r['phone'] or 'بدون نام'} | {r['router']} | {r['ip'] or '-'}" for r in rows
                ) if rows else "در حال حاضر نشست فعالی ثبت نشده است."
            )
            _send_user(cfg, chat_id, text, _main_keyboard())
        elif data == "wy:reservations":
            if not rbac.can(role, "reservations.view"):
                raise PermissionError()
            sql="SELECT r.id,r.starts_at,r.ends_at,r.status,r.people,a.name,a.phone,x.name resource FROM reservations r JOIN accounts a ON a.id=r.account_id JOIN resources x ON x.id=r.resource_id WHERE r.status IN ('pending','confirmed','checked_in')"
            args=[]
            if staff["branch_id"] is not None:
                sql += " AND (a.branch_id IS NULL OR a.branch_id=? )"
                args.append(staff["branch_id"])
            rows=conn.execute(sql+" ORDER BY r.starts_at LIMIT 8",args).fetchall()
            text="📅 رزروهای پیش‌رو\n" + (
                "\n".join(
                    f"#{r['id']} | {r['resource']} | {r['starts_at']} | {r['name'] or r['phone'] or 'مشتری'} | {r['status']}" for r in rows
                ) if rows else "رزروی وجود ندارد."
            )
            kb=[]
            if rbac.can(role, "reservations.manage"):
                for r in rows:
                    if r['status']=='pending':
                        kb.append(
                            [
                                {
                                    "text":f"✅ تأیید رزرو #{r['id']}",
                                    "callback_data":f"wy:res:{r['id']}:confirm"
                                },
                                {"text":f"❌ رد #{r['id']}","callback_data":f"wy:res:{r['id']}:reject"}
                            ]
                        )
            kb.append([{"text":"↩️ منوی اصلی","callback_data":"wy:dashboard"}])
            _send_user(cfg, chat_id, text, kb)
        elif data == "wy:plans":
            if not rbac.can(role, "plans.view"):
                raise PermissionError()
            rows=plans.list_sellable(conn, "cashier", staff["branch_id"])
            text="📦 بسته‌های قابل فروش\n" + (
                "\n".join(
                    f"#{p['id']} — {p['name']} — {_money(p['price'])} {cfg.CURRENCY_LABEL}" for p in rows[:30]
                ) if rows else "بستهٔ قابل فروشی تعریف نشده است."
            )
            _send_user(cfg, chat_id, text, _main_keyboard())
        elif data == "wy:health":
            if not rbac.can(role, "health.view"):
                raise PermissionError()
            rows=conn.execute(
                "SELECT component,status,detail,checked_at FROM health_state ORDER BY component"
            ).fetchall()
            text="🩺 سلامت اجزا\n" + (
                "\n".join(
                    f"{'🟢' if r['status']=='ok' else '🔴' if r['status']=='down' else '🟠'} {r['component']}: {r['status']} — {r['detail'] or ''}" for r in rows
                ) if rows else "هنوز گزارشی از سلامت ثبت نشده است."
            )
            _send_user(cfg, chat_id, text, _main_keyboard())
        elif data.startswith("wy:res:"):
            if not rbac.can(role, "reservations.manage"):
                raise PermissionError()
            _,_,rid,act=data.split(":",3)
            if act not in ("confirm", "reject"):
                raise ValueError("invalid action")
            row, changed=reservations.decide(
                conn,cfg,int(rid),act,staff=staff,via="telegram",actor_name=staff['username']
            )
            _send_user(
                cfg,
                chat_id,
                (
                    "✅ وضعیت رزرو به‌روزرسانی شد." if changed else f"این رزرو قبلاً تعیین‌تکلیف شده: {reservations.LABEL.get(row['status'],row['status'])}"
                ),
                _main_keyboard()
            )
        elif data.startswith("wy:sell:") or data.startswith("wy:token:"):
            if not cfg.TELEGRAM_ALLOW_SALES or not rbac.can(role, "sales.create"):
                raise PermissionError()
            _,kind,pid,aid,qty,nonce=data.split(":",5)
            pid,qty=int(pid),int(qty)
            aid=int(aid) if aid!="0" else None
            if kind not in ("sell", "token") or not 1 <= qty <= 20 or not nonce or len(nonce) > 32:
                raise ValueError("پارامترهای فروش معتبر نیستند.")
            p=conn.execute("SELECT * FROM plans WHERE id=? AND active=1 AND sell_cashier=1",(pid,)).fetchone()
            if not p:
                raise ValueError("بسته پیدا نشد یا برای فروش صندوقی فعال نیست.")
            if kind=="sell":
                account=conn.execute(
                    "SELECT id,branch_id FROM accounts WHERE id=?",(aid,)
                ).fetchone() if aid else None
                if not account:
                    raise ValueError("شناسهٔ مشتری معتبر نیست.")
                if staff["branch_id"] is not None and account["branch_id"] not in (None, staff["branch_id"]):
                    raise ValueError("این مشتری متعلق به شعبهٔ دیگری است.")
            # The sale, token hashes and encrypted raw-code recovery payload must commit
            # together. A crash between two independent commits would lose the only raw codes.
            with tx(conn):
                o, delivered, created=orders.sell_at_cashier(
                    conn,
                    cfg,
                    staff,
                    plan_id=pid,
                    payment_method="cash",
                    kind="token" if kind=="token" else "credit",
                    account_id=aid,
                    quantity=qty,
                    idem_key=f"telegram:{cq['from']['id']}:{nonce}",
                    note="فروش از ربات تلگرام"
                )
                tokens=delivered.get("tokens") or []
                if tokens:
                    _stash_sale_codes(conn, cfg, o["id"], tokens)
            text=f"✅ فروش ثبت شد\nسفارش: #{o['id']}\nبسته: {p['name']}\nمبلغ: {_money(o['amount'])} {cfg.CURRENCY_LABEL}\nتعداد: {qty}"
            sale_pending = o["id"]   # committed sale: a send failure must replay, not consume the update
            if not created:
                # a replayed confirm (crash/retry): the codes are the ones stashed pre-send
                tokens=_stashed_sale_codes(conn, cfg, o["id"]) or []
            if tokens:
                text += "\n\nکدهای توکن (فقط همین‌بار نمایش داده می‌شوند):\n" + "\n".join(
                    f"{t['public_no']}: `{t['code']}`" for t in tokens
                )
            _send_user(cfg, chat_id, text, _main_keyboard())
            sale_pending = None   # Telegram accepted the confirmation; cleanup must not misreport a failed sale
            if tokens:
                try:
                    _drop_sale_codes(conn, o["id"])
                except Exception:
                    # The manager has the codes; leave the encrypted stash for later cleanup/recovery.
                    log.exception("Telegram sale code stash cleanup failed for order %s", o["id"])
        elif data.startswith("wy:cancel:"):
            _send_user(cfg, chat_id, "عملیات لغو شد.", _main_keyboard())
        else:
            return False
    except PermissionError:
        _send_user(cfg, chat_id, "⛔️ نقش کاربری شما اجازهٔ این عملیات را ندارد.", _main_keyboard())
    except Exception as e:
        log.warning("Telegram manager action failed: %s", type(e).__name__)
        if sale_pending is not None:
            # The sale is COMMITTED but its confirmation (and the one-time codes) never reached the
            # manager. Reporting a plain failure here would consume the update (poll saves the offset
            # when this returns True), stranding the stashed codes forever and inviting the manager
            # to start a second, duplicate sale. Re-raise instead: poll keeps the offset and the
            # replayed confirm re-sends the confirmation with the stashed codes.
            raise
        _send_user(cfg, chat_id, "⚠️ عملیات انجام نشد. شناسه‌ها و دسترسی را بررسی کنید.", _main_keyboard())
    return True

def _manager_message(conn, cfg, msg, staff, uid):
    """Handle a manager's slash command; plain text is ignored."""
    from .services import plans
    text=str(msg.get("text", "")).strip()
    chat_id=str((msg.get("chat") or {}).get("id", ""))
    if not text.startswith("/"):
        return
    parts=text.split()
    cmd=parts[0].split("@",1)[0].lower()
    try:
        if cmd in ("/start","/help"):
            _send_user(
                cfg,
                chat_id,
                f"سلام {staff['username']}!\nربات مدیریتی وای‌فای‌یار فعال است. دسترسی‌ها براساس نقش ثبت‌شدهٔ کارمند کنترل می‌شود.\n\nبرای فروش: /sell شناسه_بسته شناسه_مشتری [تعداد]\nبرای فروش توکن: /token شناسه_بسته [تعداد]\nبرای جست‌وجوی مشتری: /customer عبارت\nبرای دیدن شناسهٔ تلگرام خودت: /myid",
                _main_keyboard()
            )
        elif cmd in ("/id", "/myid"):
            _send_user(cfg, chat_id, f"شناسهٔ عددی تلگرام شما: {uid}", _main_keyboard())
        elif cmd=="/customer":
            if not rbac.can(staff['role'],"customers.view"):
                raise PermissionError()
            q=" ".join(parts[1:]).strip()
            if not q:
                _send_user(
                    cfg, chat_id,
                    "مثال: /customer username یا /customer 0912 یا /customer علی",
                    _main_keyboard()
                )
                return
            sql = (
                "SELECT id,name,username,phone,status FROM accounts "
                "WHERE (username LIKE ? OR name LIKE ? OR phone LIKE ?)"
            )
            args=[f"%{q.casefold()}%",f"%{q}%",f"%{q}%"]
            if staff["branch_id"] is not None:
                sql += " AND (branch_id IS NULL OR branch_id=?)"
                args.append(staff["branch_id"])
            rows=conn.execute(sql+" ORDER BY id DESC LIMIT 10",args).fetchall()
            _send_user(
                cfg,
                chat_id,
                "🔎 نتیجهٔ جست‌وجو\n"+(
                    "\n".join(
                        f"#{r['id']} | {r['name'] or 'بدون نام'} | @{r['username'] or '-'} | "
                        f"{r['phone'] or '-'} | {r['status']}" for r in rows
                    ) if rows else "مشتری پیدا نشد."
                ),
                _main_keyboard()
            )
        elif cmd in ("/sell","/token"):
            if not cfg.TELEGRAM_ALLOW_SALES or not rbac.can(staff['role'],"sales.create"):
                raise PermissionError()
            if len(parts)<2 or not parts[1].isdecimal():
                _send_user(
                    cfg,
                    chat_id,
                    "فرمت فروش: /sell شناسه_بسته شناسه_مشتری [تعداد]\nفرمت توکن: /token شناسه_بسته [تعداد]",
                    _main_keyboard()
                )
                return
            kind="token" if cmd=="/token" else "sell"
            pid=int(parts[1])
            aid=0
            qty=1
            if kind=="sell":
                if len(parts)<3 or not parts[2].isdecimal():
                    _send_user(
                        cfg,
                        chat_id,
                        "شناسهٔ مشتری لازم است. ابتدا /customer عبارت را اجرا کنید.",
                        _main_keyboard()
                    )
                    return
                aid=int(parts[2])
                qty=int(parts[3]) if len(parts)>3 and parts[3].isdecimal() else 1
            else:
                qty=int(parts[2]) if len(parts)>2 and parts[2].isdecimal() else 1
            if not 1<=qty<=20:
                _send_user(cfg,chat_id,"تعداد باید بین ۱ تا ۲۰ باشد.",_main_keyboard())
                return
            p=conn.execute("SELECT * FROM plans WHERE id=? AND active=1 AND sell_cashier=1",(pid,)).fetchone()
            if not p:
                _send_user(cfg,chat_id,"بستهٔ فعال و قابل فروش پیدا نشد.",_main_keyboard())
                return
            if kind=="sell":
                account=conn.execute("SELECT id,branch_id FROM accounts WHERE id=?",(aid,)).fetchone()
                if not account:
                    _send_user(cfg,chat_id,"مشتری پیدا نشد.",_main_keyboard())
                    return
                if staff["branch_id"] is not None and account["branch_id"] not in (None, staff["branch_id"]):
                    _send_user(cfg,chat_id,"این مشتری متعلق به شعبهٔ دیگری است.",_main_keyboard())
                    return
            nonce=secrets.token_hex(5)
            kb=[
                [
                    {"text":"✅ تأیید و ثبت فروش نقدی","callback_data":f"wy:{kind}:{pid}:{aid}:{qty}:{nonce}"},
                    {"text":"لغو","callback_data":f"wy:cancel:{nonce}"}
                ]
            ]
            _send_user(
                cfg,
                chat_id,
                f"⚠️ لطفاً فروش را بررسی کنید\nنوع: {'توکن' if kind=='token' else 'اعتبار مشتری'}\nبسته: {p['name']} (#{pid})\nمشتری: #{aid if aid else '—'}\nتعداد: {qty}\nمبلغ کل: {_money(p['price']*qty)} {cfg.CURRENCY_LABEL}\nروش پرداخت: نقدی\n\nبا زدن تأیید، فروش در دفتر حسابداری ثبت می‌شود.",
                kb
            )
        else:
            _send_user(cfg,chat_id,"دستور شناخته نشد. /help",_main_keyboard())
    except PermissionError:
        _send_user(cfg,chat_id,"⛔️ نقش کاربری شما اجازهٔ این عملیات را ندارد.",_main_keyboard())
    except Exception as e:
        log.warning("Telegram manager message failed: %s", type(e).__name__)
        _send_user(cfg,chat_id,"⚠️ درخواست انجام نشد. ورودی و دسترسی را بررسی کنید.",_main_keyboard())

def _group_staff(conn, cfg, cq):
    """Staff behind a button pressed in the notification GROUP: the Telegram user id must be in TELEGRAM_STAFF_MAP to an ACTIVE staff account whose role may
    manage reservations (same RBAC as the private bot). Anyone else who happens to be in the group gets nothing."""
    uid = str((cq.get("from") or {}).get("id", ""))
    sid = _staff_map(cfg).get(uid) if uid else None
    if sid is None:
        return None
    staff = conn.execute("SELECT * FROM staff WHERE id=? AND active=1", (sid,)).fetchone()
    return (
        staff if staff and not _staff_gate_reason(conn, cfg, staff, uid)
        and rbac.can(staff["role"], "reservations.manage") else None
    )

def _tg_save_offset(conn, offset):
    """Persist the poll offset after ONE update, so a crash replays at most the update that was
    being handled (a whole batch replaying could re-run commands and lose one-time sale codes)."""
    with tx(conn):
        conn.execute(
            "INSERT INTO kv_state(key,value) VALUES('tg_offset',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (str(offset),)
        )

def _stash_sale_codes(conn, cfg, order_id, tokens):
    """Keep a sale's one-time token codes (encrypted) BEFORE they are sent, keyed by order.

    The sale commits and the codes exist only in `delivered`; if the process dies between the
    sale and the Telegram send, a replayed confirm would re-run the idempotent sale and get
    back NO codes (the database stores only their hashes) — the codes would be lost forever.
    Stashing them first lets the replay re-send them; the stash is dropped once sent. A stash
    whose send never succeeds simply stays (encrypted, keyed by order) for support to recover,
    instead of the codes vanishing."""
    payload = secrets_store.encrypt(cfg.MASTER_KEY, json.dumps(
        [{"public_no": t["public_no"], "code": t["code"]} for t in tokens], ensure_ascii=False
    ))
    with tx(conn):
        conn.execute(
            "INSERT INTO kv_state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (f"tg_codes:{order_id}", payload)
        )

def _stashed_sale_codes(conn, cfg, order_id):
    """The stashed one-time codes of a sale, or None; the caller drops them after sending."""
    r = conn.execute("SELECT value FROM kv_state WHERE key=?", (f"tg_codes:{order_id}",)).fetchone()
    if not r:
        return None
    try:
        return json.loads(secrets_store.resolve(cfg.MASTER_KEY, r["value"]))
    except (secrets_store.SecretError, ValueError):
        return None

def _drop_sale_codes(conn, order_id):
    """Forget a sale's stashed codes once they have been sent."""
    with tx(conn):
        conn.execute("DELETE FROM kv_state WHERE key=?", (f"tg_codes:{order_id}",))

def poll(conn, cfg):
    """Poll staff commands using the bot token. Group IDs are optional for private management."""
    if not polling_enabled(cfg):
        return 0
    if _paused(conn):
        return 0
    from .services import reservations
    off = conn.execute("SELECT value FROM kv_state WHERE key='tg_offset'").fetchone()
    offset = int(off["value"]) if off else 0
    n = 0
    try:
        updates = _api(
            cfg, "getUpdates", offset=offset, timeout=0, allowed_updates=["callback_query", "message"]
        )
    except requests.RequestException as exc:
        log.warning("Telegram polling failed: %s", exc)
        if isinstance(exc, TelegramUnreachable):
            _pause(conn)
        return 0
    for u in updates:
        offset = max(offset, u["update_id"] + 1)
        cq = u.get("callback_query")
        msg = u.get("message")
        if msg:
            staff, uid = _staff_for_update(conn, cfg, u)
            if staff:
                text = str(msg.get("text", "")).strip()
                command = text.split(None, 1)[0].split("@", 1)[0].lower() if text else ""
                reason = _staff_gate_reason(conn, cfg, staff, uid)
                if reason == "password_change_required":
                    audit.log(
                        conn, "telegram.denied", "staff", staff["id"], {"reason": reason, "via": "private"}
                    )
                    _send_user(
                        cfg, str((msg.get("chat") or {}).get("id", "")),
                        "⛔️ پیش از استفاده از ربات، ورود به پنل وب و تغییر رمز عبور اولیه را کامل کنید."
                    )
                elif reason == "two_factor_setup_required":
                    audit.log(
                        conn, "telegram.denied", "staff", staff["id"], {"reason": reason, "via": "private"}
                    )
                    _send_user(
                        cfg, str((msg.get("chat") or {}).get("id", "")),
                        "⛔️ نقش شما به ورود دومرحله‌ای نیاز دارد. ابتدا در پنل وب تأیید دومرحله‌ای را فعال کنید."
                    )
                elif _requires_telegram_totp(staff, cfg) and command == "/totp":
                    _complete_telegram_totp(conn, cfg, staff, uid, msg)
                elif reason == "totp_verification_required":
                    audit.log(
                        conn, "telegram.denied", "staff", staff["id"], {"reason": reason, "via": "private"}
                    )
                    _send_user(
                        cfg, str((msg.get("chat") or {}).get("id", "")),
                        "برای ادامه، کد تازهٔ برنامهٔ تأیید هویت را با دستور /totp کد_شش_رقمی بفرستید."
                    )
                else:
                    _manager_message(conn, cfg, msg, staff, uid)
            else:
                # Safe onboarding: an unregistered person can see only their own Telegram ID,
                # which the owner needs to allowlist them. No customer/business data is exposed.
                chat = msg.get("chat") or {}
                text = str(msg.get("text", "")).strip().split(" ", 1)[0].split("@", 1)[0].lower()
                sender = msg.get("from") or {}
                if (
                    chat.get("type") == "private"
                    and text in ("/start", "/id", "/myid")
                    and sender.get("id") is not None
                ):
                    try:
                        _send_user(cfg, str(chat.get("id", "")),
                                   f"شناسهٔ عددی تلگرام شما: {sender['id']}\nبرای دسترسی مدیریتی، این شناسه را فقط به مالک وای‌فای‌یار بده تا به یک حساب کارمند فعال متصل کند.")
                    except requests.RequestException:
                        log.warning("Could not send Telegram onboarding message")
            _tg_save_offset(conn, offset)
            continue
        if not cq:
            _tg_save_offset(conn, offset)
            continue
        staff, uid = _staff_for_update(conn, cfg, u)
        reason = _staff_gate_reason(conn, cfg, staff, uid) if staff else None
        if staff and reason:
            audit.log(
                conn, "telegram.denied", "staff", staff["id"], {"reason": reason, "via": "private_callback"}
            )
            prompt = (
                "ابتدا رمز عبور اولیه را در پنل وب تغییر دهید."
                if reason == "password_change_required"
                else (
                    "ابتدا تأیید دومرحله‌ای را در پنل وب فعال کنید."
                    if reason == "two_factor_setup_required"
                    else "در گفت‌وگوی خصوصی ربات دستور /totp کد_شش_رقمی را بفرستید و دوباره دکمه را بزنید."
                )
            )
            try:
                _api(
                    cfg, "answerCallbackQuery", callback_query_id=cq["id"],
                    text="⛔️ " + prompt, show_alert=True
                )
            except requests.RequestException:
                pass
            _tg_save_offset(conn, offset)
            continue
        if staff and _manager_callback(conn, cfg, cq, staff):
            try:
                _api(cfg, "answerCallbackQuery", callback_query_id=cq["id"], text="انجام شد")
            except requests.RequestException:
                pass
            _tg_save_offset(conn, offset)
            continue
        chat = str(((cq.get("message") or {}).get("chat") or {}).get("id", ""))
        who = (cq.get("from") or {}).get("username") or (cq.get("from") or {}).get("first_name") or "تلگرام"
        answer = "نامعتبر"
        if chat in cfg.TELEGRAM_CHAT_IDS and str(cq.get("data", "")).startswith("rv:"):
            # the group only carries the notification; WHO presses must still be a mapped, active staff member
            # with the role
            gstaff = _group_staff(conn, cfg, cq)
            if gstaff is None:
                audit.log(
                    conn,
                    "telegram.denied",
                    "telegram",
                    chat,
                    {
                        "data": str(cq.get("data", ""))[:40],
                        "from": str((cq.get("from") or {}).get("id", "")),
                        "name": who[:40]
                    }
                )
                try:
                    _api(
                        cfg,
                        "answerCallbackQuery",
                        callback_query_id=cq["id"],
                        text="⛔️ شما اجازهٔ این کار را ندارید.",
                        show_alert=True
                    )
                except requests.RequestException:
                    pass
                _tg_save_offset(conn, offset)
                continue
            try:
                _, pid, act = cq["data"].split(":")
                row, changed = reservations.decide(
                    conn,
                    cfg,
                    pid,
                    {"ok": "confirm", "no": "reject"}[act],
                    staff=gstaff,
                    via="telegram",
                    actor_name=gstaff["username"]
                )
                answer = (
                    "✅ انجام شد" if changed else f"قبلاً انجام شده: {reservations.LABEL[row['status']]}"
                )
                n += 1
                if cq.get("message"):
                    _api(
                        cfg,
                        "editMessageReplyMarkup",
                        chat_id=chat,
                        message_id=cq["message"]["message_id"],
                        reply_markup={"inline_keyboard": []}
                    )
            except (reservations.ResError, KeyError, ValueError, requests.RequestException) as e:
                answer = "خطا: " + str(e)[:60]
        else:
            audit.log(conn, "telegram.ignored", "telegram", chat, {"data": str(cq.get("data", ""))[:40]})
        try:
            _api(cfg, "answerCallbackQuery", callback_query_id=cq["id"], text=answer)
        except requests.RequestException:
            pass
        _tg_save_offset(conn, offset)
    return n
