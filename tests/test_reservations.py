"""Online reservations: capacity under concurrency, policies as data, Telegram notification + button, fees, expiry - all through the real API."""
import random
import threading, unittest
from datetime import (
    datetime as _OccupancyDateTime,
    timedelta as _OccupancyTimedelta,
    timezone as _OccupancyTimezone,
)
from datetime import timedelta
from zoneinfo import ZoneInfo
from tests.support.web import WebEnv
from tests.support.fake_telegram import FakeTelegram
from wifiyar import util, settings
from wifiyar.services import reservations as resv, tab, ledger
from wifiyar.services.reservations import _usage_by_slots, _used_at

CHAT = "-1001"
class Base(unittest.TestCase):
    def setUp(self):
        self.tg = FakeTelegram()
        self.e = WebEnv(
            gateway=False, TELEGRAM_TOKEN="TKN", TELEGRAM_CHAT_IDS=CHAT, TELEGRAM_API_BASE=self.tg.url
        )
        own_id = self.e.add_staff("own", "owner")
        self.e.cfg.TELEGRAM_STAFF_MAP = f"7001:{own_id}"
        self.e.add_staff("cash", "cashier")
        self.e.add_staff("sup", "support")
        self.o = self.e.client()
        self.o.staff_login("own")
        self.r1 = self.res("میز ۱", 1, 40000)
        self.r2 = self.res("میز مشترک", 2, 20000, per_person=1)
        self.key = self.o.jpost(
            "/api/v1/api-keys",
            {
                "name": "site",
                "scopes": [
                    "reservations:read",
                    "reservations:write",
                    "customers:write",
                    "settings:read",
                    "settings:write",
                    "plans:write",
                    "accounting:read",
                    "accounting:write"
                ]
            }
        ).get_json()["data"]["api_key"]
        self.H = {"Authorization": f"Bearer {self.key}"}
        self.site = self.e.client()
        self.aid = self.signup("09121234000")
    def tearDown(self):
        self.e.close()
        self.tg.close()
    def res(self, name, cap, price, per_person=0):
        return self.e.conn.execute(
            "INSERT INTO resources(name,capacity,price_per_hour,per_person,created_at,updated_at) VALUES(?,?,?,?,?,?)",
            (name, cap, price, per_person, util.iso(), util.iso())
        ).lastrowid
    def signup(self, phone):
        return self.site.jpost(
            "/api/v1/customers/register",
            {"name": "علی", "phone": phone, "password": "customer-pass-1"},
            headers=self.H
        ).get_json()["data"]["id"]
    def at(self, hour, minute=0, days=1):
        d = util.now().astimezone(ZoneInfo(self.e.cfg.TIMEZONE)).date() + timedelta(days=days)
        return f"{d.isoformat()}T{hour:02d}:{minute:02d}"
    def book(self, rid, start, hours=1, people=1, aid=None, key=None, **kw):
        h = dict(self.H)
        h.update({"Idempotency-Key": key} if key else {})
        return self.site.jpost(
            "/api/v1/reservations",
            {
                "account_id": aid or self.aid,
                "resource_id": rid,
                "start": start,
                "hours": hours,
                "people": people,
                **kw
            },
            headers=h
        )
    def rows(self):
        return self.e.conn.execute("SELECT * FROM reservations ORDER BY id").fetchall()
    def bot(self):
        self.e.worker.fast_tick()
        return self.tg.sent()

class TestBookingAndTelegram(Base):
    def test_site_booking_notifies_cashier_and_button_confirms(self):
        r = self.book(self.r1, self.at(10))
        self.assertEqual(r.status_code, 201)
        d = r.get_json()["data"]
        self.assertEqual((d["status"], d["amount"]), ("pending", 40000))
        sent = self.bot()
        self.assertEqual(len(sent), 1)
        self.assertIn("رزرو جدید", sent[0]["text"])
        self.assertIn("میز ۱", sent[0]["text"])
        self.assertEqual(sent[0]["chat_id"], CHAT)
        btn = sent[0]["reply_markup"]["inline_keyboard"][0]
        self.assertEqual([b["text"] for b in btn], ["✅ تأیید", "❌ رد"])
        self.tg.press("-999", btn[0]["callback_data"])
        self.e.worker.fast_tick()
        self.assertEqual(self.rows()[0]["status"], "pending", "button from a foreign chat is ignored")
        self.tg.press(CHAT, btn[0]["callback_data"], uid_from=7001)
        self.e.worker.fast_tick()
        row = self.rows()[0]
        self.assertEqual((row["status"], row["decided_via"]), ("confirmed", "telegram"))
        self.assertTrue(
            self.e.conn.execute(
                "SELECT 1 FROM audit_log WHERE action='reservation.confirmed' AND actor_type='telegram' AND actor_name='own'"
            ).fetchone(),
            "audited under the staff account, not the Telegram display name"
        )
        self.assertIsNotNone(self.rows()[0]["decided_by"])
        self.tg.press(CHAT, btn[1]["callback_data"], uid_from=7001)
        self.e.worker.fast_tick()
        self.assertEqual(
            self.rows()[0]["status"], "confirmed", "a late 'reject' press cannot flip a confirmed reservation"
        )
        self.assertIn("answerCallbackQuery", [m for m, b in self.tg.calls])
        self.assertTrue(
            any(
                "قبلاً انجام شده" in (b.get("text") or "") for m,
                b in self.tg.calls if m == "answerCallbackQuery"
            )
        )

    def test_reject_button_and_panel_agree(self):
        self.book(self.r1, self.at(10))
        self.bot()
        self.tg.press(CHAT, f"rv:{self.rows()[0]['public_id']}:no", uid_from=7001)
        self.e.worker.fast_tick()
        self.assertEqual(self.rows()[0]["status"], "rejected")
        c = self.e.client()
        c.staff_login("cash")
        self.book(self.r1, self.at(10))
        rid = self.rows()[1]["id"]
        self.assertEqual(
            c.post(f"/admin/reservations/{rid}/confirm", {}, page="/admin/reservations").status_code, 302
        )
        self.assertEqual(self.rows()[1]["status"], "confirmed")
        c.post(f"/admin/reservations/{rid}/confirm", {}, page="/admin/reservations")
        self.assertEqual(self.rows()[1]["decided_via"], "panel")

    def test_notification_survives_telegram_outage(self):
        self.tg.fail_send = 1
        self.book(self.r1, self.at(10))
        self.e.worker.fast_tick()
        self.assertEqual(
            self.e.conn.execute("SELECT status,attempts FROM notify_outbox").fetchone()["status"], "pending"
        )
        self.e.clock.advance(60)
        self.e.worker.fast_tick()
        self.assertEqual(self.e.conn.execute("SELECT status FROM notify_outbox").fetchone()["status"], "sent")

    def test_idempotent_booking_and_auto_confirm_policy(self):
        a = self.book(self.r1, self.at(10), key="K1")
        b = self.book(self.r1, self.at(10), key="K1")
        self.assertEqual((a.status_code, b.status_code, b.get_json()["data"]["replayed"]), (201, 200, True))
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(
            self.book(self.r1, self.at(12), key="K1").status_code, 422, "same key, different request"
        )
        self.site.jpost("/api/v1/settings", {"auto_confirm": 1}, method="put", headers=self.H)
        d = self.book(self.r2, self.at(14)).get_json()["data"]
        self.assertEqual(d["status"], "confirmed")

class TestCapacityAndRules(Base):
    def test_slot_level_capacity(self):
        self.assertEqual(self.book(self.r1, self.at(10), 1).status_code, 201)
        self.assertEqual(self.book(self.r1, self.at(11), 1).status_code, 201)
        self.assertEqual(self.book(self.r1, self.at(10), 2).status_code, 422, "overlaps both")
        self.assertEqual(self.book(self.r1, self.at(12), 1).status_code, 201, "back-to-back is fine")
        self.assertEqual(self.book(self.r2, self.at(10), 1, people=2).status_code, 201)
        self.assertEqual(self.book(self.r2, self.at(10), 1, people=1).status_code, 422)
        self.assertEqual(self.book(self.r2, self.at(10), 1, people=3).status_code, 422)
        self.assertEqual(self.rows()[3]["amount"], 40000, "per-person pricing: 2 people x 20000 x 1h")
        self.assertEqual(
            self.book(self.r1, self.at(10), 1, aid=self.signup("09121234001")).get_json()["error"]["code"],
            "reservation_failed"
        )

    def test_cancelled_or_rejected_free_the_seat(self):
        self.book(self.r1, self.at(10))
        rid = self.rows()[0]["id"]
        self.assertEqual(self.book(self.r1, self.at(10)).status_code, 422)
        self.assertEqual(
            self.site.jpost(f"/api/v1/reservations/{rid}/reject", {}, headers=self.H).status_code, 200
        )
        self.assertEqual(self.book(self.r1, self.at(10)).status_code, 201)

    def test_no_double_booking_under_concurrency(self):
        results = []
        aids = [self.signup(f"0912555{i:04d}") for i in range(8)]
        def go(a):
            results.append(
                self.e.client().jpost(
                    "/api/v1/reservations",
                    {"account_id": a, "resource_id": self.r1, "start": self.at(15), "hours": 1},
                    headers=self.H
                ).status_code
            )
        ts = [threading.Thread(target=go, args=(a,)) for a in aids]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(sorted(results).count(201), 1, results)
        self.assertEqual(len(self.rows()), 1)

    def test_policy_validation(self):
        bad = {
            "past": self.at(10, days=-1),
            "not on a slot": self.at(10, 15),
            "before opening": self.at(6),
            "after closing": self.at(22, 30),
            "too far": self.at(10, days=60)
        }
        for name, st in bad.items():
            self.assertEqual(self.book(self.r1, st, 1).status_code, 422, name)
        self.assertEqual(self.book(self.r1, self.at(10), 0.5).status_code, 422, "below the 1h minimum")
        self.assertEqual(self.book(self.r1, self.at(10), 9).status_code, 422, "above max hours")
        self.assertEqual(self.book(self.r1, "garbage").status_code, 422)
        # an unknown customer answers like another branch's: 404, so ids cannot be probed (since 3.0.1)
        self.assertEqual(self.book(self.r1, self.at(10), 1, aid=99999).status_code, 404)

    def test_availability_for_the_website_calendar(self):
        self.book(self.r2, self.at(10), 1, people=1)
        d = self.e.client().get(
            f"/api/v1/public/availability?resource_id={self.r2}&date={self.at(10).split('T')[0]}"
        ).get_json()["data"]
        by = {s["local"]: s["free"] for s in d["slots"]}
        self.assertEqual((by["10:00"], by["10:30"], by["11:00"], by["11:30"]), (1, 1, 2, 2))
        self.assertEqual(d["slots"][0]["local"], "10:00")

class TestPoliciesAndMoney(Base):
    def confirm(self, rid):
        self.site.jpost(f"/api/v1/reservations/{rid}/confirm", {}, headers=self.H)
    def test_checkin_charges_the_tab_once_and_ledger_matches(self):
        self.site.jpost("/api/v1/settings", {"checkin_early_minutes": 100000}, method="put", headers=self.H)
        self.book(self.r1, self.at(10))
        rid = self.rows()[0]["id"]
        self.confirm(rid)
        self.assertEqual(
            self.site.jpost(f"/api/v1/reservations/{rid}/check-in", {}, headers=self.H).status_code, 200
        )
        self.assertEqual(
            self.site.jpost(f"/api/v1/reservations/{rid}/check-in", {}, headers=self.H).status_code, 409
        )
        self.assertEqual(
            (
                tab.balance(self.e.conn, self.aid),
                self.e.conn.execute("SELECT COUNT(*) n FROM charges").fetchone()["n"]
            ),
            (40000, 1)
        )
        self.assertEqual(
            sum(
                r["debit"] - r["credit"] for r in ledger.trial_balance(self.e.conn) if r["account"] == "1300"
            ),
            40000
        )
        self.assertEqual(self.e.conn.execute("SELECT kind FROM charges").fetchone()["kind"], "reservation")

    def test_late_cancel_fee_vs_free_cancel(self):
        self.site.jpost(
            "/api/v1/settings",
            {"cancel_late_fee_percent": 50},
            method="put",
            headers=self.H
        )
        tok = self.e.client().jpost(
            "/api/v1/customer/login", {"phone": "09121234000", "password": "customer-pass-1"}
        ).get_json()["data"]["access_token"]
        C = {"Authorization": f"Bearer {tok}"}
        cu = self.e.client()

        # A reservation created within the internal free window stays fee-free,
        # even when the customer cancels shortly before the visit starts.
        a = cu.jpost(
            "/api/v1/customer/reservations",
            {"resource_id": self.r1, "start": self.at(10), "hours": 1},
            headers=C
        )
        self.assertEqual(a.status_code, 201)
        pa = a.get_json()["data"]["public_id"]
        self.confirm(self.rows()[0]["id"])
        self.e.conn.execute(
            "UPDATE reservations SET created_at=? WHERE public_id=?",
            (util.iso(util.now() - timedelta(days=6)), pa)
        )
        self.e.clock.t = util.parse(self.rows()[0]["starts_at"]) - timedelta(minutes=30)
        self.assertEqual(
            cu.jpost(f"/api/v1/customer/reservations/{pa}/cancel", {}, headers=C).status_code, 200
        )
        self.assertEqual(tab.balance(self.e.conn, self.aid), 0, "recently created booking: no fee")

        # A reservation created outside the free window can incur the configured
        # fee even though its scheduled visit is still several days away.
        b = cu.jpost(
            "/api/v1/customer/reservations",
            {"resource_id": self.r1, "start": self.at(10, days=8), "hours": 1},
            headers=C
        )
        self.assertEqual(b.status_code, 201)
        pb = b.get_json()["data"]["public_id"]
        self.confirm(self.rows()[1]["id"])
        self.e.conn.execute(
            "UPDATE reservations SET created_at=? WHERE public_id=?",
            (util.iso(util.now() - timedelta(days=8)), pb)
        )
        self.assertEqual(
            cu.jpost(f"/api/v1/customer/reservations/{pb}/cancel", {}, headers=C).status_code, 200
        )
        self.assertEqual(tab.balance(self.e.conn, self.aid), 20000, "old booking: 50% fee")

        self.signup("09121234777")
        tok2 = self.e.client().jpost(
            "/api/v1/customer/login", {"phone": "09121234777", "password": "customer-pass-1"}
        ).get_json()["data"]["access_token"]
        self.assertEqual(
            self.e.client().jpost(
                f"/api/v1/customer/reservations/{pb}/cancel",
                {},
                headers={"Authorization": f"Bearer {tok2}"}
            ).status_code,
            422,
            "cannot touch someone else's reservation"
        )

    def test_system_cancel_of_confirmed_reservation_does_not_apply_customer_fee(self):
        self.site.jpost(
            "/api/v1/settings",
            {"cancel_late_fee_percent": 50},
            method="put",
            headers=self.H
        )
        self.book(self.r1, self.at(10))
        row = self.rows()[0]
        self.confirm(row["id"])
        current, changed = resv.decide(
            self.e.conn, self.e.cfg, row["id"], "cancel", via="system"
        )
        self.assertTrue(changed)
        self.assertEqual(current["status"], "cancelled")
        self.assertEqual(current["fee_amount"], 0)

    def test_sweep_expires_holds_marks_no_show_and_completes(self):
        self.site.jpost(
            "/api/v1/settings", {"noshow_fee_percent": 50, "hold_minutes": 30, "checkin_early_minutes": 100000},
            method="put",
            headers=self.H
        )
        self.book(self.r1, self.at(10))
        self.book(self.r2, self.at(10), people=1)
        self.book(self.r1, self.at(12))
        ids = [r["id"] for r in self.rows()]
        self.confirm(ids[1])
        self.confirm(ids[2])
        self.site.jpost(f"/api/v1/reservations/{ids[2]}/check-in", {}, headers=self.H)
        self.e.clock.advance(31 * 60)
        out = resv.sweep(self.e.conn, self.e.cfg)
        st = {r["id"]: r["status"] for r in self.rows()}
        self.assertEqual(st[ids[0]], "cancelled", "unconfirmed hold expired")
        self.assertEqual(out["expired"], 1)
        # fee 50% of 20000 + checked-in 40000
        self.e.clock.t = util.parse(self.rows()[1]["starts_at"]) + timedelta(minutes=31)
        resv.sweep(self.e.conn, self.e.cfg)
        self.assertEqual(self.rows()[1]["status"], "no_show")
        self.assertEqual(tab.balance(self.e.conn, self.aid), 10000 + 40000)
        self.e.clock.t = util.parse(self.rows()[2]["ends_at"]) + timedelta(minutes=1)
        resv.sweep(self.e.conn, self.e.cfg)
        self.assertEqual(self.rows()[2]["status"], "completed")

    def test_support_can_view_but_not_change_reservations(self):
        self.book(self.r1, self.at(10))
        s = self.e.client()
        s.staff_login("sup")
        self.assertEqual(s.get("/admin/reservations").status_code, 200)
        self.assertEqual(s.get("/api/v1/reservations").status_code, 200)
        filtered = s.get(f"/api/v1/reservations?status={self.rows()[0]['status']}")
        self.assertEqual(filtered.status_code, 200, filtered.get_data(as_text=True))
        self.assertEqual(len(filtered.get_json()["data"]), 1)
        self.assertEqual(s.jpost(f"/api/v1/reservations/{self.rows()[0]['id']}/confirm", {}).status_code, 403)
        c = self.e.client()
        c.staff_login("cash")
        c.post(
            "/admin/reservations/new",
            {
                "phone": "09123339999",
                "name": "تلفنی",
                "resource_id": self.r2,
                "date": self.at(16).split("T")[0],
                "time": "16:00",
                "hours": "2",
                "people": "2",
                "idem": "p1"
            },
            page="/admin/reservations"
        )
        row = self.rows()[-1]
        self.assertEqual((row["status"], row["source"], row["amount"]), ("confirmed", "cashier", 80000))


class TestReservationOccupancySweep(unittest.TestCase):
    def test_adjacent_and_overlapping_intervals_use_start_inclusive_end_exclusive_rules(self):
        base = _OccupancyDateTime(2026, 12, 20, tzinfo=_OccupancyTimezone.utc)
        rows = [
            (base, base + _OccupancyTimedelta(minutes=15), 2),
            (base + _OccupancyTimedelta(minutes=15), base + _OccupancyTimedelta(minutes=30), 3),
            (base + _OccupancyTimedelta(minutes=10), base + _OccupancyTimedelta(minutes=30), 4),
            (base + _OccupancyTimedelta(minutes=30), base + _OccupancyTimedelta(minutes=45), 5),
        ]
        instants = [base + _OccupancyTimedelta(minutes=m) for m in (0, 10, 15, 29, 30, 45)]
        self.assertEqual(_usage_by_slots(rows, instants), [2, 6, 7, 7, 5, 0])

    def test_randomized_results_match_reference_scan(self):
        rng = random.Random(20261220)
        base = _OccupancyDateTime(2026, 12, 20, tzinfo=_OccupancyTimezone.utc)
        rows = []
        for _ in range(750):
            start = base + _OccupancyTimedelta(minutes=rng.randint(-90, 720))
            end = start + _OccupancyTimedelta(minutes=rng.randint(1, 240))
            rows.append((start, end, rng.randint(1, 12)))
        instants = [base + _OccupancyTimedelta(minutes=5 * i) for i in range(145)]
        expected = [
            sum(people for start, end, people in rows if start <= instant < end)
            for instant in instants
        ]
        self.assertEqual(_usage_by_slots(rows, instants), expected)

    def test_instants_in_any_order_keep_the_callers_order(self):
        rnd = random.Random(11)
        base = _OccupancyDateTime(2026, 12, 20, tzinfo=_OccupancyTimezone.utc)
        for _ in range(500):
            rows = []
            for _ in range(rnd.randint(0, 10)):
                start = base + _OccupancyTimedelta(minutes=15 * rnd.randint(0, 20))
                rows.append(
                (
                    start,
                    start + _OccupancyTimedelta(minutes=15 * rnd.randint(0, 6)),
                    rnd.randint(0, 4)
                )
            )
            instants = [
                base + _OccupancyTimedelta(minutes=15 * rnd.randint(-2, 26))
                for _ in range(rnd.randint(0, 15))
            ]
            self.assertEqual(_usage_by_slots(rows, instants), [_used_at(rows, t) for t in instants])

    def test_empty_rows_and_empty_instants(self):
        base = _OccupancyDateTime(2026, 12, 20, tzinfo=_OccupancyTimezone.utc)
        instants = [base, base + _OccupancyTimedelta(minutes=15)]
        self.assertEqual(_usage_by_slots([], instants), [0, 0])
        self.assertEqual(_usage_by_slots([(base, base + _OccupancyTimedelta(minutes=15), 1)], []), [])

    def test_zero_length_interval_never_occupies_a_slot(self):
        base = _OccupancyDateTime(2026, 12, 20, tzinfo=_OccupancyTimezone.utc)
        rows = [(base, base, 9), (base, base + _OccupancyTimedelta(minutes=15), 2)]
        self.assertEqual(_usage_by_slots(rows, [base, base + _OccupancyTimedelta(minutes=15)]), [2, 0])


if __name__ == "__main__":
    unittest.main()
