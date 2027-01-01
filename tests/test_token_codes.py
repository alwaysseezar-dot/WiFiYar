"""Token codes: 8 characters by default (old 12-character tokens keep working), configurable, and a site-wide brake on guessing."""
import re, unittest
from tests.support.web import WebEnv
from wifiyar import util
from wifiyar.services import orders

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
