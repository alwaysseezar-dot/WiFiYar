"""R-101/R-203: customers share the cafe's public IP, so a guest's wrong passwords or invented names must not lock the staff out.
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

    def test_a_hundred_made_up_names_do_not_lock_the_staff(self):
        """R-203/D: a guest on the cafe Wi-Fi shares the cafe's address; invented names must lock nobody."""
        for i in range(105):
            self.attempt("y%d" % i, "no")
        self.assertEqual(self.attempt("boss", "a-very-long-passphrase"), 200)

    def test_a_hundred_failures_against_real_names_still_stop_the_address(self):
        names = ["r%d" % i for i in range(10)]
        for n in names:
            self.e.add_staff(n, "cashier")
        for n in names:
            for _ in range(10):
                self.assertEqual(self.attempt(n, "no"), 401)
        self.assertEqual(self.attempt("boss", "a-very-long-passphrase"), 429)

    def test_made_up_and_real_names_answer_alike_so_names_cannot_be_probed(self):
        c = self.e.client()
        real = c.jpost("/api/v1/auth/login", {"username": "boss", "password": "no"})
        fake = c.jpost("/api/v1/auth/login", {"username": "nobody", "password": "no"})
        self.assertEqual((real.status_code, real.get_data()), (fake.status_code, fake.get_data()))
        for _ in range(9):
            self.attempt("nobody", "no")
            self.attempt("boss", "no")
        self.assertEqual(self.attempt("nobody", "no"), 429, "a made-up name locks per name like a real one")
        self.assertEqual(self.attempt("boss", "no"), 429)

    def test_a_flood_of_made_up_names_stops_costing_a_password_hash(self):
        from unittest.mock import patch
        self.e.app.extensions["wy"].cfg.LOGIN_UNKNOWN_RATE = (20, 300)       # the running app has its own config object
        hashed = []
        real = security.dummy_verify
        with patch.object(security, "dummy_verify", lambda pw: (hashed.append(1), real(pw))[1]), \
                patch.object(security, "flooded_login_delay", lambda: None):
            for i in range(20):
                self.assertEqual(self.attempt("z%d" % i, "no"), 401)
            self.assertEqual(len(hashed), 20)
            audits = self.e.conn.execute(
                "SELECT COUNT(*) FROM audit_log WHERE action='staff.login_failed'"
            ).fetchone()[0]
            flooded = [self.attempt("w%d" % i, "no") for i in range(30)]
            self.assertEqual(
                set(flooded), {401}, "a flooded made-up name gets the same answer as any wrong login"
            )
            self.assertEqual(len(hashed), 20, "no further hashing once the flood budget is used")
            self.assertEqual(
                self.e.conn.execute("SELECT COUNT(*) FROM audit_log WHERE action='staff.login_failed'").fetchone()[0],
                audits, "a flood does not fill the audit log")
            self.assertEqual(
                self.attempt("boss", "a-very-long-passphrase"), 200, "a real name is never flooded out"
            )


    def test_public_staff_login_requires_pre_enrolled_totp(self):
        cfg = self.e.app.extensions["wy"].cfg
        cfg.REQUIRE_2FA_ROLES = ["manager"]
        cfg.REQUIRE_TOTP_ENROLLED_LOGIN = True
        response = self.e.client().jpost(
            "/api/v1/auth/login",
            {"username": "boss", "password": "a-very-long-passphrase"}
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.get_json()["error"]["code"], "two_factor_not_enrolled")
        row = self.e.conn.execute(
            "SELECT failed_attempts,totp_enabled FROM staff WHERE username='boss'"
        ).fetchone()
        self.assertEqual(row["failed_attempts"], 0, "correct password must not count as a bad attempt")
        self.assertEqual(row["totp_enabled"], 0)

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
