"""What the café-pi website needs: peak-aware server-side prices, whole-table event booking, floor-plan summary, guest requests with abuse limits, CORS."""
import unittest
from datetime import timedelta
from zoneinfo import ZoneInfo
from tests.support.web import WebEnv
from tests.support.fake_telegram import FakeTelegram
from wifiyar import util, cli, settings, security
from wifiyar.services import pricing, reservations as resv, seats as seat_svc

ORIGIN = "https://cafepi.example"
class Base(unittest.TestCase):
    def setUp(self):
        self.tg = FakeTelegram()
        self.e = WebEnv(
            gateway=False,
            SITE_ORIGINS=ORIGIN,
            TELEGRAM_TOKEN="TKN",
            TELEGRAM_CHAT_IDS="-1001",
            TELEGRAM_API_BASE=self.tg.url
        )
        cli.seed_pi_cafe(self.e.conn)
        own_id = self.e.add_staff("own", "owner")
        self.e.cfg.TELEGRAM_STAFF_MAP = f"7001:{own_id}"
        self.o = self.e.client()
        self.o.staff_login("own")
        self.key = self.o.jpost(
            "/api/v1/api-keys",
            {
                "name": "site",
                "scopes": ["reservations:write", "reservations:read", "settings:write", "customers:write"]
            }
        ).get_json()["data"]["api_key"]
        self.H = {"Authorization": f"Bearer {self.key}"}
        self.site = self.e.client()
    def tearDown(self):
        self.e.close()
        self.tg.close()
    def at(self, h, m=0, days=1):
        d = util.now().astimezone(ZoneInfo(self.e.cfg.TIMEZONE)).date() + timedelta(days=days)
        return f"{d.isoformat()}T{h:02d}:{m:02d}"
    def quote(self, res, start, hours, people=1, seats=None):
        suffix = f"&people={people}" + ("&seats=" + ",".join(map(str, seats)) if seats else "")
        return self.site.get(
            f"/api/v1/public/quote?resource={res}&start={start}&hours={hours}{suffix}"
        ).get_json()["data"]
    def guest(self, **kw):
        b = {
            "name": "سارا",
            "phone": "09121234567",
            "resource": "s6",
            "start": self.at(18),
            "hours": 2,
            "people": 2
        }
        b.update(kw)
        return self.site.jpost("/api/v1/public/reservations", b, csrf=False, headers=kw.pop("headers", None))
    def rows(self):
        return self.e.conn.execute("SELECT * FROM reservations ORDER BY id").fetchall()
    def _acct(self, phone="09121110000"):
        return self.site.jpost(
            "/api/v1/customers/register",
            {"name": "x", "phone": phone},
            headers=self.H
        ).get_json()["data"]["id"]

class TestPricing(Base):
    def test_bulk_calendar_reads_match_single_resource_reads(self):
        aid = self._acct()
        start = self.at(10)
        created = self.site.jpost(
            "/api/v1/reservations",
            {"account_id": aid, "resource_id": "s6", "start": start, "hours": 1},
            headers=self.H
        )
        self.assertEqual(created.status_code, 201, created.get_json())
        settings.set_many(self.e.conn, {"seat_block_minutes": 30})
        rid = self.e.conn.execute("SELECT id FROM resources WHERE code='s1'").fetchone()["id"]
        self.e.conn.execute(
            "INSERT INTO seat_sessions(public_id,resource_id,people,status,started_at,created_at) "
            "VALUES(?,?,1,'active',?,?)",
            ("seat-batch-test", rid, util.iso(util.now()), util.iso())
        )
        resources = self.e.conn.execute(
            "SELECT id FROM resources WHERE active=1 AND walkin_only=0 ORDER BY sort_order,id"
        ).fetchall()
        ids = [row["id"] for row in resources]
        lo = resv.parse_start(self.e.cfg, start)
        hi = lo + timedelta(hours=1)
        expected = {
            resource_id: resv._concurrent(self.e.conn, resource_id, lo, hi)
            for resource_id in ids
        }
        actual = resv._concurrent_many(self.e.conn, ids, lo, hi)
        self.assertEqual(actual, expected)
        bulk_rules = pricing.load_many(self.e.conn, ids)
        for resource_id in ids:
            self.assertEqual(
                [dict(row) for row in bulk_rules[resource_id]],
                [dict(row) for row in pricing.load(self.e.conn, resource_id)]
            )

    def test_day_summary_matches_single_space_availability_and_batches_reads(self):
        day = self.at(10).split("T")[0]
        aid = self._acct()
        for code, hour in (("s4", 10), ("s1", 12)):
            response = self.site.jpost(
                "/api/v1/reservations",
                {"account_id": aid, "resource_id": code, "start": self.at(hour), "hours": 1},
                headers=self.H
            )
            self.assertEqual(response.status_code, 201, response.get_json())
        settings.set_many(self.e.conn, {"seat_block_minutes": 30})
        resources = self.e.conn.execute(
            "SELECT * FROM resources WHERE active=1 AND walkin_only=0 ORDER BY sort_order,id"
        ).fetchall()
        expected = []
        for resource in resources:
            data = resv.availability(self.e.conn, self.e.cfg, resource["id"], day)
            need = resource["capacity"] if resource["whole_only"] else 1
            usable = [slot for slot in data["slots"] if slot["start"] and slot["free"] >= need]
            total = data["slots"]
            past = sum(
                1 for slot in total if slot["free"] == 0
                and util.parse(slot["start"].replace("Z", "").split(".")[0] + "Z") <= util.now()
            )
            counted = len(total) - past
            expected.append({
                "id": resource["id"],
                "code": resource["code"],
                "name": resource["name"],
                "free_slots": len(usable),
                "total_slots": counted,
                "status": "full" if counted and not usable
                else ("free" if len(usable) == counted else "partial")
            })
        statements = []
        self.e.conn.set_trace_callback(statements.append)
        try:
            actual = resv.day_summary(self.e.conn, self.e.cfg, day)
        finally:
            self.e.conn.set_trace_callback(None)
        self.assertEqual(actual, expected)
        self.assertEqual(
            sum("FROM reservations r JOIN resources s" in sql for sql in statements),
            1,
            "all reservation occupancy is fetched once"
        )
        self.assertEqual(
            sum("FROM seat_sessions s JOIN resources r" in sql for sql in statements),
            1,
            "all active seated customers are fetched once"
        )

    def test_day_grid_uses_batched_occupancy_and_pricing_queries(self):
        day = self.at(10).split("T")[0]
        statements = []
        self.e.conn.set_trace_callback(statements.append)
        try:
            grid = resv.day_grid(self.e.conn, self.e.cfg, day)
        finally:
            self.e.conn.set_trace_callback(None)
        self.assertEqual(len(grid["resources"]), 7)
        self.assertEqual(
            sum("FROM reservations r JOIN resources s" in sql for sql in statements),
            1,
            "all reservation occupancy is fetched in one query"
        )
        self.assertEqual(
            sum("FROM seat_sessions s JOIN resources r" in sql for sql in statements),
            1,
            "all active seated customers are fetched in one query"
        )
        self.assertEqual(
            sum("FROM price_rules" in sql for sql in statements),
            1,
            "all pricing rules are fetched in one query"
        )

    def test_peak_pricing_per_slot_and_per_space(self):
        self.assertEqual(self.quote("s6", self.at(17), 2)["amount"], 250000 + 350000)
        self.assertEqual(self.quote("s6", self.at(18), 2)["amount"], 700000)
        self.assertEqual(self.quote("s6", self.at(17, 30), 1.5)["amount"], 125000 + 350000)
        self.assertEqual(
            self.quote("s6", self.at(21), 1.5)["amount"], 350000 + 125000, "22:00 ends the peak window"
        )
        self.assertEqual(self.quote("s6", self.at(10), 2)["amount"], 500000)
        self.assertEqual(self.quote("s1", self.at(18), 2)["amount"], 660000, "each space has its own tariff")
        self.assertEqual(self.quote("s3", self.at(18), 2)["amount"], 440000)
        self.assertEqual(self.quote("s6", self.at(18), 2)["peak_minutes"], 120)
        q = self.quote(1, self.at(10), 1)
        self.assertTrue(q["valid"])
        self.assertEqual(q["resource"]["code"], "s1", "numeric id and code are interchangeable")

    def test_quote_explains_why_a_request_is_invalid(self):
        for res, start, why in (
            ("s6", self.at(10, days=-1), "آینده"),
            ("s6", self.at(6), "ساعت کاری"),
            ("s6", self.at(10, 10), "مضرب"),
            ("nope", self.at(10), "پیدا نشد"),
            ("s6", self.at(10, days=99), "آینده")
        ):
            q = self.quote(res, start, 1.0 if res != "s6" or "10" not in start else 1)
            self.assertFalse(q["valid"], (res, start))
            self.assertIn(why, q["reason"])
        self.assertFalse(
            self.site.get(
                "/api/v1/public/quote?resource=r1&start=garbage&hours=1"
            ).get_json()["data"]["valid"]
        )

    def test_overnight_window_rule(self):
        self.o.jpost("/api/v1/settings", {"close_time": "23:59"}, method="put")
        rid = self.e.conn.execute("SELECT id FROM resources WHERE code='s5'").fetchone()["id"]
        self.e.conn.execute("DELETE FROM price_rules WHERE resource_id=?", (rid,))
        self.e.conn.execute(
            "INSERT INTO price_rules(resource_id,from_time,to_time,mode,value,created_at,updated_at) VALUES(?,'22:00','02:00','price',400000,'t','t')",
            (rid,)
        )
        self.assertEqual(
            self.quote("s5", self.at(21, 30), 1.5)["amount"],
            100000 + 400000,
            "21:30-22:00 base, 22:00-23:00 inside the overnight rule"
        )

    def test_price_edits_in_the_panel_reach_the_site_immediately(self):
        v0 = self.site.get("/api/v1/public/config").get_json()["data"]["version"]
        rid = self.e.conn.execute("SELECT id FROM resources WHERE code='s6'").fetchone()["id"]
        self.o.post(
            "/admin/resources",
            {
                "id": rid,
                "name": "اتاق ۱",
                "kind": "room",
                "capacity": "5",
                "price_per_hour": "300000",
                "code": "s6",
                "active": "on",
                "whole_only": "on"
            },
            page="/admin/resources"
        )
        self.o.post(
            "/admin/pricing",
            {
                "resource_id": rid,
                "days": list("0123456"),
                "from_time": "18:00",
                "to_time": "22:00",
                "mode": "price",
                "value": "500000",
                "name": "شلوغ"
            },
            page="/admin/pricing"
        )
        d = self.site.get("/api/v1/public/config").get_json()["data"]
        r1 = next(r for r in d["resources"] if r["code"] == "s6")
        self.assertEqual((r1["price_per_hour"], d["version"] > v0), (300000, True))
        self.assertEqual(self.quote("s6", self.at(18), 1)["amount"], 500000)
        self.assertTrue(
            any("۵۰۰٬۰۰۰" in x["text"] for x in d["price_rules"]),
            "the site can show the rules as plain sentences"
        )
        self.assertEqual(
            self.o.post(
                "/admin/pricing", {"days": ["1"], "mode": "price", "value": "-5"}, page="/admin/pricing"
            ).status_code,
            302
        )
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) n FROM price_rules WHERE value<0").fetchone()["n"],
            0,
            "invalid rule rejected"
        )

class TestGuestPhoneRateLimit(Base):
    def test_recent_booking_limit_uses_indexed_normalized_contact_phone(self):
        phone = "09121234567"
        # Keep successful requests outside the separate pending-request ceiling.
        # The hourly phone counter includes saved requests after cancellation.
        for day in range(1, 5):
            response = self.guest(
                phone=phone, start=self.at(10, days=day), hours=1
            )
            self.assertEqual(response.status_code, 201, response.get_json())
            self.e.conn.execute(
                "UPDATE reservations SET status='cancelled' WHERE id=("
                "SELECT id FROM reservations WHERE source='site' AND status='pending' "
                "AND contact_phone=? ORDER BY id DESC LIMIT 1)",
                (phone,)
            )

        # Emulate legacy international-format values that predate canonical storage.
        self.e.conn.execute(
            "UPDATE accounts SET phone=? WHERE phone=?",
            ("+989121234567", phone)
        )
        self.e.conn.execute(
            "UPDATE reservations SET contact_phone=? WHERE source='site' AND contact_phone=?",
            ("+989121234567", phone)
        )
        blocked = self.guest(
            phone=phone, start=self.at(10, days=5), hours=1
        )
        self.assertEqual(blocked.status_code, 429, blocked.get_json())
        self.assertEqual(blocked.get_json()["error"]["code"], "rate_limited")


class TestMiddleTableChairReservations(Base):
    def test_disabled_chair_mode_requires_all_thirteen_chairs_for_availability(self):
        start = self.at(10)
        booked = self.guest(resource="s7", start=start, hours=1, people=1,
                            seat_numbers=[1], phone="09121239991")
        self.assertEqual(booked.status_code, 201, booked.get_json())
        settings.set_many(self.e.conn, {"chair_booking_enabled": 0}, "owner")

        denied = self.quote("s7", start, 1, people=1, seats=[2])
        self.assertFalse(denied["valid"])
        day = start.split("T")[0]
        summary = self.site.get(f"/api/v1/public/availability/summary?date={day}").get_json()["data"]
        middle_summary = next(item for item in summary if item["code"] == "s7")
        self.assertEqual((middle_summary["free_slots"], middle_summary["total_slots"]), (23, 25))
        grid = self.site.get(f"/api/v1/public/day?date={day}").get_json()["data"]
        middle = next(item for item in grid["resources"] if item["code"] == "s7")
        self.assertEqual(middle["slots"][0]["state"], "taken")
        self.assertFalse(grid["chair_booking"])

    def test_cashier_reservation_form_uses_whole_table_when_chair_sales_are_disabled(self):
        settings.set_many(self.e.conn, {"chair_booking_enabled": 0}, "owner")
        page = self.o.get("/admin/reservations").get_data(as_text=True)
        self.assertIn("adminWholeTableOnlyNote", page)
        self.assertIn("فروش میز ۷ فقط به‌صورت کل میز", page)
        self.assertNotIn('name="seat_numbers"', page)
        rid = self.e.conn.execute("SELECT id FROM resources WHERE code='s7'").fetchone()["id"]
        day = self.at(18).split("T")[0]
        response = self.o.post("/admin/reservations/new", {
            "resource_id": str(rid), "date": day, "time": "18:00", "hours": "1",
            "people": "1", "phone": "09121239992", "name": "Cafe guest"
        }, page="/admin/reservations")
        self.assertEqual(response.status_code, 302)
        row = self.e.conn.execute(
            "SELECT id,people FROM reservations WHERE source='cashier' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        self.assertEqual(row["people"], 13)
        seats = [x["seat_no"] for x in self.e.conn.execute(
            "SELECT seat_no FROM reservation_seats WHERE reservation_id=? ORDER BY seat_no", (row["id"],)
        )]
        self.assertEqual(seats, list(range(1, 14)))

        rejected = self.o.post("/admin/reservations/new", {
            "resource_id": str(rid), "date": day, "time": "20:00", "hours": "1",
            "people": "1", "phone": "09121239993", "seat_numbers": ["1"]
        }, page="/admin/reservations")
        self.assertEqual(rejected.status_code, 302)
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) FROM reservations WHERE source='cashier'").fetchone()[0], 1
        )

    def test_middle_table_allows_exact_numbered_chairs_and_prevents_double_booking(self):
        settings.set_many(self.e.conn, {"chair_booking_enabled": 1})      # off by default: whole table only
        q = self.quote("s7", self.at(18), 3, people=2, seats=[1, 2])      # two chairs at the chair rate
        self.assertEqual((q["amount"], q["needs_approval"], q["seat_numbers"]), (2 * 3 * 60000, True, [1, 2]))
        every = self.quote("s7", self.at(18), 3, people=13, seats=range(1, 14))
        table = self.e.conn.execute("SELECT * FROM resources WHERE code='mid-table'").fetchone()
        cashier_start = resv.parse_start(self.e.cfg, self.at(18))
        cashier_amount, _ = seat_svc._price(self.e.conn, self.e.cfg, table, cashier_start, 180, 13)
        self.assertEqual(
            every["amount"], cashier_amount,
            "the online whole-table quote must use the exact same tariff calculation as the cashier"
        )
        self.assertTrue(q["available"])
        self.assertFalse(self.quote("s7", self.at(18), 3, people=2, seats=[1])["valid"])

        self.o.jpost("/api/v1/settings", {"auto_confirm": 1}, method="put")
        first = self.guest(resource="s7", start=self.at(18), hours=3, people=2,
                           seat_numbers=[1, 2], phone="09121112222")
        self.assertEqual(first.status_code, 201, first.get_json())
        created = first.get_json()["data"]
        self.assertEqual(
            (created["people"], created["seat_numbers"], created["status"]), (2, [1, 2], "pending")
        )

        tracked = self.site.get(
            f"/api/v1/public/reservations/{created['public_id']}?phone=09121112222"
        ).get_json()["data"]
        self.assertEqual(tracked["seat_numbers"], [1, 2], "the tracked ticket names the chairs")

        # Same chairs and overlapping interval are rejected; a different chair remains independently bookable.
        duplicate = self.guest(resource="s7", start=self.at(19), hours=1, people=1,
                               seat_numbers=[2], phone="09121113333")
        self.assertEqual(duplicate.status_code, 422, duplicate.get_json())
        separate = self.guest(resource="s7", start=self.at(19), hours=1, people=1,
                              seat_numbers=[3], phone="09121114444")
        self.assertEqual(separate.status_code, 201, separate.get_json())

        grid = self.site.get(f"/api/v1/public/day?date={self.at(18).split('T')[0]}").get_json()["data"]
        middle = next(x for x in grid["resources"] if x["code"] == "s7")
        self.assertEqual(len(middle["chairs"]), 13)
        self.assertEqual(middle["chairs"][1]["slots"][(18 - 10) * 2], "taken")
        self.assertEqual(middle["chairs"][2]["slots"][(18 - 10) * 2], "free")

    def test_multi_chair_price_is_capped_at_the_whole_table_price_in_quote_and_booking(self):
        settings.set_many(self.e.conn, {"chair_booking_enabled": 1})
        chair = self.e.conn.execute("SELECT id FROM resources WHERE code='mid-seat'").fetchone()
        self.e.conn.execute("DELETE FROM price_rules WHERE resource_id=?", (chair["id"],))
        self.e.conn.execute("UPDATE resources SET price_per_hour=2000000 WHERE id=?", (chair["id"],))

        selected = self.quote("s7", self.at(18), 1, people=2, seats=[1, 2])
        whole = self.quote("s7", self.at(18), 1, people=13, seats=range(1, 14))
        self.assertTrue(selected["valid"], selected)
        self.assertTrue(whole["valid"], whole)
        self.assertEqual(whole["amount"], 2200000)
        self.assertEqual(
            selected["amount"], whole["amount"],
            "two chairs at the deliberately inflated chair tariff must not exceed the table price"
        )

        booked = self.guest(
            resource="s7", start=self.at(18), hours=1, people=2,
            seat_numbers=[1, 2], phone="09121115555"
        )
        self.assertEqual(booked.status_code, 201, booked.get_json())
        self.assertEqual(
            booked.get_json()["data"]["amount"], whole["amount"],
            "the created reservation must use the same capped amount as its quote"
        )

    def test_mid_table_is_not_a_separate_pricing_rule_target(self):
        mid = self.e.conn.execute("SELECT id FROM resources WHERE code='mid-table'").fetchone()
        with self.assertRaises(pricing.PricingError):
            pricing.save(
                self.e.conn,
                {
                    "resource_id": mid["id"],
                    "days": "0123456",
                    "from_time": "00:00",
                    "to_time": "24:00",
                    "mode": "percent",
                    "value": 25
                }
            )
        resources_page = self.o.get("/admin/resources").get_data(as_text=True)
        self.assertIn("تعرفهٔ متصل به s7", resources_page)
        pricing_page = self.o.get("/admin/pricing").get_data(as_text=True)
        self.assertIn("تعرفهٔ میز کامل وسط", pricing_page)

    def _acct(self, phone="09121110000"):
        return self.site.jpost(
            "/api/v1/customers/register", {"name": "x", "phone": phone}, headers=self.H
        ).get_json()["data"]["id"]

    def test_summary_colours_the_map(self):
        day = self.at(10).split("T")[0]
        S = lambda: {
            x["code"]: x for x in self.site.get(
                f"/api/v1/public/availability/summary?date={day}"
            ).get_json()["data"]
        }
        s = S()
        self.assertEqual({x["status"] for x in s.values()}, {"free"})
        self.assertEqual(len(s), 7)
        aid = self._acct()
        [
            self.site.jpost(
                "/api/v1/reservations",
                {"account_id": aid, "resource_id": "s4", "start": self.at(h), "hours": n},
                headers=self.H
            ) for h,
            n in ((10, 6), (16, 6.5))
        ]
        s = S()
        self.assertEqual((s["s4"]["status"], s["s6"]["status"]), ("full", "free"))
        self.site.jpost(
            "/api/v1/reservations",
            {"account_id": aid, "resource_id": "s1", "start": self.at(10), "hours": 2},
            headers=self.H
        )
        self.assertEqual(S()["s1"]["status"], "partial")
        self.assertEqual(self.site.get("/api/v1/public/availability/summary?date=bad").status_code, 422)

class TestGuestRequests(Base):
    def test_guest_request_is_pending_notifies_telegram_and_can_be_followed(self):
        r = self.guest()
        self.assertEqual(r.status_code, 201, r.get_json())
        d = r.get_json()["data"]
        self.assertEqual((d["status"], d["amount"]), ("pending", 700000))
        acc = self.e.conn.execute("SELECT * FROM accounts").fetchone()
        self.assertEqual((acc["source"], acc["password_hash"]), ("site", None))
        self.e.worker.fast_tick()
        sent = self.tg.sent()
        self.assertIn("رزرو جدید", sent[0]["text"])
        self.assertEqual(len(sent[0]["reply_markup"]["inline_keyboard"][0]), 2)
        # Public reservation codes may be entered with ASCII, Persian or Arabic numerals.
        persian_code = d["public_id"].translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
        arabic_code = d["public_id"].translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))
        st = self.site.get(
            f"/api/v1/public/reservations/{persian_code}?phone=09121234567"
        ).get_json()["data"]
        self.assertEqual((st["status"], st["status_label"]), ("pending", "در انتظار تأیید"))
        st = self.site.get(
            f"/api/v1/public/reservations/{arabic_code}?phone=09121234567"
        ).get_json()["data"]
        self.assertEqual(st["public_id"], d["public_id"])
        self.assertEqual(
            self.site.get(f"/api/v1/public/reservations/{d['public_id']}?phone=09129999999").status_code,
            404,
            "needs the right phone"
        )
        self.assertEqual(self.site.get(f"/api/v1/public/reservations/{d['public_id']}").status_code, 404)
        self.tg.press("-1001", f"rv:{d['public_id']}:ok", uid_from=7001)
        self.e.worker.fast_tick()
        self.assertEqual(
            self.site.get(
                f"/api/v1/public/reservations/{d['public_id']}?phone=09121234567"
            ).get_json()["data"]["status"],
            "confirmed"
        )
        self.assertEqual(
            self.site.jpost(
                f"/api/v1/public/reservations/{d['public_id']}/cancel", {"phone": "09120000000"}, csrf=False
            ).status_code,
            404
        )
        self.assertEqual(
            self.site.jpost(
                f"/api/v1/public/reservations/{arabic_code}/cancel", {"phone": "۰۹۱۲۱۲۳۴۵۶۷"}, csrf=False
            ).status_code,
            200
        )
        self.assertEqual(self.rows()[0]["status"], "cancelled")

    def test_guest_reservation_fails_closed_for_ambiguous_legacy_phones(self):
        first = self.e.customer("09120000011")
        second = self.e.customer("09120000012")
        self.e.conn.execute("UPDATE accounts SET phone=? WHERE id=?", ("09121234567", first))
        self.e.conn.execute("UPDATE accounts SET phone=? WHERE id=?", ("+989121234567", second))
        response = self.guest(phone="09121234567")
        self.assertEqual(response.status_code, 422, response.get_json())
        self.assertEqual(len(self.rows()), 0)
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0],
            2,
            "ambiguous accounts are retained and never auto-merged"
        )

    def test_guest_requests_never_auto_confirm_and_validate_input(self):
        self.o.jpost("/api/v1/settings", {"auto_confirm": 1}, method="put")
        self.assertEqual(self.guest(resource="s5").get_json()["data"]["status"], "pending")
        for bad in (
            {"phone": "123"},
            {"name": ""},
            {"name": "x" * 200},
            {"start": self.at(10, days=-1)},
            {"resource": "zzz"},
            {"hours": 0},
            {"people": 50}
        ):
            self.assertEqual(self.guest(**bad).status_code, 422, bad)

    def test_abuse_limits(self):
        self.assertEqual(self.guest(website="http://spam.example").status_code, 422, "honeypot")
        self.assertEqual(len(self.rows()), 0)
        codes = [self.guest(resource=f"s{i}", phone="09127776655", people=1).status_code for i in range(1, 6)]
        self.assertEqual(codes[:3], [201, 201, 201])
        self.assertEqual(codes[3], 429, "max 3 open requests per phone")
        self.assertEqual(len(self.rows()), 3)
        flood = [
            self.site.jpost(
                "/api/v1/public/reservations", {"phone": "1"}, csrf=False
            ).status_code for _ in range(70)
        ]
        self.assertEqual(flood.count(429) >= 5 and flood[0], 422, "per-IP flood ceiling")

    def test_typos_never_lock_an_honest_visitor_out(self):
        for _ in range(8):
            self.assertEqual(self.guest(phone="09128889900", hours=0).status_code, 422)
        self.assertEqual(self.guest(phone="09128889900").status_code, 201)

    def test_hourly_cap_counts_only_successful_requests(self):
        for i in range(4):
            r = self.guest(phone="09126665544", resource="s3", start=self.at(10 + i * 2), people=1)
            self.assertEqual(r.status_code, 201, i)
            self.rows()
            pid = r.get_json()["data"]["public_id"]
            self.site.jpost(f"/api/v1/public/reservations/{pid}/cancel", {"phone": "09126665544"}, csrf=False)
        self.assertEqual(
            self.guest(phone="09126665544", resource="s3", start=self.at(20)).status_code,
            429,
            "4 per hour even if cancelled"
        )

    def test_idempotent_retry_does_not_duplicate(self):
        a = self.site.jpost(
            "/api/v1/public/reservations",
            {"name": "ع", "phone": "09121234567", "resource": "s6", "start": self.at(10), "hours": 1},
            csrf=False,
            headers={"Idempotency-Key": "k1"}
        )
        b = self.site.jpost(
            "/api/v1/public/reservations",
            {"name": "ع", "phone": "09121234567", "resource": "s6", "start": self.at(10), "hours": 1},
            csrf=False,
            headers={"Idempotency-Key": "k1"}
        )
        self.assertEqual((a.status_code, b.status_code, len(self.rows())), (201, 200, 1))

    def test_idempotent_guest_replay_is_allowed_at_the_open_request_cap(self):
        phone = "09129990123"
        for hour in (10, 12):
            response = self.guest(phone=phone, resource="s6", start=self.at(hour), hours=1)
            self.assertEqual(response.status_code, 201, response.get_json())

        body = {
            "name": "سارا",
            "phone": phone,
            "resource": "s6",
            "start": self.at(13),
            "hours": 1,
            "people": 2
        }
        headers = {"Idempotency-Key": "lost-response-replay"}
        first = self.site.jpost(
            "/api/v1/public/reservations", body, csrf=False, headers=headers
        )
        self.assertEqual(first.status_code, 201, first.get_json())
        self.assertEqual(len(self.rows()), 3)

        replay = self.site.jpost(
            "/api/v1/public/reservations", body, csrf=False, headers=headers
        )
        self.assertEqual(
            replay.status_code,
            200,
            "an exact replay must be resolved before the three-open-booking abuse cap",
        )
        self.assertEqual(replay.get_json()["data"]["public_id"], first.get_json()["data"]["public_id"])
        self.assertEqual(len(self.rows()), 3, "the lost response must not create another booking")

    def test_idempotency_key_is_scoped_to_the_stable_device(self):
        browser = self.e.app.test_client(use_cookies=False)
        body = {
            "name": "مهمان",
            "phone": "09129990124",
            "resource": "s6",
            "start": self.at(10),
            "hours": 1,
            "people": 2
        }
        one = {"X-Wifiyar-Device": "device-alpha3-00000001", "Idempotency-Key": "device-scope-key"}
        other = {"X-Wifiyar-Device": "device-alpha3-00000002", "Idempotency-Key": "device-scope-key"}
        first = browser.post(
            "/api/v1/public/reservations", json=body, headers=one
        )
        replay = browser.post(
            "/api/v1/public/reservations", json=body, headers=one
        )
        second_device = browser.post(
            "/api/v1/public/reservations", json=body | {"start": self.at(12)}, headers=other
        )
        self.assertEqual((first.status_code, replay.status_code), (201, 200))
        self.assertEqual(second_device.status_code, 201)
        self.assertEqual(
            len(self.rows()),
            2,
            "an idempotency key from one device cannot replay another device's booking"
        )

    def test_replay_with_a_changed_booking_identity_is_rejected(self):
        body = {
            "name": "مهمان",
            "phone": "09129990125",
            "resource": "s6",
            "start": self.at(10),
            "hours": 1,
            "people": 2
        }
        headers = {"Idempotency-Key": "changed-booking-payload"}
        first = self.site.jpost(
            "/api/v1/public/reservations", body, csrf=False, headers=headers
        )
        changed = self.site.jpost(
            "/api/v1/public/reservations",
            body | {"start": self.at(12)},
            csrf=False,
            headers=headers
        )
        self.assertEqual(first.status_code, 201)
        self.assertEqual(changed.status_code, 422)
        self.assertEqual(len(self.rows()), 1)

class TestCors(Base):
    def test_only_the_configured_website_origin_gets_cors(self):
        r = self.site.c.get("/api/v1/public/config", headers={"Origin": ORIGIN})
        self.assertEqual((r.headers["Access-Control-Allow-Origin"], r.headers["Vary"]), (ORIGIN, "Origin"))
        self.assertIn("ETag", r.headers["Access-Control-Expose-Headers"])
        self.assertNotIn(
            "Access-Control-Allow-Origin",
            self.site.c.get("/api/v1/public/config", headers={"Origin": "https://evil.example"}).headers
        )
        pre = self.site.c.options(
            "/api/v1/public/reservations", headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST"}
        )
        self.assertEqual(pre.headers["Access-Control-Allow-Origin"], ORIGIN)
        self.assertIn("Idempotency-Key", pre.headers["Access-Control-Allow-Headers"])
        ok = self.site.c.post(
            "/api/v1/public/reservations",
            json={"name": "ع", "phone": "09121234567", "resource": "s6", "start": self.at(10), "hours": 1},
            headers={"Origin": ORIGIN}
        )
        self.assertEqual(ok.status_code, 201)
        bad = self.site.c.post(
            "/api/v1/public/reservations",
            json={"name": "ع", "phone": "09121234568", "resource": "s6", "start": self.at(12), "hours": 1},
            headers={"Origin": "https://evil.example"}
        )
        self.assertEqual(bad.status_code, 403)
        self.assertEqual(len(self.rows()), 1)
        self.assertNotIn(
            "Access-Control-Allow-Origin",
            self.site.c.get("/api/v1/customers", headers={"Origin": ORIGIN}).headers,
            "private API never gets CORS"
        )
    def test_staff_endpoints_still_need_csrf(self):
        self.assertEqual(
            self.o.c.post("/api/v1/plans", data="{}", content_type="application/json").status_code, 403
        )

class TestSeed(Base):
    def test_seed_enables_chairs_on_first_run_but_preserves_an_explicit_owner_choice(self):
        self.assertEqual(settings.get(self.e.conn, "chair_booking_enabled"), 1)
        settings.set_many(self.e.conn, {"chair_booking_enabled": 0}, "owner")
        cli.seed_pi_cafe(self.e.conn)
        self.assertEqual(settings.get(self.e.conn, "chair_booking_enabled"), 0)

    def test_seed_creates_the_seven_numbered_spaces_once_and_site_sees_them(self):
        cli.seed_pi_cafe(self.e.conn)
        d = self.site.get("/api/v1/public/config").get_json()["data"]["resources"]
        self.assertEqual(sorted(r["code"] for r in d), ["s1", "s2", "s3", "s4", "s5", "s6", "s7"])
        ev = next(r for r in d if r["code"] == "s7")
        self.assertEqual(
            (ev["whole_only"], ev["needs_approval"], ev["capacity"], ev["price_per_hour"]),
            (0, 1, 13, 1500000)
        )
        self.assertTrue(
            all(r["map_x"] is not None and r["map_y"] is not None for r in d),
            "every space has a pin on the floor plan"
        )

    def test_public_tariffs_hide_walkin_table_but_keep_chair_and_cashier_pricing(self):
        data = self.site.get("/api/v1/public/config").get_json()["data"]
        self.assertEqual(
            sorted(resource["code"] for resource in data["resources"]),
            ["s1", "s2", "s3", "s4", "s5", "s6", "s7"]
        )

        mid_seat = self.e.conn.execute(
            "SELECT * FROM resources WHERE code='mid-seat'"
        ).fetchone()
        mid_table = self.e.conn.execute(
            "SELECT * FROM resources WHERE code='mid-table'"
        ).fetchone()
        whole_table = self.e.conn.execute(
            "SELECT * FROM resources WHERE code='s7'"
        ).fetchone()
        self.assertIsNotNone(mid_seat)
        self.assertIsNotNone(mid_table)
        self.assertIsNotNone(whole_table)

        public_rule_ids = {
            rule["resource_id"] for rule in data["price_rules"]
            if rule["resource_id"] is not None
        }
        self.assertIn(mid_seat["id"], public_rule_ids)
        self.assertNotIn(mid_table["id"], public_rule_ids)
        self.assertTrue(any("صندلی‌های میز وسط" in rule["text"] for rule in data["price_rules"]))
        self.assertFalse(any("میز وسط (کامل)" in rule["text"] for rule in data["price_rules"]))

        # The cashier still retains its walk-in occupancy resource, but bills it
        # using the canonical s7 tariff rather than the obsolete mid-table rule.
        cashier_start = resv.parse_start(self.e.cfg, self.at(18))
        cashier_amount, _ = seat_svc._price(
            self.e.conn, self.e.cfg, mid_table, cashier_start, 60, 1
        )
        table_amount, _ = seat_svc._price(
            self.e.conn, self.e.cfg, whole_table, cashier_start, 60, 1
        )
        self.assertEqual(cashier_amount, table_amount)
        self.assertIsNotNone(
            self.e.conn.execute(
                "SELECT 1 FROM price_rules WHERE active=1 AND resource_id=?",
                (mid_table["id"],)
            ).fetchone(),
            "the cashier's walk-in tariff data remains stored"
        )

        settings.set_many(self.e.conn, {"chair_booking_enabled": 1})
        chair_quote = self.quote("s7", self.at(18), 1, people=1, seats=[1])
        self.assertTrue(chair_quote["valid"], chair_quote)
        self.assertEqual(chair_quote["amount"], 60000)

    def test_reseeding_moves_old_pins_to_the_new_plan_but_not_ones_the_cafe_moved(self):
        cli.seed_pi_cafe(self.e.conn)
        self.e.conn.execute("UPDATE resources SET map_x=54.0, map_y=70.5 WHERE code='s1'")
        self.e.conn.execute("UPDATE resources SET map_x=10, map_y=20 WHERE code='s2'")
        self.e.conn.execute(
            "UPDATE resources SET map_x=68.5, map_y=42.0, capacity=11, whole_only=1 WHERE code='s7'"
        )
        cli.seed_pi_cafe(self.e.conn)
        got = {r["code"]: (r["map_x"], r["map_y"], r["capacity"]) for r in self.e.conn.execute(
            "SELECT code,map_x,map_y,capacity FROM resources WHERE code IN ('s1','s2','s7')")}
        self.assertEqual(got, {"s1": (49.3, 77.6, 2), "s2": (10, 20, 1), "s7": (83.4, 45.1, 13)})
class TestRoomsAreBookedWhole(Base):
    def test_one_booking_takes_the_whole_room_whatever_the_head_count(self):
        a = self.guest(resource="s6", people=1)
        self.assertEqual(a.status_code, 201)
        self.assertEqual(
            self.guest(resource="s6", people=1, phone="09125554433").status_code,
            422,
            "a 6-seat room with 1 guest is still taken"
        )
        self.assertEqual(self.guest(resource="s5", people=2, phone="09125554433").status_code, 201)
        s = {
            x["code"]: x["status"] for x in self.site.get(
                f"/api/v1/public/availability/summary?date={self.at(18).split('T')[0]}"
            ).get_json()["data"]
        }
        self.assertEqual((s["s6"], s["s5"], s["s3"]), ("partial", "partial", "free"))

class TestSiteAccounts(Base):
    def test_register_login_and_bearer_calls_work_cross_origin(self):
        h = {"Origin": ORIGIN}
        r = self.site.c.post(
            "/api/v1/public/register",
            json={
                "username": "sara-customer", "name": "سارا",
                "phone": "09121234567", "password": "customer-pass-1"
            },
            headers=h
        )
        self.assertEqual(r.status_code, 201)
        tok = r.get_json()["data"]["access_token"]
        self.assertEqual(r.headers["Access-Control-Allow-Origin"], ORIGIN)
        pre = self.site.c.options(
            "/api/v1/customer/credit",
            headers={
                "Origin": ORIGIN,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization"
            }
        )
        self.assertIn("Authorization", pre.headers["Access-Control-Allow-Headers"])
        me = self.site.c.get("/api/v1/customer/credit", headers={**h, "Authorization": f"Bearer {tok}"})
        self.assertEqual((me.status_code, me.headers["Access-Control-Allow-Origin"]), (200, ORIGIN))
        lg = self.site.c.post(
            "/api/v1/public/login",
            json={"username": "sara-customer", "password": "customer-pass-1"}, headers=h
        )
        self.assertEqual(lg.status_code, 200)
        self.assertEqual(
            self.site.c.post(
                "/api/v1/public/login", json={"username": "sara-customer", "password": "bad"}, headers=h
            ).status_code,
            401
        )
        self.assertEqual(
            self.site.c.post(
                "/api/v1/public/register",
                json={
                    "username": "another-sara", "name": "x",
                    "phone": "09121234567", "password": "another-pass-12"
                },
                headers=h
            ).status_code,
            422,
            "an existing phone can never be claimed; public response is uniform"
        )
        self.assertEqual(
            self.site.c.post(
                "/api/v1/public/register",
                json={"username": "short-password", "name": "x", "phone": "09121234568", "password": "short"},
                headers=h
            ).status_code,
            422
        )
        self.assertEqual(
            self.site.c.post(
                "/api/v1/public/register",
                json={
                    "username": "spam-customer", "name": "x", "phone": "09121234569",
                    "password": "customer-pass-1", "website": "spam"
                },
                headers=h
            ).status_code,
            422
        )
        self.assertEqual(
            self.site.c.post(
                "/api/v1/public/login",
                json={"phone": "09121234567", "password": "x"},
                headers={"Origin": "https://evil.example"}
            ).status_code,
            403
        )
    def test_duplicate_and_invalid_registration_responses_are_identical(self):
        headers = {"Origin": ORIGIN}
        created = self.site.c.post(
            "/api/v1/public/register",
            json={
                "username": "customer-90001", "name": "Customer",
                "phone": "09129990001", "password": "customer-pass-1"
            },
            headers=headers
        )
        self.assertEqual(created.status_code, 201)
        duplicate = self.site.c.post(
            "/api/v1/public/register",
            json={
                "username": "customer-90001", "name": "Customer",
                "phone": "09129990001", "password": "customer-pass-1"
            },
            headers=headers
        )
        invalid = self.site.c.post(
            "/api/v1/public/register",
            json={
                "username": "customer-invalid-phone", "name": "Customer",
                "phone": "12", "password": "customer-pass-1"
            },
            headers=headers
        )
        self.assertEqual(
            (duplicate.status_code, duplicate.get_data()), (invalid.status_code, invalid.get_data())
        )
        self.assertEqual(duplicate.status_code, 422)

    def test_registration_velocity_is_audit_only_and_does_not_tighten_shared_ip_limits(self):
        self.site.jpost(
            "/api/v1/public/register",
            {
                "username": "customer-90002", "name": "Customer",
                "phone": "09129990002", "password": "customer-pass-1"
            },
            csrf=False
        )
        client = self.e.app.test_client(use_cookies=False)
        for i in range(25):
            response = client.post(
                "/api/v1/public/register",
                data=__import__("json").dumps({
                    "username": "customer-90002", "name": "Customer",
                    "phone": "09129990002", "password": "customer-pass-1"
                }),
                content_type="application/json",
                headers={"Origin": ORIGIN, "X-Wifiyar-Device": f"velocity-{i:02d}-" + "x" * 24}
            )
            self.assertEqual(response.status_code, 422)
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) FROM audit_log WHERE action='customer.registration_velocity'"
            ).fetchone()[0],
            1
        )

    def test_customer_idempotent_replay_survives_the_new_booking_rate_cap(self):
        phone = "09129990126"
        registered = self.site.jpost(
            "/api/v1/public/register",
            {
                "username": "reservation-customer", "name": "مشتری",
                "phone": phone, "password": "customer-pass-1"
            },
            csrf=False
        )
        self.assertEqual(registered.status_code, 201, registered.get_json())
        token = registered.get_json()["data"]["access_token"]
        aid = self.e.conn.execute(
            "SELECT id FROM accounts WHERE phone=?", (phone,)
        ).fetchone()["id"]
        headers = {"Authorization": "Bearer " + token, "Idempotency-Key": "customer-replay-cap"}
        body = {
            "resource": "s6",
            "start": self.at(10),
            "hours": 1,
            "people": 2,
            "note": "مهم"
        }
        first = self.site.jpost(
            "/api/v1/customer/reservations", body, csrf=False, headers=headers
        )
        self.assertEqual(first.status_code, 201, first.get_json())

        # Simulate the existing per-customer window being exhausted by other
        # successful bookings. A replay is not a new booking and must still resolve.
        for _ in range(19):
            security.rate_limit(self.e.conn, f"cr:{aid}", 20, 3600)
        replay = self.site.jpost(
            "/api/v1/customer/reservations", body, csrf=False, headers=headers
        )
        new_request = self.site.jpost(
            "/api/v1/customer/reservations",
            body | {"start": self.at(12)},
            csrf=False,
            headers={"Authorization": "Bearer " + token, "Idempotency-Key": "customer-new-after-cap"}
        )
        self.assertEqual(replay.status_code, 200, replay.get_json())
        self.assertEqual(replay.get_json()["data"]["public_id"], first.get_json()["data"]["public_id"])
        self.assertEqual(new_request.status_code, 429)
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) FROM reservations WHERE account_id=?", (aid,)
            ).fetchone()[0],
            1
        )

    def test_guest_account_cannot_be_claimed_by_registering(self):
        self.guest()
        self.assertEqual(
            self.site.c.post(
                "/api/v1/public/register",
                json={
                    "username": "guest-claim", "name": "x",
                    "phone": "09121234567", "password": "customer-pass-1"
                },
                headers={"Origin": ORIGIN}
            ).status_code,
            422
        )


    def test_signed_in_reservation_uses_its_own_contact_phone(self):
        headers = {"Origin": ORIGIN}
        profile_phone = "09120000021"
        booking_phone = "09120000022"
        registered = self.site.c.post(
            "/api/v1/public/register",
            json={
                "username": "contact-phone-owner", "name": "Customer",
                "phone": profile_phone, "password": "customer-pass-1"
            },
            headers=headers
        )
        self.assertEqual(registered.status_code, 201, registered.get_json())
        token = registered.get_json()["data"]["access_token"]
        account_id = self.e.conn.execute(
            "SELECT id FROM accounts WHERE username='contact-phone-owner'"
        ).fetchone()["id"]
        booking_headers = {
            "Authorization": "Bearer " + token,
            "Idempotency-Key": "reservation-contact-number-01",
            "Origin": ORIGIN
        }
        body = {
            "phone": booking_phone, "resource": "s6",
            "start": self.at(10), "hours": 1, "people": 1
        }
        created = self.site.c.post(
            "/api/v1/customer/reservations", json=body, headers=booking_headers
        )
        self.assertEqual(created.status_code, 201, created.get_json())
        data = created.get_json()["data"]
        reservation = self.e.conn.execute(
            "SELECT * FROM reservations WHERE public_id=?", (data["public_id"],)
        ).fetchone()
        account = self.e.conn.execute(
            "SELECT phone FROM accounts WHERE id=?", (account_id,)
        ).fetchone()
        self.assertEqual(reservation["contact_phone"], booking_phone)
        self.assertEqual(account["phone"], profile_phone)
        self.assertEqual(data["phone"], booking_phone)

        followed = self.site.get(
            f"/api/v1/public/reservations/{data['public_id']}?phone={booking_phone}"
        )
        wrong = self.site.get(
            f"/api/v1/public/reservations/{data['public_id']}?phone={profile_phone}"
        )
        self.assertEqual(followed.status_code, 200, followed.get_data(as_text=True))
        self.assertEqual(followed.get_json()["data"]["phone"], booking_phone)
        self.assertEqual(wrong.status_code, 404)
        staff_reservations = self.o.get("/admin/reservations").get_data(as_text=True)
        self.assertIn(booking_phone, staff_reservations)

        changed_replay = self.site.c.post(
            "/api/v1/customer/reservations",
            json=body | {"phone": profile_phone},
            headers=booking_headers
        )
        self.assertEqual(changed_replay.status_code, 422, changed_replay.get_json())
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) FROM reservations WHERE account_id=?", (account_id,)
            ).fetchone()[0],
            1
        )


class TestDeviceHeaderForAnotherOrigin(Base):
    """R-206: a website on another origin never sends the API's cookie, so its per-device limit rests on its own device header."""

    def register(self, client, i, device=None):
        headers = {"Origin": ORIGIN}
        if device:
            headers["X-Wifiyar-Device"] = device
        return client.post(
            "/api/v1/public/register",
            json={
                "username": f"device-test-{i}", "name": "Device Test",
                "phone": f"0912{3000000 + i}", "password": "Reg-Test-1234"
            },
            headers=headers
        ).status_code

    def test_ten_registrations_per_device_even_though_no_cookie_ever_arrives(self):
        browser = self.e.app.test_client(use_cookies=False)
        codes = [self.register(browser, i, "a" * 24) for i in range(12)]
        self.assertTrue(all(c < 300 for c in codes[:10]), codes)
        self.assertEqual(codes[10:], [429, 429])

    def test_other_devices_have_their_own_budget(self):
        browser = self.e.app.test_client(use_cookies=False)
        codes = [self.register(browser, 100 + i, f"device-{i:02d}-" + "b" * 12) for i in range(12)]
        self.assertTrue(all(c < 300 for c in codes), codes)

    def test_a_malformed_header_is_ignored_not_trusted(self):
        browser = self.e.app.test_client(use_cookies=False)
        codes = [self.register(browser, 200 + i, "bad id with spaces!!") for i in range(12)]
        self.assertTrue(all(c < 300 for c in codes), "no stable device: only the per-IP ceiling applies")

    def test_a_real_cookie_wins_over_a_rotating_header(self):
        browser = self.e.app.test_client()
        self.register(browser, 300, "c" * 24)           # the first answer sets the cookie
        codes = [self.register(browser, 301 + i, f"rotating-{i:02d}-" + "d" * 12) for i in range(11)]
        self.assertEqual(
            codes[-1], 429, "after ten registrations from one cookie, new header ids do not help"
        )

    def test_the_preflight_allows_the_header(self):
        r = self.e.app.test_client().open(
            "/api/v1/public/register",
            method="OPTIONS",
            headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST",
                     "Access-Control-Request-Headers": "content-type,x-wifiyar-device"}
        )
        self.assertIn("X-Wifiyar-Device", r.headers.get("Access-Control-Allow-Headers", ""))


class TestCafeServiceCalls(Base):
    def call_request(self, resource="s7", note="آب لطفاً", key="cafe-waiter-call-key-0001"):
        return self.site.jpost(
            "/api/v1/public/service-calls",
            {"resource": resource, "note": note, "website": ""},
            csrf=False,
            headers={"Idempotency-Key": key}
        )

    def test_guest_service_call_is_queued_and_idempotent(self):
        first = self.call_request()
        self.assertEqual(first.status_code, 201, first.get_data(as_text=True))
        data = first.get_json()["data"]
        self.assertEqual(data["status"], "open")
        row = self.e.conn.execute(
            "SELECT * FROM cafe_service_calls WHERE public_id=?", (data["public_id"],)
        ).fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["note"], "آب لطفاً")
        self.assertEqual(row["resource_id"], self.e.conn.execute(
            "SELECT id FROM resources WHERE code='s7'"
        ).fetchone()["id"])
        queued = self.e.conn.execute(
            "SELECT text FROM notify_outbox WHERE ref=?", (data["public_id"],)
        ).fetchone()
        self.assertIsNotNone(queued, "the request must enter the durable Telegram outbox")
        self.assertIn("درخواست گارسون", queued["text"])

        replay = self.call_request()
        self.assertEqual(replay.status_code, 200, replay.get_data(as_text=True))
        self.assertEqual(replay.get_json()["data"]["public_id"], data["public_id"])
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) FROM cafe_service_calls").fetchone()[0],
            1,
            "replaying the same device/idempotency key cannot create a second waiter call"
        )
        conflict = self.call_request(note="منو لطفاً")
        self.assertEqual(conflict.status_code, 409, conflict.get_data(as_text=True))

    def test_guest_cannot_call_walkin_only_resource_or_bypass_honeypot(self):
        walkin = self.call_request(
            resource="mid-seat",
            key="cafe-waiter-call-key-0002"
        )
        self.assertEqual(walkin.status_code, 422, walkin.get_data(as_text=True))
        trapped = self.site.jpost(
            "/api/v1/public/service-calls",
            {"resource": "s7", "note": "", "website": "spam.example"},
            csrf=False,
            headers={"Idempotency-Key": "cafe-waiter-call-key-0003"}
        )
        self.assertEqual(trapped.status_code, 422, trapped.get_data(as_text=True))
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) FROM cafe_service_calls").fetchone()[0], 0)

    def test_guest_service_calls_are_limited_per_device(self):
        codes = [
            self.call_request(key=f"cafe-waiter-rate-limit-{i:02d}").status_code
            for i in range(4)
        ]
        self.assertEqual(codes, [201, 201, 201, 429])

    def test_queue_authorized_staff_can_complete_service_request(self):
        created = self.call_request(key="cafe-waiter-call-key-0004")
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        public_id = created.get_json()["data"]["public_id"]
        call_id = self.e.conn.execute(
            "SELECT id FROM cafe_service_calls WHERE public_id=?", (public_id,)
        ).fetchone()["id"]
        page = self.o.get("/admin/service-calls")
        self.assertEqual(page.status_code, 200)
        self.assertIn(public_id, page.get_data(as_text=True))
        done = self.o.post(f"/admin/service-calls/{call_id}/complete", page="/admin/")
        self.assertEqual(done.status_code, 302)
        row = self.e.conn.execute(
            "SELECT status,completed_by FROM cafe_service_calls WHERE id=?", (call_id,)
        ).fetchone()
        owner_id = self.e.conn.execute("SELECT id FROM staff WHERE username='own'").fetchone()["id"]
        self.assertEqual((row["status"], row["completed_by"]), ("completed", owner_id))
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) FROM audit_log WHERE action='cafe.service_call.completed'"
            ).fetchone()[0],
            1
        )

        support = self.e.client()
        self.e.add_staff("svc-support", "support")
        support.staff_login("svc-support")
        self.assertEqual(support.get("/admin/service-calls").status_code, 403)


class BlueprintRegistry(unittest.TestCase):
    def test_api_and_admin_route_contracts_are_registered_once(self):
        env = WebEnv(gateway=False)
        try:
            rules = list(env.app.url_map.iter_rules())
            api_rules = [rule for rule in rules if rule.rule.startswith("/api/v1")]
            admin_rules = [rule for rule in rules if rule.rule.startswith("/admin")]

            self.assertEqual(len(api_rules), 108, "the API route inventory changed")
            self.assertEqual(len(admin_rules), 93, "the admin route inventory changed")

            for label, selected in (("API", api_rules), ("admin", admin_rules)):
                seen = set()
                for rule in selected:
                    methods = tuple(sorted(rule.methods - {"HEAD", "OPTIONS"}))
                    key = (rule.rule, methods)
                    self.assertNotIn(key, seen, f"duplicate {label} route: {key}")
                    seen.add(key)
        finally:
            env.close()


if __name__ == "__main__":
    unittest.main()
