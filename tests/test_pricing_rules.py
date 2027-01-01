"""Flexible pricing: weekday / hour / date-range rules, absolute or percent, deterministic winner, explainable, editable by manager (panel) and website (API key)."""
import unittest
from datetime import timedelta, datetime
from zoneinfo import ZoneInfo
from tests.support.web import WebEnv
from wifiyar import util
from wifiyar.services import pricing, reservations as resv

TZ = ZoneInfo("Asia/Tehran")
class Base(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.e.add_staff("own", "owner")
        self.e.add_staff("mgr", "manager")
        self.e.add_staff("cash", "cashier")
        self.e.add_staff("sup", "support")
        self.rid = self.e.conn.execute(
            "INSERT INTO resources(code,name,capacity,price_per_hour,whole_only,created_at,updated_at) VALUES('a','اتاق الف',4,100000,1,'t','t')"
        ).lastrowid
        self.rid2 = self.e.conn.execute(
            "INSERT INTO resources(code,name,capacity,price_per_hour,whole_only,created_at,updated_at) VALUES('b','اتاق ب',4,100000,1,'t','t')"
        ).lastrowid
        self.site = self.e.client()
        self.o = self.e.client()
        self.o.staff_login("own")
    def tearDown(self):
        self.e.close()
    def day(self, iran_idx, weeks=1):
        """Local date of the next given Iranian weekday (0=Saturday) at least `weeks` weeks ahead of the virtual 'today'."""
        d = util.now().astimezone(TZ).date() + timedelta(days=1)
        while pricing.iran_day(d) != iran_idx:
            d += timedelta(days=1)
        return d
    def rule(self, **kw):
        b = dict(mode="percent", value=30, days="0123456", from_time="00:00", to_time="24:00")
        b.update(kw)
        return pricing.save(self.e.conn, b)
    def amount(self, res, d, hhmm="10:00", hours=1):
        q = self.site.get(
            f"/api/v1/public/quote?resource={res}&start={d.isoformat()}T{hhmm}&hours={hours}"
        ).get_json()["data"]
        assert q["valid"], q
        return q["amount"]

class TestEngine(Base):
    def test_weekday_rules_follow_the_iranian_week(self):
        self.rule(days="56", value=30, name="آخر هفته")                                       # Thursday + Friday
        thu, fri, sat, wed = self.day(5), self.day(6), self.day(0), self.day(4)
        self.assertEqual(
            [pricing.DAYS[pricing.iran_day(d)] for d in (sat, wed, thu, fri)],
            ["شنبه", "چهارشنبه", "پنجشنبه", "جمعه"]
        )
        self.assertEqual(
            (self.amount("a", thu), self.amount("a", fri), self.amount("a", sat), self.amount("a", wed)),
            (130000, 130000, 100000, 100000)
        )

    def test_time_window_percent_and_absolute(self):
        self.rule(from_time="10:00", to_time="12:00", value=-20, name="صبح")
        self.rule(from_time="18:00", to_time="22:00", mode="price", value=250000, name="عصر")
        d = self.day(2)
        self.assertEqual(
            (self.amount("a", d, "10:00"), self.amount("a", d, "14:00"), self.amount("a", d, "19:00")),
            (80000, 100000, 250000)
        )
        self.assertEqual(
            self.amount("a", d, "11:00", 2),
            80000 + 100000,
            "a booking crossing the end of a rule is priced slot by slot"
        )

    def test_wrapping_window_belongs_to_the_day_it_started(self):
        # Thursday night
        self.o.jpost("/api/v1/settings", {"close_time": "23:59"}, method="put")
        self.rule(days="5", from_time="22:00", to_time="02:00", mode="price", value=400000)
        thu = self.day(5)
        self.assertEqual(self.amount("a", thu, "22:00"), 400000)
        self.assertEqual(self.amount("a", thu, "21:00", 2), 100000 + 400000)
        fri = self.day(6)
        self.assertEqual(self.amount("a", fri, "10:00"), 100000, "Friday daytime is untouched")

    def test_date_range_rule_for_a_holiday(self):
        d = self.day(1)
        self.rule(date_from=d.isoformat(), date_to=d.isoformat(), value=50, name="تعطیلی")
        self.assertEqual(self.amount("a", d), 150000)
        self.assertEqual(self.amount("a", d + timedelta(days=1)), 100000)
        self.assertEqual(self.amount("a", d - timedelta(days=1)), 100000)

    def test_winner_is_deterministic_specific_then_dated_then_priority_then_newest(self):
        d = self.day(2)
        self.rule(value=10, name="همه ۱۰٪")
        self.assertEqual(self.amount("a", d), 110000)
        self.rule(value=20, name="همه ۲۰٪ اولویت بالا", priority=200)
        self.assertEqual(self.amount("a", d), 120000, "higher priority wins among equals")
        self.rule(resource_id=self.rid, value=5, name="فقط الف")
        self.assertEqual(
            (self.amount("a", d), self.amount("b", d)),
            (105000, 120000),
            "a rule for the space itself beats global rules"
        )
        self.rule(date_from=d.isoformat(), date_to=d.isoformat(), value=60, name="امروز")
        self.assertEqual(self.amount("b", d), 160000, "a dated rule beats undated ones")
        self.assertEqual(self.amount("a", d), 105000, "...but not a space-specific one")
        q = self.site.get(f"/api/v1/public/quote?resource=a&start={d}T10:00&hours=1").get_json()["data"]
        self.assertEqual(q["breakdown"][0]["rule"], "فقط الف")

    def test_inactive_rule_and_percent_floor(self):
        r = self.rule(value=-100)
        d = self.day(2)
        self.assertEqual(self.amount("a", d), 0, "-100% = free")
        self.e.conn.execute("UPDATE price_rules SET active=0 WHERE id=?", (r,))
        self.assertEqual(self.amount("a", d), 100000)

    def test_validation(self):
        for bad in (dict(days=""), dict(days="9"), dict(from_time="25:00"),
            dict(from_time="10:00", to_time="10:00"), dict(mode="x"), dict(value="abc"),
            dict(mode="price", value=-1), dict(mode="percent", value=5000), dict(resource_id=9999),
                    dict(date_from="2026-02-01"), dict(date_from="2026-03-01", date_to="2026-02-01"),
                    dict(date_from="bad", date_to="bad")):
            with self.assertRaises(pricing.PricingError):
                self.rule(**bad)

    def test_describe_is_plain_persian(self):
        r = self.e.conn.execute(
            "SELECT * FROM price_rules WHERE id=?", (self.rule(days="56", resource_id=self.rid),)
        ).fetchone()
        t = pricing.describe(r, {self.rid: "اتاق الف"})
        self.assertIn("اتاق الف", t)
        self.assertIn("پنجشنبه و جمعه", t)
        self.assertIn("۳۰٪ گران‌تر", t)

class TestGridAndConfig(Base):
    def test_day_grid_for_the_calendar_screen(self):
        d = self.day(5)
        self.rule(days="5", from_time="18:00", to_time="23:00", value=50, name="پنجشنبه شب")
        g = self.site.get(f"/api/v1/public/day?date={d}").get_json()["data"]
        self.assertEqual((g["weekday"], g["slot_minutes"], g["open_time"]), ("پنجشنبه", 30, "10:00"))
        a = next(r for r in g["resources"] if r["code"] == "a")
        by = {s["local"]: s for s in a["slots"]}
        self.assertEqual(
            (by["10:00"]["rate"], by["10:00"]["price"], by["10:00"]["state"]), (100000, 50000, "free")
        )
        self.assertEqual((by["19:00"]["rate"], by["19:00"]["rule"]), (150000, "پنجشنبه شب"))
        resv.create(
            self.e.conn,
            self.e.cfg,
            account_id=self.e.customer(),
            resource_id="a",
            start=f"{d}T12:00",
            hours=2,
            source="cashier"
        )
        a = next(
            r for r in self.site.get(
                f"/api/v1/public/day?date={d}"
            ).get_json()["data"]["resources"] if r["code"] == "a"
        )
        by = {s["local"]: s["state"] for s in a["slots"]}
        self.assertEqual(
            (by["11:30"], by["12:00"], by["13:30"], by["14:00"]), ("free", "taken", "taken", "free")
        )
        self.assertEqual(self.site.get("/api/v1/public/day?date=bad").status_code, 422)
        past = self.site.get(
            f"/api/v1/public/day?date={util.now().astimezone(TZ).date()}"
        ).get_json()["data"]["resources"][0]["slots"]
        self.assertEqual(past[0]["state"], "past")

    def test_config_carries_rules_as_sentences_and_pin_positions(self):
        self.rule(days="56", value=30)
        d = self.site.get("/api/v1/public/config").get_json()["data"]
        self.assertTrue(any("پنجشنبه و جمعه" in x["text"] for x in d["price_rules"]))
        self.assertIn("map_x", d["resources"][0])

class TestWhoCanEdit(Base):
    def test_global_discount_with_nonexistent_plan_returns_validation_error_not_500(self):
        response = self.o.jpost(
            "/api/v1/discounts",
            {"name": "invalid plan", "kind": "percent", "value": 10, "plan_id": 999999}
        )
        self.assertEqual(response.status_code, 422, response.get_data(as_text=True))
        self.assertEqual(response.get_json()["error"]["code"], "invalid_discount")

    def test_manager_panel_cashier_preview_support_nothing(self):
        m = self.e.client()
        m.staff_login("mgr")
        c = self.e.client()
        c.staff_login("cash")
        s = self.e.client()
        s.staff_login("sup")
        self.assertEqual(m.get("/admin/pricing").status_code, 200)
        self.assertEqual(c.get("/admin/pricing").status_code, 403)
        self.assertEqual(s.get("/admin/pricing").status_code, 403)
        self.assertEqual(
            (c.get("/admin/price-check").status_code, s.get("/admin/price-check").status_code),
            (200, 200),
            "anyone who handles reservations can quote a price"
        )
        self.assertEqual(
            c.post(
                "/admin/pricing", {"days": ["1"], "mode": "percent", "value": "10"}, page="/admin/"
            ).status_code,
            403
        )
        m.post(
            "/admin/pricing",
            {
                "name": "آخر هفته",
                "days": ["5", "6"],
                "from_time": "00:00",
                "whole_day": "on",
                "mode": "percent",
                "value": "30"
            },
            page="/admin/pricing"
        )
        r = self.e.conn.execute("SELECT * FROM price_rules").fetchone()
        self.assertEqual((r["days"], r["from_time"], r["to_time"], r["value"]), ("56", "00:00", "24:00", 30))
        m.post(f"/admin/pricing/{r['id']}/toggle", {}, page="/admin/pricing")
        self.assertEqual(self.e.conn.execute("SELECT active FROM price_rules").fetchone()["active"], 0)
        m.post(f"/admin/pricing/{r['id']}/delete", {}, page="/admin/pricing")
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM price_rules").fetchone()["n"], 0)
        self.assertTrue(
            self.e.conn.execute("SELECT 1 FROM audit_log WHERE action='price_rule.saved'").fetchone()
        )

    def test_price_check_explains_every_slot(self):
        self.rule(days="56", value=30, name="آخر هفته")
        c = self.e.client()
        c.staff_login("cash")
        d = self.day(5)
        h = c.post(
            "/admin/price-check",
            {"resource": self.rid, "date": d.isoformat(), "time": "10:00", "hours": "1", "people": "1"},
            page="/admin/price-check"
        ).get_data(as_text=True)
        self.assertIn("130,000", h)
        self.assertIn("آخر هفته", h)

    def test_website_can_manage_rules_with_a_key_and_manager_presets_prefill(self):
        key = self.o.jpost(
            "/api/v1/api-keys", {"name": "site", "scopes": ["resources:write"]}
        ).get_json()["data"]["api_key"]
        H = {"Authorization": f"Bearer {key}"}
        r = self.site.jpost(
            "/api/v1/price-rules", {"days": "56", "mode": "percent", "value": 20, "name": "x"}, headers=H
        )
        self.assertEqual(r.status_code, 201)
        rid = r.get_json()["data"]["id"]
        self.assertEqual(
            self.site.jpost(
                f"/api/v1/price-rules/{rid}", {"value": 35}, method="patch", headers=H
            ).status_code,
            200
        )
        self.assertEqual(self.e.conn.execute("SELECT value FROM price_rules").fetchone()["value"], 35)
        self.assertEqual(
            self.site.jpost(
                "/api/v1/price-rules", {"days": "", "mode": "percent", "value": 1}, headers=H
            ).status_code,
            422
        )
        self.assertEqual(
            self.site.jpost(f"/api/v1/price-rules/{rid}", {}, method="delete", headers=H).status_code, 200
        )
        m = self.e.client()
        m.staff_login("mgr")
        self.assertIn("آخر هفته", m.get("/admin/pricing?preset=weekend").get_data(as_text=True))

class TestMigrationOfOldPeak(unittest.TestCase):
    def test_old_peak_columns_become_rules_with_the_same_price(self):
        import tempfile, os, hashlib, glob
        from wifiyar import db
        d = tempfile.mkdtemp()
        c = db.connect(os.path.join(d, "a.db"))
        c.execute(
            "CREATE TABLE schema_migrations(version INTEGER PRIMARY KEY, name TEXT NOT NULL, checksum TEXT NOT NULL, applied_at TEXT NOT NULL)"
        )
        for f in sorted(glob.glob(os.path.join(db.MIGRATIONS_DIR, "*.sql")))[:5]:
            sql = open(f, encoding="utf-8").read()
            c.executescript(sql)
            c.execute(
                "INSERT INTO schema_migrations VALUES(?,?,?,?)",
                (
                    int(os.path.basename(f)[:4]),
                    os.path.basename(f),
                    hashlib.sha256(sql.encode()).hexdigest(),
                    "t"
                )
            )
        c.execute(
            "INSERT INTO resources(code,name,capacity,price_per_hour,peak_price_per_hour,peak_from,peak_to,created_at,updated_at) VALUES('r1','a',2,100000,150000,'18:00','22:00','t','t')"
        )
        db.migrate(c)
        r = c.execute("SELECT * FROM price_rules").fetchone()
        self.assertEqual(
            (r["mode"], r["value"], r["from_time"], r["to_time"], r["days"]),
            ("price", 150000, "18:00", "22:00", "0123456")
        )

if __name__ == "__main__":
    unittest.main()
