"""R-010: the generic create/update API for menu items and rooms/tables rejects values of the wrong type instead of
storing them (a text capacity used to break seating), and never returns database error text."""
import sqlite3, unittest
from tests.support.web import WebEnv


class Base(unittest.TestCase):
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


class TestResources(Base):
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
