"""v5.9.21-25: reservation payment hold, stuck verifying in review, MikroTik create race (also across two clients), installer under set -u and ADMIN_ALLOW validation, a NOK during a running check closes the dead Authority, compact phone bar."""
import subprocess, textwrap, threading, time, unittest
from datetime import timedelta
from tests.test_food_orders import Base as FoodBase
from tests.test_reservation_payment import Base as SiteBase
from wifiyar import util
from wifiyar.db import tx
from wifiyar.payments import service as ps
from wifiyar.routeros.adapter import RouterOSAdapter
from wifiyar.routeros.api import RouterOSTrap

class TestReservationPaymentLifecycle(SiteBase):
    def setUp(self):
        super().setUp()
        self.settings(prepay_mode=2, deposit_percent=100)
    def park(self):
        self.assertEqual(self.book().status_code, 201)
        a = self.e.gw.last_authority()
        c = self.e.conn
        c.execute("UPDATE payments SET status='verify_pending',needs_review=1,review_reason='x'")
        return a, c, c.execute("SELECT id FROM payments").fetchone()["id"]
    def test_manager_reject_releases_the_held_slot(self):
        a, c, pid = self.park()
        self.assertEqual(self.row()["awaiting_payment"], 1)
        ps.review_resolve(c, self.e.cfg, self.e.gateway, pid, "reject", "nothing arrived")
        self.assertEqual(
            (self.row()["status"], self.row()["decision_note"]), ("cancelled", "expired_payment")
        )
    def test_late_proof_after_a_reject_brings_the_booking_back(self):
        a, c, pid = self.park()
        ps.review_resolve(c, self.e.cfg, self.e.gateway, pid, "reject", "mistake")
        self.e.gw.pay(a)
        self.site.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK"})
        r = self.row()
        self.assertEqual(
            (r["status"], r["awaiting_payment"], r["paid_amount"]), ("confirmed", 0, r["required_amount"])
        )
    def test_a_gateway_refusal_keeps_the_hold_and_the_customer_can_pay_again(self):
        self.assertEqual(self.book().status_code, 201)
        a = self.e.gw.last_authority()
        c = self.e.conn
        d = self.row()["public_id"]
        c.execute("UPDATE payments SET status='failed',last_error='-51: failed'")      # what a definitive gateway refusal leaves behind
        ps._fail_subject(c, c.execute("SELECT * FROM payments").fetchone(), self.e.cfg)
        self.assertEqual((self.row()["status"], self.row()["awaiting_payment"]), ("pending", 1))
        r = self.site.jpost(
            f"/api/v1/public/reservations/{d}/pay",
            {"phone": "09121234567", "return_url": "https://cafepi.example/index.html"},
            csrf=False
        )
        self.assertEqual(r.status_code, 200, r.get_json())
    def test_reconcile_expires_an_unpaid_reservation_without_the_sweep(self):
        self.book()
        c = self.e.conn
        c.execute("UPDATE payments SET status='failed',last_error='x'")
        c.execute("UPDATE reservations SET pay_by=?", (util.iso(util.now() - timedelta(minutes=1)),))
        ps.reconcile(c, self.e.cfg, self.e.gateway)
        self.assertEqual(self.row()["status"], "cancelled")
    def test_reconcile_keeps_the_hold_while_money_is_in_doubt(self):
        self.book()
        c = self.e.conn
        c.execute(
            "UPDATE payments SET status='verify_pending',next_check_at=?",
            (util.iso(util.now() + timedelta(hours=1)),)
        )
        c.execute("UPDATE reservations SET pay_by=?", (util.iso(util.now() - timedelta(minutes=1)),))
        ps.reconcile(c, self.e.cfg, self.e.gateway)
        self.assertEqual(self.row()["status"], "pending")

class TestStuckVerifyingInReview(FoodBase):
    def stuck(self, age_s):
        self.order()
        a = self.e.gw.last_authority()
        c = self.e.conn
        self.e.gw.pay(a)
        c.execute(
            "UPDATE payments SET status='verifying',needs_review=1,review_reason='x',updated_at=?",
            (util.iso(util.now() - timedelta(seconds=age_s)),)
        )
        return c, c.execute("SELECT id FROM payments").fetchone()["id"]
    def test_worker_recovers_it(self):
        c, pid = self.stuck(600)
        ps.reconcile(c, self.e.cfg, self.e.gateway)
        self.assertEqual(c.execute("SELECT status FROM payments").fetchone()["status"], "verified")
    def test_manager_retry_recovers_it(self):
        c, pid = self.stuck(600)
        ps.review_resolve(c, self.e.cfg, self.e.gateway, pid, "retry", "again")
        self.assertEqual(c.execute("SELECT status FROM payments").fetchone()["status"], "verified")
    def test_a_fresh_verifying_is_left_to_the_check_that_is_running(self):
        c, pid = self.stuck(5)
        n = self.e.gw.verify_calls
        with self.assertRaises(ps.PaymentError) as cm:
            ps.review_resolve(c, self.e.cfg, self.e.gateway, pid, "retry", "again")
        self.assertIn("ثانیه", str(cm.exception))
        self.assertEqual(
            (self.e.gw.verify_calls, c.execute("SELECT status FROM payments").fetchone()["status"]),
            (n, "verifying")
        )
    def test_manual_recheck_that_says_unpaid_is_also_rescheduled(self):
        self.order()
        c = self.e.conn
        c.execute(
            "UPDATE payments SET status='failed',last_error=?,needs_review=1,review_reason='x',next_check_at=NULL",
            (ps.EXPIRED_UNPAID,)
        )
        pid = c.execute("SELECT id FROM payments").fetchone()["id"]
        real = ps._ask
        ps._ask = lambda gw, pay: ("unpaid", None)
        try:
            ps.review_resolve(c, self.e.cfg, self.e.gateway, pid, "retry", "again")
        finally:
            ps._ask = real
        self.assertIsNotNone(c.execute("SELECT next_check_at FROM payments").fetchone()["next_check_at"])
    def test_nok_during_a_running_check_marks_it_and_a_verdictless_end_closes_the_dead_authority(self):
        from wifiyar.payments.base import VerifyResult
        self.order()
        c = self.e.conn
        pay = c.execute("SELECT * FROM payments").fetchone()
        gw = self.e.gateway
        def refuse(a, amt):
            c.execute("UPDATE payments SET status='verifying' WHERE id=?", (pay["id"],))
            return VerifyResult(False, code=-51, message="x")
        real = gw.verify
        gw.verify = refuse
        try:
            st = ps.handle_callback(c, self.e.cfg, gw, {"Authority": pay["authority"], "Status": "NOK"})[0]
        finally:
            gw.verify = real
        self.assertEqual(
            (st, c.execute("SELECT status,last_error FROM payments").fetchone()["last_error"]),
            ("pending", ps.BANK_SAID_UNPAID)
        )
        ps._retry_later(c, c.execute("SELECT * FROM payments").fetchone(), "down", True)      # the running check ends without a verdict (gateway unreachable)
        row = c.execute("SELECT status,last_error,next_check_at FROM payments").fetchone()
        self.assertEqual((row["status"], row["last_error"]), ("failed", ps.EXPIRED_UNPAID))
        self.assertIsNotNone(row["next_check_at"])
    def test_a_running_check_that_finds_the_money_wins_over_the_mark(self):
        self.order()
        a = self.e.gw.last_authority()
        c = self.e.conn
        self.e.gw.pay(a)
        c.execute("UPDATE payments SET status='verifying',last_error=?", (ps.BANK_SAID_UNPAID,))
        pay = c.execute("SELECT * FROM payments").fetchone()
        ps._finish_paid(c, self.e.cfg, pay, ps._subject(c, pay), "ref1", "6037")
        self.assertEqual(c.execute("SELECT status FROM payments").fetchone()["status"], "verified")
    def test_manual_recheck_of_an_expired_payment_stays_scheduled(self):
        self.order()
        c = self.e.conn
        c.execute(
            "UPDATE payments SET status='failed',last_error=?,needs_review=1,review_reason='x',next_check_at=NULL",
            (ps.EXPIRED_UNPAID,)
        )
        pid = c.execute("SELECT id FROM payments").fetchone()["id"]
        real = ps._ask
        ps._ask = lambda gw, pay: ("unknown", None)
        try:
            ps.review_resolve(c, self.e.cfg, self.e.gateway, pid, "retry", "again")
        finally:
            ps._ask = real
        self.assertIsNotNone(c.execute("SELECT next_check_at FROM payments").fetchone()["next_check_at"])

class FakeClient:
    """Plays a router where another process creates the object between our read and our write."""
    sock = object()
    def __init__(self):
        self.users = {}
        self.profiles = {}
        self.rival = True
    def talk(self, path, attrs=None, query=None):
        t = self.users if "/user/profile" not in path else self.profiles
        t = self.profiles if "/user/profile" in path else self.users
        if path.endswith("/print"):
            n = query[0].split("=", 1)[1] if query else None
            return [dict(v) for k, v in t.items() if n in (None, k)]
        if path.endswith("/add"):
            if self.rival:
                self.rival = False
                t[attrs["name"]] = {".id": "*9", "name": attrs["name"]}
                raise RouterOSTrap("failure: already have user with this name for this server")
            t[attrs["name"]] = {".id": "*1", **attrs}
            return []
        if path.endswith("/set"):
            for v in t.values():
                if v[".id"] == attrs[".id"]:
                    v.update({k: x for k, x in attrs.items() if k != ".id"})
            return []
        return []

class TestRouterCreateRace(unittest.TestCase):
    def ad(self):
        a = RouterOSAdapter("10.0.0.1", 8729, "u", "p")
        a._c = FakeClient()
        return a
    def test_user_lost_race_becomes_an_update(self):
        a = self.ad()
        self.assertFalse(a.upsert_user("wy_a", "p1", 60, None, False, password="x"))
        self.assertEqual(a._c.users["wy_a"]["profile"], "p1")
    def test_profile_lost_race_becomes_an_update(self):
        a = self.ad()
        a._c.rival = True
        self.assertEqual(a.ensure_profile("pf", 1000, 500, 1), "updated")
    def test_other_traps_still_raise(self):
        a = self.ad()
        a._c.talk = lambda *x, **k: (_ for _ in ()).throw(RouterOSTrap("failure: invalid value"))
        with self.assertRaises(RouterOSTrap):
            a.upsert_user("wy_a", "p1", 60, None, False, password="x")

class SharedRouter:
    """One router, two clients (= two processes): each reads, waits a moment, then writes, so both see 'missing' before either adds."""
    def __init__(self):
        self.users = {}
        self.lock = threading.Lock()
    def client(self):
        outer = self
        class C:
            sock = object()
            def talk(self, path, attrs=None, query=None):
                if path.endswith("/print"):
                    n = query[0].split("=", 1)[1]
                    rows = [dict(v) for k, v in outer.users.items() if k == n]
                    time.sleep(0.05)
                    return rows
                if path.endswith("/add"):
                    with outer.lock:
                        if attrs["name"] in outer.users:
                            raise RouterOSTrap("failure: already have user with this name for this server")
                        outer.users[attrs["name"]] = {".id": "*" + str(len(outer.users) + 1), **attrs}
                        return []
                if path.endswith("/set"):
                    for v in outer.users.values():
                        if v[".id"] == attrs[".id"]:
                            v.update({k: x for k, x in attrs.items() if k != ".id"})
                return []
        return C()

class TestTwoProcessesCreateTheSameUser(unittest.TestCase):
    def test_both_succeed_and_exactly_one_user_exists(self):
        r = SharedRouter()
        out = []
        errs = []
        def go():
            a = RouterOSAdapter("10.0.0.1", 8729, "u", "p")
            a._c = r.client()
            try:
                out.append(a.upsert_user("wy_same", "p1", 60, None, False, password="x"))
            except Exception as e:
                errs.append(e)
        ts = [threading.Thread(target=go) for _ in range(4)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(errs, [])
        self.assertEqual(len(r.users), 1)
        self.assertEqual(out.count(True), 1)

class TestInstallerUnderStrictMode(unittest.TestCase):
    def run_write_nginx(self, env=""):
        script = textwrap.dedent(f'''
            set -Eeuo pipefail
            dfn=$(sed -n '/^valid_ipv4()/,/^}}/p;/^detect_tun_ip()/,/^}}/p' deploy/install-server.sh); eval "$dfn"; WG_CONF=/nonexistent
            src=$(sed -n '/^SERVER_TUN_IP=/p;/^ADMIN_ALLOW=/p' deploy/install-server.sh); eval "$src"
            die() {{ echo "$*" >&2; exit 1; }}
            {env}
            fn=$(sed -n '/^write_nginx()/,/^enable_nginx()/p' deploy/install-server.sh | head -n -1); eval "$fn"
            T=$(mktemp -d); NGINX_AVAIL=$T/a; NGINX_ENABLED=$T/e; APP_DIR=/opt/x; PORTAL=p.example.ir; SITE=
            write_nginx; cat $T/a/wifiyar''')
        return subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    def test_runs_with_nothing_configured(self):
        r = self.run_write_nginx()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("allow 10.99.0.0/24;", r.stdout)
    def test_admin_allow_list_is_expanded(self):
        r = self.run_write_nginx("ADMIN_ALLOW=1.2.3.4,5.6.7.0/24")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("allow 5.6.7.0/24;", r.stdout)
    def test_impossible_or_sloppy_addresses_are_refused(self):
        for bad in (
            "999.999.999.999",
            "1.2.3.256",
            "01.2.3.4",
            "1.2.3.4.",
            "1.2.3",
            "1.2.3.4/33",
            "1.2.3.4/",
            "a.b.c.d",
            "1.2.3.4/24/1"
        ):
            r = self.run_write_nginx(f"ADMIN_ALLOW='{bad}'")
            self.assertNotEqual(r.returncode, 0, bad)
            self.assertIn("ADMIN_ALLOW entry", r.stderr, bad)
    def test_valid_addresses_and_ranges_are_accepted(self):
        r = self.run_write_nginx("ADMIN_ALLOW=0.0.0.0/0,255.255.255.255,203.0.113.7,10.1.0.0/16")
        self.assertEqual(r.returncode, 0, r.stderr)
        for a in ("allow 255.255.255.255;", "allow 10.1.0.0/16;"):
            self.assertIn(a, r.stdout)
    def test_a_bad_tunnel_address_stops_the_install(self):
        r = self.run_write_nginx("SERVER_TUN_IP=999.1.1.1")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("SERVER_TUN_IP", r.stderr)
    def test_a_bad_admin_allow_entry_stops_the_install(self):
        r = self.run_write_nginx("ADMIN_ALLOW='1.2.3.4;deny all'")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("ADMIN_ALLOW entry", r.stderr)
    def test_http_block_does_not_claim_https(self):
        r = self.run_write_nginx()
        self.assertIn("X-Forwarded-Proto $scheme;", r.stdout)
        self.assertNotIn("Proto https", r.stdout)

class TestCompactMobileBar(unittest.TestCase):
    def test_user_name_moves_into_the_menu_and_the_bar_is_one_row_on_phones(self):
        t = open("wifiyar/web/templates/admin/base.html", encoding="utf-8").read()
        c = open("wifiyar/web/static/app.css", encoding="utf-8").read()
        self.assertIn('class="menu-who', t)
        self.assertRegex(c, r"@media\(max-width:640px\)\{[^@]*\.top \.wrap\{flex-wrap:nowrap")
        self.assertIn(".who>.mut{display:none}", c)

class TestWorkerTickKeepsHoldWhileMoneyIsInDoubt(SiteBase):
    """The Worker runs reconcile AND reservations.sweep in the same tick; the hold must survive BOTH (a test of reconcile alone hid this)."""
    def setUp(self):
        super().setUp()
        self.settings(prepay_mode=2, deposit_percent=100)
    def tick(self):
        from wifiyar.services import reservations as resv
        ps.reconcile(self.e.conn, self.e.cfg, self.e.gateway)
        resv.sweep(self.e.conn, self.e.cfg)
    def test_verify_pending_keeps_the_slot_after_pay_by(self):
        self.book()
        c = self.e.conn
        c.execute(
            "UPDATE payments SET status='verify_pending',next_check_at=?",
            (util.iso(util.now() + timedelta(hours=1)),)
        )
        c.execute("UPDATE reservations SET pay_by=?", (util.iso(util.now() - timedelta(minutes=1)),))
        self.tick()
        self.assertEqual(self.row()["status"], "pending")
    def test_start_time_does_not_cancel_a_booking_whose_payment_is_in_doubt(self):
        self.book()
        c = self.e.conn
        c.execute("UPDATE payments SET status='verifying'")
        c.execute(
            "UPDATE reservations SET starts_at=?,ends_at=?",
            (util.iso(util.now() - timedelta(minutes=5)), util.iso(util.now() + timedelta(minutes=55)))
        )
        self.tick()
        self.assertEqual(self.row()["status"], "pending")
    def test_after_the_visit_would_be_over_the_doubt_no_longer_holds_it(self):
        self.book()
        c = self.e.conn
        c.execute("UPDATE payments SET status='verify_pending'")
        c.execute(
            "UPDATE reservations SET starts_at=?,ends_at=?,pay_by=?",
            (
                util.iso(util.now() - timedelta(hours=3)),
                util.iso(util.now() - timedelta(hours=1)),
                util.iso(util.now() - timedelta(hours=4))
            )
        )
        self.tick()
        self.assertEqual(self.row()["status"], "cancelled")
    def test_without_doubt_the_hold_is_released_by_both(self):
        self.book()
        c = self.e.conn
        c.execute("UPDATE payments SET status='failed'")
        c.execute("UPDATE reservations SET pay_by=?", (util.iso(util.now() - timedelta(minutes=1)),))
        self.tick()
        self.assertEqual(self.row()["status"], "cancelled")

class TestAccountApiPayButton(SiteBase):
    def setUp(self):
        super().setUp()
        self.settings(prepay_mode=1, deposit_percent=50)
        r = self.o.jpost(
            "/api/v1/customers/register",
            {"name": "علی", "phone": "09121234000", "password": "customer-pass-1"}
        )
        self.assertEqual(r.status_code, 201, r.get_json())
        tok = self.e.client().jpost(
            "/api/v1/customer/login", {"phone": "09121234000", "password": "customer-pass-1"}
        ).get_json()["data"]["access_token"]
        self.C = {"Authorization": f"Bearer {tok}"}
        self.cu = self.e.client()
    def mine(self):
        return self.cu.get("/api/v1/customer/reservations", headers=self.C).get_json()["data"]
    def test_optional_prepay_is_offered_to_the_logged_in_customer_too(self):
        r = self.cu.jpost(
            "/api/v1/customer/reservations",
            {"resource_id": self.room, "start": self.at(18), "hours": 2},
            headers=self.C
        )
        self.assertEqual(r.status_code, 201, r.get_json())
        d = self.mine()[0]
        self.assertEqual(d["awaiting_payment"], 0)
        self.assertTrue(d["can_pay"])
        self.assertGreater(d["amount_due"], 0)
    def test_a_cancelled_booking_cannot_be_paid_even_if_awaiting_payment_stayed_on(self):
        self.cu.jpost(
            "/api/v1/customer/reservations",
            {"resource_id": self.room, "start": self.at(18), "hours": 2},
            headers=self.C
        )
        self.e.conn.execute(
            "UPDATE reservations SET status='cancelled',awaiting_payment=1,required_amount=100000"
        )
        d = self.mine()[0]
        self.assertFalse(d["can_pay"])
        self.assertEqual(d["amount_due"], 0)
        self.assertEqual(d["status_label"], "لغوشده")

class TestHealthSeparatesStuckFromReviewQueue(FoodBase):
    def parked(self, hours_old=0):
        self.order()
        c = self.e.conn
        c.execute(
            "UPDATE payments SET status='verify_pending',needs_review=1,review_reason='x',next_check_at=?,updated_at=?,review_since=?",
            (
                util.iso(util.now() + timedelta(hours=5)),
                util.iso(util.now() - timedelta(hours=1)),
                util.iso(util.now() - timedelta(hours=hours_old))
            )
        )
    def states(self):
        from wifiyar import health
        health.run_checks(self.e.conn, self.e.cfg, internet=False)
        return {
            r["component"]: r["status"] for r in self.e.conn.execute(
                "SELECT component,status FROM health_state"
            )
        }
    def test_a_payment_waiting_for_the_manager_is_not_a_stuck_payment(self):
        self.parked()
        st = self.states()
        self.assertEqual((st["payments"], st["payment_review"]), ("ok", "ok"))
    def test_an_old_review_item_is_flagged_separately(self):
        self.parked(hours_old=30)
        st = self.states()
        self.assertEqual((st["payments"], st["payment_review"]), ("ok", "degraded"))
    def test_an_old_payment_that_only_just_entered_the_queue_is_not_flagged(self):
        self.parked()
        c = self.e.conn
        c.execute("UPDATE payments SET created_at=?", (util.iso(util.now() - timedelta(hours=48)),))
        self.assertEqual(self.states()["payment_review"], "ok")
    def test_flagging_records_when_it_entered_the_queue_and_keeps_that_time(self):
        self.order()
        c = self.e.conn
        pay = c.execute("SELECT * FROM payments").fetchone()
        ps._flag_review(c, pay, "x")
        first = c.execute("SELECT review_since FROM payments").fetchone()["review_since"]
        self.assertIsNotNone(first)
        c.execute("UPDATE payments SET review_since=?", (util.iso(util.now() - timedelta(hours=30)),))
        old = c.execute("SELECT review_since FROM payments").fetchone()["review_since"]
        ps._flag_review(c, pay, "x")
        self.assertEqual(c.execute("SELECT review_since FROM payments").fetchone()["review_since"], old)
    def test_a_check_that_stopped_moving_is_stuck(self):
        self.order()
        self.e.conn.execute(
            "UPDATE payments SET status='verifying',updated_at=?",
            (util.iso(util.now() - timedelta(hours=1)),)
        )
        self.assertEqual(self.states()["payments"], "degraded")

class TestInstallerFindsTheRealTunnelAddress(unittest.TestCase):
    def detect(self, conf):
        import tempfile, os
        d = tempfile.mkdtemp()
        f = os.path.join(d, "wg0.conf")
        if conf is not None:
            open(f, "w").write(conf)
        script = 'set -Eeuo pipefail; fn=$(sed -n "/^detect_tun_ip()/,/^}/p" deploy/install-server.sh); eval "$fn"; WG_CONF=%s; detect_tun_ip' % f
        r = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
        return r.returncode, r.stdout.strip()
    def test_reads_the_address_from_the_wireguard_config(self):
        self.assertEqual(
            self.detect("[Interface]\nAddress = 10.7.0.1/24\nListenPort = 51820\n"), (0, "10.7.0.1")
        )
    def test_no_config_means_empty_so_the_default_applies(self):
        self.assertEqual(self.detect(None), (0, ""))

class TestSiteScriptDecidesPayButtonFromServer(unittest.TestCase):
    def test_pay_button_and_countdown_only_for_a_live_booking(self):
        js = open("site/pi-cafe-reservation/app.js", encoding="utf-8").read()
        self.assertIn("if (d.can_pay) act +=", js)
        self.assertNotIn("d.can_pay = d.awaiting_payment", js)
        self.assertIn('d.awaiting_payment && d.status === "pending" && d.pay_by', js)

if __name__ == "__main__":
    unittest.main()
