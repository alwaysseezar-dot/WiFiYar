"""Seated customers. The cashier writes the start time when someone sits down and closes it when they leave; the price is computed automatically from the space's own hourly
rate (per person for the middle seats, per table / per room otherwise, with the same peak-hour rules as reservations) and then paid at the counter or put on the customer's tab.
Sitting down does NOT include internet: that is sold separately (token, online purchase, account)."""
import json, math
from datetime import datetime, timedelta, timezone
from .. import util, audit, settings
from ..db import tx
from . import ledger, events, reservations, tab as tab_svc, accounts, shifts

class SeatError(ValueError):
    pass
PAY_METHODS = {"cash": "نقد", "pos": "کارتخوان", "transfer": "کارت‌به‌کارت", "tab": "ثبت روی حساب مشتری"}
COUNTER_METHODS = ("cash", "pos", "transfer")

def local_hm(cfg, iso):
    """ISO UTC time as local HH:MM."""
    return util.parse(iso).astimezone(util.cafe_timezone(cfg)).strftime("%H:%M")

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

def parse_hm(cfg, hm, now):
    """'HH:MM' on the café's clock; Persian and Arabic digits and the usual separators are fine (the form itself shows ۱۴:۳۰). It means the MOST RECENT such time that is not in the
    future: at 01:00 the text 23:40 is yesterday evening, so a session can run past midnight. The callers still refuse anything older than 12 hours. Returns UTC."""
    txt = str(hm or "").translate(_DIGITS).strip()
    for sep in ("：", "٫", ".", "،"):
        txt = txt.replace(sep, ":")
    try:
        h, m = txt.split(":")
        h, m = int(h), int(m)
        assert 0 <= h < 24 and 0 <= m < 60
    except Exception:
        raise SeatError("ساعت را به شکل ۱۴:۳۰ وارد کنید.")
    local = now.astimezone(util.cafe_timezone(cfg)).replace(hour=h, minute=m, second=0, microsecond=0)
    if local.astimezone(timezone.utc) > now:
        local -= timedelta(days=1)
    return local.astimezone(timezone.utc)

def billable_minutes(pol, elapsed):
    """The café's rule. Leaving inside the free minutes costs nothing. Every COMPLETE hour is charged at the hourly rate; the crumb after the last complete hour follows the rule:
    up to the grace it costs nothing (2h10 = 2h), up to the limit it costs one step (2h30 = 2h15), beyond that exactly the minutes spent (3h45 = 3h45), never rounded up.
    At least the minimum (one hour) is always charged."""
    if elapsed <= pol["seat_free_minutes"]:
        return 0
    hours, crumb = divmod(elapsed, 60)
    if crumb <= pol["seat_grace_minutes"]:
        billed = hours * 60
    elif crumb <= pol["seat_step_limit_minutes"]:
        billed = hours * 60 + pol["seat_round_minutes"]
    else:
        billed = elapsed
    return max(billed, pol["seat_min_minutes"])

def _price(conn, cfg, r, start, minutes, people):
    """The exact price of `minutes` from `start`: every minute at the hourly rate that applies at that time of day (peak rules); per-person places multiply by the head count. The minutes are
    summed as hourly rates and divided once at the end, so there is no floating drift. Returns (amount, segments) - consecutive minutes at the same rate are one segment."""
    from . import pricing
    # The website's public s7 tariff is the single source of truth for a whole-table
    # cashier walk-in. mid-table remains the occupancy resource, not a second tariff.
    price_resource = r
    if r["code"] == "mid-table":
        canonical = conn.execute(
            "SELECT * FROM resources WHERE code='s7' AND active=1"
        ).fetchone()
        if canonical is not None:
            price_resource = canonical
    rules = pricing.load(conn, price_resource["id"])
    tz = util.cafe_timezone(cfg)
    acc = 0
    segs = []
    for t in range(minutes):
        local = (start + timedelta(minutes=t)).astimezone(tz)
        rate, rule = pricing.rate_at(rules, price_resource["price_per_hour"], local)
        name = rule["name"] if rule is not None else None
        # Every minute adds its hourly rate and the sum is divided by 60 once at the end: dividing each minute
        # would round 60 times and drift by a few tomans.
        acc += rate
        if segs and segs[-1]["rate"] == rate and segs[-1]["rule"] == name:
            segs[-1]["minutes"] += 1
        else:
            segs.append({"time": local.strftime("%H:%M"), "rate": rate, "rule": name, "minutes": 1})
    total = acc / 60 * (people if r["per_person"] and not r["whole_only"] else 1)
    return math.ceil(round(total, 6)), segs

def bill(conn, cfg, s, end_utc):
    """(amount, billed_minutes, breakdown) for a session that ran from s.started_at to end_utc (see billable_minutes for the rule). The total rounds up to the cash step
    (seat_round_amount; 1 = exact)."""
    pol = settings.get_all(conn)
    start = util.parse(s["started_at"])
    elapsed = max(0, math.ceil((end_utc - start).total_seconds() / 60))
    minutes = billable_minutes(pol, elapsed)
    if not minutes:
        return 0, 0, []
    r = conn.execute("SELECT * FROM resources WHERE id=?", (s["resource_id"],)).fetchone()
    amount, breakdown = _price(conn, cfg, r, start, minutes, s["people"])
    # The cash step rounds the TOTAL up (never each peak/off-peak segment), so the customer is rounded once.
    cash = pol["seat_round_amount"]
    amount = math.ceil(amount / cash) * cash if cash > 1 else amount
    return amount, minutes, breakdown

def estimate(conn, cfg, s, now=None):
    """Price and minutes so far of a session, billed at `now`."""
    amount, minutes, _ = bill(conn, cfg, s, now or util.now())
    return amount, minutes

def _clean(v, n):
    """Squash whitespace and cut to `n` characters."""
    return " ".join(str(v or "").split())[:n]


def _check_branch(conn, session, staff):
    """A branch-scoped staff member may act only on a session and account owned by that branch."""
    branch_id = staff["branch_id"] if staff else None
    if branch_id is None:
        return
    account = (
        conn.execute("SELECT branch_id FROM accounts WHERE id=?", (session["account_id"],)).fetchone()
        if session["account_id"] else None
    )
    if session["branch_id"] != branch_id or (
        account and account["branch_id"] not in (None, branch_id)
    ):
        raise SeatError("نشست پیدا نشد.")


MIDDLE = ("s7", "mid-seat", "mid-table")


def _claim_chairs(conn, chairs, minutes):
    """Refuse chairs that someone is sitting on or has booked. Call inside the write transaction,
    so that two cash desks cannot both get the same chair."""
    wanted = set(chairs)
    if not wanted or not wanted <= set(range(1, 14)):
        raise SeatError("شمارهٔ صندلی باید از ۱ تا ۱۳ باشد.")
    # a person who is physically there holds the chair, whatever `seat_block_minutes` says
    for s in conn.execute(
        "SELECT s.chairs FROM seat_sessions s JOIN resources x ON x.id=s.resource_id "
        "WHERE s.status='active' AND x.code IN ('s7','mid-seat','mid-table')"
    ).fetchall():
        if wanted & reservations._walkin_chairs(s["chairs"]):
            raise SeatError("صندلی انتخاب‌شده اشغال است.")
    table = conn.execute("SELECT * FROM resources WHERE code='s7'").fetchone()
    now = util.now()
    if table and not reservations._seat_selection_free(
            conn, table, now, now + timedelta(minutes=minutes), sorted(wanted)):
        raise SeatError("صندلی انتخاب‌شده در این مدت رزرو دارد.")


def warnings(conn, cfg, r, people, now):
    """Reasons to hesitate before seating this table now: it is full, or a reservation starts within the next half hour."""
    msgs = []
    cap = r["capacity"]
    need = cap if r["whole_only"] else people
    busy = conn.execute(
        "SELECT COALESCE(SUM(people),0) p, COUNT(*) n FROM seat_sessions WHERE resource_id=? AND status='active'",
        (r["id"],)
    ).fetchone()
    used = (cap if busy["n"] else 0) if r["whole_only"] else busy["p"]
    if used + need > cap:
        msgs.append(
            f"«{r['name']}» الان پر است ({'در حال استفاده' if r['whole_only'] else f'{used} از {cap} صندلی'})."
        )
    rows = reservations._concurrent(conn, r["id"], now, now + timedelta(minutes=30), seats=False)
    soon = [s for s, e, p in rows if s > now]
    here = reservations._used_at(rows, now) if rows else 0
    if here and used + here + need > cap:
        msgs.append(f"«{r['name']}» الان رزرو دارد.")
    elif soon and used + need + max(p for s, e, p in rows) > cap:
        msgs.append(f"«{r['name']}» از ساعت {local_hm(cfg, util.iso(min(soon)))} رزرو دارد.")
    if r["code"] in ("mid-seat", "mid-table"):      # online chair bookings live on s7, not on these
        booked = conn.execute(
            '''SELECT b.starts_at,s.seat_no FROM reservations b JOIN resources x ON x.id=b.resource_id
               LEFT JOIN reservation_seats s ON s.reservation_id=b.id
               WHERE x.code='s7' AND b.status IN ('pending','confirmed','checked_in')
                 AND b.starts_at<? AND b.ends_at>? ORDER BY b.starts_at,s.seat_no''',
            (util.iso(now + timedelta(minutes=60)), util.iso(now))
        ).fetchall()
        if booked:
            chairs = "، ".join(str(x["seat_no"]) for x in booked if x["seat_no"] is not None) or "همه"
            msgs.append(f"میز وسط رزرو آنلاین دارد؛ صندلی‌ها: {chairs} "
                        f"(از ساعت {local_hm(cfg, booked[0]['starts_at'])}).")
    return msgs

def start(
    conn, cfg, *, resource_id, people, name, phone, note, staff, started_hm=None, idem_key=None, force=False,
    chairs=None, minutes=60
):
    """Register someone sitting down: checks the space, capacity and time (at most 12 hours back), warns
    about conflicts unless `force`, and is safe against double taps through `idem_key`; returns
    (session, created)."""
    r = conn.execute("SELECT * FROM resources WHERE id=? AND active=1", (resource_id,)).fetchone()
    if not r or (
        staff["branch_id"] is not None
        and r["branch_id"] not in (None, staff["branch_id"])
    ):
        raise SeatError("جای نشستن پیدا نشد.")
    try:
        people = int(people or 1)
    except (TypeError, ValueError):
        raise SeatError("تعداد نفرات نامعتبر است.")
    if people < 1 or people > r["capacity"]:
        raise SeatError(f"ظرفیت «{r['name']}» {r['capacity']} نفر است.")
    now = util.now()
    started = parse_hm(cfg, started_hm, now) if (started_hm or "").strip() else now
    if started < now - timedelta(hours=12):
        raise SeatError("این ساعت یا هنوز نرسیده یا بیش از ۱۲ ساعت پیش است.")
    phone = util.norm_phone(phone or "") or None
    if phone and not util.valid_phone(phone):
        raise SeatError("شمارهٔ موبایل درست نیست.")
    idem_key = (idem_key or "")[:64] or None
    with tx(conn):                                                            # one write transaction: the check and the row cannot be separated by another cash desk
        try:
            acc = accounts.find_by_phone(conn, phone) if phone else None
        except accounts.AccountError as e:
            raise SeatError(str(e)) from e
        if (
            acc and r["branch_id"] is not None and acc["branch_id"] is not None
            and acc["branch_id"] != r["branch_id"]
        ):
            raise SeatError("مشتری و فضای نشستن متعلق به شعبه‌های متفاوت هستند.")
        if (
            acc and staff["branch_id"] is not None
            and acc["branch_id"] not in (None, staff["branch_id"])
        ):
            raise SeatError("این مشتری متعلق به شعبهٔ دیگری است.")
        effective_branch = (
            r["branch_id"] if r["branch_id"] is not None
            else acc["branch_id"] if acc else staff["branch_id"]
        )
        if idem_key:
            ex = conn.execute("SELECT * FROM seat_sessions WHERE idem_key=?", (idem_key,)).fetchone()
            # double tap: the same session
            if ex:
                _check_branch(conn, ex, staff)        # a key from another branch reveals nothing
                return ex, False                      # and a replay changes nothing
        if r["code"] == "mid-seat":
            # The online single-chair policy does not disable cashier walk-ins.
            # Staff must still name each physical chair to preserve table occupancy.
            try:
                raw_chairs = [int(value) for value in (chairs or ())]
            except (TypeError, ValueError):
                raise SeatError("شمارهٔ صندلی نامعتبر است.")
            chairs = sorted(set(raw_chairs))
            if not chairs or len(chairs) != len(raw_chairs) or len(chairs) != people:
                raise SeatError("برای هر نفر دقیقاً یک صندلی مشخص از میز وسط انتخاب کنید.")
        elif r["code"] == "mid-table":
            chairs = list(range(1, 14))
        else:
            chairs = []
        if chairs:
            _claim_chairs(conn, chairs, minutes)
            force = True                              # the exact chairs were just checked
        # Physical capacity is a hard invariant, not a warning. The force flag may waive a
        # future-booking warning, but it must never put a second group into an occupied room
        # or allocate more people than a shared space can hold.
        busy = conn.execute(
            "SELECT COALESCE(SUM(people),0) p, COUNT(*) n FROM seat_sessions "
            "WHERE resource_id=? AND status='active'",
            (r["id"],)
        ).fetchone()
        if r["whole_only"] and busy["n"]:
            raise SeatError(f"«{r['name']}» اشغال است؛ پس از ثبت خروج می‌توانید گروه بعدی را ثبت کنید.")
        if not r["whole_only"] and busy["p"] + people > r["capacity"]:
            raise SeatError(
                f"ظرفیت «{r['name']}» پر است؛ {busy['p']} از {r['capacity']} نفر در حال استفاده هستند."
            )
        w = warnings(conn, cfg, r, people, now)
        if w and not force:
            raise SeatError(
                " ".join(w)
                + " اگر این فقط هشدار رزرو آینده است و ظرفیت فیزیکی آزاد است، گزینهٔ "
                + "«با وجود هشدار رزرو آینده ثبت کن» را بزنید."
            )
        cur = conn.execute("INSERT INTO seat_sessions(public_id,resource_id,people,name,phone,account_id,note,status,started_at,started_by,branch_id,idem_key,created_at,chairs) VALUES(?,?,?,?,?,?,?,'active',?,?,?,?,?,?)",
                           (util.public_id("seat_"), r["id"], people, _clean(name, 40), phone,
                            acc["id"] if acc else None, _clean(note, 120), util.iso(started), staff["id"],
                            effective_branch, idem_key, util.iso(),
                            ",".join(map(str, chairs)) or None))
        audit.log(
            conn,
            "seat.started",
            "seat_session",
            cur.lastrowid,
            {
                "resource": r["name"],
                "people": people,
                "started_at": util.iso(started),
                "backdated": started < now - timedelta(seconds=60),
                "forced": bool(w)
            }
        )
    return conn.execute("SELECT * FROM seat_sessions WHERE id=?", (cur.lastrowid,)).fetchone(), True

def stop(conn, cfg, sid, staff, ended_hm=None):
    """Close the session and price it. A forgotten close can be fixed by writing the real leaving time (never in the future, never before the start)."""
    now = util.now()
    with tx(conn):
        s = conn.execute("SELECT * FROM seat_sessions WHERE id=?", (sid,)).fetchone()
        if not s:
            raise SeatError("نشست پیدا نشد.")
        _check_branch(conn, s, staff)
        # already closed by a colleague / double tap
        if s["status"] != "active":
            return s, False
        end = parse_hm(cfg, ended_hm, now) if (ended_hm or "").strip() else now
        if end < util.parse(s["started_at"]):
            raise SeatError("ساعت خروج نمی‌تواند قبل از ساعت شروع باشد.")
        amount, minutes, breakdown = bill(conn, cfg, s, end)
        conn.execute("UPDATE seat_sessions SET status=?,ended_at=?,billed_minutes=?,amount=?,breakdown=?,ended_by=?,paid_at=?,closed_at=? WHERE id=?",
                     ("paid" if amount == 0 else "ended", util.iso(end), minutes, amount,
                      json.dumps(breakdown, ensure_ascii=False), staff["id"],
                      util.iso() if amount == 0 else None, util.iso(), sid))
        audit.log(
            conn,
            "seat.stopped",
            "seat_session",
            sid,
            {
                "minutes": minutes,
                "amount": amount,
                "ended_at": util.iso(end),
                "backdated": end < now - timedelta(seconds=60)
            }
        )
        events.emit(conn, "seat.stopped", {"public_id": s["public_id"], "amount": amount, "minutes": minutes})
    return conn.execute("SELECT * FROM seat_sessions WHERE id=?", (sid,)).fetchone(), True

def pay(conn, cfg, sid, staff, method, phone=None):
    """Take the money (cash / card reader / transfer) or put it on the customer's tab. Counter money belongs to the cash shift of the person who took it."""
    if method not in PAY_METHODS:
        raise SeatError("روش پرداخت نامعتبر است.")
    with tx(conn):
        s = conn.execute("SELECT * FROM seat_sessions WHERE id=?", (sid,)).fetchone()
        if not s:
            raise SeatError("نشست پیدا نشد.")
        _check_branch(conn, s, staff)
        # replay: never charge twice
        if s["status"] not in ("ended", "paid"):
            raise SeatError("اول باید خروج مشتری را ثبت کنید.")
        from . import food
        owed = food.open_orders(conn, sid)
        try:
            food.settle_open(conn, cfg, sid, method, staff)
        except food.FoodError as e:
            raise SeatError(str(e))
        if s["status"] == "paid":
            return s, bool(owed)
        shifts.require_open(conn, cfg, staff, method, SeatError)               # (after the replay check: a paid session never needs a shift again)
        if method == "tab":
            acc_id = s["account_id"]
            ph = util.norm_phone(phone or "") or s["phone"]
            if not acc_id:
                if not ph:
                    raise SeatError("برای ثبت روی حساب، شمارهٔ موبایل مشتری لازم است.")
                try:
                    acc_id, _ = accounts.upsert_external(
                        conn, cfg, s["name"] or "مشتری", ph, source="seat", branch_id=s["branch_id"]
                    )
                except accounts.AccountError as e:
                    raise SeatError(str(e))
                conn.execute("UPDATE seat_sessions SET phone=?,account_id=? WHERE id=?", (ph, acc_id, sid))
            res = conn.execute(
                "SELECT name FROM resources WHERE id=?", (s["resource_id"],)
            ).fetchone()["name"]
            try:
                ch, _ = tab_svc.create_charge(
                    conn,
                    cfg,
                    account_id=acc_id,
                    amount=s["amount"],
                    description=f"نشستن در {res} ({s['billed_minutes']} دقیقه)",
                    kind="reservation",
                    staff=staff,
                    ref=("seat_session", sid)
                )
            except tab_svc.TabError as e:
                raise SeatError(str(e))
            conn.execute(
                "UPDATE seat_sessions SET status='paid',paid_with='tab',paid_at=?,charge_id=?,sold_by=? WHERE id=?",
                (util.iso(), ch["id"], staff["id"], sid)
            )
        else:
            conn.execute(
                "UPDATE seat_sessions SET status='paid',paid_with=?,paid_at=?,sold_by=? WHERE id=?",
                (method, util.iso(), staff["id"], sid)
            )
            ledger.post_seat_sale(
                conn, conn.execute("SELECT * FROM seat_sessions WHERE id=?", (sid,)).fetchone(), method
            )
        audit.log(conn, "seat.paid", "seat_session", sid, {"method": method, "amount": s["amount"]})
    return conn.execute("SELECT * FROM seat_sessions WHERE id=?", (sid,)).fetchone(), True

def cancel(conn, sid, staff, reason, override=False):
    """A session started by mistake. Only before any money was taken. A cashier may cancel a session that is still inside the free minutes (a mis-tap); once the clock has been
    priced or has run longer, only a manager may (otherwise cash could be taken off the books and the session simply cancelled)."""
    reason = _clean(reason, 120)
    if not reason:
        raise SeatError("علت لغو را بنویسید.")
    with tx(conn):
        from . import food
        if food.open_orders(conn, sid):
            raise SeatError("اول سفارش باز این نشست را لغو کنید.")
        s = conn.execute("SELECT * FROM seat_sessions WHERE id=?", (sid,)).fetchone()
        if not s or s["status"] not in ("active", "ended"):
            raise SeatError("فقط نشست‌های هنوز پرداخت‌نشده قابل لغو هستند.")
        _check_branch(conn, s, staff)
        free = settings.get(conn, "seat_free_minutes")
        elapsed = (util.now() - util.parse(s["started_at"])).total_seconds() / 60
        if not override and (s["status"] != "active" or elapsed > free):
            raise SeatError(
                "این نشست را فقط مدیر می‌تواند لغو کند (بعد از دقایق رایگان یا بعد از محاسبهٔ هزینه)."
            )
        conn.execute("UPDATE seat_sessions SET status='cancelled',cancel_reason=? WHERE id=?", (reason, sid))
        audit.log(
            conn, "seat.cancelled", "seat_session", sid, {"reason": reason, "status_before": s["status"]}
        )

FIX_MINUTES = 10          # the person who pressed "leave" may fix a slip in these first minutes; later only a manager

def _may_fix(s, override):
    """True when a session may still be corrected: with override, or within FIX_MINUTES after it closed."""
    if override:
        return True
    return bool(s["closed_at"]) and (
        util.now() - util.parse(s["closed_at"])
    ).total_seconds() <= FIX_MINUTES * 60

def reprice(conn, cfg, sid, staff, ended_hm, reason, override=False):
    """The leaving time was wrong: write the right one and the price is computed again. Only while nothing is paid. The first minutes after pressing "leave" it is the cashier's
    correction; later only a manager's. Always with a reason; the old and the new amount are in the audit log."""
    reason = _clean(reason, 120)
    if not reason:
        raise SeatError("علت اصلاح را بنویسید.")
    if not (ended_hm or "").strip():
        raise SeatError("ساعت خروج درست را بنویسید.")
    now = util.now()
    with tx(conn):
        s = conn.execute("SELECT * FROM seat_sessions WHERE id=?", (sid,)).fetchone()
        if not s or s["status"] != "ended":
            raise SeatError("فقط نشستی که خروجش ثبت شده و هنوز پرداخت نشده قابل اصلاح است.")
        _check_branch(conn, s, staff)
        if not _may_fix(s, override):
            raise SeatError("اصلاح ساعت خروج بعد از چند دقیقه فقط با مدیر است.")
        end = parse_hm(cfg, ended_hm, now)
        if end < util.parse(s["started_at"]):
            raise SeatError("ساعت خروج نمی‌تواند قبل از ساعت شروع باشد.")
        amount, minutes, breakdown = bill(conn, cfg, s, end)
        conn.execute("UPDATE seat_sessions SET status=?,ended_at=?,billed_minutes=?,amount=?,breakdown=?,paid_at=? WHERE id=?",
                     ("paid" if amount == 0 else "ended", util.iso(end), minutes, amount,
                      json.dumps(breakdown, ensure_ascii=False), util.iso() if amount == 0 else None, sid))
        audit.log(
            conn,
            "seat.repriced",
            "seat_session",
            sid,
            {
                "reason": reason,
                "old_ended_at": s["ended_at"],
                "old_amount": s["amount"],
                "new_ended_at": util.iso(end),
                "new_amount": amount,
                "by": staff["username"]
            }
        )
    return conn.execute("SELECT * FROM seat_sessions WHERE id=?", (sid,)).fetchone()

def reopen(conn, sid, staff, reason, override=False):
    """"Leave" was pressed by mistake (the customer is still here): the clock runs again from the original start. Same time rule as reprice."""
    reason = _clean(reason, 120)
    if not reason:
        raise SeatError("علت را بنویسید.")
    with tx(conn):
        s = conn.execute("SELECT * FROM seat_sessions WHERE id=?", (sid,)).fetchone()
        if not s or s["status"] != "ended":
            raise SeatError("فقط نشستی که خروجش ثبت شده و هنوز پرداخت نشده قابل برگشت است.")
        _check_branch(conn, s, staff)
        if not _may_fix(s, override):
            raise SeatError("برگرداندن نشست بعد از چند دقیقه فقط با مدیر است.")
        if s["chairs"]:
            _claim_chairs(conn, [int(n) for n in s["chairs"].split(",")], 1)
        conn.execute(
            "UPDATE seat_sessions SET status='active',ended_at=NULL,billed_minutes=NULL,amount=NULL,breakdown=NULL,ended_by=NULL,closed_at=NULL,paid_at=NULL WHERE id=?",
            (sid,)
        )
        audit.log(
            conn,
            "seat.reopened",
            "seat_session",
            sid,
            {"reason": reason, "old_amount": s["amount"], "by": staff["username"]}
        )
    return conn.execute("SELECT * FROM seat_sessions WHERE id=?", (sid,)).fetchone()

def fix_method(conn, cfg, sid, staff, new_method, reason):
    """A MANAGER corrects how a counter payment was taken (cash typed instead of the card reader). Only while the cash shift that carried the money is still open: the shift's totals
    are computed from this field, and a closed shift must never change. The ledger gets a correcting entry between the two accounts."""
    reason = _clean(reason, 120)
    if not reason:
        raise SeatError("علت اصلاح را بنویسید.")
    if new_method not in COUNTER_METHODS:
        raise SeatError("روش پرداخت نامعتبر است.")
    with tx(conn):
        s = conn.execute("SELECT * FROM seat_sessions WHERE id=?", (sid,)).fetchone()
        if not s or s["status"] != "paid" or s["paid_with"] not in COUNTER_METHODS:
            raise SeatError("فقط پرداخت‌شدهٔ نقد/کارتخوان/کارت‌به‌کارت قابل اصلاح روش است.")
        _check_branch(conn, s, staff)
        if s["paid_with"] == new_method:
            raise SeatError("روش پرداخت همین است.")
        if s["shift_id"]:
            raise SeatError(
                "صندوق این پرداخت قبلاً بسته شده و اصلاح نمی‌شود؛ مدیر باید اختلاف را در حسابداری ثبت کند."
            )
        old = s["paid_with"]
        conn.execute("UPDATE seat_sessions SET paid_with=? WHERE id=?", (new_method, sid))
        ledger.post_seat_method_fix(conn, s, old, new_method)
        audit.log(
            conn,
            "seat.method_fixed",
            "seat_session",
            sid,
            {"from": old, "to": new_method, "amount": s["amount"], "reason": reason, "by": staff["username"]}
        )
    return conn.execute("SELECT * FROM seat_sessions WHERE id=?", (sid,)).fetchone()

def _scope(branch):
    """SQL branch filter and its parameters; empty without a branch."""
    return (" AND s.branch_id=?", (branch,)) if branch is not None else ("", ())
def active(conn, branch=None):
    """Sessions currently in the café, with their space."""
    q, p = _scope(branch)
    return conn.execute(
        "SELECT s.*,r.name resource,r.per_person,r.whole_only FROM seat_sessions s JOIN resources r ON r.id=s.resource_id WHERE s.status='active'" + q + " ORDER BY s.started_at",
        p
    ).fetchall()
def unpaid(conn, branch=None):
    """Finished sessions that are not paid yet, oldest exit first."""
    q, p = _scope(branch)
    return conn.execute(
        "SELECT s.*,r.name resource FROM seat_sessions s JOIN resources r ON r.id=s.resource_id WHERE s.status='ended'" + q + " ORDER BY s.ended_at",
        p
    ).fetchall()
def recent(conn, limit=12, branch=None):
    """The latest paid or cancelled sessions."""
    q, p = _scope(branch)
    return conn.execute(
        "SELECT s.*,r.name resource FROM seat_sessions s JOIN resources r ON r.id=s.resource_id WHERE s.status IN ('paid','cancelled')" + q + " ORDER BY COALESCE(s.paid_at,s.started_at) DESC LIMIT ?",
        p + (limit,)
    ).fetchall()
def spaces(conn, branch=None):
    """Active rooms and tables a branch can seat people in."""
    return conn.execute(
        "SELECT id,code,name,capacity,price_per_hour,per_person,whole_only FROM resources WHERE active=1 AND (code IS NULL OR code NOT IN ('s7','mid-seat')) AND (? IS NULL OR branch_id IS NULL OR branch_id=?) ORDER BY sort_order,id",
        (branch, branch)
    ).fetchall()
