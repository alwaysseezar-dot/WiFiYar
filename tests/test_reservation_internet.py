"""Internet that comes with a reservation: a window grant (usable only inside the reserved hours) that follows the booking, and sign-in with the reservation code."""
import unittest
from datetime import timedelta
from zoneinfo import ZoneInfo
from tests.support.web import WebEnv
from wifiyar import util
from wifiyar.services import credits

MAC, IP = "aa:bb:cc:00:00:07", "10.5.0.77"
PHONE = "09121234567"

class Base(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=True)
        self.e.worker.gateway = self.e.gateway
        self.e.add_staff("own", "owner")
        # OFF by default (seating and rooms sell no internet): these tests are about the opt-in
        from wifiyar import settings as S
        S.set_many(self.e.conn, {"rsv_internet_enabled": True}, "test")
        self.site = self.e.client()
        self.o = self.e.client()
        self.o.staff_login("own")
        self.e.router.add_host(MAC, IP)
        self.room = self.e.conn.execute(
            "INSERT INTO resources(code,name,capacity,price_per_hour,whole_only,created_at,updated_at) VALUES('r1','اتاق ۱',4,100000,1,'t','t')"
        ).lastrowid
    def tearDown(self):
        self.e.close()
    def at(self, h, days=1):
        d = util.now().astimezone(ZoneInfo(self.e.cfg.TIMEZONE)).date() + timedelta(days=days)
        return f"{d.isoformat()}T{h:02d}:00"
    def book(self, hour=18, hours=2, people=3, phone=PHONE, pay=True):
        r = self.site.jpost(
            "/api/v1/public/reservations",
            {
                "name": "سارا",
                "phone": phone,
                "resource": "r1",
                "start": self.at(hour),
                "hours": hours,
                "people": people
            },
            csrf=False
        )
        self.assertEqual(r.status_code, 201, r.get_json())
        d = r.get_json()["data"]
        if pay:
            a = self.e.gw.last_authority()
            self.e.gw.pay(a)
            self.site.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK"})
        return d
    def rsv(self):
        return self.e.conn.execute("SELECT * FROM reservations ORDER BY id DESC").fetchone()
    def grants(self):
        return self.e.conn.execute(
            "SELECT * FROM credit_grants WHERE reservation_id IS NOT NULL ORDER BY id"
        ).fetchall()
    def tick(self):
        return self.e.worker.tick(force=True)
    def to(self, iso, plus=0):
        self.e.clock.t = util.parse(iso) + timedelta(seconds=plus)
    def login(self, code, phone=PHONE):
        w = self.e.client()
        w.portal_entry(mac=MAC, ip=IP)
        return w, w.post("/portal/reservation-login", {"phone": phone, "code": code}, page="/portal/")

class TestWindowGrant(Base):
    def test_confirmed_booking_gets_exactly_one_window_grant(self):
        d = self.book()
        self.assertEqual(self.rsv()["status"], "confirmed")
        self.assertEqual(self.grants(), [])
        self.tick()
        self.tick()
        gs = self.grants()
        self.assertEqual(len(gs), 1, "idempotent")
        g = gs[0]
        r = self.rsv()
        self.assertEqual(
            (g["source"], g["status"], g["devices"], g["expires_at"]),
            ("adjustment", "active", 6, r["ends_at"])
        )
        self.assertEqual(util.parse(g["valid_from"]), util.parse(r["starts_at"]) - timedelta(minutes=10))
        self.assertIsNone(g["time_total_s"])
        self.assertIsNone(g["data_total_b"])
    def test_off_by_default(self):
        from wifiyar import settings as S
        S.set_many(self.e.conn, {"rsv_internet_enabled": False}, "test")
        self.book()
        self.tick()
        self.assertEqual(self.grants(), [])
        self.assertNotIn(
            "کد رزرو",
            self.site.jpost(
                "/api/v1/public/reservations",
                {"name": "ا", "phone": PHONE, "resource": "r1", "start": self.at(15), "hours": 1},
                csrf=False
            ).get_json()["data"]["message"],
            "no internet promise on the site"
        )
    def test_unpaid_or_pending_booking_gets_nothing(self):
        self.book(pay=False)
        self.tick()
        self.assertEqual(self.grants(), [])
    def test_switch_off_creates_nothing(self):
        self.o.jpost("/api/v1/settings", {"rsv_internet_enabled": False}, method="put")
        self.book()
        self.tick()
        self.assertEqual(self.grants(), [])
    def test_rescheduled_booking_moves_the_window_and_cancelled_one_closes_it(self):
        self.book()
        self.tick()
        r = self.rsv()
        s2 = util.iso(util.parse(r["starts_at"]) + timedelta(hours=3))
        e2 = util.iso(util.parse(r["ends_at"]) + timedelta(hours=3))
        self.e.conn.execute("UPDATE reservations SET starts_at=?,ends_at=? WHERE id=?", (s2, e2, r["id"]))
        self.tick()
        g = self.grants()[0]
        self.assertEqual(
            (g["expires_at"], util.parse(g["valid_from"])), (e2, util.parse(s2) - timedelta(minutes=10))
        )
        self.e.conn.execute("UPDATE reservations SET status='cancelled' WHERE id=?", (r["id"],))
        self.tick()
        self.assertEqual(self.grants()[0]["status"], "revoked")

class TestUsageInsideTheWindow(Base):
    def test_no_internet_before_yes_inside_cut_at_the_end(self):
        d = self.book()
        self.tick()
        r = self.rsv()
        g = self.grants()[0]
        aid = r["account_id"]
        w, resp = self.login(d["public_id"])
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(
            credits.summary(self.e.conn, aid)["usable"], "before the window the customer has no credit"
        )
        page = w.get("/portal/account").get_data(as_text=True)
        self.assertIn("دسترسی محدود رزرو", page)
        self.assertIn("اتاق ۱", page)
        denied = w.post("/portal/connect", page="/portal/account")
        self.assertEqual(
            denied.status_code, 403, "reservation code cannot use the full-account connect route"
        )
        self.assertEqual(len(self.e.router.active), 0, "not connected before the window")
        not_ready = w.post("/portal/reservation-connect", page="/portal/account")
        self.assertEqual(not_ready.status_code, 302)
        self.assertEqual(len(self.e.router.active), 0, "matching reservation grant is not valid yet")
        self.to(g["valid_from"], 60)
        self.assertTrue(credits.summary(self.e.conn, aid)["usable"])
        w.post("/portal/reservation-connect", page="/portal/account")
        self.assertEqual(
            len(self.e.router.active_for(f"wy{aid}")), 1, "connected inside the matching reservation window"
        )
        self.to(r["ends_at"], 5)
        self.tick()
        self.tick()
        self.assertEqual(self.e.router.active_for(f"wy{aid}"), [], "session is cut when the reservation ends")
        self.assertEqual(self.grants()[0]["status"], "expired")
        self.assertFalse(credits.summary(self.e.conn, aid)["usable"])
        self.assertEqual(
            w.get("/portal/account").status_code, 302,
            "reservation-code session expires with the booking"
        )
    def test_cancelling_during_the_window_cuts_the_session(self):
        d = self.book()
        self.tick()
        r = self.rsv()
        aid = r["account_id"]
        self.to(self.grants()[0]["valid_from"], 60)
        w, _ = self.login(d["public_id"])
        self.assertEqual(
            len(self.e.router.active_for(f"wy{aid}")),
            1,
            "signing in with the code inside the window connects at once"
        )
        self.e.conn.execute("UPDATE reservations SET status='cancelled' WHERE id=?", (r["id"],))
        self.tick()
        self.tick()
        self.assertEqual(self.e.router.active_for(f"wy{aid}"), [])

class TestCodeLogin(Base):
    def test_wrong_phone_wrong_code_unconfirmed_and_ended_are_refused(self):
        d = self.book()
        self.tick()
        aid = self.rsv()["account_id"]
        for phone, code in (
            (PHONE, "rsv_wrong"), ("09129999999", d["public_id"]), ("", d["public_id"]), (PHONE, "")
        ):
            w, resp = self.login(code, phone)
            self.assertEqual(resp.status_code, 302)
            self.assertEqual(w.get("/portal/account").status_code, 302, "not signed in")
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) c FROM audit_log WHERE action='customer.login_failed'"
            ).fetchone()["c"],
            4
        )
        d2 = self.book(hour=20, phone="09127777777", pay=False)
        w, _ = self.login(d2["public_id"], "09127777777")
        self.assertEqual(w.get("/portal/account").status_code, 302, "unpaid request cannot sign in")
        self.to(self.rsv()["ends_at"], 60)
        w, _ = self.login(d["public_id"])
        self.assertEqual(w.get("/portal/account").status_code, 302, "ended booking cannot sign in")
    def test_guest_phone_matching_an_account_stays_reservation_scoped(self):
        # The guest supplied this existing account's phone, but has not proved account ownership.
        account_id = self.e.customer(PHONE)
        booking = self.book(phone=PHONE)
        reservation = self.rsv()
        self.assertEqual(reservation["account_id"], account_id)

        w, response = self.login(booking["public_id"], PHONE)
        self.assertEqual(response.status_code, 302)
        page = w.get("/portal/account").get_data(as_text=True)
        self.assertIn("دسترسی محدود رزرو", page)
        self.assertNotIn("اعتبار من", page)

        # Reservation-code sessions must not become full customer API credentials.
        for method, path, body in (
            ("get", "/api/v1/customer/wallet", None),
            ("get", "/api/v1/customer/reservations", None),
            ("post", f"/api/v1/customer/reservations/{booking['public_id']}/pay-wallet", {})
        ):
            result = w.get(path) if method == "get" else w.jpost(path, body)
            self.assertEqual(result.status_code, 403, (path, result.get_data(as_text=True)))
            self.assertEqual(result.get_json()["error"]["code"], "reservation_scope")

    def test_code_of_someone_else_does_not_open_my_account(self):
        a = self.book()
        b = self.book(hour=20, phone="09125550000")
        w, _ = self.login(a["public_id"], "09125550000")
        self.assertEqual(w.get("/portal/account").status_code, 302)
    def test_home_page_offers_the_code_login(self):
        self.assertIn("/portal/reservation-login", self.e.client().get("/portal/").get_data(as_text=True))
    def test_site_message_explains_how_to_get_internet(self):
        r = self.site.jpost(
            "/api/v1/public/reservations",
            {"name": "ا", "phone": PHONE, "resource": "r1", "start": self.at(15), "hours": 1},
            csrf=False
        )
        self.assertIn("کد رزرو", r.get_json()["data"]["message"])

if __name__ == "__main__":
    unittest.main()
