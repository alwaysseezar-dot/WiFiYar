"""B2: without a copy of the backups outside this server the health page says so, and a full explanation is sent
once a day; the owner can push the next reminder 24 hours further."""
import unittest
from tests.support.web import WebEnv
from wifiyar import alerts, health


class Base(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False, ALERT_WEBHOOK_URL="https://alerts.example/hook")
        self.sent = []
        self._send = alerts.send
        alerts.send = lambda cfg, text: self.sent.append(text) or True
        self.own, self.mgr = self.e.add_staff("own", "owner"), self.e.add_staff("mg", "manager")
    def tearDown(self):
        alerts.send = self._send
        self.e.close()
    def day(self, hours=24):
        self.e.clock.advance(hours * 3600)


class TestHealthState(Base):
    def test_no_copy_outside_the_server_shows_as_degraded_with_the_reason(self):
        health.run_checks(self.e.conn, self.e.cfg, internet=False)
        row = self.e.conn.execute(
            "SELECT status, detail FROM health_state WHERE component='backup_offsite'"
        ).fetchone()
        self.assertEqual(row["status"], "degraded")
        self.assertIn('"none"', row["detail"])

    def test_a_configured_copy_is_not_reported_missing(self):
        self.e.cfg.BACKUP_COPY_DIR = self.e.dir + "/copy"
        health.run_checks(self.e.conn, self.e.cfg, internet=False)
        row = self.e.conn.execute("SELECT * FROM health_state WHERE component='backup_offsite'").fetchone()
        self.assertIsNone(row)

    def test_the_generic_one_time_alert_is_not_sent_for_this_case(self):
        health.run_checks(self.e.conn, self.e.cfg, internet=False)
        self.day(1)
        health.run_checks(self.e.conn, self.e.cfg, internet=False)
        alerts.process(self.e.conn, self.e.cfg)
        self.assertEqual([t for t in self.sent if "بیرون از سرور" in t and "از کار" in t], [])


class TestDailyReminder(Base):
    def test_the_first_reminder_goes_out_at_once_and_then_once_a_day(self):
        self.assertEqual(alerts.remind_offsite(self.e.conn, self.e.cfg), 1)
        self.assertEqual(alerts.remind_offsite(self.e.conn, self.e.cfg), 0)
        self.day(23)
        self.assertEqual(alerts.remind_offsite(self.e.conn, self.e.cfg), 0)
        self.day(2)
        self.assertEqual(alerts.remind_offsite(self.e.conn, self.e.cfg), 1)
        self.assertEqual(len(self.sent), 2)

    def test_the_text_explains_how_to_set_the_backup_up_completely(self):
        alerts.remind_offsite(self.e.conn, self.e.cfg)
        text = self.sent[0]
        for part in (
            self.e.cfg.BACKUP_DIR,
            "BACKUP_COPY_DIR",
            "BACKUP_COPY_CMD",
            "{file}",
            "/etc/wifiyar/wifiyar.env",
            "sudo systemctl restart wifiyar-web wifiyar-worker",
            "ساخت پشتیبان همین حالا",
            "backup_offsite",
            "MASTER_KEY",
            "SECRET_KEY",
            "تمدید ۲۴ ساعته",
        ):
            self.assertIn(part, text)

    def test_a_configured_copy_stops_the_reminders(self):
        self.e.cfg.BACKUP_COPY_CMD = "scp {file} backup@host:/b/"
        self.assertEqual(alerts.remind_offsite(self.e.conn, self.e.cfg), 0)
        self.assertEqual(self.sent, [])

    def test_with_no_channel_nothing_is_lost_and_it_goes_out_once_a_channel_exists(self):
        self.e.cfg.ALERT_WEBHOOK_URL = ""
        self.assertEqual(alerts.remind_offsite(self.e.conn, self.e.cfg), 0)
        self.e.cfg.ALERT_WEBHOOK_URL = "https://alerts.example/hook"
        self.assertEqual(alerts.remind_offsite(self.e.conn, self.e.cfg), 1)

    def test_the_staff_bot_is_used_when_there_is_no_alert_channel(self):
        self.e.cfg.ALERT_WEBHOOK_URL = ""
        self.e.cfg.TELEGRAM_TOKEN = "t"
        self.e.cfg.TELEGRAM_CHAT_IDS = [123]
        self.assertEqual(alerts.remind_offsite(self.e.conn, self.e.cfg), 1)
        n = self.e.conn.execute(
            "SELECT COUNT(*) FROM notify_outbox WHERE text LIKE '%BACKUP_COPY_DIR%'"
        ).fetchone()[0]
        self.assertEqual(n, 1)


class TestSnooze(Base):
    def test_snoozing_moves_the_next_reminder_a_full_day_further_each_time(self):
        alerts.remind_offsite(self.e.conn, self.e.cfg)
        alerts.snooze_offsite(self.e.conn)
        self.day(25)
        self.assertEqual(
            alerts.remind_offsite(self.e.conn, self.e.cfg), 0, "24 h after the last one is not enough now"
        )
        self.day(24)
        self.assertEqual(alerts.remind_offsite(self.e.conn, self.e.cfg), 1)
        alerts.snooze_offsite(self.e.conn)
        alerts.snooze_offsite(self.e.conn)
        self.day(24 * 2 + 1)
        self.assertEqual(alerts.remind_offsite(self.e.conn, self.e.cfg), 0, "two presses = two extra days")
        self.day(24)
        self.assertEqual(alerts.remind_offsite(self.e.conn, self.e.cfg), 1)

    def test_snoozing_before_the_first_reminder_delays_the_first_one(self):
        alerts.snooze_offsite(self.e.conn)
        self.assertEqual(alerts.remind_offsite(self.e.conn, self.e.cfg), 0)
        self.day(25)
        self.assertEqual(alerts.remind_offsite(self.e.conn, self.e.cfg), 1)


class TestPanel(Base):
    def login(self, u):
        c = self.e.client()
        c.staff_login(u)
        return c

    def test_the_health_page_explains_it_and_only_the_owner_gets_the_button(self):
        health.run_checks(self.e.conn, self.e.cfg, internet=False)
        own = self.login("own").get("/admin/health").get_data(as_text=True)
        mgr = self.login("mg").get("/admin/health").get_data(as_text=True)
        for page in (own, mgr):
            self.assertIn("BACKUP_COPY_DIR", page)
        self.assertIn("/admin/health/offsite-snooze", own)
        self.assertNotIn("/admin/health/offsite-snooze", mgr)

    def test_the_owner_snoozes_from_the_panel_and_it_is_audited_and_a_manager_cannot(self):
        health.run_checks(self.e.conn, self.e.cfg, internet=False)
        self.assertEqual(self.login("mg").post("/admin/health/offsite-snooze").status_code, 403)
        r = self.login("own").post("/admin/health/offsite-snooze")
        self.assertEqual(r.status_code, 302)
        n = self.e.conn.execute(
            "SELECT COUNT(*) FROM audit_log WHERE action='backup.offsite_snoozed'"
        ).fetchone()[0]
        self.assertEqual(n, 1)
        self.assertEqual(alerts.remind_offsite(self.e.conn, self.e.cfg), 0)

    def test_nothing_is_shown_once_a_copy_is_configured(self):
        other = WebEnv(gateway=False, BACKUP_COPY_DIR="/tmp/wy_copy_target")
        try:
            other.add_staff("own", "owner")
            c = other.client()
            c.staff_login("own")
            page = c.get("/admin/health").get_data(as_text=True)
            self.assertNotIn("/admin/health/offsite-snooze", page)
            self.assertNotIn("BACKUP_COPY_DIR", page)
        finally:
            other.close()


if __name__ == "__main__":
    unittest.main()
