"""R-101: customers share the cafe's public IP, so a guest's wrong passwords must not lock the staff out.
R-104: a changed SECRET_KEY is reported."""
import re, unittest
from tests.support.web import WebEnv
from wifiyar import health, security


class LoginLock(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.e.add_staff("boss", "manager")

    def tearDown(self):
        self.e.close()

    def attempt(self, user, pw):
        return self.e.client().jpost("/api/v1/auth/login", {"username": user, "password": pw}).status_code

    def test_wrong_names_from_a_guest_leave_the_staff_able_to_sign_in(self):
        for i in range(15):
            self.attempt("x%d" % i, "no")
        self.assertEqual(self.attempt("boss", "a-very-long-passphrase"), 200)

    def test_ten_wrong_passwords_lock_that_name_only(self):
        for _ in range(10):
            self.assertEqual(self.attempt("boss", "no"), 401)
        self.assertEqual(self.attempt("boss", "a-very-long-passphrase"), 429)
        self.assertEqual(self.attempt("cashier1", "a-very-long-passphrase"), 200)

    def test_the_html_login_page_locks_the_same_way(self):
        c = self.e.client()

        def post(user, pw):
            html = c.get("/admin/login").get_data(as_text=True)
            token = re.search(r'name="csrf_token" value="([0-9a-f]+)"', html).group(1)
            return c.post(
                "/admin/login", data={"username": user, "password": pw, "csrf_token": token}
            ).status_code
        self.assertEqual({post("ghost%d" % i, "x") for i in range(30)}, {200}, "fake names lock nobody")
        self.assertEqual([post("boss", "wrong-pass-123") for _ in range(12)], [200] * 10 + [429] * 2)
        self.assertEqual(post("boss", "a-very-long-passphrase"), 429, "locked even with the right password")

    def test_successful_logins_use_up_nothing(self):
        for _ in range(12):
            self.assertEqual(self.attempt("boss", "a-very-long-passphrase"), 200)

    def test_a_hundred_failures_from_one_address_stop_it(self):
        for i in range(100):
            self.attempt("y%d" % i, "no")
        self.assertEqual(self.attempt("boss", "a-very-long-passphrase"), 429)


class KeyFingerprint(unittest.TestCase):
    def test_a_changed_secret_key_is_reported(self):
        e = WebEnv(gateway=False)
        try:
            self.assertEqual(security.check_key_fingerprint(e.conn, e.cfg.SECRET_KEY)[0], "ok")
            self.assertEqual(security.check_key_fingerprint(e.conn, "another-key" * 5)[0], "degraded")
            health.run_checks(e.conn, e.cfg, internet=False)
            row = e.conn.execute("SELECT status FROM health_state WHERE component='secret_key'").fetchone()
            self.assertEqual(row["status"], "ok")
        finally:
            e.close()
