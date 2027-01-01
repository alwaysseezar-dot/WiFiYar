"""Regression tests for bad input that used to crash a route, pretend to succeed or be silently stored."""
import datetime, sqlite3, unittest
from tests.support.web import WebEnv
from wifiyar import settings, util


class Base(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.e.add_staff("own", "owner")
        self.o = self.e.client()
        self.o.staff_login("own")
        self.c = self.o
        self.site = self.e.client()
        self.plan = self.e.plan()

    def tearDown(self):
        self.e.close()

    def one(self, sql, *args):
        return self.e.conn.execute(sql, args).fetchone()[0]

    def rows(self, sql):
        return [tuple(row) for row in self.e.conn.execute(sql).fetchall()]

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


class ResourceApiBase(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.e.add_staff("own", "owner")
        self.c = self.e.client()
        self.c.staff_login("own")
    def tearDown(self):
        self.e.close()
    def res(self, **kw):
        b = {"name": "Table", "capacity": 4, "price_per_hour": 1000}
        b.update(kw)
        return self.c.jpost("/api/v1/resources", b)
    def rows(self, sql):
        return [tuple(r) for r in self.e.conn.execute(sql).fetchall()]



class TestResources(ResourceApiBase):
    def test_a_text_capacity_is_refused_and_nothing_is_stored(self):
        r = self.res(capacity="abc")
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.rows("SELECT id FROM resources"), [])

    def test_whole_numbers_given_as_text_or_as_x_point_zero_are_accepted_and_stored_as_integers(self):
        self.assertEqual(self.res(capacity="4", price_per_hour="1500").status_code, 201)
        self.assertEqual(self.res(name="B", capacity=3.0).status_code, 201)
        self.assertEqual(
            self.rows("SELECT capacity, typeof(capacity), price_per_hour, typeof(price_per_hour) FROM resources ORDER BY id"),
            [(4, "integer", 1500, "integer"), (3, "integer", 1000, "integer")]
        )

    def test_fractions_booleans_zero_capacity_and_huge_numbers_are_refused(self):
        for bad in (2.5, True, 0, -1, 10 ** 15, None, "", "1e3", [1]):
            self.assertEqual(self.res(capacity=bad).status_code, 422, f"capacity={bad!r}")
        self.assertEqual(self.rows("SELECT id FROM resources"), [])

    def test_a_negative_price_is_refused_on_create_and_on_update_without_database_text(self):
        self.assertEqual(self.res(price_per_hour=-5).status_code, 422)
        rid = self.res().get_json()["data"]["id"]
        r = self.c.jpost(f"/api/v1/resources/{rid}", {"price_per_hour": -5}, method="patch")
        self.assertEqual(r.status_code, 422)
        msg = r.get_json()["error"]["message"].lower()
        for leak in ("constraint", "check", "sqlite", "price_per_hour>="):
            self.assertNotIn(leak, msg)
        self.assertEqual(self.rows("SELECT price_per_hour FROM resources"), [(1000,)])

    def test_update_applies_the_same_checks(self):
        rid = self.res().get_json()["data"]["id"]
        self.assertEqual(
            self.c.jpost(f"/api/v1/resources/{rid}", {"capacity": "abc"}, method="patch").status_code, 422
        )
        ok = self.c.jpost(f"/api/v1/resources/{rid}", {"capacity": "6", "active": False}, method="patch")
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(
            self.rows("SELECT capacity, typeof(capacity), active FROM resources"), [(6, "integer", 0)]
        )

    def test_flags_text_and_map_coordinates_are_checked(self):
        self.assertEqual(self.res(whole_only="maybe").status_code, 422)
        self.assertEqual(self.res(active=None).status_code, 422)
        self.assertEqual(self.res(name="").status_code, 422)
        self.assertEqual(self.res(name=7).status_code, 422)
        self.assertEqual(self.res(name="x" * 500).status_code, 422)
        self.assertEqual(self.res(map_x=150).status_code, 422)
        self.assertEqual(self.res(map_y="left").status_code, 422)
        self.assertEqual(self.rows("SELECT id FROM resources"), [])
        self.assertEqual(
            self.res(whole_only=True, needs_approval="yes", map_x=12.5, map_y=None).status_code, 201
        )
        self.assertEqual(self.rows("SELECT whole_only, needs_approval, map_x FROM resources"), [(1, 1, 12.5)])

    def test_unknown_fields_are_ignored_as_before(self):
        self.assertEqual(self.res(branch_id=99, evil="x").status_code, 201)
        self.assertEqual(self.rows("SELECT branch_id FROM resources"), [(None,)])

    def test_a_database_error_never_reaches_the_caller(self):
        from wifiyar import audit
        real = audit.log
        def boom(*a, **k):
            raise sqlite3.OperationalError("secret table detail")
        audit.log = boom
        try:
            r = self.res()
        finally:
            audit.log = real
        self.assertEqual(r.status_code, 422)
        self.assertNotIn("secret", r.get_data(as_text=True))
        self.assertEqual(self.rows("SELECT id FROM resources"), [], "the failed write was rolled back")


class TestExternalLinks(Base):
    def test_duplicate_external_reference_returns_a_fixed_conflict(self):
        first = self.e.customer("09121234001")
        second = self.e.customer("09121234002")
        ok = self.c.jpost(f"/api/v1/links/erp/customer/{first}", {"ref": "customer-001"}, method="put")
        self.assertEqual(ok.status_code, 200, ok.get_data(as_text=True))
        duplicate = self.c.jpost(
            f"/api/v1/links/erp/customer/{second}", {"ref": "customer-001"}, method="put"
        )
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(duplicate.get_json()["error"]["code"], "ref_in_use")
        self.assertNotIn("UNIQUE", duplicate.get_data(as_text=True))

    def test_unexpected_database_error_is_a_generic_server_failure(self):
        from wifiyar import audit
        account = self.e.customer("09121234003")
        real_log = audit.log
        def fail_audit(*args, **kwargs):
            raise sqlite3.OperationalError("private database diagnostic")
        audit.log = fail_audit
        try:
            response = self.c.jpost(
                f"/api/v1/links/erp/customer/{account}", {"ref": "customer-003"}, method="put"
            )
        finally:
            audit.log = real_log
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.get_json()["error"]["code"], "internal_error")
        self.assertNotIn("private database diagnostic", response.get_data(as_text=True))
        self.assertEqual(self.rows("SELECT id FROM external_refs"), [])


class TestMenu(Base):
    def item(self, **kw):
        b = {"name": "Tea", "price": 1500}
        b.update(kw)
        return self.c.jpost("/api/v1/menu", b)

    def test_menu_prices_must_be_whole_non_negative_numbers(self):
        self.assertEqual(self.item(price="abc").status_code, 422)
        self.assertEqual(self.item(price=-1).status_code, 422)
        self.assertEqual(self.item(price=1.5).status_code, 422)
        self.assertEqual(self.item(price="2500").status_code, 201)
        self.assertEqual(self.rows("SELECT price, typeof(price) FROM menu_items"), [(2500, "integer")])

    def test_menu_update_is_checked_too(self):
        iid = self.item().get_json()["data"]["id"]
        self.assertEqual(
            self.c.jpost(f"/api/v1/menu/{iid}", {"price": "free"}, method="patch").status_code, 422
        )
        self.assertEqual(
            self.c.jpost(f"/api/v1/menu/{iid}", {"price": 1800, "sort_order": 5}, method="patch").status_code,
            200
        )
        self.assertEqual(self.rows("SELECT price, sort_order FROM menu_items"), [(1800, 5)])



if __name__ == "__main__":
    unittest.main()
