"""Regression tests for bad input that used to crash a route, pretend to succeed or be silently stored."""
import datetime, unittest
from tests.support.web import WebEnv
from wifiyar import settings, util


class Base(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.e.add_staff("own", "owner")
        self.o = self.e.client()
        self.o.staff_login("own")
        self.site = self.e.client()
        self.plan = self.e.plan()

    def tearDown(self):
        self.e.close()

    def one(self, sql, *args):
        return self.e.conn.execute(sql, args).fetchone()[0]

    def resource(self, code, capacity):
        now = util.iso()
        self.e.conn.execute(
            "INSERT INTO resources(name,code,capacity,price_per_hour,active,created_at,updated_at) "
            "VALUES(?,?,?,1000,1,?,?)", (code, code, capacity, now, now))

    def at(self, hour):
        return f"{(util.now() + datetime.timedelta(days=1)).date().isoformat()}T{hour:02d}:00"

    def refused(self, r, code="invalid_input"):
        self.assertEqual(r.status_code, 422, r.get_data(as_text=True)[:300])
        self.assertEqual(r.get_json()["error"]["code"], code)


class TestPublicQuote(Base):
    def quote(self, **kw):
        r = self.site.get("/api/v1/public/quote", query_string={"hours": 2, **kw})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True)[:300])
        return r.get_json()["data"]

    def test_a_start_inside_the_minimum_notice_is_an_invalid_quote(self):
        self.resource("r1", 4)
        q = self.quote(resource="r1", start=util.iso(util.now() + datetime.timedelta(minutes=30)))
        self.assertFalse(q["valid"])
        self.assertIn("60", q["reason"])

    def test_single_chairs_while_chair_booking_is_off_are_an_invalid_quote(self):
        self.resource("s7", 13)
        q = self.quote(resource="s7", start=self.at(18), people=2, seats="1,2")
        self.assertFalse(q["valid"])
        self.assertIn("تک‌صندلی", q["reason"])

    def test_a_superscript_digit_as_resource_is_not_a_crash(self):
        r = self.site.get("/api/v1/public/availability", query_string={"resource": "²", "date": "2026-11-02"})
        self.assertEqual(r.status_code, 422)


class TestCustomerLogout(Base):
    def test_a_cookie_session_is_really_ended(self):
        body = {"name": "x", "username": "zed123", "password": "customer-pass-1"}
        self.site.jpost("/api/v1/public/register", body, csrf=False)
        self.site.post("/portal/login", data=body)
        self.assertEqual(self.site.get("/api/v1/customer/credit").status_code, 200)
        token = self.site.c.get_cookie("wy_cust").value
        self.assertEqual(self.site.jpost("/api/v1/customer/logout").status_code, 200)
        self.assertEqual(self.site.get("/api/v1/customer/credit").status_code, 401)
        # the old token must be dead on the server, not only removed from this browser
        self.site.c.set_cookie("wy_cust", token)
        self.assertEqual(self.site.get("/api/v1/customer/credit").status_code, 401)


class TestMalformedUrls(Base):
    def test_a_broken_origin_or_referer_is_refused(self):
        for header in ("Origin", "Referer"):
            r = self.o.jpost("/api/v1/customers", {}, headers={header: "http://["})
            self.assertEqual(r.status_code, 403, header)
        r = self.site.jpost("/api/v1/public/login", {}, headers={"Origin": "http://["}, csrf=False)
        self.assertEqual(r.status_code, 403)

    def test_broken_portal_links_are_ignored(self):
        for kw in ({"login_url": "http://["}, {"orig": "http://["}):
            self.assertLess(self.e.client().portal_entry(**kw).status_code, 400, kw)


class TestContainersInTextFields(Base):
    def test_objects_and_lists_are_refused_and_nothing_is_stored(self):
        staff = {"username": "u1", "name": "n", "password": "a-very-long-passphrase"}
        calls = (
            ("/api/v1/customers", {"name": {"a": 1}, "phone": "09121110000"}),
            ("/api/v1/staff", {**staff, "role": []}),
            ("/api/v1/staff", {**staff, "role": {}}),
            ("/api/v1/reservations", {"name": "n", "phone": "09121110001", "note": {"a": 1}}),
            ("/api/v1/sales", {"plan_id": self.plan, "phone": "09121110002", "name": ["a"]}),
        )
        for path, body in calls:
            self.refused(self.o.jpost(path, body, headers={"Idempotency-Key": "k1"}))
        self.assertEqual(self.one("SELECT COUNT(*) FROM accounts"), 0)
        self.assertEqual(self.one("SELECT COUNT(*) FROM staff WHERE username='u1'"), 0)

    def test_null_or_unknown_values_in_required_fields_are_refused(self):
        sale = {"plan_id": self.plan, "phone": "09121110003"}
        staff = {"username": None, "name": None, "role": "cashier", "password": "a-very-long-passphrase"}
        router = {"branch_id": 1, "code": "r9", "name": None, "host": "10.0.0.9", "username": "a",
                  "password": "p"}
        for i, (path, body) in enumerate((
            ("/api/v1/sales", {**sale, "kind": None}),
            ("/api/v1/sales", {**sale, "plan_id": None}),
            ("/api/v1/sales", {**sale, "quantity": None}),
            ("/api/v1/staff", staff),
            ("/api/v1/routers", router),
            ("/api/v1/discounts", {"name": "d", "kind": "fixed", "value": None}),
        )):
            r = self.o.jpost(path, body, headers={"Idempotency-Key": f"n{i}"})
            self.assertEqual(r.status_code, 422, (path, body, r.get_data(as_text=True)[:200]))
        r = self.o.jpost(f"/api/v1/plans/{self.plan}", {"branch_id": 99}, method="patch")
        self.refused(r, "invalid_plan")


class TestApiKeys(Base):
    def make(self, **kw):
        return self.o.jpost("/api/v1/api-keys", {"name": "k", "scopes": ["plans:read"], **kw})

    def use(self, key):
        return self.e.client().get("/api/v1/plans", headers={"Authorization": "Bearer " + key}).status_code

    def test_malformed_values_create_no_key(self):
        for bad in ({"expires_at": "garbage"}, {"expires_at": 5}, {"expires_at": "2027-01-01T10:00:00"},
                    {"per_minute": 0}, {"per_minute": -1}, {"per_minute": "abc"}, {"per_minute": 1.5},
                    {"per_minute": True}, {"name": 5}, {"name": " "}):
            self.refused(self.make(**bad))
        for scopes in (5, "plans:read", [{}], [], ["root"]):
            self.refused(self.make(scopes=scopes), "invalid_scopes")
        self.assertEqual(self.one("SELECT COUNT(*) FROM api_keys"), 0)

    def test_a_time_with_an_offset_is_stored_in_utc_and_honoured(self):
        key = self.make(expires_at="2026-11-01T13:00:00+03:30").get_json()["data"]["api_key"]
        self.assertEqual(self.one("SELECT expires_at FROM api_keys"), "2026-11-01T09:30:00Z")
        self.assertEqual(self.use(key), 200)
        self.e.clock.advance(1800)
        self.assertEqual(self.use(key), 401)

    def test_an_old_key_with_an_unreadable_expiry_is_refused_not_a_crash(self):
        key = self.make().get_json()["data"]["api_key"]
        self.e.conn.execute("UPDATE api_keys SET expires_at='garbage'")
        self.assertEqual(self.use(key), 401)


class TestSettings(Base):
    def test_wrong_types_are_refused_and_nothing_changes(self):
        before = settings.get_all(self.e.conn)
        for body in ({"support_phone": {"a": 1}}, {"support_phone": None}, {"welcome_text": [1]},
                     {"reservation_enabled": {"a": 1}}, {"reservation_enabled": None},
                     {"reservation_enabled": "maybe"}, {"slot_minutes": 30.9}, {"min_slots": True}):
            self.refused(self.o.jpost("/api/v1/settings", body, method="put"), "invalid_settings")
        self.assertEqual(settings.get_all(self.e.conn), before)

    def test_the_usual_spellings_still_work(self):
        body = {"reservation_enabled": False, "auto_confirm": "true", "slot_minutes": "30", "min_slots": 2.0}
        self.assertEqual(self.o.jpost("/api/v1/settings", body, method="put").status_code, 200)
        s = settings.get_all(self.e.conn)
        self.assertEqual((s["reservation_enabled"], s["auto_confirm"], s["min_slots"]), (0, 1, 2))


class TestPublicRegistration(Base):
    def register(self, **kw):
        body = {"name": "x", "username": "user1", "password": "customer-pass-1", **kw}
        return self.e.client().jpost("/api/v1/public/register", body, csrf=False)

    def test_a_wrongly_typed_field_is_invalid_input(self):
        for phone in ([], {}, False, 0, 9121234567):
            self.refused(self.register(phone=phone))
        self.refused(self.register(name=True, username=None))
        self.assertEqual(self.one("SELECT COUNT(*) FROM accounts"), 0)

    def test_the_phone_stays_optional(self):
        self.assertEqual(self.register(phone=None).status_code, 201)
        self.assertEqual(self.register(username="user2", phone="").status_code, 201)


class TestStaffForms(Base):
    def send(self, path, data):
        r = self.o.post(path, data=data, page="/admin/")
        self.assertEqual(r.status_code, 302, (path, data, r.get_data(as_text=True)[:200]))

    def test_non_numbers_in_plan_and_menu_fields_change_nothing(self):
        for bad in ({"down_kbps": "x"}, {"up_kbps": "x"}, {"time_minutes": "x"}, {"time_minutes": "nan"},
                    {"time_minutes": "inf"}, {"data_mb": "x"}, {"validity_hours": "x"}, {"id": "x"}):
            self.send("/admin/plans", {"name": "New", "price": "1", "time_minutes": "10", **bad})
        self.send("/admin/menu", {"id": "x", "name": "Tea", "price": "1"})
        self.assertEqual(self.one("SELECT COUNT(*) FROM plans"), 1)
        self.assertEqual(self.one("SELECT COUNT(*) FROM menu_items"), 0)

    def test_an_unreadable_quantity_stops_the_whole_charge(self):
        aid = self.e.customer()
        now = util.iso()
        for name in ("tea", "cake"):
            self.e.conn.execute(
                "INSERT INTO menu_items(name,category,price,active,created_at,updated_at) "
                "VALUES(?,'',5,1,?,?)", (name, now, now))
        for bad in ({"qty_1": "1", "qty_2": "x"}, {"qty_1": "1", "qty_2": "1.5"}, {"qty_x": "1"},
                    {"qty_": "2"}):
            self.send(f"/admin/tab/{aid}/charge", bad)
        self.assertEqual(self.one("SELECT COUNT(*) FROM charges"), 0)
        self.send(f"/admin/tab/{aid}/charge", {"qty_1": "۲", "qty_2": ""})
        self.assertEqual(self.one("SELECT SUM(amount) FROM charges"), 10)


if __name__ == "__main__":
    unittest.main()
