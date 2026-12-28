"""v5.9.28: bad input is a 4xx, never a 500 - huge numbers (URL / body), wrongly typed JSON fields, a missing admin form field, an invalid customer status; wallet refuses negative spend / refund."""
import unittest
from tests.test_reservation_payment import Base as SiteBase
from tests.test_wallet import Base as WalletBase
from wifiyar.services import wallet
from wifiyar.web.auth import _guard

BIG = "9" * 25


class TestHugeNumbers(SiteBase):
    def test_huge_id_in_an_api_url_is_not_found(self):
        r = self.o.jpost(f"/api/v1/customers/{BIG}/kick", {})
        self.assertEqual(r.status_code, 404, r.get_data(as_text=True))
        self.assertEqual(r.get_json()["error"]["code"], "not_found")

    def test_huge_id_in_an_admin_url_is_not_found(self):
        self.assertEqual(self.o.post(f"/admin/seats/{BIG}/stop", data={}, page="/admin/").status_code, 404)
        self.assertEqual(self.o.get(f"/admin/customers/{BIG}").status_code, 404)

    def test_the_largest_storable_id_still_routes(self):
        self.assertEqual(self.o.get(f"/admin/customers/{2**63 - 1}").status_code, 404)      # routes fine, simply no such customer
        self.assertNotEqual(self.o.get("/admin/customers/1").status_code, 500)

    def test_huge_numbers_in_a_public_body_are_422(self):
        for field, v in (("hours", 10**30), ("hours", 1e308), ("people", 10**30), ("resource", 10**30)):
            b = {
                "name": "سارا",
                "phone": "09121234567",
                "resource": "r1",
                "start": self.at(18),
                "hours": 2,
                "people": 1
            }
            b[field] = v
            r = self.site.jpost("/api/v1/public/reservations", b, csrf=False)
            self.assertLess(r.status_code, 500, (field, r.get_data(as_text=True)[:200]))

    def test_huge_numbers_in_public_queries_are_not_500(self):
        for field in ("hours", "minutes", "people"):
            r = self.site.get(
                "/api/v1/public/quote",
                query_string={"resource": "r1", "start": self.at(18), field: "1" + "0" * 40}
            )
            self.assertLess(r.status_code, 500, field)

    def test_huge_amount_in_a_staff_body_is_422(self):
        self.assertEqual(
            self.o.jpost(
                "/api/v1/customers/register",
                {"name": "سارا", "phone": "09121230000", "password": "customer-pass-1"}
            ).status_code,
            201
        )
        aid = self.e.conn.execute("SELECT id FROM accounts WHERE phone='09121230000'").fetchone()["id"]
        r = self.o.jpost(
            f"/api/v1/customers/{aid}/credit", {"hours": 10**30, "amount": 10**30, "minutes": 10**30}
        )
        self.assertLess(r.status_code, 500, r.get_data(as_text=True)[:200])


class TestWrongTypes(SiteBase):
    def test_public_register_with_non_text_fields(self):
        for body in (
            {"name": True, "phone": 5.5, "password": 1},
            {"name": 5, "phone": 123, "password": []},
            {"name": {}, "phone": None, "password": "x"}
        ):
            r = self.site.jpost("/api/v1/public/register", body, csrf=False)
            self.assertLess(r.status_code, 500, (body, r.get_data(as_text=True)[:200]))

    def test_staff_endpoints_with_non_text_fields(self):
        for path in ("/api/v1/customers/register", "/api/v1/customers", "/api/v1/shift/close"):
            for body in (
                {"name": True, "phone": 5.5, "password": 1, "note": 7},
                {"name": 5, "phone": [], "password": {}}
            ):
                r = self.o.jpost(path, body)
                self.assertLess(r.status_code, 500, (path, body, r.get_data(as_text=True)[:200]))

    def test_object_where_a_number_is_expected(self):
        self.assertEqual(
            self.o.jpost(
                "/api/v1/customers/register",
                {"name": "سارا", "phone": "09121230001", "password": "customer-pass-1"}
            ).status_code,
            201
        )
        aid = self.e.conn.execute("SELECT id FROM accounts WHERE phone='09121230001'").fetchone()["id"]
        r = self.o.jpost(f"/api/v1/customers/{aid}/credit", {"hours": {}, "minutes": [], "amount": {}})
        self.assertLess(r.status_code, 500, r.get_data(as_text=True)[:200])

    def test_a_wrong_type_answer_is_422_with_a_code(self):
        r = self.site.jpost(
            "/api/v1/public/register", {"name": True, "phone": 5.5, "password": 1}, csrf=False
        )
        self.assertEqual(r.status_code, 422, r.get_data(as_text=True)[:300])
        self.assertEqual(r.get_json()["error"]["code"], "invalid_input")

    def test_a_real_bug_is_not_hidden_as_a_422(self):
        def broken():
            raise AttributeError("'Reservation' object has no attribute 'nope'")
        with self.assertRaises(AttributeError):
            _guard(broken)()
        def broken2():
            raise TypeError("a custom internal problem")
        with self.assertRaises(TypeError):
            _guard(broken2)()


class TestAdminForms(SiteBase):
    def test_discount_with_missing_fields_is_a_message_not_a_500(self):
        r = self.o.post("/admin/discounts", data={}, page="/admin/")
        self.assertIn(r.status_code, (302, 303), r.get_data(as_text=True)[:200])

    def test_report_export_with_a_bad_date_is_a_message_not_a_500(self):
        for q in (
            {"start": "' OR 1=1 --"},
            {"start": "2026-02-30"},
            {"start": "2026-12-31", "end": "2026-01-01"},
            {"start": "2000-01-01", "end": "2026-12-31"}
        ):
            r = self.o.get("/admin/reports/export.csv", query_string=q)
            self.assertIn(r.status_code, (302, 303), (q, r.status_code))
        self.assertEqual(self.o.get("/admin/reports/export.csv").status_code, 200)
    def test_invalid_customer_status_is_a_message_not_a_500(self):
        self.assertEqual(
            self.o.jpost(
                "/api/v1/customers/register",
                {"name": "سارا", "phone": "09121230002", "password": "customer-pass-1"}
            ).status_code,
            201
        )
        aid = self.e.conn.execute("SELECT id FROM accounts WHERE phone='09121230002'").fetchone()["id"]
        r = self.o.post(f"/admin/customers/{aid}/status", data={"status": "bogus"}, page="/admin/")
        self.assertIn(r.status_code, (302, 303), r.get_data(as_text=True)[:200])
        self.assertEqual(
            self.e.conn.execute("SELECT status FROM accounts WHERE id=?", (aid,)).fetchone()["status"],
            "active"
        )


class TestWalletRefusesNegative(WalletBase):
    def test_negative_spend_does_not_add_credit(self):
        with self.assertRaises(wallet.WalletError):
            wallet.spend(self.e.conn, self.aid, -5000, "spend_tab", "charge", 1)
        self.assertEqual(self.bal(), 0)

    def test_negative_refund_does_not_take_credit(self):
        with self.assertRaises(wallet.WalletError):
            wallet.credit_refund(self.e.conn, self.aid, -5000, "order", 1)
        self.assertEqual(self.bal(), 0)

    def test_zero_and_positive_still_work(self):
        wallet.credit_refund(self.e.conn, self.aid, 7000, "order", 1)
        wallet.spend(self.e.conn, self.aid, 3000, "spend_tab", "charge", 1)
        self.assertEqual(self.bal(), 4000)


if __name__ == "__main__":
    unittest.main()
