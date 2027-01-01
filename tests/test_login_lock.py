"""R-101/R-203: login throttles must not lock accounts across source IPs or reveal username existence."""
import json
import re
import threading
import unittest
from tests.support.web import WebEnv
from wifiyar import db, health, security, secrets_store


class LoginLock(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.e.add_staff("boss", "manager")
        self.e.customer("09120000007")

    def tearDown(self):
        self.e.close()

    def post(self, path, data, ip="198.51.100.10"):
        client = self.e.client().c
        response = client.get("/api/v1/csrf", environ_overrides={"REMOTE_ADDR": ip})
        token = response.get_json()["data"]["csrf_token"]
        return client.post(
            path,
            data=json.dumps(data),
            content_type="application/json",
            headers={"X-CSRF-Token": token},
            environ_overrides={"REMOTE_ADDR": ip}
        )

    def attempt(self, user, pw, ip="198.51.100.10"):
        return self.post("/api/v1/auth/login", {"username": user, "password": pw}, ip)

    def test_attacker_ip_cannot_lock_staff_out_on_another_ip(self):
        for _ in range(10):
            self.assertEqual(self.attempt("boss", "wrong-password", "198.51.100.10").status_code, 401)
        self.assertEqual(self.attempt("boss", "wrong-password", "198.51.100.10").status_code, 429)
        self.assertEqual(self.attempt("boss", "a-very-long-passphrase", "198.51.100.11").status_code, 200)

    def test_real_and_invented_usernames_have_identical_responses_after_ip_pressure(self):
        for i in range(30):
            self.attempt(f"invented-{i}", "wrong-password")
        real = self.attempt("boss", "wrong-password")
        fake = self.attempt("ghost", "wrong-password")
        self.assertEqual((real.status_code, real.get_data()), (fake.status_code, fake.get_data()))
        self.assertEqual(real.status_code, 401)

    def test_shared_ip_budget_never_hard_blocks_a_different_staff_pair(self):
        cfg = self.e.app.extensions["wy"].cfg
        cfg.LOGIN_IP_RATE = (5, 300)
        for i in range(12):
            self.attempt(f"random-{i}", "wrong-password")
        self.assertEqual(self.attempt("boss", "a-very-long-passphrase").status_code, 200)

    def test_successful_logins_are_not_counted(self):
        for _ in range(12):
            self.assertEqual(self.attempt("boss", "a-very-long-passphrase").status_code, 200)
        blocked, _ = security.login_throttle(self.e.conn, self.e.cfg, "198.51.100.10", "boss", "staff")
        self.assertFalse(blocked)

    def test_a_totp_code_cannot_be_replayed(self):
        # regression: the accepted step was written non-atomically (verify, then UPDATE), so
        # two concurrent sign-ins with the SAME code both succeeded; the step is now claimed
        # with a compare-and-swap and a second claim of the same step loses
        from wifiyar import util
        from wifiyar.services import accounts
        sid = self.e.conn.execute("SELECT id FROM staff WHERE username='boss'").fetchone()["id"]
        secret = security.totp_new_secret()
        self.e.conn.execute(
            "UPDATE staff SET totp_enabled=1,totp_secret=?,totp_last_step=0 WHERE id=?",
            (secrets_store.encrypt(self.e.cfg.MASTER_KEY, secret), sid)
        )
        code = security.totp_code(secret, int(util.now().timestamp()) // 30)
        st, _ = accounts.staff_login(self.e.conn, self.e.cfg, "boss", "a-very-long-passphrase", code)
        self.assertEqual(st, "ok")
        st, _ = accounts.staff_login(self.e.conn, self.e.cfg, "boss", "a-very-long-passphrase", code)
        self.assertEqual(st, "bad", "the same code a second time is a replay")
        step = int(util.now().timestamp()) // 30 + 5
        self.assertTrue(accounts._claim_totp_step(self.e.conn, sid, step))
        self.assertFalse(
            accounts._claim_totp_step(self.e.conn, sid, step), "CAS: a concurrent claim of the same step loses"
        )
        self.assertFalse(accounts._claim_totp_step(self.e.conn, sid, step - 1))

    def test_totp_step_claim_is_atomic_across_sqlite_connections(self):
        from wifiyar.services import accounts
        sid = self.e.conn.execute("SELECT id FROM staff WHERE username='boss'").fetchone()["id"]
        step = 987654
        connections = [
            db.connect(self.e.cfg.DB_PATH, ensure_wal=False),
            db.connect(self.e.cfg.DB_PATH, ensure_wal=False),
        ]
        barrier = threading.Barrier(2)
        results, errors = [], []
        def claim(conn):
            try:
                barrier.wait(timeout=5)
                results.append(accounts._claim_totp_step(conn, sid, step))
            except Exception as exc:
                errors.append(exc)
        threads = [threading.Thread(target=claim, args=(conn,)) for conn in connections]
        try:
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=10)
            self.assertFalse(any(thread.is_alive() for thread in threads), "both SQLite claims finish")
            self.assertEqual(errors, [])
            self.assertEqual(sorted(results), [False, True])
            self.assertEqual(
                self.e.conn.execute("SELECT totp_last_step FROM staff WHERE id=?", (sid,)).fetchone()[0],
                step
            )
        finally:
            for conn in connections:
                conn.close()

    def test_missing_encrypted_totp_secret_fails_closed_without_a_500(self):
        sid = self.e.conn.execute("SELECT id FROM staff WHERE username='boss'").fetchone()["id"]
        self.e.conn.execute("UPDATE staff SET totp_enabled=1,totp_secret=NULL WHERE id=?", (sid,))
        response = self.attempt("boss", "a-very-long-passphrase")
        self.assertEqual(response.status_code, 401)
        self.assertTrue(
            self.e.conn.execute(
                "SELECT 1 FROM audit_log WHERE action='staff.totp_secret_unavailable' AND target_id=?",
                (str(sid),)
            ).fetchone()
        )

    def test_totp_disable_retains_the_claimed_step(self):
        from wifiyar.services import accounts
        sid = self.e.conn.execute("SELECT id FROM staff WHERE username='boss'").fetchone()["id"]
        secret = security.totp_new_secret()
        self.e.conn.execute(
            "UPDATE staff SET totp_enabled=1,totp_secret=?,totp_last_step=0 WHERE id=?",
            (secrets_store.encrypt(self.e.cfg.MASTER_KEY, secret), sid)
        )
        step = int(self.e.clock().timestamp()) // 30
        code = security.totp_code(secret, step)
        accounts.totp_disable(self.e.conn, self.e.cfg, sid, "a-very-long-passphrase", code)
        row = self.e.conn.execute(
            "SELECT totp_enabled,totp_secret,totp_last_step FROM staff WHERE id=?", (sid,)
        ).fetchone()
        self.assertEqual((row["totp_enabled"], row["totp_secret"], row["totp_last_step"]), (0, None, step))

    def test_totp_failures_never_set_account_wide_locked_until(self):
        sid = self.e.conn.execute("SELECT id FROM staff WHERE username='boss'").fetchone()["id"]
        self.e.conn.execute(
            "UPDATE staff SET totp_enabled=1,totp_secret=? WHERE id=?",
            (secrets_store.encrypt(self.e.cfg.MASTER_KEY, security.totp_new_secret()), sid)
        )
        for _ in range(4):
            self.assertEqual(self.attempt("boss", "a-very-long-passphrase").status_code, 401)
        row = self.e.conn.execute("SELECT locked_until FROM staff WHERE id=?", (sid,)).fetchone()
        self.assertIsNone(row["locked_until"])

    def test_customer_password_login_uses_ip_identifier_pairs_too(self):
        for _ in range(10):
            self.assertEqual(self.post("/api/v1/customer/login", {
                "phone": "09120000007", "password": "wrong-password"
            }, "198.51.100.20").status_code, 401)
        self.assertEqual(self.post("/api/v1/customer/login", {
            "phone": "09120000007", "password": "wrong-password"
        }, "198.51.100.20").status_code, 429)
        self.assertEqual(self.post("/api/v1/customer/login", {
            "phone": "09120000007", "password": "customer-pass-1"
        }, "198.51.100.21").status_code, 200)

    def test_old_username_global_counters_are_not_consulted(self):
        # Existing rows can remain until normal rate-limit cleanup; they no longer affect auth decisions.
        security.rate_limit(self.e.conn, "su:boss", *self.e.cfg.LOGIN_RATE)
        self.assertFalse(security.login_blocked(self.e.conn, self.e.cfg, "198.51.100.30", "boss"))

    def test_customer_username_throttle_uses_nfkc_casefold(self):
        for _ in range(self.e.cfg.LOGIN_RATE[0]):
            security.login_failed(self.e.conn, self.e.cfg, "198.51.100.50", "userabc", "customer")
        blocked, _ = security.login_throttle(
            self.e.conn, self.e.cfg, "198.51.100.50", "ｕｓｅｒａｂｃ", "customer"
        )
        self.assertTrue(blocked)

    def test_customer_phone_throttle_uses_phone_lookup_normalization(self):
        for _ in range(self.e.cfg.LOGIN_RATE[0]):
            security.login_failed(
                self.e.conn, self.e.cfg, "198.51.100.51", "09120000007", "customer"
            )
        blocked, _ = security.login_throttle(
            self.e.conn, self.e.cfg, "198.51.100.51", "۰۹۱۲ ۰۰۰ ۰۰۰۷", "customer"
        )
        self.assertTrue(blocked)

    def test_reservation_phone_throttle_uses_phone_lookup_normalization(self):
        for _ in range(self.e.cfg.LOGIN_RATE[0]):
            security.login_failed(
                self.e.conn, self.e.cfg, "198.51.100.52", "09120000007", "reservation"
            )
        blocked, _ = security.login_throttle(
            self.e.conn, self.e.cfg, "198.51.100.52", "۰۹۱۲ ۰۰۰ ۰۰۰۷", "reservation"
        )
        self.assertTrue(blocked)

    def test_registration_velocity_counter_is_observational_only(self):
        key = security._login_counter_key(self.e.cfg, "register-ip", "198.51.100.40")
        for _ in range(24):
            security.increment_rate_limit(self.e.conn, key, 3600)
        self.assertEqual(security.increment_rate_limit(self.e.conn, key, 3600), 25)
        # It is an audit signal, not a registration or login block.
        blocked, _ = security.login_throttle(self.e.conn, self.e.cfg, "198.51.100.40", "boss", "staff")
        self.assertFalse(blocked)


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
