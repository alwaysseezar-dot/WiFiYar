"""R-402: a website (Bearer) session must end when it should: on the customer's own password change, on a
staff reset, and when the customer presses 'sign out' on the site."""
import unittest
from tests.test_site_public_api import Base, ORIGIN
from wifiyar.services import accounts

PHONE = "09121234567"


class TestSiteSessions(Base):
    def setUp(self):
        super().setUp()
        self.e.customer(PHONE)                       # password: customer-pass-1
        self.h = {"Origin": ORIGIN}
        self.aid = self.e.conn.execute("SELECT id FROM accounts WHERE phone=?", (PHONE,)).fetchone()["id"]

    def login(self):
        r = self.site.c.post(
            "/api/v1/public/login", json={"phone": PHONE, "password": "customer-pass-1"}, headers=self.h
        )
        self.assertEqual(r.status_code, 200)
        return r.get_json()["data"]["access_token"]

    def status(self, token):
        return self.site.c.get(
            "/api/v1/customer/credit", headers={**self.h, "Authorization": f"Bearer {token}"}
        ).status_code

    def test_changing_the_password_signs_out_the_website_sessions(self):
        t1, t2 = self.login(), self.login()
        self.assertEqual((self.status(t1), self.status(t2)), (200, 200))
        accounts.change_customer_password(
            self.e.conn, self.e.cfg, self.aid, "customer-pass-1", "new-password-123"
        )
        self.assertEqual((self.status(t1), self.status(t2)), (401, 401))

    def test_a_staff_reset_signs_out_the_website_sessions(self):
        t = self.login()
        accounts.reset_customer_password(self.e.conn, self.e.cfg, self.aid, "temporary-pass-9")
        self.assertEqual(self.status(t), 401)

    def test_sign_out_on_the_site_ends_only_that_session(self):
        t1, t2 = self.login(), self.login()
        r = self.site.c.post("/api/v1/customer/logout", headers={**self.h, "Authorization": f"Bearer {t1}"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual((self.status(t1), self.status(t2)), (401, 200))

    def test_sign_out_without_a_valid_session_is_refused(self):
        r = self.site.c.post("/api/v1/customer/logout", headers={**self.h, "Authorization": "Bearer nope"})
        self.assertEqual(r.status_code, 401)
        r = self.site.c.post("/api/v1/customer/logout", headers=self.h)
        self.assertIn(r.status_code, (401, 403))

    def test_an_api_key_cannot_use_the_customer_sign_out(self):
        r = self.site.c.post("/api/v1/customer/logout", headers=self.H)
        self.assertEqual(r.status_code, 403)


if __name__ == "__main__":
    unittest.main()
