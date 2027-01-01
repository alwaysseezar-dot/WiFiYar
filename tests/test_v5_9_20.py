"""v5.9.20: RouterOS socket is serialized across threads; the hotspot password goes only to the router's own origin; validation happens before the router is touched;
a gateway "paid" answer is not lost to a racing manual reject; a reservation owes what it owed when it was made; /admin is not public."""
import re, threading, time, unittest
from tests.test_food_orders import Base as FoodBase
from tests.test_reservation_payment import Base as SiteBase
from tests.test_waiting_connect import Base as ConnBase, MAC, IP
from wifiyar import util
from wifiyar.db import tx
from wifiyar.payments import service as ps
from wifiyar.services import prepay

class TestRouterSocketIsSerialized(unittest.TestCase):
    def test_threads_never_overlap_on_one_router_socket(self):
        from wifiyar.routeros.adapter import RouterOSAdapter
        a = RouterOSAdapter("10.0.0.1", 8729, "u", "p")
        st = {"now": 0, "max": 0}
        class C:
            sock = object()
            def talk(self, *x, **k):
                st["now"] += 1
                st["max"] = max(st["max"], st["now"])
                time.sleep(0.03)
                st["now"] -= 1
                return []
        a._c = C()
        ts = [threading.Thread(target=lambda: a.list_users("wy")) for _ in range(8)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(st["max"], 1)
    def test_pool_builds_one_adapter_per_router_even_when_threads_race(self):
        from wifiyar.routers import AdapterPool
        built = []
        def factory(cfg, router):
            built.append(1)
            time.sleep(0.05)
            return object()
        pool = AdapterPool(None, factory)
        router = {
            "id": 1,
            "host": "10.0.0.1",
            "port": 8729,
            "username": "test",
            "secret_ref": None,
            "use_tls": True,
            "tls_verify": True,
            "tls_fingerprint": None,
            "hotspot_server": ""
        }
        out = []
        ts = [threading.Thread(target=lambda: out.append(pool.get(router))) for _ in range(8)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual((len(built), len({id(x) for x in out})), (1, 1))

class TestHotspotOrigins(ConnBase):
    def page(self, login_url, origins=None):
        self.credit()
        c = self.e.conn
        c.execute("UPDATE routers SET login_mode='form'")
        if origins is not None:
            c.execute("UPDATE routers SET login_origins=?", (origins,))
        self.e.router.add_host(MAC, IP)
        w = self.e.client()
        w.portal_entry(mac=MAC, ip=IP, login_url=login_url)
        return w.post(
            "/portal/login", {"phone": "09121110000", "password": "customer-pass-1"}
        ).get_data(as_text=True)
    def form(self, html):
        return re.findall(r'<form id="hs-login"[^>]*action="([^"]+)"', html)
    def test_another_guests_private_address_never_gets_the_password(self):
        html = self.page("http://192.168.88.77/login")
        self.assertEqual(self.form(html), [])
        self.assertNotIn("192.168.88.77", html)
    def test_a_configured_login_origin_of_this_router_is_accepted(self):
        self.assertEqual(self.form(self.page("http://10.5.0.1/login", "10.5.0.1")), ["http://10.5.0.1/login"])
    def test_origin_with_a_port_must_be_listed_or_default(self):
        self.assertEqual(
            self.form(self.page("http://10.5.0.1:9000/login", "10.5.0.1")), [], "an unlisted port is refused"
        )
    def test_a_listed_host_and_port_is_accepted(self):
        self.assertEqual(
            self.form(self.page("http://10.5.0.1:9000/login", "10.5.0.1:9000")),
            ["http://10.5.0.1:9000/login"]
        )
    def test_scheme_must_be_http_or_https(self):
        self.assertEqual(self.form(self.page("ftp://127.0.0.1/login")), [])
    def test_rejected_login_url_touches_neither_router_nor_audit(self):
        c = self.e.conn
        before = c.execute("SELECT COUNT(*) n FROM audit_log WHERE action='device.connected'").fetchone()["n"]
        html = self.page("http://192.168.88.77/login")
        self.assertEqual(
            c.execute("SELECT COUNT(*) n FROM audit_log WHERE action='device.connected'").fetchone()["n"],
            before,
            "no 'connected' audit for a login that cannot happen"
        )
        self.assertEqual(self.form(html), [])      # the customer is sent back to the account page with a message, not into a dead form

class TestAdminEditsLoginOrigins(FoodBase):
    def test_owner_sets_origins_and_junk_is_refused(self):
        o = self.staffc("own")
        rid = self.e.conn.execute("SELECT id FROM routers").fetchone()["id"]
        o.post(
            f"/admin/routers/{rid}/login-origins",
            {"origins": "10.5.0.1, hotspot.cafe.local:8080"},
            page="/admin/routers"
        )
        self.assertEqual(
            self.e.conn.execute("SELECT login_origins FROM routers").fetchone()["login_origins"],
            "10.5.0.1,hotspot.cafe.local:8080"
        )
        o.post(
            f"/admin/routers/{rid}/login-origins",
            {"origins": "evil.example/collect?x"},
            page="/admin/routers"
        )
        self.assertEqual(
            self.e.conn.execute("SELECT login_origins FROM routers").fetchone()["login_origins"],
            "10.5.0.1,hotspot.cafe.local:8080"
        )

class TestProofBeatsRacingReject(FoodBase):
    def parked(self):
        self.order()
        a = self.e.gw.last_authority()
        c = self.e.conn
        c.execute(
            "UPDATE payments SET status='verify_pending',needs_review=1,review_reason='amount mismatch (-50)'"
        )
        self.e.gw.pay(a)
        return a, c
    def test_nok_callback_that_gets_paid_is_not_lost_when_a_manager_rejects_in_between(self):
        a, c = self.parked()
        pid = c.execute("SELECT id FROM payments").fetchone()["id"]
        real = ps._ask
        def racing(gw, pay):
            # the manager clicks reject right after the gateway said paid
            r = real(gw, pay)
            ps.review_resolve(c, self.e.cfg, self.e.gateway, pid, "reject", "looked unpaid")
            return r
        ps._ask = racing
        try:
            st = ps.handle_callback(c, self.e.cfg, self.e.gateway, {"Authority": a, "Status": "NOK"})[0]
        finally:
            ps._ask = real
        self.assertEqual(st, "success")
        self.assertEqual(
            (self.fo()["status"], c.execute("SELECT status FROM payments").fetchone()["status"]),
            ("paid", "verified")
        )
        self.assertTrue(
            c.execute("SELECT 1 FROM audit_log WHERE action='payment.proof_over_reject'").fetchone()
        )
    def test_the_second_ask_is_not_made(self):
        a, c = self.parked()
        n = self.e.gw.verify_calls
        ps.handle_callback(c, self.e.cfg, self.e.gateway, {"Authority": a, "Status": "NOK"})
        self.assertEqual(self.e.gw.verify_calls - n, 1)
    def test_a_late_callback_on_a_wrongly_rejected_payment_finds_the_money(self):
        a, c = self.parked()
        pid = c.execute("SELECT id FROM payments").fetchone()["id"]
        ps.review_resolve(c, self.e.cfg, self.e.gateway, pid, "reject", "mistake")
        self.assertEqual(self.fo()["status"], "failed")
        self.cust.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK"})
        self.assertEqual(
            (self.fo()["status"], c.execute("SELECT status FROM payments").fetchone()["status"]),
            ("paid", "verified")
        )
    def test_a_rejected_payment_that_is_really_unpaid_stays_rejected(self):
        self.order()
        a = self.e.gw.last_authority()
        c = self.e.conn
        c.execute("UPDATE payments SET status='verify_pending',needs_review=1")
        pid = c.execute("SELECT id FROM payments").fetchone()["id"]
        ps.review_resolve(c, self.e.cfg, self.e.gateway, pid, "reject", "unpaid")
        self.cust.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK"})
        self.assertEqual(
            (self.fo()["status"], c.execute("SELECT status FROM payments").fetchone()["status"]),
            ("failed", "failed")
        )

class TestReservationOwesWhatItOwedWhenMade(SiteBase):
    def setUp(self):
        super().setUp()
        self.settings(prepay_mode=2, deposit_percent=50)
    def test_changing_the_percentage_does_not_change_an_existing_booking(self):
        d = self.book().get_json()["data"]
        r = self.row()
        self.assertEqual((r["required_amount"], d["payment"]["amount"]), (100000, 100000))
        self.settings(prepay_mode=2, deposit_percent=80)
        c = self.e.conn
        self.assertEqual(prepay.remaining_due(c, self.e.cfg, self.e.gateway, r), 100000)
        r2 = self.site.jpost(
            f"/api/v1/public/reservations/{d['public_id']}/pay",
            {"phone": "09121234567", "return_url": "https://cafepi.example/index.html"},
            csrf=False
        ).get_json()["data"]["payment"]
        self.assertEqual(
            r2["amount"], 100000, "the API reports the amount of the transaction that is really open"
        )
        self.pay_at_gateway()
        r = self.row()
        self.assertEqual((r["paid_amount"], r["awaiting_payment"]), (100000, 0))
        self.assertEqual(r["status"], "confirmed")
    def test_a_booking_made_after_the_change_owes_the_new_percentage(self):
        self.settings(prepay_mode=2, deposit_percent=80)
        d = self.book(hour=12).get_json()["data"]
        self.assertEqual((self.row()["required_amount"], d["payment"]["amount"]), (160000, 160000))
    def test_a_payment_below_the_owed_amount_does_not_release_the_hold(self):
        self.book()
        r = self.row()
        c = self.e.conn
        with tx(c):
            pid = c.execute(
                "INSERT INTO payments(reservation_id,gateway,authority,amount,gateway_amount,status,created_at,updated_at) VALUES(?,?,?,?,?,'verified',?,?)",
                (r["id"], "zarinpal", "A_small", 40000, 400000, util.iso(), util.iso())
            ).lastrowid
            prepay.fulfil(c, self.e.cfg, c.execute("SELECT * FROM payments WHERE id=?", (pid,)).fetchone())
        r = self.row()
        self.assertEqual((r["paid_amount"], r["awaiting_payment"]), (40000, 1))
        self.assertEqual(prepay.remaining_due(c, self.e.cfg, self.e.gateway, r), 60000)
    def test_migration_backfills_excess_from_old_refunds(self):
        self.book()
        r = self.row()
        c = self.e.conn
        c.execute(
            "INSERT INTO reservation_refunds(reservation_id,amount,method,reason,created_at) VALUES(?,?,?,?,?)",
            (r["id"], 30000, "gateway", "پرداخت بیش از مبلغ رزرو", util.iso())
        )
        sql = [
            l.rstrip().rstrip(";") for l in open(
                "wifiyar/migrations/0026_login_origins_required_amount.sql", encoding="utf-8"
            ).read().splitlines() if l.startswith("UPDATE reservations SET excess_amount")
        ][0]
        c.execute(sql)
        self.assertEqual(self.row()["excess_amount"], 30000)

class TestAdminIsNotPublic(unittest.TestCase):
    def test_nginx_sample_and_installer_restrict_admin(self):
        s = open("deploy/nginx.conf", encoding="utf-8").read()
        self.assertRegex(s, r"(?m)^\s*location /admin \{[^}]*deny all;")
        i = open("deploy/install-server.sh", encoding="utf-8").read()
        self.assertIn("location /admin {", i)
        self.assertIn("deny all;", i)
        self.assertIn("ADMIN_ALLOW", i)
    def test_readme_names_the_current_version(self):
        from wifiyar import __version__
        self.assertIn(__version__, open("README_FA.md", encoding="utf-8").read())

if __name__ == "__main__":
    unittest.main()
