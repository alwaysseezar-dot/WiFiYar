"""Token codes: 8 characters by default (old 12-character tokens keep working), configurable, and a site-wide brake on guessing."""
import json, re, unittest
from datetime import timedelta
from tests.support.web import WebEnv
from wifiyar import util
from wifiyar.services import accounts, orders

class TestCodeFormat(unittest.TestCase):
    def test_default_is_eight_characters_in_two_groups_without_lookalikes(self):
        for _ in range(200):
            self.assertRegex(util.new_token_code(8), r"^[A-HJKMNP-Z2-9]{4}-[A-HJKMNP-Z2-9]{4}$")
    def test_digits_only_and_other_lengths(self):
        self.assertRegex(util.new_token_code(8, True), r"^\d{4}-\d{4}$")
        self.assertRegex(util.new_token_code(10), r"^\w{4}-\w{4}-\w{2}$")
        self.assertRegex(util.new_token_code(12), r"^\w{4}-\w{4}-\w{4}$")
    def test_hash_ignores_dashes_spaces_and_case_so_any_length_works(self):
        k = "secret"
        self.assertEqual(util.token_hash(k, "ab2d-ef3g"), util.token_hash(k, "AB2D EF3G"))
        self.assertEqual(util.token_hash(k, "ab2d-ef3g"), util.token_hash(k, "AB2DEF3G"))

class Base(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False, **self.cfg())
        self.pid = self.e.plan()
        self.c9 = self.e.add_staff("c9", "cashier")
        self.e.router.add_host("aa:bb:cc:00:00:01", "10.5.0.10")
    def cfg(self):
        return {}
    def tearDown(self):
        self.e.close()
    def sell(self, n=1):
        return [
            t["code"] for t in orders.sell_at_cashier(
                self.e.conn,
                self.e.cfg,
                self.e.staff(self.c9),
                plan_id=self.pid,
                payment_method="cash",
                kind="token",
                quantity=n
            )[1]["tokens"]
        ]

class TestSoldCodes(Base):
    def test_sold_codes_follow_the_settings_and_still_redeem(self):
        code = self.sell()[0]
        self.assertRegex(code, r"^[A-Z0-9]{4}-[A-Z0-9]{4}$")
        w = self.e.client()
        w.portal_entry()
        w.post("/portal/token-login", {"code": code.lower()})
        self.assertEqual(len(self.e.router.active), 1, "typed in lower case, still works")
    def test_old_twelve_character_tokens_keep_working(self):
        code = self.sell()[0]
        self.e.conn.execute(
            "UPDATE tokens SET code_hash=? WHERE status='unused'",
            (util.token_hash(self.e.cfg.SECRET_KEY, "ABCD-EFGH-JKMN"),)
        )
        w = self.e.client()
        w.portal_entry()
        w.post("/portal/token-login", {"code": "abcd efgh jkmn"})
        self.assertEqual(len(self.e.router.active), 1)
    def test_codes_of_one_batch_are_all_different(self):
        codes = self.sell(30)
        self.assertEqual(len(set(codes)), 30)

class TestDigitsOnly(Base):
    def cfg(self):
        return {"TOKEN_CODE_DIGITS_ONLY": "1", "TOKEN_CODE_LENGTH": "8"}
    def test_digits_only_when_configured(self):
        self.assertRegex(self.sell()[0], r"^\d{4}-\d{4}$")

class TestGuessingWarnOnly(Base):
    # default action: warn
    def cfg(self):
        return {"TOKEN_GLOBAL_FAIL_MAX": "5", "TOKEN_RATE_MAX": "1000"}
    def test_default_only_logs_and_never_stops_a_real_customer(self):
        good = self.sell()[0]
        for i in range(8):
            with self.assertRaises(orders.OrderError):
                orders.redeem_token(self.e.conn, self.e.cfg, "ZZZZ-ZZZ%d" % i)
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) n FROM audit_log WHERE action='token.guessing_suspected'"
            ).fetchone()["n"],
            1,
            "logged once per window, not once per failure"
        )
        w = self.e.client()
        w.portal_entry()
        w.post("/portal/token-login", {"code": good})
        self.assertEqual(
            len(self.e.router.active),
            1,
            "the right code still works: nobody can pause the cafe by typing wrong codes"
        )

class TestRegressions(Base):
    def test_expired_token_flip_is_committed_not_rolled_back(self):
        # regression: the flip lived in the redeem transaction that the same code path then
        # raised from, so the rollback undid it and the token stayed 'unused' forever
        code = self.sell()[0]
        self.e.conn.execute(
            "UPDATE tokens SET redeem_by=?", (util.iso(util.now() - timedelta(seconds=5)),)
        )
        with self.assertRaises(orders.OrderError) as cm:
            orders.redeem_token(self.e.conn, self.e.cfg, code)
        self.assertEqual(str(cm.exception), "expired")
        status = self.e.conn.execute("SELECT status FROM tokens").fetchone()["status"]
        self.assertEqual(status, "expired")
        with self.assertRaises(orders.OrderError) as cm:
            orders.redeem_token(self.e.conn, self.e.cfg, code)
        self.assertEqual(str(cm.exception), "expired")

    def test_used_code_shows_one_generic_message_when_signed_out(self):
        # regression: entry used to distinguish used/expired/revoked/invalid — an oracle for
        # probing other people's codes; signed-out callers now get only 'invalid'
        # (redeemed INTO an account: redeeming it bare would create the voucher account whose
        # code-hash then simply signs this browser in, never reaching the 'used' path)
        code = self.sell()[0]
        aid = self.e.customer("09121110000")
        acc = self.e.conn.execute("SELECT * FROM accounts WHERE id=?", (aid,)).fetchone()
        orders.redeem_token(self.e.conn, self.e.cfg, code, acc)
        w = self.e.client()
        w.portal_entry()
        w.post("/portal/token-login", {"code": code})
        h = w.get("/portal/").get_data(as_text=True)
        self.assertIn("توکن نامعتبر است.", h)
        self.assertNotIn("قبلاً استفاده شده", h)

    def test_register_surfaces_unrelated_integrity_errors_loudly(self):
        # only actual duplicates get the generic message; a different integrity failure
        # (here: a bogus branch FK) must surface as itself, not masquerade as a duplicate
        import sqlite3
        with self.assertRaises(sqlite3.IntegrityError):
            accounts.register_customer(
                self.e.conn, self.e.cfg, "Ali", "09129990000", "Test2026ab-pass",
                branch_id=999999, username="uniqueuser1",
            )

    def test_registration_duplicates_share_one_generic_message(self):
        # regression: phone-taken and username-taken flashes were distinguishable oracles
        accounts.register_customer(
            self.e.conn, self.e.cfg, "Ali", "09121112222", "Test2026ab-pass", username="ali2026"
        )
        with self.assertRaises(accounts.AccountError) as cm1:
            accounts.register_customer(
                self.e.conn, self.e.cfg, "Bob", "09121112222", "Test2026ab-pass", username="bob2026"
            )
        with self.assertRaises(accounts.AccountError) as cm2:
            accounts.register_customer(
                self.e.conn, self.e.cfg, "Cat", "09123334444", "Test2026ab-pass", username="ali2026"
            )
        self.assertEqual(str(cm1.exception), str(cm2.exception))
        self.assertIn("قبلاً ثبت شده است", str(cm1.exception))

    def test_signed_in_portal_entry_does_not_fill_empty_session_fields_from_url(self):
        w = self.e.client()
        # Initial hotspot context has no valid MAC or original destination.
        w.portal_entry(mac="", orig="")
        w.post("/portal/register", {
            "name": "Ali", "username": "emptyctx1", "phone": "", "password": "Test2026ab-pass",
        })
        w.portal_entry(mac="aa:bb:cc:66:66:66", orig="http://evil.example/")
        row = self.e.conn.execute(
            "SELECT data FROM web_sessions WHERE kind='customer' AND subject_id IS NOT NULL "
            "ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
        data = json.loads(row["data"])
        self.assertIsNone(data.get("mac"))
        self.assertIsNone(data.get("orig"))

    def test_signed_in_portal_entry_keeps_the_sessions_own_mac_and_origin(self):
        # regression: a crafted portal link (mac/link-orig query args) used to rebind a
        # signed-in session to another MAC and rewrite its destination
        import json
        w = self.e.client()
        w.portal_entry(mac="aa:bb:cc:00:00:01", ip="10.5.0.10", orig="http://good.example/")
        w.post("/portal/register", {
            "name": "Ali", "username": "ali2026", "phone": "", "password": "Test2026ab-pass",
        })
        w.portal_entry(mac="aa:bb:cc:66:66:66", ip="10.5.0.66", orig="http://evil.example/")
        row = self.e.conn.execute(
            "SELECT data FROM web_sessions WHERE kind='customer' AND subject_id IS NOT NULL "
            "ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
        data = json.loads(row["data"])
        self.assertEqual(data["mac"], "AA:BB:CC:00:00:01")   # MACs are stored normalized (upper-case)
        self.assertEqual(data["orig"], "http://good.example/")


class TestForwardedHostNotTrusted(Base):
    def cfg(self):
        return {"TRUSTED_PROXY_HOPS": "1"}

    def test_forwarded_host_header_does_not_replace_the_host_header(self):
        # regression: with TRUSTED_PROXY_HOPS=1, ProxyFix trusted X-Forwarded-Host, which the
        # deployed nginx passed through from the client — request.host (the CSRF origin check's
        # reference) was attacker-chosen. It must come from the Host header only. (Every request
        # carries the same Host so the test client's cookies stay in scope.)
        w = self.e.client()
        host = {"Host": "good.example"}
        w.c.get(
            "/portal/r/r1",
            query_string={"mac": "aa:bb:cc:00:00:01", "ip": "10.5.0.10"},
            headers=host,
        )
        page = w.c.get("/portal/", headers=host).get_data(as_text=True)
        token = re.search(r'name="csrf_token" value="([0-9a-f]+)"', page).group(1)
        r = w.c.post(
            "/portal/token-login",
            data={"code": "ZZZZ-ZZZZ", "csrf_token": token},
            headers={
                "Host": "good.example",
                "X-Forwarded-Host": "evil.example",
                "Origin": "http://good.example",
            },
        )
        self.assertEqual(r.status_code, 302, "the origin check runs against Host, not X-Forwarded-Host")


class TestGuessingBrake(Base):
    # blocking is opt-in
    def cfg(self):
        return {"TOKEN_GLOBAL_FAIL_MAX": "5", "TOKEN_RATE_MAX": "1000", "TOKEN_GLOBAL_FAIL_ACTION": "block"}
    def test_failures_from_many_devices_together_pause_code_entry_for_everyone_then_it_recovers(self):
        good = self.sell()[0]
        for i in range(5):                                                                        # five different devices each make one wrong guess
            w = self.e.client()
            mac = "aa:bb:cc:01:00:%02x" % i
            self.e.router.add_host(mac, "10.5.1.%d" % (10 + i))
            w.portal_entry(mac=mac, ip="10.5.1.%d" % (10 + i))
            w.post("/portal/token-login", {"code": "ZZZZ-ZZZZ"})
        w = self.e.client()
        w.portal_entry()
        w.post("/portal/token-login", {"code": good})
        self.assertEqual(
            len(self.e.router.active),
            0,
            "even the RIGHT code waits: this is what stops guessing with rotating MAC addresses"
        )
        self.assertIn("تلاش‌های ناموفق زیاد", w.get("/portal/").get_data(as_text=True))
        self.assertTrue(
            self.e.conn.execute("SELECT 1 FROM audit_log WHERE action='token.guessing_suspected'").fetchone()
        )
        self.assertEqual(
            self.e.conn.execute("SELECT status FROM tokens WHERE status='unused'").fetchone()["status"],
            "unused"
        )
        self.e.clock.advance(601)
        w2 = self.e.client()
        w2.portal_entry()
        w2.post("/portal/token-login", {"code": good})
        self.assertEqual(len(self.e.router.active), 1, "the window ended")
    def test_successful_entries_do_not_count_and_the_service_then_says_busy(self):
        good = self.sell(3)
        for code in good[:3]:                                                                     # successful entries never count against the brake
            w = self.e.client()
            mac = "aa:bb:cc:02:00:%02x" % good.index(code)
            self.e.router.add_host(mac, "10.5.2.%d" % (10 + good.index(code)))
            w.portal_entry(mac=mac, ip="10.5.2.%d" % (10 + good.index(code)))
            w.post("/portal/token-login", {"code": code})
        self.assertEqual(len(self.e.router.active), 3)
        for _ in range(5):                                                                        # exactly the allowed number of failures, each answered "invalid"
            with self.assertRaises(orders.OrderError) as cm:
                orders.redeem_token(self.e.conn, self.e.cfg, "QQQQ-QQQQ")
            self.assertEqual(str(cm.exception), "invalid")
        with self.assertRaises(orders.OrderError) as cm:
            orders.redeem_token(self.e.conn, self.e.cfg, "QQQQ-QQQQ")
        self.assertEqual(str(cm.exception), "busy")


class CodeDigits(unittest.TestCase):
    def test_token_hash_accepts_persian_and_arabic_digits(self):
        ascii_hash = util.token_hash("k", "ABCD-2345")
        self.assertEqual(util.token_hash("k", "ABCD-۲۳۴۵"), ascii_hash)
        self.assertEqual(util.token_hash("k", "abcd ٢٣٤٥"), ascii_hash)


if __name__ == "__main__":
    unittest.main()
