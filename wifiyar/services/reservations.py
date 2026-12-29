"""Online reservations of resources (desks / tables / rooms). Rules come from `settings` (editable by manager and website), capacity is checked
slot-by-slot inside one write transaction (no double booking even under concurrency), money lands on the customer's tab at check-in."""
import json, math
from datetime import datetime, timedelta, timezone
from .. import util, audit, settings
from ..db import tx
from . import events, tab, prepay
import logging
log = logging.getLogger(__name__)

class ResError(ValueError):
    pass
ACTIVE = ("pending", "confirmed", "checked_in")
LABEL = {
    "pending": "در انتظار تأیید",
    "confirmed": "تأییدشده",
    "rejected": "ردشده",
    "cancelled": "لغوشده",
    "checked_in": "حاضر",
    "completed": "انجام‌شده",
    "no_show": "عدم حضور"
}

def parse_start(cfg, value):
    """ISO string with offset (…+03:30 / Z) or local 'YYYY-MM-DDTHH:MM' (café timezone) -> aware UTC datetime."""
    try:
        d = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        raise ResError("زمان شروع نامعتبر است.")
    return (
        (d if d.tzinfo else d.replace(tzinfo=util.cafe_timezone(cfg)))
        .astimezone(timezone.utc)
        .replace(microsecond=0)
    )
def _t(s):
    """'HH:MM' as minutes since midnight."""
    h, m = s.split(":")
    return int(h) * 60 + int(m)

def resolve_resource(conn, ident, active=True):
    """Resource by numeric id or by its stable code (the website's map pins use codes like 'r1' / 'event')."""
    s = str(ident or "").strip()
    q = "SELECT * FROM resources WHERE " + ("id=?" if s.isdecimal() else "code=?") + (
        " AND active=1 AND walkin_only=0" if active else ""
    )
    r = conn.execute(q, (int(s) if s.isdecimal() else s,)).fetchone()
    if not r:
        raise ResError("منبع پیدا نشد.")
    return r

def price(conn, cfg, r, start_utc, minutes, people, slot):
    """Price of a booking. Chairs of the middle table (s7) cost the `mid-seat` hourly rate each and
    never more than the whole table; all 13 chairs are charged as the table."""
    whole = _space_price(conn, cfg, r, start_utc, minutes, people, slot)
    if r["code"] != "s7" or int(people) >= int(r["capacity"]):
        return whole
    chair = conn.execute("SELECT * FROM resources WHERE code='mid-seat' AND active=1").fetchone()
    if not chair:
        return whole
    chairs = _space_price(conn, cfg, chair, start_utc, minutes, people, slot)
    return chairs if chairs[0] < whole[0] else whole


def _check_chair_mode(pol, selected):
    """Single chairs of the middle table are sold only while the manager allows it."""
    if selected and len(selected) < 13 and not pol["chair_booking_enabled"]:
        raise ResError("رزرو تک‌صندلی فعلاً فعال نیست؛ می‌توانید کل میز را رزرو کنید.")


def _availability_need(resource, pol):
    """Capacity required to advertise a resource as bookable in its current mode."""
    if resource["whole_only"] or (resource["code"] == "s7" and not pol["chair_booking_enabled"]):
        return resource["capacity"]
    return 1


def _check_notice(pol, s):
    """Online bookings must be made at least `min_notice_minutes` before they start."""
    lead = pol["min_notice_minutes"]
    if lead and s < util.now() + timedelta(minutes=lead):
        raise ResError(f"رزرو آنلاین باید دست‌کم {lead} دقیقه پیش از شروع ثبت شود.")


def _space_price(conn, cfg, r, start_utc, minutes, people, slot):
    """Sum over slots; every slot is charged at the hourly rate chosen by the pricing rules (weekday / time / date range). Returns (amount, adjusted_minutes, breakdown)."""
    from . import pricing
    rules = pricing.load(conn, r["id"])
    total = 0
    adj = 0
    tz = util.cafe_timezone(cfg)
    t = 0
    breakdown = []
    while t < minutes:
        local = (start_utc + timedelta(minutes=t)).astimezone(tz)
        rate, rule = pricing.rate_at(rules, r["price_per_hour"], local)
        total += rate * slot
        adj += slot if rule is not None else 0
        breakdown.append(
            {
                "time": local.strftime("%H:%M"),
                "rate": rate,
                "rule": rule["name"] or pricing.describe(rule) if rule is not None else None
            }
        )
        t += slot
    if r["per_person"] and not r["whole_only"]:
        total *= people
    # the slots add up as whole rate-minutes and are divided ONCE: float rounding can no longer add a toman
    return math.ceil(round(total / 60, 6)), adj, breakdown

def check_rules(conn, cfg, pol, r, s, minutes, people):
    """Validate a booking request against the policies; returns the (possibly adjusted) people count. Raises ResError with a customer-readable message."""
    now = util.now()
    slot = pol["slot_minutes"]
    ls = s.astimezone(util.cafe_timezone(cfg))
    if not pol["reservation_enabled"]:
        raise ResError("رزرو آنلاین فعلاً غیرفعال است.")
    if minutes <= 0 or minutes % slot or ls.minute % slot or ls.second:
        raise ResError(f"زمان‌ها باید مضرب {slot} دقیقه باشند.")
    if minutes < pol["min_slots"] * slot:
        raise ResError(f"حداقل مدت رزرو {pol['min_slots'] * slot} دقیقه است.")
    if minutes > pol["max_hours"] * 60:
        raise ResError(f"حداکثر مدت رزرو {pol['max_hours']} ساعت است.")
    if s <= now:
        raise ResError("زمان شروع باید در آینده باشد.")
    if s > now + timedelta(days=pol["max_days_ahead"]):
        raise ResError(f"فقط تا {pol['max_days_ahead']} روز آینده قابل رزرو است.")
    start_min = ls.hour * 60 + ls.minute      # a booking stays inside one day; it may end exactly at 24:00
    if start_min < _t(pol["open_time"]) or start_min + minutes > _t(pol["close_time"]):
        raise ResError(f"ساعت کاری از {pol['open_time']} تا {pol['close_time']} است.")
    people = int(people or 1)      # for whole-unit spaces this is informational (how many guests); occupancy is always the full space
    if people < 1 or people > r["capacity"]:
        raise ResError(f"ظرفیت این مورد {r['capacity']} نفر است.")
    return people

def is_free(conn, r, s, e, people, slot):
    """True when `people` fit in the space for every slot between s and e; a whole-unit space needs its
    entire capacity free."""
    rows = _concurrent(conn, r["id"], s, e)
    instants = []
    t = s
    while t < e:
        instants.append(t)
        t += timedelta(minutes=slot)
    used = _usage_by_slots(rows, instants)
    people = r["capacity"] if r["whole_only"] else people
    return all(count + people <= r["capacity"] for count in used)

def _normalize_seat_numbers(r, seat_numbers, people, *, required=False):
    """Validate the exact numbered chairs selected on table 7."""
    if r["code"] != "s7":
        if seat_numbers not in (None, (), []):
            raise ResError("انتخاب شماره صندلی فقط برای میز وسط فعال است.")
        return None
    if seat_numbers is None:
        if required:
            raise ResError("ابتدا صندلی‌های موردنظر را روی پلان انتخاب کنید.")
        return None
    if not isinstance(seat_numbers, (list, tuple)):
        raise ResError("فهرست صندلی‌ها معتبر نیست.")
    try:
        values = [int(x) for x in seat_numbers]
    except (TypeError, ValueError):
        raise ResError("شماره صندلی نامعتبر است.")
    if len(values) != int(people) or len(set(values)) != len(values):
        raise ResError("تعداد صندلی‌های انتخاب‌شده باید دقیقاً با تعداد نفرات برابر باشد.")
    if not values or any(x < 1 or x > 13 for x in values):
        raise ResError("میز وسط دقیقاً ۱۳ صندلی دارد؛ شماره صندلی باید بین ۱ تا ۱۳ باشد.")
    return sorted(values)


def _seat_selection_free(conn, r, start, end, seat_numbers, exclude=None):
    """Check chair-level overlap. Old whole-table reservations and counter sessions block the complete table."""
    if r["code"] != "s7" or not seat_numbers:
        return True
    rows = conn.execute(
        """SELECT b.id,b.starts_at,b.ends_at,s.seat_no
           FROM reservations b LEFT JOIN reservation_seats s ON s.reservation_id=b.id
           WHERE b.resource_id=? AND b.status IN ('pending','confirmed','checked_in')
             AND b.starts_at<? AND b.ends_at>? AND b.id<>?""",
        (r["id"], util.iso(end), util.iso(start), exclude or 0)
    ).fetchall()
    by_booking = {}
    for row in rows:
        entry = by_booking.setdefault(row["id"], {
            "start": util.parse(row["starts_at"]), "end": util.parse(row["ends_at"]), "chairs": set()
        })
        if row["seat_no"] is not None:
            entry["chairs"].add(int(row["seat_no"]))
    selected = set(seat_numbers)
    for booking in by_booking.values():
        # A legacy booking made before chair selection has no chair rows: preserve safety by blocking all 13.
        if not booking["chairs"] or selected.intersection(booking["chairs"]):
            return False
    # The till's older walk-in record did not capture chair numbers. Treat an active walk-in on this table as
    # a full-table block rather than risk selling a chair which is physically occupied.
    block_minutes = int(settings.get(conn, "seat_block_minutes") or 0)
    if block_minutes > 0:
        now = util.now()
        for session in conn.execute(
            """SELECT ss.started_at,ss.chairs FROM seat_sessions ss JOIN resources x ON x.id=ss.resource_id
               WHERE x.code IN ('s7','mid-seat','mid-table') AND ss.status='active'"""
        ).fetchall():
            started = util.parse(session["started_at"])
            blocked_until = max(now, started) + timedelta(minutes=block_minutes)
            if started < end and blocked_until > start and selected & _walkin_chairs(session["chairs"]):
                return False
    return True


def _walkin_chairs(text):
    """Chairs a counter session sits on; a session without numbers holds the whole table."""
    return {int(n) for n in text.split(",")} if text else set(range(1, 14))


def _chair_slots(conn, resource_id, slot_instants, now):
    """Per-chair state for the 13 seats of table 7, aligned with the same slots as the main calendar."""
    end = slot_instants[-1] + timedelta(minutes=1) if slot_instants else now
    start = slot_instants[0] if slot_instants else now
    rows = conn.execute(
        """SELECT b.id,b.starts_at,b.ends_at,s.seat_no
           FROM reservations b LEFT JOIN reservation_seats s ON s.reservation_id=b.id
           WHERE b.resource_id=? AND b.status IN ('pending','confirmed','checked_in')
             AND b.starts_at<? AND b.ends_at>?""",
        (resource_id, util.iso(end), util.iso(start))
    ).fetchall()
    by_booking = {}
    for row in rows:
        entry = by_booking.setdefault(row["id"], {
            "start": util.parse(row["starts_at"]), "end": util.parse(row["ends_at"]), "chairs": set()
        })
        if row["seat_no"] is not None:
            entry["chairs"].add(int(row["seat_no"]))
    block_minutes = int(settings.get(conn, "seat_block_minutes") or 0)
    walkin_blocks = []
    if block_minutes > 0:
        for session in conn.execute(
            """SELECT ss.started_at,ss.chairs FROM seat_sessions ss JOIN resources x ON x.id=ss.resource_id
               WHERE x.code IN ('s7','mid-seat','mid-table') AND ss.status='active'"""
        ).fetchall():
            started = util.parse(session["started_at"])
            walkin_blocks.append(
                (started, max(now, started) + timedelta(minutes=block_minutes), _walkin_chairs(session["chairs"])))
    result = []
    for number in range(1, 14):
        states = []
        for instant in slot_instants:
            if instant <= now:
                state = "past"
            elif any(a <= instant < b and number in chairs for a, b, chairs in walkin_blocks):
                state = "taken"
            else:
                busy = False
                for booking in by_booking.values():
                    if booking["start"] <= instant < booking["end"] and (
                        not booking["chairs"] or number in booking["chairs"]
                    ):
                        busy = True
                        break
                state = "taken" if busy else "free"
            states.append(state)
        result.append({"number": number, "slots": states})
    return result


def quote(conn, cfg, ident, start, minutes=None, hours=None, people=1, seat_numbers=None):
    """What the website shows BEFORE booking: valid?, reason, amount (server-side, peak-aware), availability. Never writes."""
    pol = settings.get_all(conn)
    try:
        r = resolve_resource(conn, ident)
        s = parse_start(cfg, start)
        minutes = int(minutes if minutes is not None else round(float(hours or 0) * 60))
        people = check_rules(conn, cfg, pol, r, s, minutes, people)
        selected = _normalize_seat_numbers(r, seat_numbers, people, required=(r["code"] == "s7"))
        amount, peak, breakdown = price(conn, cfg, r, s, minutes, people, pol["slot_minutes"])
        _check_chair_mode(pol, selected)
        _check_notice(pol, s)
    except (ResError, ValueError, TypeError) as e:
        return {"valid": False, "reason": str(e) if isinstance(e, ResError) else "ورودی نامعتبر است."}
    free = is_free(conn, r, s, s + timedelta(minutes=minutes), people, pol["slot_minutes"])
    chairs_free = _seat_selection_free(conn, r, s, s + timedelta(minutes=minutes), selected)
    available = free and chairs_free
    reason = None if available else (
        "یکی از صندلی‌های انتخاب‌شده در این بازه رزرو شده است یا در کافه استفاده می‌شود." if not chairs_free else "این بازه ظرفیت کافی ندارد."
    )
    return {"valid": True, "available": available, "reason": reason,
        "amount": amount, "currency": cfg.CURRENCY, "minutes": minutes, "peak_minutes": peak,
        "adjusted_minutes": peak, "breakdown": breakdown, "people": people,
            "seat_numbers": selected,
            "resource": {"id": r["id"], "code": r["code"], "name": r["name"]},
            "needs_approval": bool(r["needs_approval"]) or not pol["auto_confirm"]}

def day_summary(conn, cfg, day):
    """For the map: availability for every space, using one shared occupancy read."""
    pol = settings.get_all(conn)
    resources = conn.execute(
        "SELECT * FROM resources WHERE active=1 AND walkin_only=0 ORDER BY sort_order,id"
    ).fetchall()
    # Preserve the empty-floor behavior: no resources means an empty summary, even for an unused date.
    if not resources:
        return []
    tz = util.cafe_timezone(cfg)
    try:
        d = datetime.strptime(day, "%Y-%m-%d").date()
    except ValueError:
        raise ResError("تاریخ نامعتبر است.")
    base = datetime(d.year, d.month, d.day, tzinfo=tz)
    t0 = base + timedelta(minutes=_t(pol["open_time"]))
    t1 = base + timedelta(minutes=_t(pol["close_time"]))
    lo, hi = t0.astimezone(timezone.utc), t1.astimezone(timezone.utc)
    ids = [r["id"] for r in resources]
    occupancy = _concurrent_many(
        conn, ids, lo, hi, seat_block_minutes=pol["seat_block_minutes"]
    )
    now = util.now()
    slot_instants = []
    cur = t0
    while cur < t1:
        slot_instants.append(cur.astimezone(timezone.utc))
        cur += timedelta(minutes=pol["slot_minutes"])
    out = []
    for r in resources:
        need = _availability_need(r, pol)
        free_slots = total_slots = 0
        used_by_slot = _usage_by_slots(occupancy[r["id"]], slot_instants)
        for instant, used in zip(slot_instants, used_by_slot):
            if instant > now:
                total_slots += 1
                free = max(0, r["capacity"] - used)
                if free >= need:
                    free_slots += 1
        out.append(
            {
                "id": r["id"],
                "code": r["code"],
                "name": r["name"],
                "free_slots": free_slots,
                "total_slots": total_slots,
                "status": "full" if total_slots and not free_slots
                else ("free" if free_slots == total_slots else "partial")
            }
        )
    return out

def _concurrent(conn, resource_id, start, end, exclude=None, seats=True):
    """Bookings and counter-seated customers overlapping [start, end) for a space, as (start, end, people);
    a whole-only space counts as full for any booking."""
    # a whole-unit space (private room, event table) is fully occupied by ANY booking, whatever the head count
    # says
    rows = conn.execute("""SELECT r.starts_at,r.ends_at,CASE WHEN s.whole_only=1 THEN s.capacity ELSE r.people END people FROM reservations r JOIN resources s ON s.id=r.resource_id
        WHERE r.resource_id=? AND r.status IN ('pending','confirmed','checked_in') AND r.starts_at<? AND r.ends_at>? AND r.id<>?""", (resource_id, util.iso(end), util.iso(start), exclude or 0)).fetchall()
    out = [(util.parse(r["starts_at"]), util.parse(r["ends_at"]), r["people"]) for r in rows]
    # somebody seated at the counter in a place that can be booked online occupies it from the moment they sat
    # until a while ahead (seat_block_minutes)
    if seats:
        from .. import settings
        block = settings.get(conn, "seat_block_minutes")
        now = util.now()
        if block > 0:
            for s in conn.execute("""SELECT s.started_at,s.people,r.whole_only,r.capacity FROM seat_sessions s JOIN resources r ON r.id=s.resource_id
                                     WHERE s.resource_id=? AND s.status='active' AND r.walkin_only=0""", (resource_id,)).fetchall():
                s0 = util.parse(s["started_at"])
                s1 = max(now, s0) + timedelta(minutes=block)
                if s0 < end and s1 > start:
                    out.append((s0, s1, s["capacity"] if s["whole_only"] else s["people"]))
    return out
def _concurrent_many(conn, resource_ids, start, end, seats=True, seat_block_minutes=None):
    """Fetch occupancy for many resources using one reservation query and at most one seat query."""
    ids = tuple(dict.fromkeys(int(rid) for rid in resource_ids))
    out = {rid: [] for rid in ids}
    if not ids:
        return out
    marks = ",".join("?" for _ in ids)
    params = (*ids, util.iso(end), util.iso(start))
    rows = conn.execute(
        f"""SELECT r.resource_id,r.starts_at,r.ends_at,
                   CASE WHEN s.whole_only=1 THEN s.capacity ELSE r.people END people
            FROM reservations r JOIN resources s ON s.id=r.resource_id
            WHERE r.resource_id IN ({marks})
              AND r.status IN ('pending','confirmed','checked_in')
              AND r.starts_at<? AND r.ends_at>?""",
        params
    ).fetchall()
    for row in rows:
        out[row["resource_id"]].append(
            (util.parse(row["starts_at"]), util.parse(row["ends_at"]), row["people"])
        )
    if seats:
        block = (
            settings.get(conn, "seat_block_minutes")
            if seat_block_minutes is None else int(seat_block_minutes)
        )
        if block > 0:
            now = util.now()
            seat_rows = conn.execute(
                f"""SELECT s.resource_id,s.started_at,s.people,r.whole_only,r.capacity
                    FROM seat_sessions s JOIN resources r ON r.id=s.resource_id
                    WHERE s.resource_id IN ({marks})
                      AND s.status='active' AND r.walkin_only=0""",
                ids
            ).fetchall()
            for row in seat_rows:
                started = util.parse(row["started_at"])
                ends = max(now, started) + timedelta(minutes=block)
                if started < end and ends > start:
                    out[row["resource_id"]].append(
                        (started, ends, row["capacity"] if row["whole_only"] else row["people"])
                    )
    return out


def _used_at(rows, t):
    """People already using the space at time `t`."""
    return sum(p for s, e, p in rows if s <= t < e)


def _usage_by_slots(rows, instants):
    """Return occupied capacity at each instant (any order) in O(n log n + slots), respecting [start, end)."""
    instants = tuple(instants)
    if not instants:
        return []
    if not rows:
        return [0] * len(instants)
    timeline = []
    for start, end, people in rows:
        if people:
            timeline.append((start, people))
            timeline.append((end, -people))
    timeline.sort(key=lambda item: item[0])
    usage = [0] * len(instants)
    active = position = 0
    # walk the instants in time order whatever order the caller gave them; the result keeps the caller's order
    for index in sorted(range(len(instants)), key=instants.__getitem__):
        while position < len(timeline) and timeline[position][0] <= instants[index]:
            active += timeline[position][1]
            position += 1
        usage[index] = active
    return usage

def availability(conn, cfg, resource_id, day):
    """Free seats for every slot of a local date (YYYY-MM-DD) - for the website's calendar."""
    r = resolve_resource(conn, resource_id)
    resource_id = r["id"]
    pol = settings.get_all(conn)
    tz = util.cafe_timezone(cfg)
    try:
        d = datetime.strptime(day, "%Y-%m-%d").date()
    except ValueError:
        raise ResError("تاریخ نامعتبر است.")
    t0 = datetime(d.year, d.month, d.day, tzinfo=tz) + timedelta(minutes=_t(pol["open_time"]))
    t1 = datetime(d.year, d.month, d.day, tzinfo=tz) + timedelta(minutes=_t(pol["close_time"]))
    lo, hi = t0.astimezone(timezone.utc), t1.astimezone(timezone.utc)
    rows = _concurrent(conn, resource_id, lo, hi)
    slot_times = []
    cur = t0
    while cur < t1:
        slot_times.append((cur, cur.astimezone(timezone.utc)))
        cur += timedelta(minutes=pol["slot_minutes"])
    used_by_slot = _usage_by_slots(rows, [instant for _, instant in slot_times])
    out = []
    now = util.now()
    for (local_time, instant), used in zip(slot_times, used_by_slot):
        free = max(0, r["capacity"] - used)
        out.append(
            {
                "start": instant.isoformat().replace("+00:00", "Z"),
                "local": local_time.strftime("%H:%M"),
                "free": free if instant > now else 0
            }
        )
    return {
        "resource_id": resource_id,
        "date": day,
        "capacity": r["capacity"],
        "slot_minutes": pol["slot_minutes"],
        "slots": out
    }

def create(
    conn,
    cfg,
    *,
    account_id,
    resource_id,
    start,
    minutes=None,
    hours=None,
    people=1,
    source,
    staff=None,
    note="",
    idem_scope=None,
    idem_key=None,
    force_pending=False,
    awaiting_payment=False,
    required_amount=0,
    seat_numbers=None,
    contact_phone=None
):
    """Returns (row, created). Raises ResError with a customer-readable Persian message. `resource_id` may be the numeric id or the code.
    force_pending: unauthenticated guest requests always wait for a human, whatever the auto-confirm policy says."""
    pol = settings.get_all(conn)
    s = parse_start(cfg, start)
    minutes = int(minutes if minutes is not None else round(float(hours or 0) * 60))
    e = s + timedelta(minutes=minutes)
    slot = pol["slot_minutes"]
    r0 = resolve_resource(conn, resource_id)
    people = check_rules(conn, cfg, pol, r0, s, minutes, people)
    selected_seats = _normalize_seat_numbers(
        r0, seat_numbers, people, required=(source == "site" and r0["code"] == "s7")
    )
    contact_phone = util.norm_phone(str(contact_phone or "")) or None
    if contact_phone and not util.valid_phone(contact_phone):
        raise ResError("شمارهٔ تماس رزرو معتبر نیست.")
    h = json.dumps(
        [
            account_id,
            r0["id"],
            util.iso(s),
            minutes,
            people,
            source,
            selected_seats,
            contact_phone,
        ],
        sort_keys=True,
    )
    with tx(conn):
        # Policies are read again under the write lock. A request may have waited while
        # an administrator changed the reservation limits; never commit against a stale snapshot.
        pol = settings.get_all(conn)
        slot = pol["slot_minutes"]
        people = check_rules(conn, cfg, pol, r0, s, minutes, people)
        selected_seats = _normalize_seat_numbers(
            r0, selected_seats, people, required=(source == "site" and r0["code"] == "s7")
        )
        if idem_key:
            old = conn.execute(
                "SELECT * FROM reservations WHERE idem_scope=? AND idem_key=?", (idem_scope, idem_key)
            ).fetchone()
            if old:
                if old["idem_hash"] != h:
                    raise ResError("Idempotency-Key با درخواست دیگری استفاده شده است.")
                return old, False
        # re-read inside the lock
        r = resolve_resource(conn, r0["id"])
        acc = conn.execute(
            "SELECT status,branch_id,phone FROM accounts WHERE id=?", (account_id,)
        ).fetchone()
        if not acc:
            raise ResError("مشتری پیدا نشد.")
        effective_contact_phone = contact_phone or util.norm_phone(acc["phone"] or "") or None
        if effective_contact_phone and not util.valid_phone(effective_contact_phone):
            effective_contact_phone = None
        if (
            r["branch_id"] is not None and acc["branch_id"] is not None
            and r["branch_id"] != acc["branch_id"]
        ):
            raise ResError("مشتری و فضای رزرو متعلق به شعبه‌های متفاوت هستند.")
        if staff and staff["branch_id"] is not None:
            if r["branch_id"] not in (None, staff["branch_id"]):
                raise ResError("این فضا متعلق به شعبهٔ دیگری است.")
            if acc["branch_id"] not in (None, staff["branch_id"]):
                raise ResError("این مشتری متعلق به شعبهٔ دیگری است.")
        if acc["status"] != "active":
            raise ResError("حساب مشتری مسدود است.")
        cap = pol["max_active_reservations"]
        if cap and source != "cashier" and not staff:
            n_open = conn.execute(
                "SELECT COUNT(*) n FROM reservations WHERE account_id=? AND ends_at>? "
                "AND status IN ('pending','confirmed','checked_in')",
                (account_id, util.iso())
            ).fetchone()["n"]
            if n_open >= cap:
                raise ResError(
                    f"حداکثر {cap} رزرو فعال می‌توانید داشته باشید؛ بعد از پایان یا لغو یکی از آن‌ها رزرو تازه ثبت کنید."
                )
        _check_chair_mode(pol, selected_seats)
        if not staff and source != "cashier":
            _check_notice(pol, s)
        if not is_free(conn, r, s, e, people, slot):
            raise ResError("این بازهٔ زمانی ظرفیت کافی ندارد؛ زمان دیگری را انتخاب کنید.")
        if not _seat_selection_free(conn, r, s, e, selected_seats):
            raise ResError("یکی از صندلی‌های انتخاب‌شده در این بازه رزرو شده است یا در کافه استفاده می‌شود.")
        amount, _, _ = price(conn, cfg, r, s, minutes, people, slot)
        auto = (
            (pol["auto_confirm"] and not r["needs_approval"] and not force_pending) or source == "cashier"
        ) and not awaiting_payment
        status = "confirmed" if auto else "pending"
        # the slot is held (counts against capacity) until then
        pay_by = util.iso(
            util.now() + timedelta(minutes=pol["pay_hold_minutes"])
        ) if awaiting_payment else None
        cur = conn.execute("""INSERT INTO reservations(public_id,resource_id,account_id,starts_at,ends_at,people,status,source,amount,note,decided_via,decided_by,decided_at,idem_scope,idem_key,idem_hash,created_at,awaiting_payment,pay_by,required_amount,contact_phone)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (util.public_id("rsv_"), r["id"], account_id, util.iso(s), util.iso(e), people, status, source,
             amount, (note or "")[:300],
             "auto" if status == "confirmed" and source != "cashier" else ("panel" if status == "confirmed" else None),
             staff["id"] if staff and status == "confirmed" else None,
             util.iso() if status == "confirmed" else None, idem_scope, idem_key, h if idem_key else None,
             util.iso(), 1 if awaiting_payment else 0, pay_by,
             int(required_amount) if awaiting_payment else 0, effective_contact_phone))
        if selected_seats:
            conn.executemany(
                "INSERT INTO reservation_seats(reservation_id,seat_no,created_at) VALUES(?,?,?)",
                [(cur.lastrowid, seat_no, util.iso()) for seat_no in selected_seats]
            )
        row = conn.execute("SELECT * FROM reservations WHERE id=?", (cur.lastrowid,)).fetchone()
        audit.log(
            conn,
            "reservation.created",
            "reservation",
            row["id"],
            {
                "resource": r["name"],
                "start": row["starts_at"],
                "people": people,
                "seat_numbers": selected_seats,
                "source": source,
                "status": status
            }
        )
        events.emit(conn, "reservation.created", _payload(conn, cfg, row))
        # staff hear about a paid-booking request only AFTER the money arrives
        if not awaiting_payment:
            _notify(conn, cfg, row, new=True)
    return row, True

def _payload(conn, cfg, r):
    """A reservation as a plain dict with the space, customer and assigned chair numbers."""
    res = conn.execute("SELECT name FROM resources WHERE id=?", (r["resource_id"],)).fetchone()
    a = conn.execute("SELECT name,phone FROM accounts WHERE id=?", (r["account_id"],)).fetchone()
    chairs = [x["seat_no"] for x in conn.execute(
        "SELECT seat_no FROM reservation_seats WHERE reservation_id=? ORDER BY seat_no", (r["id"],)
    ).fetchall()]
    return {"reservation_id": r["id"], "public_id": r["public_id"], "status": r["status"],
        "resource": res["name"] if res else None, "account_id": r["account_id"],
        "customer": a["name"] if a else None,
        "phone": (r["contact_phone"] or a["phone"]) if a else r["contact_phone"],
            "starts_at": r["starts_at"], "ends_at": r["ends_at"], "people": r["people"],
            "seat_numbers": chairs, "amount": r["amount"], "source": r["source"]}

def describe(conn, cfg, r):
    """A short Persian text for a reservation: space, date, time, people, customer, amount and online
    payment."""
    p = _payload(conn, cfg, r)
    tz = util.cafe_timezone(cfg)
    s = util.parse(r["starts_at"]).astimezone(tz)
    e = util.parse(r["ends_at"]).astimezone(tz)
    return (
        f"{p['resource']} · {util.jdate(s)} · {s:%H:%M} تا {e:%H:%M} · {r['people']} نفر" +
        (f" · صندلی‌های {', '.join(map(str, p['seat_numbers']))}" if p.get("seat_numbers") else "") +
        f"\nمشتری: {p['customer']} {p['phone'] or ''}\nمبلغ: {r['amount']:,} {cfg.CURRENCY_LABEL}" + (
            f"\nپرداخت‌شده آنلاین: {r['paid_amount']:,} {cfg.CURRENCY_LABEL}" if r["paid_amount"] else ""
        ) + (f"\nیادداشت: {r['note']}" if r["note"] else "")
    )

def _notify(conn, cfg, r, new=False, text=None):
    """Telegram note for staff. `text` (e.g. 'payment received - booking confirmed') becomes the headline so the cashier knows exactly what happened."""
    from .. import telegram
    if new and r["status"] == "pending":
        head = "🔔 رزرو جدید — " + (text if text else "منتظر تأیید")
        telegram.enqueue(
            conn,
            cfg,
            f"{head}\n{describe(conn, cfg, r)}\nمنبع: {r['source']}",
            [[("✅ تأیید", f"rv:{r['public_id']}:ok"), ("❌ رد", f"rv:{r['public_id']}:no")]],
            ref=r["public_id"]
        )
    elif new:
        telegram.enqueue(
            conn,
            cfg,
            f"{text or '📅 رزرو ' + LABEL[r['status']]}\n{describe(conn, cfg, r)}",
            ref=r["public_id"]
        )
    elif text:
        telegram.enqueue(conn, cfg, text + "\n" + describe(conn, cfg, r), ref=r["public_id"])


# Internal cancellation-fee window is measured from reservation creation, never visit start.
CUSTOMER_CANCEL_FREE_WINDOW = timedelta(days=7)

TRANS = {
    "confirm": ("pending", "confirmed"),
    "reject": ("pending", "rejected"),
    "check_in": ("confirmed", "checked_in"),
    "complete": ("checked_in", "completed")
}

def decide(conn, cfg, rid, action, *, staff=None, via="panel", actor_name=None, note=""):
    """confirm | reject | check_in | complete | no_show | cancel. Compare-and-set on status, so double clicks / two cashiers / bot+panel never conflict."""
    pol = settings.get_all(conn)
    with tx(conn):
        r = conn.execute(
            "SELECT b.*,x.branch_id AS resource_branch,a.branch_id AS account_branch "
            "FROM reservations b JOIN resources x ON x.id=b.resource_id "
            "JOIN accounts a ON a.id=b.account_id WHERE b.id=? OR b.public_id=?",
            (rid if isinstance(rid, int) else -1, str(rid))
        ).fetchone()
        if not r:
            raise ResError("رزرو پیدا نشد.")
        if staff and staff["branch_id"] is not None:
            branch_id = staff["branch_id"]
            if r["resource_branch"] not in (None, branch_id):
                raise ResError("این رزرو متعلق به شعبهٔ دیگری است.")
            if r["account_branch"] not in (None, branch_id):
                raise ResError("این مشتری متعلق به شعبهٔ دیگری است.")
        if action in TRANS:
            frm, to = TRANS[action]
            allowed = (frm,)
        elif action == "no_show":
            allowed, to = ("confirmed",), "no_show"
        elif action == "cancel":
            allowed, to = ("pending", "confirmed"), "cancelled"
        else:
            raise ResError("عملیات نامعتبر است.")
        if via != "system":
            start, end, t_now = util.parse(r["starts_at"]), util.parse(r["ends_at"]), util.now()
            if action == "check_in":
                early = pol["checkin_early_minutes"]
                if t_now < start - timedelta(minutes=early):
                    raise ResError(f"چک‌این فقط از {early} دقیقه قبل از شروع رزرو ممکن است.")
                if t_now >= end:
                    raise ResError("زمان این رزرو تمام شده است.")
            elif action == "no_show" and t_now < start:
                raise ResError("زمان شروع رزرو هنوز نرسیده است؛ عدم حضور بعد از شروع ثبت می‌شود.")
        if action == "confirm" and r["awaiting_payment"]:
            raise ResError("این رزرو هنوز پیش‌پرداخت نشده است؛ پس از پرداخت خودکار قطعی می‌شود.")
        n = conn.execute(f"UPDATE reservations SET status=?,decided_via=?,decided_by=?,decided_at=?,decision_note=? WHERE id=? AND status IN ({','.join('?' * len(allowed))})",
                         (to, via, staff["id"] if staff else None, util.iso(), (note or "")[:200], r["id"],
                          *allowed)).rowcount
        cur = conn.execute("SELECT * FROM reservations WHERE id=?", (r["id"],)).fetchone()
        if n == 0:
            return cur, False
        fee = 0
        if to == "checked_in" and cur["amount"] > 0:
            ch, _ = tab.create_charge(
                conn,
                cfg,
                account_id=cur["account_id"],
                amount=cur["amount"],
                description=f"رزرو {cur['public_id']}",
                kind="reservation",
                staff=staff,
                ref=("reservation", cur["id"]),
                allow_over_limit=True
            )
            prepay.apply_deposit(conn, cfg, cur, ch)                              # prepaid money settles the visit
        if to == "no_show" and pol["noshow_fee_percent"] and cur["amount"]:
            fee = cur["amount"] * pol["noshow_fee_percent"] // 100
        if (
            to == "cancelled"
            and r["status"] == "confirmed"
            and pol["cancel_late_fee_percent"]
            and cur["amount"]
            and via in ("customer", "site")
            and t_now > util.parse(r["created_at"]) + CUSTOMER_CANCEL_FREE_WINDOW
        ):
            fee = cur["amount"] * pol["cancel_late_fee_percent"] // 100
        settled = prepay.settle(
            conn,
            cfg,
            cur,
            fee,
            {
                "no_show": "عدم حضور",
                "rejected": "رد رزرو",
                "cancelled": "لغو رزرو" if not fee else "لغو دیرهنگام"
            }[to]
        ) if to in ("rejected", "cancelled", "no_show") else None
        audit.log(
            conn,
            f"reservation.{to}",
            "reservation",
            cur["id"],
            {"via": via, "by": actor_name or (staff["username"] if staff else None), "fee": fee},
            actor={"actor_type": "telegram", "actor_name": actor_name} if via == "telegram" else None
        )
        events.emit(conn, "reservation.status_changed", {**_payload(conn, cfg, cur), "fee": fee})
        if to != "completed" and not (cur["awaiting_payment"] and cur["paid_amount"] == 0):
            _notify(
                conn,
                cfg,
                cur,
                text=f"{'✅' if to in ('confirmed', 'checked_in') else '❌'} رزرو {LABEL[to]}" + (
                    f" توسط {actor_name}" if actor_name else ""
                ) + (f" (جریمه {fee:,})" if fee else "")
            )
    return cur, True

def cancel_by_customer(conn, cfg, rid, account_id, via="site"):
    """Cancel a reservation for the customer who owns it (found by public id or id); someone else's
    reservation is reported as not found."""
    r = conn.execute(
        "SELECT * FROM reservations WHERE public_id=? OR id=?",
        (str(rid), rid if isinstance(rid, int) else -1)
    ).fetchone()
    if not r or r["account_id"] != account_id:
        raise ResError("رزرو پیدا نشد.")
    cur, ok = decide(conn, cfg, r["id"], "cancel", via=via, actor_name="مشتری")
    if not ok:
        raise ResError("این رزرو دیگر قابل لغو نیست.")
    return cur

MONEY_IN_DOUBT = ("verifying", "verify_pending")      # a gateway answer for this booking is still being sought: the customer may already have paid
# NOT "verified": a verified payment was applied. If it covered only part of what the booking owed
# (awaiting_payment stays 1) or the booking still waits for a
# manager's approval, the normal expiry rules apply and what was paid goes back - otherwise a part-payment
# would hold a slot until the visit is over.

def _money_in_doubt(conn, rid):
    """True when a payment of the reservation is in a state where money may have arrived but is not
    confirmed (MONEY_IN_DOUBT)."""
    return conn.execute(
        "SELECT 1 FROM payments WHERE reservation_id=? AND status IN (%s)" % ",".join("?" * len(MONEY_IN_DOUBT)),
        (rid, *MONEY_IN_DOUBT)
    ).fetchone() is not None

def expire_unpaid(conn, cfg):
    """Cancel pending bookings whose payment window / hold ended or whose start time came. The ONE place this rule lives: the worker's sweep and
    payments.reconcile both call it, so they can never disagree. While money is in doubt the hold stays (the slot is not given to the next person while the
    bank may still confirm it), but only until the visit would be over, so a payment stuck in review cannot keep a past booking alive forever.
    Returns how many were cancelled."""
    pol = settings.get_all(conn)
    now = util.now()
    n = 0
    for r in conn.execute(
        "SELECT id,created_at,awaiting_payment,pay_by,ends_at FROM reservations WHERE status='pending'"
    ).fetchall():
        if _money_in_doubt(conn, r["id"]) and util.parse(r["ends_at"]) > now:
            continue
        late = (util.parse(r["pay_by"]) <= now) if r["awaiting_payment"] and r["pay_by"] else (
            not r["awaiting_payment"]
            and util.parse(r["created_at"]) + timedelta(minutes=pol["hold_minutes"]) <= now
        )
        if (
            late
            or conn.execute(
                "SELECT 1 FROM reservations WHERE id=? AND starts_at<=?", (r["id"], util.iso(now))
            ).fetchone()
        ):
            try:
                cancelled = decide(
                    conn,
                    cfg,
                    r["id"],
                    "cancel",
                    via="system",
                    actor_name="سیستم (مهلت تمام شد)",
                    note="expired_payment" if r["awaiting_payment"] else "expired"
                )[1]
            except Exception:
                # one booking that cannot be cancelled (changed meanwhile, bad data) must not stop the others
                # from expiring
                log.exception("could not expire the reservation %s", r["id"])
                continue
            if cancelled:
                n += 1
    return n

def sweep(conn, cfg):
    """Worker housekeeping: expire un-confirmed holds, mark no-shows, complete finished visits. Returns counts."""
    pol = settings.get_all(conn)
    now = util.now()
    out = {"expired": 0, "no_show": 0, "completed": 0}
    out["expired"] = expire_unpaid(conn, cfg)
    grace = util.iso(now - timedelta(minutes=pol["noshow_grace_minutes"]))
    for r in conn.execute(
        "SELECT id FROM reservations WHERE status='confirmed' AND starts_at<=?", (grace,)
    ).fetchall():
        if decide(conn, cfg, r["id"], "no_show", via="system", actor_name="سیستم")[1]:
            out["no_show"] += 1
    for r in conn.execute(
        "SELECT id FROM reservations WHERE status='checked_in' AND ends_at<=?", (util.iso(now),)
    ).fetchall():
        if decide(conn, cfg, r["id"], "complete", via="system")[1]:
            out["completed"] += 1
    return out


def day_grid(conn, cfg, day):
    """Everything the calendar screen needs in ONE call: for the chosen date, every space with each slot's state and price (cinema-style picker)."""
    from . import pricing
    pol = settings.get_all(conn)
    tz = util.cafe_timezone(cfg)
    try:
        d = datetime.strptime(day, "%Y-%m-%d").date()
    except ValueError:
        raise ResError("تاریخ نامعتبر است.")
    base = datetime(d.year, d.month, d.day, tzinfo=tz)
    t0 = base + timedelta(minutes=_t(pol["open_time"]))
    t1 = base + timedelta(minutes=_t(pol["close_time"]))
    now = util.now()
    slot = pol["slot_minutes"]
    out = []
    resources = conn.execute(
        "SELECT * FROM resources WHERE active=1 AND walkin_only=0 ORDER BY sort_order,id"
    ).fetchall()
    ids = [r["id"] for r in resources]
    lo, hi = t0.astimezone(timezone.utc), t1.astimezone(timezone.utc)
    occupancy = _concurrent_many(conn, ids, lo, hi, seat_block_minutes=pol["seat_block_minutes"])
    rules_by_resource = pricing.load_many(conn, ids)
    slot_times = []
    cur = t0
    while cur < t1:
        slot_times.append((cur, cur.astimezone(timezone.utc)))
        cur += timedelta(minutes=slot)
    instants = [instant for _, instant in slot_times]
    for r in resources:
        rows = occupancy[r["id"]]
        rules = rules_by_resource[r["id"]]
        need = _availability_need(r, pol)
        used_by_slot = _usage_by_slots(rows, instants)
        slots = []
        for (local_time, instant), used in zip(slot_times, used_by_slot):
            free = max(0, r["capacity"] - used)
            rate, rule = pricing.rate_at(rules, r["price_per_hour"], local_time)
            state = "past" if instant <= now + timedelta(minutes=pol["min_notice_minutes"]) else (
                "free" if free >= need else "taken"
            )
            slots.append(
                {
                    "start": instant.isoformat().replace("+00:00", "Z"),
                    "local": local_time.strftime("%H:%M"),
                    "state": state,
                    "free": free if state == "free" else 0,
                    "rate": rate,
                    "price": math.ceil(rate * slot / 60),
                    "rule": (rule["name"] or "") if rule is not None else None
                }
            )
        item = {"id": r["id"], "code": r["code"], "name": r["name"], "kind": r["kind"],
            "capacity": r["capacity"], "whole_only": r["whole_only"], "needs_approval": r["needs_approval"],
            "per_person": r["per_person"],
                    "base_rate": r["price_per_hour"], "map_x": r["map_x"], "map_y": r["map_y"],
                    "description": r["description"], "slots": slots}
        if r["code"] == "s7":
            item["chairs"] = _chair_slots(conn, r["id"], instants, now)
            cutoff = now + timedelta(minutes=pol["min_notice_minutes"])
            for chair in item["chairs"]:
                chair["slots"] = ["past" if t <= cutoff else v for t, v in zip(instants, chair["slots"])]
        out.append(item)
    return {
        "date": day,
        "weekday": pricing.DAYS[pricing.iran_day(d)],
        "slot_minutes": slot,
        "open_time": pol["open_time"],
        "close_time": pol["close_time"],
        "chair_booking": bool(pol["chair_booking_enabled"]),
        "resources": out
    }
