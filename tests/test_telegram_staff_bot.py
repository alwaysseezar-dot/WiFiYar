"""Private staff bot: Telegram user -> staff mapping, role checks, confirmed sales, safe onboarding. Group reservation buttons keep working."""
import sqlite3
import unittest
from unittest.mock import patch
from tests.support.web import WebEnv
from tests.support.fake_telegram import FakeTelegram
from wifiyar import util, telegram, config
from wifiyar.config import Config
from wifiyar.services import orders

MGR, CASH, SUP, OUTSIDER = 1001, 1002, 1003, 9999

class Base(unittest.TestCase):
    sales = "0"
    def setUp(self):
        self.tg = FakeTelegram()
        self.e = WebEnv(
            gateway=False,
            TELEGRAM_TOKEN="TKN",
            TELEGRAM_CHAT_IDS="-1001",
            TELEGRAM_API_BASE=self.tg.url,
            TELEGRAM_ALLOW_SALES=self.sales
        )
        self.mgr = self.e.add_staff("mgr", "manager")
        self.cash = self.e.add_staff("cash", "cashier")
        self.sup = self.e.add_staff("sup", "support")
        self.off = self.e.add_staff("gone", "cashier")
        self.e.conn.execute("UPDATE staff SET active=0 WHERE id=?", (self.off,))
        self.e.cfg.TELEGRAM_STAFF_MAP = f"{MGR}:{self.mgr},{CASH}:{self.cash},{SUP}:{self.sup},5555:{self.off},bad:1,7:x"
        self.e.cfg.REQUIRE_2FA_ROLES = ()
        self.pid = self.e.plan(name="یک ساعته", price=15000)
        self.aid = self.e.customer("09121110000")
    def tearDown(self):
        self.e.close()
        self.tg.close()
    def msg(self, uid, text, chat_type="private"):
        n = len(self.tg.updates) + 1
        self.tg.updates.append(
            {
                "update_id": n,
                "message": {
                    "message_id": n,
                    "from": {"id": uid, "username": f"u{uid}"},
                    "chat": {"id": uid, "type": chat_type},
                    "text": text
                }
            }
        )
    def press(self, uid, data, chat_type="private"):
        n = len(self.tg.updates) + 1
        self.tg.updates.append(
            {
                "update_id": n,
                "callback_query": {
                    "id": f"cb{n}",
                    "data": data,
                    "from": {"id": uid, "username": f"u{uid}"},
                    "message": {"message_id": n, "chat": {"id": uid, "type": chat_type}}
                }
            }
        )
    def gpress(self, uid, data):      # a button pressed inside the notification GROUP (chat -1001) by Telegram user `uid`
        n = len(self.tg.updates) + 1
        self.tg.updates.append(
            {
                "update_id": n,
                "callback_query": {
                    "id": f"cb{n}",
                    "data": data,
                    "from": {"id": uid, "username": f"u{uid}"},
                    "message": {"message_id": n, "chat": {"id": -1001, "type": "supergroup"}}
                }
            }
        )
    def run_bot(self):
        return telegram.poll(self.e.conn, self.e.cfg)
    def texts(self):
        return [b.get("text") or "" for m, b in self.tg.calls if m == "sendMessage"]
    def last(self):
        return self.texts()[-1]

class TestAccessAndOnboarding(Base):
    def test_unknown_user_sees_only_their_own_id(self):
        self.msg(OUTSIDER, "/start")
        self.msg(OUTSIDER, "/customer 0912")
        self.msg(OUTSIDER, "/sell 1 1")
        self.run_bot()
        sent = self.texts()
        self.assertEqual(len(sent), 1)
        self.assertIn(str(OUTSIDER), sent[0])
        self.assertNotIn("09121110000", " ".join(sent))
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM orders").fetchone()["n"], 0)

    def test_group_chat_and_inactive_staff_cannot_use_management_commands(self):
        self.msg(MGR, "/customer 0912", chat_type="supergroup")
        self.msg(5555, "/start")
        self.run_bot()
        self.assertFalse(
            any("09121110000" in t for t in self.texts()),
            "management commands only in a private chat with an active mapped staff member"
        )
        self.assertTrue(
            any("5555" in t for t in self.texts()),
            "inactive staff is treated as unregistered (gets only their id)"
        )

    def test_password_change_and_required_totp_gate_private_bot_commands_and_buttons(self):
        from wifiyar import security, secrets_store

        self.e.conn.execute("UPDATE staff SET must_change_password=1 WHERE id=?", (self.mgr,))
        self.msg(MGR, "/customer 0912")
        self.press(MGR, "wy:dashboard")
        self.run_bot()
        self.assertNotIn("09121110000", " ".join(self.texts()))
        self.assertTrue(all("ورود" in text or "امنیتی" in text for text in self.texts()))
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) FROM audit_log WHERE action='telegram.denied' AND target_id=?",
                (str(self.mgr),)
            ).fetchone()[0],
            2
        )

        self.tg.calls.clear()
        self.e.conn.execute("UPDATE staff SET must_change_password=0,totp_enabled=0 WHERE id=?", (self.mgr,))
        self.e.cfg.REQUIRE_2FA_ROLES = ("manager",)
        self.msg(MGR, "/customer 0912")
        self.run_bot()
        self.assertNotIn("09121110000", " ".join(self.texts()))
        self.assertIn("فعال کنید", self.last())

        secret = security.totp_new_secret()
        encrypted = secrets_store.encrypt(self.e.cfg.MASTER_KEY, secret)
        self.e.conn.execute(
            "UPDATE staff SET totp_secret=?,totp_enabled=1,totp_last_step=0 WHERE id=?",
            (encrypted, self.mgr)
        )
        self.msg(MGR, "/customer 0912")
        self.run_bot()
        self.assertNotIn("09121110000", " ".join(self.texts()))
        self.assertIn("/totp", self.last())
        self.assertIsNone(
            telegram._group_staff(
                self.e.conn, self.e.cfg, {"from": {"id": MGR}}
            ),
            "group approval must also require a verified Telegram TOTP session"
        )

        step = int(self.e.clock().timestamp()) // 30
        code = security.totp_code(secret, step)
        self.msg(MGR, f"/totp {code}")
        self.run_bot()
        session = self.e.conn.execute(
            "SELECT * FROM telegram_auth_sessions WHERE staff_id=? AND telegram_user_id=?",
            (self.mgr, str(MGR))
        ).fetchone()
        self.assertIsNotNone(session)
        self.assertEqual(session["totp_last_step"], step)
        self.assertIn("تا پنج دقیقه", self.last())
        self.assertIsNotNone(
            telegram._group_staff(self.e.conn, self.e.cfg, {"from": {"id": MGR}})
        )

        self.msg(MGR, "/customer 0912")
        self.run_bot()
        self.assertIn("09121110000", " ".join(self.texts()))

        self.e.conn.execute(
            "UPDATE telegram_auth_sessions SET expires_at='2000-01-01T00:00:00+00:00' WHERE staff_id=?",
            (self.mgr,)
        )
        self.msg(MGR, "/customer 0912")
        self.run_bot()
        self.assertNotIn("09121110000", " ".join(self.texts()[-1:]))
        self.assertIn("/totp", self.last())

        # The consumed code cannot be replayed to reopen the expired bot session.
        self.msg(MGR, f"/totp {code}")
        self.run_bot()
        self.assertNotIn("09121110000", " ".join(self.texts()[-1:]))
        self.assertIn("قبلاً استفاده شده", self.last())
        audit_details = " ".join(
            row["detail"] for row in self.e.conn.execute(
                "SELECT detail FROM audit_log WHERE action IN ('telegram.totp_verified','telegram.totp_failed')"
            ).fetchall()
        )
        self.assertNotIn(code, audit_details)

    def test_enabled_totp_is_enforced_even_when_role_is_not_required(self):
        from wifiyar import security, secrets_store

        secret = security.totp_new_secret()
        encrypted = secrets_store.encrypt(self.e.cfg.MASTER_KEY, secret)
        self.e.conn.execute(
            "UPDATE staff SET totp_secret=?,totp_enabled=1,totp_last_step=0 WHERE id=?",
            (encrypted, self.cash)
        )
        self.e.cfg.REQUIRE_2FA_ROLES = ("manager",)

        self.msg(CASH, "/start")
        self.run_bot()
        self.assertIn("/totp", self.last())
        self.assertNotIn("ربات مدیریتی وای‌فای‌یار فعال است", " ".join(self.texts()))

        step = int(self.e.clock().timestamp()) // 30
        code = security.totp_code(secret, step)
        self.msg(CASH, f"/totp {code}")
        self.run_bot()
        self.assertIn("تا پنج دقیقه", self.last())

        self.msg(CASH, "/start")
        self.run_bot()
        self.assertIn("ربات مدیریتی وای‌فای‌یار فعال است", self.last())

    def test_malformed_map_entries_are_ignored(self):
        self.msg(7, "/start")
        self.msg(MGR, "/start")
        self.run_bot()
        self.assertIn("mgr", self.texts()[-1])

    def test_manager_can_search_and_see_dashboard(self):
        self.msg(MGR, "/customer 0912")
        self.press(MGR, "wy:dashboard")
        self.run_bot()
        t = self.texts()
        self.assertIn("09121110000", t[0])
        self.assertIn("داشبورد", t[1])

class TestRoles(Base):
    def test_support_cannot_see_money_cashier_cannot_see_health(self):
        self.press(SUP, "wy:reports")
        self.press(CASH, "wy:health")
        self.press(SUP, "wy:online")
        self.press(CASH, "wy:reports")
        self.run_bot()
        t = self.texts()
        self.assertIn("اجازه", t[0])
        self.assertIn("اجازه", t[1])
        self.assertNotIn("اجازه", t[2], "support may see who is online")
        self.assertNotIn("اجازه", t[3], "cashier may see sales")

    def test_unknown_callback_data_is_ignored_safely(self):
        self.press(MGR, "wy:res:1:cancel")
        self.press(MGR, "wy:res:x:confirm")
        self.press(MGR, "garbage")
        self.run_bot()
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) n FROM audit_log WHERE action LIKE 'reservation.%'"
            ).fetchone()["n"],
            0
        )

class TestSalesAreOffByDefault(Base):
    def test_sell_and_token_refused_unless_enabled(self):
        self.msg(CASH, "/sell %d %d" % (self.pid, self.aid))
        self.msg(CASH, "/token %d 2" % self.pid)
        self.press(CASH, f"wy:sell:{self.pid}:{self.aid}:1:abc")
        self.run_bot()
        self.assertTrue(all("اجازه" in t for t in self.texts()[:3]))
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM orders").fetchone()["n"], 0)

class TestSalesEnabled(Base):
    sales = "1"
    def confirm_data(self):
        for m, b in reversed(self.tg.calls):
            if m == "sendMessage" and b.get("reply_markup"):
                return b["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
    def test_sell_requires_explicit_confirmation_and_is_idempotent(self):
        from wifiyar.services import shifts
        shifts.open_shift(self.e.conn, self.e.cfg, self.e.staff(self.cash), 0)
        self.msg(CASH, f"/sell {self.pid} {self.aid} 1")
        self.run_bot()
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) n FROM orders").fetchone()["n"], 0, "preview only"
        )
        self.assertIn("15,000", self.last())
        data = self.confirm_data()
        self.press(CASH, data)
        self.press(CASH, data)
        self.run_bot()
        o = self.e.conn.execute("SELECT * FROM orders").fetchall()
        self.assertEqual(
            (len(o), o[0]["staff_id"], o[0]["amount"], o[0]["channel"]),
            (1, self.cash, 15000, "cashier"),
            "double press = one sale, attributed to the cashier"
        )
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM credit_grants").fetchone()["n"], 1)
        from wifiyar.services import shifts
        self.assertEqual(shifts.current(self.e.conn, self.cash)["expected_cash"], 15000)

    def test_token_sale_shows_code_once_and_it_redeems_in_the_panel_process(self):
        self.msg(CASH, f"/token {self.pid} 1")
        self.run_bot()
        self.press(CASH, self.confirm_data())
        self.run_bot()
        txt = self.last()
        self.assertIn("کدهای توکن", txt)
        import re
        code = re.search(r"`([A-Z0-9]{4}-[A-Z0-9]{4}(?:-[A-Z0-9]{4})?)`", txt).group(1)
        aid, gid = orders.redeem_token(self.e.conn, self.e.cfg, code)
        self.assertTrue(gid)
        self.press(CASH, self.confirm_data())
        self.run_bot()
        self.assertNotIn(code, self.last(), "replaying the confirm never re-shows the raw code")

    def test_sale_rolls_back_if_encrypted_code_stash_cannot_be_written(self):
        self.msg(CASH, f"/token {self.pid} 1")
        self.run_bot()
        data = self.confirm_data()
        self.press(CASH, data)
        with patch(
            "wifiyar.telegram._stash_sale_codes",
            side_effect=sqlite3.OperationalError("simulated stash write failure")
        ):
            self.run_bot()
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0], 0)
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) FROM tokens").fetchone()[0], 0)
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) FROM kv_state WHERE key LIKE 'tg_codes:%'").fetchone()[0],
            0
        )
        self.assertIn("عملیات انجام نشد", self.last(), "the manager is told the sale did not commit")

    def test_codes_survive_a_crash_between_sale_and_send(self):
        # regression: the sale committed, then the process died before the codes were sent and
        # before the poll offset advanced; the replayed confirm re-ran the idempotent sale,
        # got back no codes (hashes only) and the one-time codes were lost forever. They are
        # now stashed encrypted BEFORE sending, so the replay delivers them.
        self.msg(CASH, f"/token {self.pid} 1")
        self.run_bot()
        data = self.confirm_data()
        self.tg.fail_send = 10
        self.press(CASH, data)
        with self.assertRaises(telegram.requests.RequestException):
            self.run_bot()          # dies mid-sale: send fails, offset never advances
        self.tg.fail_send = 0
        self.run_bot()              # the same update is replayed from the saved offset
        self.assertIn("کدهای توکن", self.last())
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) n FROM orders").fetchone()["n"], 1, "still exactly one sale"
        )

    def test_one_transient_send_failure_cannot_consume_a_committed_sale(self):
        # regression: ONLY the codes send fails (the error-notice send would succeed). The generic
        # handler used to report "action failed" and return True, so poll saved the offset: the
        # committed sale's codes stayed stranded in the encrypted stash forever, and the manager —
        # told the action failed — could start a second, duplicate sale. A committed-but-undelivered
        # sale must instead propagate so the update replays and the codes are delivered.
        self.msg(CASH, f"/token {self.pid} 1")
        self.run_bot()
        data = self.confirm_data()
        self.tg.fail_send = 1
        self.press(CASH, data)
        with self.assertRaises(telegram.requests.RequestException):
            self.run_bot()
        self.assertNotIn("عملیات انجام نشد", " ".join(self.texts()), "never told a committed sale failed")
        self.run_bot()              # replayed from the un-advanced offset: codes delivered now
        self.assertIn("کدهای توکن", self.last())
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) n FROM orders").fetchone()["n"], 1, "still exactly one sale"
        )
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) n FROM kv_state WHERE key LIKE 'tg_codes:%'").fetchone()["n"],
            0, "stash dropped after delivery"
        )

    def test_support_cannot_sell_even_when_enabled_and_bad_inputs_fail_closed(self):
        self.msg(SUP, f"/sell {self.pid} {self.aid}")
        self.msg(CASH, "/sell 999 1")
        self.msg(CASH, f"/sell {self.pid} 999")
        self.msg(CASH, f"/sell {self.pid} {self.aid} 99")
        self.msg(CASH, "/sell abc")
        self.run_bot()
        self.assertTrue("اجازه" in self.texts()[0])
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM orders").fetchone()["n"], 0)
        self.press(CASH, f"wy:sell:{self.pid}:{self.aid}:500:abc")
        self.press(CASH, f"wy:sell:999:{self.aid}:1:abc")
        self.run_bot()
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM orders").fetchone()["n"], 0)

class TestReservationsViaBotAndGroup(Base):
    def setUp(self):
        super().setUp()
        self.rid = self.e.conn.execute(
            "INSERT INTO resources(name,capacity,price_per_hour,created_at,updated_at) VALUES('m',1,1000,'t','t')"
        ).lastrowid
        from datetime import timedelta
        from zoneinfo import ZoneInfo
        from wifiyar.services import reservations as resv
        d = (util.now().astimezone(ZoneInfo(self.e.cfg.TIMEZONE)).date() + timedelta(days=1)).isoformat()
        self.row, _ = resv.create(
            self.e.conn,
            self.e.cfg,
            account_id=self.aid,
            resource_id=self.rid,
            start=f"{d}T10:00",
            hours=2,
            source="site"
        )
    def test_private_manager_confirms_and_group_buttons_still_work(self):
        self.press(MGR, "wy:reservations")
        self.run_bot()
        self.press(MGR, f"wy:res:{self.row['id']}:confirm")
        self.run_bot()
        r = self.e.conn.execute("SELECT * FROM reservations").fetchone()
        self.assertEqual(
            (r["status"], r["decided_by"], r["decided_via"]), ("confirmed", self.mgr, "telegram")
        )
        self.e.conn.execute("UPDATE reservations SET status='pending'")
        self.gpress(MGR, f"rv:{self.row['public_id']}:no")
        self.run_bot()
        r = self.e.conn.execute("SELECT * FROM reservations").fetchone()
        self.assertEqual(
            (r["status"], r["decided_by"]),
            ("rejected", self.mgr),
            "the group button is attributed to the mapped staff member"
        )

    def test_group_buttons_need_a_mapped_staff_member_with_the_role(self):
        data = f"rv:{self.row['public_id']}:no"
        st = lambda: self.e.conn.execute("SELECT status FROM reservations").fetchone()["status"]
        for who in (OUTSIDER, 5555, SUP):      # a random group member, an inactive mapped account, support (no reservations.manage)
            self.gpress(who, data)
            self.run_bot()
            self.assertEqual(st(), "pending", f"user {who} must not be able to decide")
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) n FROM audit_log WHERE action='telegram.denied'"
            ).fetchone()["n"],
            3
        )
        self.gpress(CASH, data)
        self.run_bot()
        r = self.e.conn.execute("SELECT * FROM reservations").fetchone()
        self.assertEqual(
            (r["status"], r["decided_by"]), ("rejected", self.cash), "a cashier may manage reservations"
        )

class TestDevSecretIsShared(unittest.TestCase):
    def test_every_process_gets_the_same_development_key(self):
        import tempfile, os
        d = tempfile.mkdtemp()
        env = {"APP_ENV": "development", "DB_PATH": os.path.join(d, "w.db")}
        a, b = config.Config(env=env), config.Config(env=env)
        self.assertEqual((a.SECRET_KEY, a.MASTER_KEY), (b.SECRET_KEY, b.MASTER_KEY))
        self.assertEqual(oct(os.stat(os.path.join(d, ".dev_secret_key")).st_mode)[-3:], "600")
        self.assertNotEqual(
            config.Config(
                env={"APP_ENV": "development", "DB_PATH": os.path.join(tempfile.mkdtemp(), "x.db")}
            ).SECRET_KEY,
            a.SECRET_KEY
        )
        with self.assertRaises(RuntimeError):
            config.Config(env={"APP_ENV": "production", "DB_PATH": os.path.join(d, "p.db")})


class TelegramBotConfigurationTests(unittest.TestCase):
    def test_private_management_does_not_require_group_chat(self):
        cfg = Config(
            env={
                "APP_ENV": "development",
                "TELEGRAM_TOKEN": "test-token",
                "TELEGRAM_CHAT_IDS": "",
                "TELEGRAM_STAFF_MAP": "123:1"
            }
        )
        self.assertTrue(telegram.polling_enabled(cfg))
        self.assertFalse(telegram.enabled(cfg))

    def test_no_token_disables_polling(self):
        cfg = Config(env={"APP_ENV": "development", "TELEGRAM_TOKEN": "", "TELEGRAM_CHAT_IDS": "-100123"})
        self.assertFalse(telegram.polling_enabled(cfg))

class TestAlertFallback(unittest.TestCase):
    def test_health_alerts_use_the_staff_bot_when_no_alert_bot_is_set(self):
        from wifiyar import alerts
        cfg = Config(
            env={"APP_ENV": "development", "TELEGRAM_TOKEN": "tok", "TELEGRAM_CHAT_IDS": "-1001,-1002"}
        )
        self.assertTrue(alerts.configured(cfg))
        self.assertEqual((cfg.ALERT_TELEGRAM_TOKEN, cfg.ALERT_TELEGRAM_CHAT_ID), ("tok", "-1001"))
    def test_explicit_alert_bot_is_kept_and_nothing_set_means_not_configured(self):
        from wifiyar import alerts
        cfg = Config(
            env={
                "APP_ENV": "development",
                "TELEGRAM_TOKEN": "tok",
                "TELEGRAM_CHAT_IDS": "-1001",
                "ALERT_TELEGRAM_TOKEN": "al",
                "ALERT_TELEGRAM_CHAT_ID": "-9"
            }
        )
        self.assertEqual((cfg.ALERT_TELEGRAM_TOKEN, cfg.ALERT_TELEGRAM_CHAT_ID), ("al", "-9"))
        self.assertFalse(alerts.configured(Config(env={"APP_ENV": "development"})))


if __name__ == "__main__":
    unittest.main()
