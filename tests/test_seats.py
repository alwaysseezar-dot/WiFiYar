"""Seated customers: the cashier writes the start time, closes it when they leave, the price is computed automatically (per person for the middle seats, per table / room otherwise,
peak hours as in reservations), then paid at the counter or put on the tab. Sitting down does not include internet."""
import unittest
from datetime import datetime, timezone
from tests.support.web import WebEnv
from wifiyar import util
from wifiyar.services import ledger, seats, shifts, tab

class Base(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        for u, r in (("own", "owner"), ("mgr", "manager"), ("cash", "cashier"), ("sup", "support")):
            self.e.add_staff(u, r)
        self.cash = self.row("cash")
        now = util.iso()
        c = self.e.conn
        shifts.open_shift(c, self.e.cfg, self.cash, 0)
        def res(code, name, cap, price, per_person, whole):
            return c.execute(
                "INSERT INTO resources(code,name,capacity,price_per_hour,per_person,whole_only,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                (code, name, cap, price, per_person, whole, now, now)
            ).lastrowid
        self.seat = res("seat", "صندلی میز وسط", 10, 40000, 1, 0)          # per PERSON
        self.table = res("table", "میز وسط (کامل)", 10, 200000, 0, 1)       # the whole table
        self.room = res("room", "اتاق ۱", 2, 150000, 0, 1)
    def tearDown(self):
        self.e.close()
    def row(self, u):
        return self.e.conn.execute("SELECT * FROM staff WHERE username=?", (u,)).fetchone()
    def go(self, rid, people=1, minutes=60, **kw):
        s, _ = seats.start(
            self.e.conn,
            self.e.cfg,
            resource_id=rid,
            people=people,
            name=kw.pop("name", "علی"),
            phone=kw.pop("phone", ""),
            note="",
            staff=self.cash,
            **kw
        )
        self.e.clock.advance(minutes * 60)
        return s
    def stop(self, s, **kw):
        return seats.stop(self.e.conn, self.e.cfg, s["id"], self.cash, **kw)[0]
    def net(self, code, side="debit"):
        b = {r["account"]: r for r in ledger.trial_balance(self.e.conn)}.get(code, {"debit": 0, "credit": 0})
        return b["debit"] - b["credit"] if side == "debit" else b["credit"] - b["debit"]
    def journal_ok(self):
        self.assertEqual(sum(r["debit"] - r["credit"] for r in ledger.trial_balance(self.e.conn)), 0)

class TestPricing(Base):
    def test_middle_seats_are_per_person_and_ten_minutes_past_the_hour_cost_nothing(self):
        s = self.go(self.seat, people=2, minutes=70)
        s = self.stop(s)
        self.assertEqual(
            (s["status"], s["billed_minutes"], s["amount"]),
            ("ended", 60, 80000),
            "one hour x 40000/h x 2 people"
        )
    def test_the_whole_table_is_one_price_whatever_the_head_count(self):
        s = self.stop(self.go(self.table, people=6, minutes=60))
        self.assertEqual((s["billed_minutes"], s["amount"]), (60, 200000))
        s2 = self.stop(self.go(self.table, people=1, minutes=60))
        self.assertEqual(s2["amount"], 200000)
    def test_a_room_is_priced_per_room(self):
        self.assertEqual(self.stop(self.go(self.room, people=2, minutes=60))["amount"], 150000)
    def test_first_ten_minutes_are_free_and_nothing_is_owed_or_posted(self):
        s = self.stop(self.go(self.seat, minutes=8))
        self.assertEqual((s["status"], s["amount"], s["billed_minutes"]), ("paid", 0, 0))
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) c FROM ledger_transactions").fetchone()["c"], 0)
    def test_a_short_stay_pays_the_base_hour(self):
        s = self.stop(self.go(self.seat, minutes=12))
        self.assertEqual((s["billed_minutes"], s["amount"]), (60, 40000))
    def test_peak_hours_use_the_peak_rate(self):
        self.e.clock.t = datetime(2026, 11, 3, 14, 0, tzinfo=timezone.utc)                 # 17:30 in Tehran
        self.e.conn.execute(
            "INSERT INTO price_rules(name,resource_id,days,from_time,to_time,mode,value,priority,created_at,updated_at) VALUES('ساعت شلوغ',?,'0123456','18:00','22:00','price',60000,100,'t','t')",
            (self.seat,)
        )
        s = self.stop(self.go(self.seat, minutes=60))
        self.assertEqual(s["amount"], 2 * 10000 + 2 * 15000, "two steps at 40000/h, two at 60000/h")
        self.assertIn("rate", s["breakdown"])
    def test_the_rule_comes_from_the_settings(self):
        from wifiyar import settings as S
        S.set_many(
            self.e.conn,
            {
                "seat_free_minutes": 0,
                "seat_min_minutes": 30,
                "seat_grace_minutes": 5,
                "seat_step_limit_minutes": 20,
                "seat_round_minutes": 10,
                "seat_round_amount": 1
            },
            "t"
        )
        # the minimum 30; the crumb after each complete hour: +5 free, to 20 one 10-minute step, then exact
        for minutes, billed, amount in (
            (5, 30, 20000),
            (12, 30, 20000),
            (33, 33, 22000),
            (40, 40, 26667),
            (65, 60, 40000),
            (75, 70, 46667),
            (90, 90, 60000)
        ):
            s = self.stop(self.go(self.seat, minutes=minutes))
            self.assertEqual((s["billed_minutes"], s["amount"]), (billed, amount), minutes)

class TestTheCafeRule(Base):
    """Every complete hour at the hourly rate; the crumb after the last complete hour: up to 10 minutes free, up to 30 one 15-minute step, beyond that the exact minutes (never rounded up)."""
    def test_the_hour_the_grace_the_step_and_the_exact_minutes(self):
        from wifiyar import settings as S
        S.set_many(self.e.conn, {"seat_round_amount": 1}, "t")
        for stay, billed, amount in (
                (60, 60, 40000), (61, 60, 40000), (70, 60, 40000), (71, 75, 50000), (80, 75, 50000),
                (90, 75, 50000), (91, 91, 60667), (100, 100, 66667), (120, 120, 80000), (135, 135, 90000),
                (125, 120, 80000), (130, 120, 80000), (131, 135, 90000), (140, 135, 90000),
                (150, 135, 90000), (151, 151, 100667), (160, 160, 106667), (185, 180, 120000),
                (205, 195, 130000), (225, 225, 150000), (245, 240, 160000), (255, 255, 170000)):
            s = self.stop(self.go(self.seat, minutes=stay))
            self.assertEqual((s["billed_minutes"], s["amount"]), (billed, amount), f"stayed {stay} minutes")
    def test_the_examples_from_the_owner(self):
        from wifiyar import settings as S
        S.set_many(self.e.conn, {"seat_round_amount": 1}, "t")
        # 2h30 -> 2h15, 3h45 stays 3h45, 4h15 -> 4h15, 1h10 -> 1h, 1h30 -> 1h15
        for stay, billed in (
            (120 + 30, 135),
            (180 + 45, 225),
            (240 + 15, 255),
            (60, 60),
            (60 + 10, 60),
            (60 + 30, 75),
            (60 + 31, 91)
        ):
            self.assertEqual(self.stop(self.go(self.seat, minutes=stay))["billed_minutes"], billed, stay)
    def test_the_money_rounds_to_the_cash_step_only(self):
        s = self.stop(self.go(self.seat, minutes=91))
        self.assertEqual(
            (s["billed_minutes"], s["amount"]),
            (91, 61000),
            "the minutes are exact; only the final amount goes to the next 1000 (set seat_round_amount=1 for exact)"
        )
    def test_peak_hours_still_apply_minute_by_minute_to_exact_minutes(self):
        self.e.clock.t = datetime(2026, 11, 3, 14, 0, tzinfo=timezone.utc)                  # 17:30
        self.e.conn.execute(
            "INSERT INTO price_rules(name,resource_id,days,from_time,to_time,mode,value,priority,created_at,updated_at) VALUES('ساعت شلوغ',?,'0123456','18:00','22:00','price',60000,100,'t','t')",
            (self.seat,)
        )
        from wifiyar import settings as S
        S.set_many(self.e.conn, {"seat_round_amount": 1}, "t")
        s = self.stop(self.go(self.seat, minutes=100))
        self.assertEqual(s["billed_minutes"], 100)
        self.assertEqual(s["amount"], 20000 + 70 * 1000, "30 min at 40000/h then 70 min at 60000/h")
        import json
        segs = json.loads(s["breakdown"])
        self.assertEqual(
            [(g["rate"], g["minutes"]) for g in segs],
            [(40000, 30), (60000, 70)],
            "consecutive minutes at one rate are one segment"
        )

class TestClockEdits(Base):
    def test_a_forgotten_start_and_a_forgotten_close_can_be_written_by_hand(self):
        # the clock says 12:30 in Tehran
        s, _ = seats.start(
            self.e.conn,
            self.e.cfg,
            resource_id=self.seat,
            people=1,
            name="x",
            phone="",
            note="",
            staff=self.cash,
            started_hm="12:00"
        )
        self.assertEqual(seats.local_hm(self.e.cfg, s["started_at"]), "12:00")
        self.e.clock.advance(3 * 3600)
        s = self.stop(s, ended_hm="14:00")
        self.assertEqual(
            (s["billed_minutes"], s["amount"]), (120, 80000), "billed to the real leaving time, not to now"
        )
    def test_future_times_and_impossible_orders_are_refused(self):
        with self.assertRaises(seats.SeatError):
            seats.start(
                self.e.conn,
                self.e.cfg,
                resource_id=self.seat,
                people=1,
                name="",
                phone="",
                note="",
                staff=self.cash,
                started_hm="23:00"
            )
        with self.assertRaises(seats.SeatError):
            seats.start(
                self.e.conn,
                self.e.cfg,
                resource_id=self.seat,
                people=1,
                name="",
                phone="",
                note="",
                staff=self.cash,
                started_hm="25:99"
            )
        s = self.go(self.seat, minutes=5)
        # before the start (12:30)
        with self.assertRaises(seats.SeatError):
            self.stop(s, ended_hm="12:00")
        with self.assertRaises(seats.SeatError):
            seats.start(
                self.e.conn,
                self.e.cfg,
                resource_id=self.seat,
                people=99,
                name="",
                phone="",
                note="",
                staff=self.cash
            )
        with self.assertRaises(seats.SeatError):
            seats.start(
                self.e.conn,
                self.e.cfg,
                resource_id=self.seat,
                people=1,
                name="",
                phone="09abc",
                note="",
                staff=self.cash
            )
    def test_double_tap_and_double_stop_change_nothing(self):
        a, c1 = seats.start(
            self.e.conn,
            self.e.cfg,
            resource_id=self.seat,
            people=1,
            name="x",
            phone="",
            note="",
            staff=self.cash,
            idem_key="k"
        )
        b, c2 = seats.start(
            self.e.conn,
            self.e.cfg,
            resource_id=self.seat,
            people=1,
            name="x",
            phone="",
            note="",
            staff=self.cash,
            idem_key="k"
        )
        self.assertEqual((a["id"], c1, c2), (b["id"], True, False))
        self.e.clock.advance(3600)
        s, ch1 = seats.stop(self.e.conn, self.e.cfg, a["id"], self.cash)
        self.e.clock.advance(1800)
        s2, ch2 = seats.stop(self.e.conn, self.e.cfg, a["id"], self.cash)
        self.assertEqual((ch1, ch2, s2["amount"], s2["ended_at"]), (True, False, s["amount"], s["ended_at"]))

class TestWarnings(Base):
    def test_an_occupied_whole_table_cannot_be_overridden_and_frees_after_exit(self):
        active = self.go(self.table, people=2, minutes=1)
        with self.assertRaises(seats.SeatError) as cm:
            seats.start(
                self.e.conn,
                self.e.cfg,
                resource_id=self.table,
                people=1,
                name="",
                phone="",
                note="",
                staff=self.cash,
                force=True
            )
        self.assertIn("اشغال است", str(cm.exception))
        self.stop(active)
        replacement, created = seats.start(
            self.e.conn,
            self.e.cfg,
            resource_id=self.table,
            people=1,
            name="",
            phone="",
            note="",
            staff=self.cash,
            force=True
        )
        self.assertTrue(created)
        self.assertEqual(replacement["status"], "active")

    def test_an_occupied_room_cannot_be_overridden_even_by_a_manager(self):
        active = self.go(self.room, people=2, minutes=1)
        for staff in (self.cash, self.row("mgr")):
            with self.assertRaises(seats.SeatError) as cm:
                seats.start(
                    self.e.conn,
                    self.e.cfg,
                    resource_id=self.room,
                    people=1,
                    name="",
                    phone="",
                    note="",
                    staff=staff,
                    force=True
                )
            self.assertIn("اشغال است", str(cm.exception))
        self.stop(active)
        replacement, _ = seats.start(
            self.e.conn,
            self.e.cfg,
            resource_id=self.room,
            people=1,
            name="",
            phone="",
            note="",
            staff=self.cash,
            force=True
        )
        self.assertEqual(replacement["status"], "active")

    def test_force_cannot_overfill_a_shared_space(self):
        for _ in range(8):
            self.go(self.seat, people=1, minutes=0)
        with self.assertRaises(seats.SeatError) as cm:
            seats.start(
                self.e.conn,
                self.e.cfg,
                resource_id=self.seat,
                people=3,
                name="",
                phone="",
                note="",
                staff=self.cash,
                force=True
            )
        self.assertIn("ظرفیت", str(cm.exception))

    def test_a_booking_that_starts_within_half_an_hour_is_mentioned(self):
        from datetime import timedelta
        now = util.now()
        self.e.conn.execute(
            "INSERT INTO accounts(kind,name,phone,status,created_at) VALUES('registered','r','09127770000','active',?)",
            (util.iso(),)
        )
        aid = self.e.conn.execute("SELECT id FROM accounts WHERE phone='09127770000'").fetchone()["id"]
        self.e.conn.execute(
            "INSERT INTO reservations(public_id,resource_id,account_id,starts_at,ends_at,people,status,amount,source,created_at) VALUES('rsv_t',?,?,?,?,1,'confirmed',100000,'cashier',?)",
            (
                self.room,
                aid,
                util.iso(now + timedelta(minutes=20)),
                util.iso(now + timedelta(minutes=80)),
                util.iso()
            )
        )
        with self.assertRaises(seats.SeatError) as cm:
            seats.start(
                self.e.conn,
                self.e.cfg,
                resource_id=self.room,
                people=1,
                name="",
                phone="",
                note="",
                staff=self.cash
            )
        self.assertIn("رزرو دارد", str(cm.exception))
        self.assertIn("رزرو آینده", str(cm.exception))
        # A future reservation is a soft warning: force can still be used intentionally.
        allowed, created = seats.start(
            self.e.conn,
            self.e.cfg,
            resource_id=self.room,
            people=1,
            name="",
            phone="",
            note="",
            staff=self.cash,
            force=True
        )
        self.assertTrue(created)
        self.assertEqual(allowed["status"], "active")

class TestPayment(Base):
    def ended(self, rid=None, people=2, minutes=60, **kw):
        return self.stop(self.go(rid or self.seat, people=people, minutes=minutes, **kw))
    def test_cash_enters_the_drawer_of_the_person_who_took_it_and_the_ledger(self):
        s = self.ended()
        self.assertEqual(s["amount"], 80000)
        r, changed = seats.pay(self.e.conn, self.e.cfg, s["id"], self.cash, "cash")
        self.assertEqual((r["status"], r["paid_with"], changed), ("paid", "cash", True))
        self.assertEqual((self.net("1100"), self.net("4020", "credit")), (80000, 80000))
        cur = shifts.current(self.e.conn, self.cash["id"])
        self.assertEqual((cur["expected_cash"], cur["orders"]), (80000, 1))
        self.journal_ok()
        st = shifts.close(self.e.conn, self.e.cfg, self.cash, 80000)
        self.assertEqual(st["difference"], 0)
        self.assertEqual(shifts.current(self.e.conn, self.cash["id"])["orders"], 0, "consumed once")
        r2, changed2 = seats.pay(self.e.conn, self.e.cfg, s["id"], self.cash, "cash")
        self.assertFalse(changed2)
        self.assertEqual(self.net("1100"), 80000, "never charged twice")
    def test_card_reader_and_transfer_have_their_own_accounts(self):
        seats.pay(self.e.conn, self.e.cfg, self.ended()["id"], self.cash, "pos")
        seats.pay(self.e.conn, self.e.cfg, self.ended()["id"], self.cash, "transfer")
        self.assertEqual((self.net("1110"), self.net("1120"), self.net("1100")), (80000, 80000, 0))
        cur = shifts.current(self.e.conn, self.cash["id"])
        self.assertEqual(
            (cur["expected_cash"], cur["sales"]["pos"], cur["sales"]["transfer"]), (0, 80000, 80000)
        )
        self.journal_ok()
    def test_cannot_pay_before_stopping_or_with_a_bad_method(self):
        s = self.go(self.seat)
        with self.assertRaises(seats.SeatError):
            seats.pay(self.e.conn, self.e.cfg, s["id"], self.cash, "cash")
        e = self.stop(s)
        with self.assertRaises(seats.SeatError):
            seats.pay(self.e.conn, self.e.cfg, e["id"], self.cash, "bitcoin")
    def test_on_the_tab_needs_a_phone_and_is_not_drawer_money(self):
        s = self.ended()
        with self.assertRaises(seats.SeatError):
            seats.pay(self.e.conn, self.e.cfg, s["id"], self.cash, "tab")
        r, _ = seats.pay(self.e.conn, self.e.cfg, s["id"], self.cash, "tab", phone="09121112233")
        self.assertEqual((r["status"], r["paid_with"]), ("paid", "tab"))
        aid = self.e.conn.execute("SELECT id FROM accounts WHERE phone='09121112233'").fetchone()["id"]
        self.assertEqual(tab.balance(self.e.conn, aid), 80000)
        self.assertEqual(shifts.current(self.e.conn, self.cash["id"])["expected_cash"], 0)
        self.journal_ok()
        s2 = self.ended(phone="09121112233")
        seats.pay(self.e.conn, self.e.cfg, s2["id"], self.cash, "tab")
        self.assertEqual(
            tab.balance(self.e.conn, aid), 160000, "a customer who gave the phone at the door is found again"
        )
    def test_a_cashier_cancels_only_a_mis_tap_a_manager_cancels_the_rest(self):
        # 15 minutes in: past the free minutes
        mgr = self.row("mgr")
        s = self.go(self.seat, minutes=15)
        with self.assertRaises(seats.SeatError) as cm:
            seats.cancel(self.e.conn, s["id"], self.cash, "اشتباه")
        self.assertIn("فقط مدیر", str(cm.exception))
        e = self.stop(s)
        # priced: cashier cannot make it disappear
        with self.assertRaises(seats.SeatError):
            seats.cancel(self.e.conn, e["id"], self.cash, "اشتباه")
        seats.cancel(self.e.conn, e["id"], mgr, "اشتباه ثبت شد", override=True)
        self.assertEqual(
            self.e.conn.execute("SELECT status FROM seat_sessions").fetchone()["status"], "cancelled"
        )
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) c FROM audit_log WHERE action='seat.cancelled'"
            ).fetchone()["c"],
            1
        )
    def test_cancel_only_before_any_money_and_with_a_reason(self):
        s = self.go(self.seat, minutes=1)
        with self.assertRaises(seats.SeatError):
            seats.cancel(self.e.conn, s["id"], self.cash, "")
        seats.cancel(self.e.conn, s["id"], self.cash, "اشتباه ثبت شد")
        self.assertEqual(
            self.e.conn.execute("SELECT status FROM seat_sessions").fetchone()["status"], "cancelled"
        )
        p = self.ended()
        seats.pay(self.e.conn, self.e.cfg, p["id"], self.cash, "cash")
        with self.assertRaises(seats.SeatError):
            seats.cancel(self.e.conn, p["id"], self.cash, "بعد از پرداخت")

class TestWalkInOnly(Base):
    def test_walk_in_places_are_not_offered_for_booking_but_are_for_sitting(self):
        self.e.conn.execute("UPDATE resources SET walkin_only=1 WHERE id IN (?,?)", (self.seat, self.table))
        site = self.e.client()
        cfg = site.get("/api/v1/public/config").get_json()["data"]
        names = [r["name"] for r in cfg["resources"]]
        self.assertEqual(names, ["اتاق ۱"], "the website only knows the room")
        r = site.jpost(
            "/api/v1/public/reservations",
            {
                "name": "x",
                "phone": "09121234567",
                "resource": "seat",
                "start": "2030-01-01T18:00",
                "hours": 1
            },
            csrf=False
        )
        self.assertIn(r.status_code, (404, 409, 422), r.get_data(as_text=True))
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) c FROM reservations").fetchone()["c"], 0)
        s = self.stop(self.go(self.seat, people=2, minutes=60))
        self.assertEqual(s["amount"], 80000, "but the cashier can still seat and price people there")
        c = self.e.client()
        c.staff_login("cash")
        self.assertIn("صندلی میز وسط", c.get("/admin/seats").get_data(as_text=True))

class TestMidnightAndDigits(Base):
    def test_persian_digits_are_accepted_exactly_as_the_form_shows_them(self):
        s, _ = seats.start(
            self.e.conn,
            self.e.cfg,
            resource_id=self.seat,
            people=1,
            name="x",
            phone="",
            note="",
            staff=self.cash,
            started_hm="۱۲:۰۰"
        )
        self.assertEqual(seats.local_hm(self.e.cfg, s["started_at"]), "12:00")
        self.e.clock.advance(3600)
        s = self.stop(s, ended_hm="۱۳:۱۵")
        self.assertEqual(seats.local_hm(self.e.cfg, s["ended_at"]), "13:15")
        # Arabic digits and the usual separators (the clock reads 12:30)
        for form, want in (
            ("٢٣:٤٠", "23:40"), ("12.30", "12:30"), ("12٫30", "12:30"), ("12：30", "12:30"), ("۰۹:۰۵", "09:05")
        ):
            self.assertEqual(
                seats.local_hm(self.e.cfg, util.iso(seats.parse_hm(self.e.cfg, form, util.now()))), want, form
            )
        for bad in ("", "abc", "12", "12:60", "24:00", "1:2:3"):
            with self.assertRaises(seats.SeatError):
                seats.parse_hm(self.e.cfg, bad, util.now())
    def test_a_session_can_start_before_midnight_and_end_after_it(self):
        self.e.clock.t = datetime(2026, 11, 3, 21, 30, tzinfo=timezone.utc)                  # 01:00 on Nov 4 in Tehran
        s, _ = seats.start(
            self.e.conn,
            self.e.cfg,
            resource_id=self.seat,
            people=1,
            name="x",
            phone="",
            note="",
            staff=self.cash,
            started_hm="23:40"
        )
        self.assertEqual(seats.local_hm(self.e.cfg, s["started_at"]), "23:40")
        self.assertEqual(
            util.parse(s["started_at"]).date().isoformat(), "2026-11-03", "yesterday evening, not tonight"
        )
        s = self.stop(s, ended_hm="00:20")
        self.assertEqual(
            (seats.local_hm(self.e.cfg, s["ended_at"]), s["billed_minutes"], s["amount"]),
            ("00:20", 60, 40000)
        )
    def test_a_time_more_than_twelve_hours_away_is_still_refused(self):
        self.e.clock.t = datetime(2026, 11, 3, 21, 30, tzinfo=timezone.utc)                  # 01:00
        # 13 hours ago
        with self.assertRaises(seats.SeatError):
            seats.start(
                self.e.conn,
                self.e.cfg,
                resource_id=self.seat,
                people=1,
                name="",
                phone="",
                note="",
                staff=self.cash,
                started_hm="12:00"
            )

class TestCorrections(Base):
    def ended_late(self):                                                                    # 90 minutes in, "leave" pressed at 14:00; the customer really left at 13:30
        s = self.go(self.seat, people=1, minutes=90)
        return self.stop(s)
    def test_the_cashier_fixes_a_wrong_leaving_time_right_after_and_the_price_follows(self):
        s = self.ended_late()
        self.assertEqual((s["billed_minutes"], s["amount"]), (75, 50000))
        with self.assertRaises(seats.SeatError):
            seats.reprice(self.e.conn, self.e.cfg, s["id"], self.cash, "13:30", "")
        r = seats.reprice(self.e.conn, self.e.cfg, s["id"], self.cash, "13:30", "ساعت را اشتباه زدم")
        self.assertEqual(
            (r["status"], r["billed_minutes"], r["amount"], seats.local_hm(self.e.cfg, r["ended_at"])),
            ("ended", 60, 40000, "13:30")
        )
        a = self.e.conn.execute("SELECT detail FROM audit_log WHERE action='seat.repriced'").fetchone()
        self.assertIn("50000", a["detail"])
        self.assertIn("40000", a["detail"])
        with self.assertRaises(seats.SeatError):
            seats.reprice(self.e.conn, self.e.cfg, s["id"], self.cash, "12:00", "قبل از شروع")
    def test_after_ten_minutes_only_a_manager_can(self):
        s = self.ended_late()
        self.e.clock.advance(11 * 60)
        with self.assertRaises(seats.SeatError) as cm:
            seats.reprice(self.e.conn, self.e.cfg, s["id"], self.cash, "13:30", "x")
        self.assertIn("فقط با مدیر", str(cm.exception))
        r = seats.reprice(
            self.e.conn, self.e.cfg, s["id"], self.row("mgr"), "13:30", "مشتری تأیید کرد", override=True
        )
        self.assertEqual(r["amount"], 40000)
    def test_a_wrong_leave_button_can_be_undone_and_the_clock_runs_on(self):
        s = self.ended_late()
        r = seats.reopen(self.e.conn, s["id"], self.cash, "هنوز نرفته")
        self.assertEqual(
            (r["status"], r["amount"], r["ended_at"], r["closed_at"]), ("active", None, None, None)
        )
        self.e.clock.advance(1800)
        s2 = self.stop(r)
        self.assertEqual(
            (s2["billed_minutes"], s2["amount"]), (120, 80000), "the whole stay from the ORIGINAL start"
        )
        self.e.clock.advance(11 * 60)
        with self.assertRaises(seats.SeatError):
            seats.reopen(self.e.conn, s2["id"], self.cash, "دیر شد")
    def test_nothing_after_payment_can_be_repriced_or_reopened(self):
        s = self.ended_late()
        seats.pay(self.e.conn, self.e.cfg, s["id"], self.cash, "cash")
        with self.assertRaises(seats.SeatError):
            seats.reprice(self.e.conn, self.e.cfg, s["id"], self.row("mgr"), "13:30", "x", override=True)
        with self.assertRaises(seats.SeatError):
            seats.reopen(self.e.conn, s["id"], self.row("mgr"), "x", override=True)
    def test_a_manager_corrects_card_reader_typed_as_cash_until_the_shift_is_closed(self):
        s = self.ended_late()
        seats.pay(self.e.conn, self.e.cfg, s["id"], self.cash, "cash")
        mgr = self.row("mgr")
        with self.assertRaises(seats.SeatError):
            seats.fix_method(self.e.conn, self.e.cfg, s["id"], mgr, "pos", "")
        # same
        with self.assertRaises(seats.SeatError):
            seats.fix_method(self.e.conn, self.e.cfg, s["id"], mgr, "cash", "x")
        # not a counter method
        with self.assertRaises(seats.SeatError):
            seats.fix_method(self.e.conn, self.e.cfg, s["id"], mgr, "tab", "x")
        r = seats.fix_method(self.e.conn, self.e.cfg, s["id"], mgr, "pos", "کارتخوان بود")
        self.assertEqual(r["paid_with"], "pos")
        self.assertEqual((self.net("1100"), self.net("1110"), self.net("4020", "credit")), (0, 50000, 50000))
        self.journal_ok()
        cur = shifts.current(self.e.conn, self.cash["id"])
        self.assertEqual(
            (cur["expected_cash"], cur["sales"]["pos"]),
            (0, 50000),
            "the shift totals follow the corrected method"
        )
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) c FROM audit_log WHERE action='seat.method_fixed'"
            ).fetchone()["c"],
            1
        )
        shifts.close(self.e.conn, self.e.cfg, self.cash, 0)
        with self.assertRaises(seats.SeatError) as cm:
            seats.fix_method(self.e.conn, self.e.cfg, s["id"], mgr, "transfer", "دیر")
        self.assertIn("بسته شده", str(cm.exception))
        self.assertEqual(
            self.e.conn.execute("SELECT paid_with FROM seat_sessions").fetchone()["paid_with"],
            "pos",
            "a closed shift never changes"
        )
    def test_the_pages_obey_the_roles(self):
        c = self.e.client()
        c.staff_login("cash")
        s = self.ended_late()
        c.staff_login("cash")
        self.assertIn("اصلاح ساعت خروج", c.get("/admin/seats").get_data(as_text=True))
        c.post(f"/admin/seats/{s['id']}/reprice", {"ended": "۱۳:۳۰", "reason": "اشتباه"}, page="/admin/seats")
        self.assertEqual(
            self.e.conn.execute("SELECT amount FROM seat_sessions").fetchone()["amount"],
            40000,
            "Persian digits through the form too"
        )
        c.post(f"/admin/seats/{s['id']}/pay", {"method": "cash"}, page="/admin/seats")
        self.assertEqual(
            c.post(
                f"/admin/seats/{s['id']}/fix-method", {"method": "pos", "reason": "x"}, page="/admin/seats"
            ).status_code,
            403,
            "only a manager"
        )
        self.assertNotIn("اصلاح روش", c.get("/admin/seats").get_data(as_text=True))
        m = self.e.client()
        m.staff_login("mgr")
        self.assertIn("اصلاح روش", m.get("/admin/seats").get_data(as_text=True))
        m.post(
            f"/admin/seats/{s['id']}/fix-method",
            {"method": "pos", "reason": "کارتخوان بود"},
            page="/admin/seats"
        )
        self.assertEqual(
            self.e.conn.execute("SELECT paid_with FROM seat_sessions").fetchone()["paid_with"], "pos"
        )

class TestTwoCashDesks(Base):
    def test_two_desks_cannot_both_see_free_for_the_last_place(self):
        import threading
        from wifiyar import db
        self.e.conn.execute("UPDATE resources SET capacity=1 WHERE id=?", (self.table,))
        out = []
        gate = threading.Barrier(2)
        def desk(n):
            conn = db.connect(self.e.cfg.DB_PATH)
            try:
                gate.wait()
                try:
                    seats.start(
                        conn,
                        self.e.cfg,
                        resource_id=self.table,
                        people=1,
                        name=f"d{n}",
                        phone="",
                        note="",
                        staff=conn.execute("SELECT * FROM staff WHERE username='cash'").fetchone(),
                        force=True
                    )
                    out.append("ok")
                except seats.SeatError:
                    out.append("warned")
            finally:
                conn.close()
        ts = [threading.Thread(target=desk, args=(i,)) for i in (1, 2)]
        [t.start() for t in ts]
        [t.join(30) for t in ts]
        self.assertEqual(sorted(out), ["ok", "warned"])
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) c FROM seat_sessions").fetchone()["c"], 1)

class TestOnlineBookingSeesSeatedCustomers(Base):
    def booking(self, code="room"):
        from wifiyar import settings
        settings.set_many(self.e.conn, {"min_notice_minutes": 0})   # these tests book within the hour
        d = util.now().astimezone(__import__("zoneinfo").ZoneInfo(self.e.cfg.TIMEZONE)).date().isoformat()
        return self.e.client().jpost(
            "/api/v1/public/reservations",
            {
                "name": "x",
                "phone": "09121234567",
                "resource": code,
                "start": f"{d}T13:00",
                "hours": 1,
                "people": 1
            },
            csrf=False
        )
    def test_somebody_sitting_in_a_bookable_room_fills_it_for_the_website_for_a_while(self):
        from wifiyar.services import reservations
        now = util.now()
        self.assertEqual(
            reservations._concurrent(
                self.e.conn, self.room, now, now + __import__("datetime").timedelta(minutes=30)
            ),
            []
        )
        # 30 minutes ago
        s, _ = seats.start(
            self.e.conn,
            self.e.cfg,
            resource_id=self.room,
            people=1,
            name="x",
            phone="",
            note="",
            staff=self.cash,
            started_hm="12:00"
        )
        rows = reservations._concurrent(
            self.e.conn, self.room, now, now + __import__("datetime").timedelta(minutes=30)
        )
        self.assertEqual([(r[2]) for r in rows], [2], "a whole room: all its capacity")
        r = self.booking()
        self.assertIn(r.status_code, (409, 422), r.get_data(as_text=True))
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) c FROM reservations").fetchone()["c"], 0)
        self.stop(s)
        self.assertEqual(
            reservations._concurrent(
                self.e.conn, self.room, now, now + __import__("datetime").timedelta(minutes=30)
            ),
            [],
            "the place is free again the moment they leave"
        )
        self.assertEqual(self.booking().status_code, 201)
    def test_walk_in_only_places_and_the_off_switch_never_block(self):
        from wifiyar import settings as S
        from wifiyar.services import reservations
        from datetime import timedelta
        self.e.conn.execute("UPDATE resources SET walkin_only=1 WHERE id=?", (self.table,))
        seats.start(
            self.e.conn,
            self.e.cfg,
            resource_id=self.table,
            people=1,
            name="x",
            phone="",
            note="",
            staff=self.cash
        )
        now = util.now()
        self.assertEqual(
            reservations._concurrent(self.e.conn, self.table, now, now + timedelta(minutes=30)), []
        )
        seats.start(
            self.e.conn,
            self.e.cfg,
            resource_id=self.room,
            people=1,
            name="y",
            phone="",
            note="",
            staff=self.cash
        )
        S.set_many(self.e.conn, {"seat_block_minutes": 0}, "t")
        self.assertEqual(
            reservations._concurrent(self.e.conn, self.room, now, now + timedelta(minutes=30)), []
        )
    def test_live_occupancy_rejects_a_second_room_session(self):
        seats.start(
            self.e.conn,
            self.e.cfg,
            resource_id=self.room,
            people=1,
            name="x",
            phone="",
            note="",
            staff=self.cash
        )
        with self.assertRaises(seats.SeatError) as cm:
            seats.start(
                self.e.conn,
                self.e.cfg,
                resource_id=self.room,
                people=1,
                name="z",
                phone="",
                note="",
                staff=self.cash
            )
        self.assertIn("اشغال است", str(cm.exception))

class TestBranches(Base):
    def setUp(self):
        super().setUp()
        c = self.e.conn
        now = util.iso()
        self.b2 = c.execute(
            "INSERT INTO branches(code,name,created_at) VALUES('b2','شعبه ۲',?)", (now,)
        ).lastrowid
        self.b1 = c.execute(
            "SELECT id FROM branches WHERE id<>? ORDER BY id LIMIT 1", (self.b2,)
        ).fetchone()["id"]
        self.e.add_staff("c1", "cashier", branch_id=self.b1)
        self.e.add_staff("c2", "cashier", branch_id=self.b2)
        # the table stays shared
        c.execute("UPDATE resources SET branch_id=? WHERE id=?", (self.b1, self.seat))
        c.execute("UPDATE resources SET branch_id=? WHERE id=?", (self.b2, self.room))
        self.s1 = self.row("c1")
        self.s2 = self.row("c2")
    def desk(self, who):
        c = self.e.client()
        c.staff_login(who)
        return c
    def test_each_branch_sees_only_its_own_places_and_people(self):
        a, _ = seats.start(
            self.e.conn,
            self.e.cfg,
            resource_id=self.seat,
            people=1,
            name="مشتری‌شعبه‌یک",
            phone="",
            note="",
            staff=self.s1
        )
        self.assertEqual(a["branch_id"], self.b1)
        one, two, owner = self.desk("c1"), self.desk("c2"), self.desk("own")
        p1 = one.get("/admin/seats").get_data(as_text=True)
        p2 = two.get("/admin/seats").get_data(as_text=True)
        self.assertIn("مشتری‌شعبه‌یک", p1)
        self.assertNotIn("مشتری‌شعبه‌یک", p2)
        self.assertIn(
            "مشتری‌شعبه‌یک",
            owner.get("/admin/seats/fragment").get_data(as_text=True),
            "an owner of no branch sees everything"
        )
        self.assertIn("صندلی میز وسط", p1)
        self.assertNotIn("صندلی میز وسط", p2, "another branch's place is not offered")
        self.assertIn("میز وسط (کامل)", p2, "a shared place is offered to everybody")
        self.assertIn("اتاق ۱", p2)
        self.assertNotIn("اتاق ۱", p1)
    def test_another_branch_cannot_touch_it_by_guessing_the_address(self):
        a, _ = seats.start(
            self.e.conn,
            self.e.cfg,
            resource_id=self.seat,
            people=1,
            name="x",
            phone="",
            note="",
            staff=self.s1
        )
        self.e.clock.advance(3600)
        two = self.desk("c2")
        for path, data in (
            (f"/admin/seats/{a['id']}/stop", {}),
            (f"/admin/seats/{a['id']}/cancel", {"reason": "x"}),
            (f"/admin/seats/{a['id']}/pay", {"method": "cash"})
        ):
            self.assertEqual(two.post(path, data, page="/admin/seats").status_code, 404, path)
        self.assertEqual(two.get(f"/admin/seats/{a['id']}/receipt").status_code, 404)
        self.assertEqual(
            self.e.conn.execute("SELECT status FROM seat_sessions").fetchone()["status"], "active"
        )
        # not his place
        with self.assertRaises(seats.SeatError):
            seats.start(
                self.e.conn,
                self.e.cfg,
                resource_id=self.seat,
                people=1,
                name="y",
                phone="",
                note="",
                staff=self.s2
            )
        self.assertEqual(
            self.desk("c1").post(f"/admin/seats/{a['id']}/stop", {}, page="/admin/seats").status_code, 302
        )


class TestPages(Base):
    def client(self, who):
        c = self.e.client()
        c.staff_login(who)
        return c
    def test_cashier_runs_the_whole_flow_from_the_page(self):
        c = self.client("cash")
        page = c.get("/admin/seats").get_data(as_text=True)
        self.assertIn("صندلی میز وسط", page)
        self.assertIn("میز وسط (کامل)", page)
        c.post(
            "/admin/seats/start",
            {
                "resource": self.seat,
                "people": "2",
                "name": "مریم",
                "phone": "",
                "note": "",
                "idem": "p1",
                "started": ""
            },
            page="/admin/seats"
        )
        s = self.e.conn.execute("SELECT * FROM seat_sessions").fetchone()
        self.assertEqual((s["status"], s["people"], s["name"]), ("active", 2, "مریم"))
        # an hour idle: the staff session timed out (the live page's polling keeps it alive in real use)
        self.assertIn("مریم", c.get("/admin/seats/fragment").get_data(as_text=True))
        self.e.clock.advance(3900)
        c.staff_login("cash")
        c.post(f"/admin/seats/{s['id']}/stop", {}, page="/admin/seats")
        s = self.e.conn.execute("SELECT * FROM seat_sessions").fetchone()
        self.assertEqual((s["status"], s["amount"]), ("ended", 80000))
        big = c.get("/admin/seats").get_data(as_text=True)
        self.assertIn("80,000", big)
        self.assertIn("/receipt", big)
        rec = c.get(f"/admin/seats/{s['id']}/receipt")
        self.assertEqual(rec.status_code, 200)
        self.assertIn("80,000", rec.get_data(as_text=True))
        c.post(f"/admin/seats/{s['id']}/pay", {"method": "cash"}, page="/admin/seats")
        self.assertEqual(self.e.conn.execute("SELECT status FROM seat_sessions").fetchone()["status"], "paid")
        self.assertEqual(self.net("1100"), 80000)
        self.assertNotIn(
            "مریم", c.get("/admin/seats/fragment").get_data(as_text=True), "paid sessions leave the live list"
        )
    def test_support_and_anonymous_have_no_access(self):
        self.assertEqual(self.client("sup").get("/admin/seats").status_code, 403)
        self.assertEqual(self.e.client().get("/admin/seats").status_code, 302)
        self.assertEqual(
            self.client("sup").post(
                "/admin/seats/start", {"resource": self.seat, "people": "1"}, page="/admin/seats"
            ).status_code,
            403
        )
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) c FROM seat_sessions").fetchone()["c"], 0)
    def test_the_cancel_button_obeys_the_role(self):
        c = self.client("cash")
        self.go(self.seat, minutes=30)
        sid = self.e.conn.execute("SELECT id FROM seat_sessions").fetchone()["id"]
        c.staff_login("cash")
        c.post(f"/admin/seats/{sid}/cancel", {"reason": "x"}, page="/admin/seats")
        self.assertEqual(
            self.e.conn.execute("SELECT status FROM seat_sessions").fetchone()["status"],
            "active",
            "a cashier cannot"
        )
        m = self.client("mgr")
        m.post(f"/admin/seats/{sid}/cancel", {"reason": "مشتری نیامد"}, page="/admin/seats")
        self.assertEqual(
            self.e.conn.execute("SELECT status FROM seat_sessions").fetchone()["status"], "cancelled"
        )
    def test_the_menu_has_the_link_for_cashiers(self):
        self.assertIn('href="/admin/seats"', self.client("cash").get("/admin/").get_data(as_text=True))

if __name__ == "__main__":
    unittest.main()
