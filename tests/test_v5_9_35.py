"""v5.9.35: the findings of the second review. Each limit has a generous default and a test showing that ordinary customers are not locked out."""
import subprocess, time, unittest
from datetime import timedelta
from unittest import mock
from tests.test_reservations import Base
from wifiyar import settings, util, webhooks
from wifiyar.selftest import _guest_isolated
from wifiyar.services import accounts, reservations as resv, wallet

class TestHotspotEntry(Base):
    def test_a_busy_cafe_behind_one_public_address_is_never_blocked(self):
        for i in range(70):          # 70 different phones, all arriving from the same IP
            r = self.e.client().get(f"/portal/r/r1?mac=AA:BB:CC:00:00:{i:02X}&ip=10.5.0.{i + 2}")
            self.assertEqual(r.status_code, 302, i)

    def test_one_device_hammering_the_entry_url_is_stopped(self):
        url = "/portal/r/r1?mac=AA:BB:CC:EE:EE:EE&ip=10.5.0.9"
        got = [self.e.client().get(url).status_code for _ in range(63)]
        self.assertEqual(got[:60], [302] * 60)
        self.assertIn(429, got)

    def test_the_session_made_before_anybody_signs_in_lives_hours_not_days(self):
        self.e.client().get("/portal/r/r1?mac=AA:BB:CC:00:00:01&ip=10.5.0.2")
        row = self.e.conn.execute(
            "SELECT created_at,expires_at FROM web_sessions WHERE kind='customer'"
        ).fetchone()
        life = (util.parse(row["expires_at"]) - util.parse(row["created_at"])).total_seconds()
        self.assertEqual(life, self.e.cfg.PORTAL_ANON_SESSION_HOURS * 3600)
        self.assertEqual(self.e.cfg.PORTAL_ANON_SESSION_HOURS, 6)

class TestCheckinWindow(Base):
    def confirm(self, rid):
        self.site.jpost(f"/api/v1/reservations/{rid}/confirm", {}, headers=self.H)

    def booked(self):
        self.book(self.r1, self.at(10))
        rid = self.rows()[0]["id"]
        self.confirm(rid)
        return rid, util.parse(self.rows()[0]["starts_at"])

    def act(self, rid, what):
        return self.site.jpost(f"/api/v1/reservations/{rid}/{what}", {}, headers=self.H)

    def test_checkin_opens_an_hour_before_the_start_and_closes_at_the_end(self):
        rid, start = self.booked()
        self.assertEqual(
            self.act(rid, "check-in").status_code, 422, "tomorrow's booking cannot be checked in today"
        )
        self.e.clock.t = start - timedelta(minutes=61)
        self.assertEqual(self.act(rid, "check-in").status_code, 422)
        self.e.clock.t = start - timedelta(minutes=59)
        self.assertEqual(self.act(rid, "check-in").status_code, 200)

    def test_nobody_can_check_in_a_visit_that_is_already_over(self):
        rid, start = self.booked()
        self.e.clock.t = start + timedelta(hours=1, minutes=1)
        r = self.act(rid, "check-in")
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.rows()[0]["status"], "confirmed")

    def test_the_window_is_a_setting_and_a_big_number_switches_it_off(self):
        rid, _ = self.booked()
        settings.set_many(self.e.conn, {"checkin_early_minutes": 100000}, "test")
        self.assertEqual(self.act(rid, "check-in").status_code, 200)

    def test_no_show_cannot_be_recorded_before_the_booking_starts(self):
        rid, start = self.booked()
        settings.set_many(self.e.conn, {"noshow_fee_percent": 100}, "test")
        self.assertEqual(self.act(rid, "no-show").status_code, 422)
        self.assertEqual(self.rows()[0]["status"], "confirmed")
        self.e.clock.t = start + timedelta(minutes=1)
        self.assertEqual(self.act(rid, "no-show").status_code, 200)
        self.assertEqual(self.rows()[0]["status"], "no_show")

    def test_the_worker_sweep_is_not_held_back_by_the_window(self):
        rid, start = self.booked()
        self.e.clock.t = start + timedelta(minutes=31)
        self.assertEqual(resv.sweep(self.e.conn, self.e.cfg)["no_show"], 1)

class TestActiveReservationCap(Base):
    def setUp(self):
        super().setUp()      # these cases are written for a 09:00-23:00 day
        settings.set_many(self.e.conn, {"open_time": "09:00", "close_time": "23:00"}, "test")

    def make(self, hour, **kw):
        return resv.create(
            self.e.conn, self.e.cfg, account_id=self.aid, resource_id=self.r1, start=self.at(hour), hours=1,
            **{"source": "site", **kw}
        )

    def test_the_default_is_generous_and_the_sixth_open_booking_is_refused(self):
        self.assertEqual(self.e.cfg and settings.get(self.e.conn, "max_active_reservations"), 5)
        for h in (9, 10, 11, 12, 13):
            self.make(h)
        with self.assertRaises(resv.ResError) as cm:
            self.make(14)
        self.assertIn("5", str(cm.exception))

    def test_a_finished_or_cancelled_booking_frees_a_place(self):
        settings.set_many(self.e.conn, {"max_active_reservations": 1}, "test")
        row, _ = self.make(9)
        with self.assertRaises(resv.ResError):
            self.make(11)
        resv.decide(self.e.conn, self.e.cfg, row["id"], "cancel", via="site")
        self.make(11)

    def test_the_cashier_and_a_zero_setting_are_not_limited(self):
        settings.set_many(self.e.conn, {"max_active_reservations": 1}, "test")
        staff = self.e.conn.execute("SELECT * FROM staff WHERE username='own'").fetchone()
        self.make(9)
        self.make(11, source="cashier", staff=staff)
        settings.set_many(self.e.conn, {"max_active_reservations": 0}, "test")
        self.make(13)

class TestPriceAndHours(Base):
    def setUp(self):
        super().setUp()      # these cases are written for a 09:00-23:00 day
        settings.set_many(self.e.conn, {"open_time": "09:00", "close_time": "23:00"}, "test")

    def test_a_twenty_minute_slot_does_not_add_a_toman_of_float_noise(self):
        settings.set_many(self.e.conn, {"slot_minutes": 20, "min_slots": 2}, "test")
        self.e.conn.execute("UPDATE resources SET price_per_hour=100000 WHERE id=?", (self.r1,))
        q = resv.quote(self.e.conn, self.e.cfg, self.r1, self.at(10), minutes=120)
        self.assertEqual((q["valid"], q["amount"]), (True, 200000))
        q = resv.quote(self.e.conn, self.e.cfg, self.r1, self.at(10), minutes=100)
        self.assertEqual(q["amount"], 166667)

    def test_the_café_can_stay_open_until_exactly_midnight(self):
        self.assertTrue(resv.quote(self.e.conn, self.e.cfg, self.r1, self.at(22), hours=1)["valid"])
        self.assertFalse(resv.quote(self.e.conn, self.e.cfg, self.r1, self.at(23), hours=1)["valid"])
        settings.set_many(self.e.conn, {"close_time": "24:00"}, "test")
        self.assertTrue(resv.quote(self.e.conn, self.e.cfg, self.r1, self.at(23), hours=1)["valid"])
        self.assertFalse(resv.quote(self.e.conn, self.e.cfg, self.r1, self.at(23, 30), hours=1)["valid"])
        grid = resv.day_grid(self.e.conn, self.e.cfg, self.at(10).split("T")[0])
        self.assertEqual(grid["resources"][0]["slots"][-1]["local"], "23:30")

    def test_midnight_is_only_accepted_as_a_closing_time(self):
        with self.assertRaises(settings.SettingsError):
            settings.set_many(self.e.conn, {"open_time": "24:00"}, "test")
        with self.assertRaises(settings.SettingsError):
            settings.set_many(self.e.conn, {"close_time": "24:01"}, "test")

class TestPasswordResetHold(Base):
    def setUp(self):
        super().setUp()
        self.staff = self.e.conn.execute("SELECT * FROM staff WHERE username='own'").fetchone()
        wallet.adjust(
            self.e.conn, self.e.cfg, account_id=self.aid, amount=50000, reason="test", staff=self.staff
        )

    def spend(self, **kw):
        return wallet.spend(self.e.conn, self.aid, 1000, "spend_tab", "charge", 1, **kw)

    def test_after_a_staff_reset_the_customer_must_choose_their_own_password_before_spending(self):
        self.spend()
        accounts.reset_customer_password(self.e.conn, self.e.cfg, self.aid, "temporary-pass-9")
        with self.assertRaises(wallet.WalletError):
            self.spend()
        self.spend(staff=self.staff)          # the cashier settling a tab at the counter is not self-service
        accounts.change_customer_password(
            self.e.conn, self.e.cfg, self.aid, "temporary-pass-9", "my-own-pass-7"
        )
        self.spend()
        self.assertEqual(wallet.balance(self.e.conn, self.aid), 50000 - 3000)

    def test_the_internet_login_with_the_temporary_password_still_works(self):
        accounts.reset_customer_password(self.e.conn, self.e.cfg, self.aid, "temporary-pass-9")
        st, acc = accounts.customer_login(self.e.conn, self.e.cfg, "09121234000", "temporary-pass-9")
        self.assertEqual(st, "ok")
        self.assertEqual(acc["pw_reset_pending"], 1)

class TestWebhookDns(unittest.TestCase):
    def test_a_slow_dns_server_cannot_hold_the_worker(self):
        # DNS now runs in a disposable child: simulate the OS resolver exceeding the hard timeout.
        t0 = time.time()
        with mock.patch.object(
            webhooks.subprocess,
            "run",
            side_effect=subprocess.TimeoutExpired("dns", 0.2)
        ) as resolver:
            with self.assertRaises(webhooks.UnresolvableHost):
                webhooks._resolve("example.org", 443, wait=0.2)
        self.assertLess(time.time() - t0, 1.0)
        self.assertEqual(resolver.call_count, 1)
        self.assertEqual(resolver.call_args.kwargs["timeout"], 0.2)

class TestGuestIsolationHeuristic(unittest.TestCase):
    drop = {"chain": "forward", "action": "drop", "in-interface": "bridge-guest", "out-interface-list": "LAN"}

    def test_only_a_broad_drop_towards_an_internal_destination_counts(self):
        self.assertTrue(_guest_isolated([self.drop], "bridge-guest"))
        self.assertFalse(_guest_isolated([dict(self.drop, **{"dst-port": "8291"})], "bridge-guest"))
        bare = {k: v for k, v in self.drop.items() if k != "out-interface-list"}
        self.assertFalse(
            _guest_isolated([bare], "bridge-guest"), "a drop with no destination would also cut the internet"
        )

    def test_a_portal_exception_above_the_drop_is_fine_but_accept_all_is_not(self):
        portal = {
            "chain": "forward", "action": "accept", "in-interface": "bridge-guest",
            "dst-address": "192.168.88.10", "dst-port": "8000"
        }
        accept_all = {"chain": "forward", "action": "accept", "in-interface": "bridge-guest"}
        self.assertTrue(_guest_isolated([portal, self.drop], "bridge-guest"))
        self.assertFalse(_guest_isolated([accept_all, self.drop], "bridge-guest"))

if __name__ == "__main__":
    unittest.main()
