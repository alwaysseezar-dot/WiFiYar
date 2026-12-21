"""A signed-in customer without credit is connected BY ITSELF when credit arrives (no button), idle sessions of the same person are replaced when a phone shows up
with a new private Wi-Fi address, and the portal tells the truth about whether THIS device has internet."""
import json, uuid, unittest
from tests.support.web import WebEnv
from wifiyar import util
from wifiyar.services import orders, network
from wifiyar.sync import queue

MAC, IP = "aa:bb:cc:00:00:01", "10.5.0.10"
MAC2, IP2 = "aa:bb:cc:00:00:02", "10.5.0.11"

class Base(unittest.TestCase):
    cfgkw = {}
    def setUp(self):
        self.e = WebEnv(gateway=False, **self.cfgkw)
        self.pid = self.e.plan(devices=1)
        self.cash = self.e.staff(self.e.add_staff("c1", "cashier"))
        r = self.e.customer("09121110000")
        self.aid = r if isinstance(r, int) else r["id"] if hasattr(r, "keys") else r[0]
        self.acc = self.e.conn.execute("SELECT * FROM accounts WHERE id=?", (self.aid,)).fetchone()
        self.router = self.e.routerrow()
        self.ad = self.e.adapter()
    def tearDown(self):
        self.e.close()
    def credit(self):
        orders.sell_at_cashier(
            self.e.conn,
            self.e.cfg,
            self.cash,
            plan_id=self.pid,
            payment_method="cash",
            kind="credit",
            account_id=self.aid,
            idem_key=uuid.uuid4().hex
        )
        queue.enqueue_account_sync(self.e.conn, self.aid)                                              # what the panel / token / payment code does after granting credit
    def work(self):
        return queue.run_due(self.e.conn, self.e.cfg, self.e.pool)
    def connect(self, mac=MAC, ip=IP):
        return network.connect_device(self.e.conn, self.e.cfg, self.ad, self.router, self.acc, mac, ip)
    def waiting(self):
        return self.e.conn.execute("SELECT * FROM waiting_devices WHERE account_id=?", (self.aid,)).fetchall()
    def jobs(self):
        return [
            c["kind"] for c in self.e.conn.execute("SELECT kind FROM router_commands WHERE status='pending'")
        ]

class TestWaitingDevice(Base):
    def test_credit_arriving_later_connects_the_waiting_device_by_itself(self):
        self.e.router.add_host(MAC, IP)
        with self.assertRaises(network.ConnectError) as cm:
            self.connect()
        self.assertEqual(cm.exception.code, "no_credit")
        self.assertEqual([(w["mac"], w["reason"]) for w in self.waiting()], [(MAC.upper(), "no_credit")])
        self.assertEqual(len(self.e.router.active), 0)
        self.credit()
        self.assertIn("connect_waiting", self.jobs())
        self.work()
        self.assertEqual(len(self.e.router.active), 1, "connected without anybody pressing anything")
        self.assertEqual(self.waiting(), [])
        self.assertTrue(
            self.e.conn.execute("SELECT 1 FROM audit_log WHERE action='device.auto_connected'").fetchone()
        )

    def test_only_a_device_the_router_really_sees_is_remembered(self):
        self.assertFalse(network.note_waiting(self.e.conn, self.ad, self.router, self.aid, MAC,
            IP))                      # not a host at all
        self.e.router.add_host(MAC, IP)
        self.assertFalse(
            network.note_waiting(self.e.conn, self.ad, self.router, self.aid, MAC, "10.5.0.99"),
            "wrong IP for that MAC"
        )
        self.assertTrue(network.note_waiting(self.e.conn, self.ad, self.router, self.aid, MAC, IP))
        self.e.router.hosts[MAC.upper()]["authorized"] = "true"
        self.assertFalse(
            network.note_waiting(self.e.conn, self.ad, self.router, self.aid, MAC, IP), "already logged in"
        )

    def test_a_device_that_waited_too_long_is_not_connected(self):
        self.e.router.add_host(MAC, IP)
        self.assertRaises(network.ConnectError, self.connect)
        self.e.clock.advance(31 * 60)
        self.credit()
        self.work()
        self.assertEqual(len(self.e.router.active), 0)

    def test_a_device_that_left_or_connected_elsewhere_is_forgotten(self):
        self.e.router.add_host(MAC, IP)
        self.assertRaises(network.ConnectError, self.connect)
        self.e.router.hosts.clear()
        self.credit()
        self.work()
        self.assertEqual(self.waiting(), [])
        self.assertEqual(len(self.e.router.active), 0)

    def test_a_full_device_limit_is_remembered_and_connects_when_a_slot_is_freed_by_a_kick(self):
        self.credit()
        self.e.router.add_host(MAC, IP)
        self.e.router.add_host(MAC2, IP2)
        self.connect(MAC, IP)
        with self.assertRaises(network.ConnectError) as cm:
            self.connect(MAC2, IP2)
        self.assertEqual(cm.exception.code, "device_limit")
        self.assertEqual([w["reason"] for w in self.waiting()], ["device_limit"])
        network.kick(self.e.conn, self.e.cfg, self.e.pool, self.aid, mac=MAC.upper())            # the REAL path: nothing is enqueued by hand below
        self.assertIn(
            "connect_waiting", self.jobs(), "kick itself asked the worker to try the waiting device"
        )
        self.work()
        self.assertEqual([a["mac-address"] for a in self.e.router.active.values()], [MAC2.upper()])

    def test_a_session_that_the_router_itself_ended_frees_the_slot_for_the_waiting_device(self):
        from wifiyar.sync import reconcile
        self.credit()
        self.e.router.add_host(MAC, IP)
        self.e.router.add_host(MAC2, IP2)
        self.connect(MAC, IP)
        self.assertRaises(network.ConnectError, self.connect, MAC2, IP2)
        reconcile.poll_router(self.e.conn, self.e.cfg, self.ad, self.router)                       # the worker's normal poll: the first session is known
        self.e.router.active.clear()                                                               # the router ended it (idle-timeout, time limit ...)
        reconcile.poll_router(self.e.conn, self.e.cfg, self.ad, self.router)                       # the next normal poll notices
        self.assertIn("connect_waiting", self.jobs(), "the ended session woke the waiting device")
        self.work()
        self.assertEqual([a["mac-address"] for a in self.e.router.active.values()], [MAC2.upper()])

    def test_a_router_restart_wakes_every_waiting_device(self):
        from wifiyar.sync import reconcile
        self.e.router.add_host(MAC, IP)
        self.assertRaises(network.ConnectError, self.connect)
        reconcile.sync_sessions(self.e.conn, self.router, [], restarted=True)
        self.assertIn("connect_waiting", self.jobs())

    def test_form_mode_routers_are_left_to_the_browser(self):
        self.e.conn.execute("UPDATE routers SET login_mode='form'")
        self.router = self.e.routerrow()
        self.e.router.add_host(MAC, IP)
        self.assertRaises(network.ConnectError, self.connect)
        self.credit()
        self.assertEqual(network.connect_waiting(self.e.conn, self.e.cfg, self.ad, self.router, self.aid), 0)
        self.assertEqual(len(self.e.router.active), 0)

class TestReplaceIdleSession(Base):
    def setUp(self):
        super().setUp()
        self.credit()
        self.e.router.add_host(MAC, IP)
        self.e.router.add_host(MAC2, IP2)
        self.connect(MAC, IP)
        self.aid_active = next(iter(self.e.router.active))
    def test_same_person_new_private_address_replaces_a_session_idle_for_three_minutes(self):
        self.e.router.active[self.aid_active]["idle"] = 240
        self.connect(MAC2, IP2)
        self.assertEqual(
            [a["mac-address"] for a in self.e.router.active.values()],
            [MAC2.upper()],
            "the old address was freed, the new one is in"
        )
        row = self.e.conn.execute("SELECT detail FROM audit_log WHERE action='device.replaced'").fetchone()
        self.assertIn(MAC.upper(), row["detail"])
    def test_a_session_that_is_still_carrying_traffic_is_never_taken(self):
        self.e.router.active[self.aid_active]["idle"] = 20
        with self.assertRaises(network.ConnectError) as cm:
            self.connect(MAC2, IP2)
        self.assertEqual(cm.exception.code, "device_limit")
        self.assertEqual(len(self.e.router.active), 1)
        self.assertIn("چند دقیقه صبر کنید", cm.exception.message)
    def test_idle_shorter_than_the_setting_is_not_enough(self):
        self.e.router.active[self.aid_active]["idle"] = 179
        self.assertRaises(network.ConnectError, self.connect, MAC2, IP2)
        self.e.router.active[self.aid_active]["idle"] = 180
        self.connect(MAC2, IP2)
    def test_waiting_device_takes_the_slot_by_itself_once_the_old_one_has_been_idle_long_enough(self):
        self.e.router.active[self.aid_active]["idle"] = 30
        self.assertRaises(network.ConnectError, self.connect, MAC2, IP2)
        self.assertEqual(len(self.waiting()), 1)
        self.e.router.active[self.aid_active]["idle"] = 300
        queue.enqueue_account_sync(self.e.conn, self.aid)
        self.work()
        self.assertEqual([a["mac-address"] for a in self.e.router.active.values()], [MAC2.upper()])

class TestReplaceOff(Base):
    cfgkw = {"SESSION_REPLACE_IDLE_MIN": "0"}
    def test_zero_turns_it_off(self):
        self.credit()
        self.e.router.add_host(MAC, IP)
        self.e.router.add_host(MAC2, IP2)
        self.connect(MAC, IP)
        next(iter(self.e.router.active.values()))["idle"] = 9999
        self.assertRaises(network.ConnectError, self.connect, MAC2, IP2)

class TestPortalBanner(Base):
    def signed_in(self, mac=MAC, ip=IP):
        self.e.router.add_host(mac, ip)
        w = self.e.client()
        w.portal_entry(mac=mac, ip=ip)
        w.post("/portal/login", {"phone": "09121110000", "password": "customer-pass-1"})
        return w
    def page(self, w):
        return w.get("/portal/account").get_data(as_text=True)
    def test_no_credit_shows_the_waiting_banner_and_records_the_device(self):
        w = self.signed_in()
        p = self.page(w)
        self.assertIn('data-state="waiting"', p)
        self.assertIn("هنوز اعتبار ندارید", p)
        self.assertNotIn("netbtn", p)
        self.assertEqual(len(self.waiting()), 1)
    def test_the_page_poll_connects_the_waiting_device_the_moment_credit_exists(self):
        w = self.signed_in()
        self.page(w)
        self.assertEqual(w.get("/portal/net-state").get_json()["state"], "waiting")
        self.credit()
        self.assertEqual(
            w.get("/portal/net-state").get_json()["state"],
            "connected",
            "the open page connects by itself, even before the worker runs"
        )
        self.assertEqual(len(self.e.router.active), 1)
        self.assertIn("اینترنت این دستگاه فعال است", self.page(w))
    def test_credit_but_not_connected_and_not_waiting_shows_the_big_red_button(self):
        self.credit()
        w = self.signed_in()
        self.e.router.active.clear()
        self.e.conn.execute("DELETE FROM waiting_devices")
        self.e.router.hosts[MAC.upper()]["authorized"] = "false"
        p = self.page(w)
        self.assertIn('data-state="offline"', p)
        self.assertIn("اینترنت هنوز وصل نیست", p)
        self.assertIn('class="netbtn"', p)
        self.assertIn('action="/portal/connect"', p)
    def test_connected_device_sees_the_green_banner_and_no_button(self):
        self.credit()
        w = self.signed_in()
        self.assertEqual(len(self.e.router.active), 1)
        p = self.page(w)
        self.assertIn('data-state="connected"', p)
        self.assertNotIn('class="netbtn"', p)
    def test_poll_requires_a_signed_in_customer_and_is_not_cached(self):
        r = self.e.client().get("/portal/net-state")
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.get_json()["state"], "signed_out")
        w = self.signed_in()
        self.assertEqual(w.get("/portal/net-state").headers["Cache-Control"], "no-store")
    def test_a_page_without_a_device_context_shows_no_banner(self):
        self.e.client().get("/portal/")                                                             # no hotspot redirect, so nothing to say about "this device"
        # default entry has MAC/IP but no such host on the router
        w = self.e.client()
        w.portal_entry()
        w.post("/portal/login", {"phone": "09121110000", "password": "customer-pass-1"})
        self.assertNotIn('id="netbanner"', self.page(w))
    def test_static_files_and_claim_pages_connect_by_themselves(self):
        import os
        root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "wifiyar", "web")
        self.assertIn(
            "form[data-autosubmit]",
            open(os.path.join(root, "static", "autosubmit.js"), encoding="utf-8").read()
        )
        self.assertIn(
            "/portal/net-state" if False else "location.reload",
            open(os.path.join(root, "static", "netstate.js"), encoding="utf-8").read()
        )
        for f in ("home", "internet"):
            self.assertIn(
                "data-autosubmit",
                open(os.path.join(root, "templates", "portal", f + ".html"), encoding="utf-8").read()
            )


class TestRouterTroubleDuringConnectWaiting(Base):
    """The worker must not report a job as done when the router was unreachable, and one bad device must not stop the others."""
    def setUp(self):
        super().setUp()
        self.e.conn.execute("UPDATE plans SET devices=2 WHERE id=?", (self.pid,))
        self.e.router.add_host(MAC, IP)
        self.e.router.add_host(MAC2, IP2)
        for mac, ip in ((MAC, IP), (MAC2, IP2)):
            with self.assertRaises(network.ConnectError):
                self.connect(mac, ip)
        self.assertEqual(len(self.waiting()), 2)
    def command(self):
        return self.e.conn.execute(
            "SELECT * FROM router_commands WHERE kind='connect_waiting' ORDER BY id DESC LIMIT 1"
        ).fetchone()

    def test_an_unreachable_router_makes_the_job_retry_instead_of_finishing(self):
        from unittest import mock
        from wifiyar.routeros.api import RouterOSConnectionError
        AdapterCls = type(self.ad)
        real = AdapterCls.find_host
        self.credit()
        with mock.patch.object(AdapterCls, "find_host", side_effect=RouterOSConnectionError("down")):
            self.work()
        cmd = self.command()
        self.assertEqual((cmd["status"], cmd["attempts"]), ("pending", 1), "retried later, not lost")
        self.assertEqual(len(self.e.router.active), 0)
        self.assertEqual(len(self.waiting()), 2)
        # the router is back and the backoff has passed
        self.e.clock.advance(600)
        self.work()
        self.assertEqual(len(self.e.router.active), 2, "both waiting devices were connected on the retry")
        self.assertEqual(self.command()["status"], "done")

    def test_a_problem_with_one_device_does_not_stop_the_next_one(self):
        from unittest import mock
        from wifiyar.routeros.api import RouterOSTrap
        AdapterCls = type(self.ad)
        real = AdapterCls.find_host
        def find_host(me, mac=None, **kw):
            if mac == MAC.upper():
                raise RouterOSTrap("failure: something about this device")
            return real(me, mac=mac, **kw)
        self.credit()
        with mock.patch.object(AdapterCls, "find_host", find_host):
            self.work()
        self.assertEqual(
            [a["mac-address"] for a in self.e.router.active.values()],
            [MAC2.upper()],
            "the second device was still connected"
        )
        self.assertEqual(
            [w["mac"] for w in self.waiting()], [MAC.upper()], "the first one is kept for the next try"
        )

    def test_the_router_going_away_in_the_middle_of_a_login_also_retries(self):
        from unittest import mock
        AdapterCls = type(self.ad)
        calls = {"n": 0}
        real = AdapterCls.login
        def login(me, *a, **kw):
            calls["n"] += 1
            if calls["n"] == 1:
                from wifiyar.routeros.api import RouterOSConnectionError
                raise RouterOSConnectionError("lost")
            return real(me, *a, **kw)
        self.credit()
        with mock.patch.object(AdapterCls, "login", login):
            self.work()
        self.assertEqual(self.command()["status"], "pending")
        self.e.clock.advance(600)
        self.work()
        self.assertEqual(self.command()["status"], "done")
        self.assertEqual(len(self.e.router.active), 2)

class TestDeviceList(Base):
    def test_old_rows_from_rotating_addresses_are_hidden_but_online_and_blocked_ones_stay(self):
        c = self.e.conn
        now = util.now()
        from datetime import timedelta
        for mac, days, blocked in (
            ("AA:00:00:00:00:01", 1, 0),
            ("AA:00:00:00:00:02", 31, 0),
            ("AA:00:00:00:00:03", 90, 1),
            ("AA:00:00:00:00:04", 200, 0)
        ):
            c.execute(
                "INSERT INTO devices(account_id,mac,first_seen_at,last_seen_at,last_ip,blocked) VALUES(?,?,?,?,?,?)",
                (self.aid, mac, util.iso(now), util.iso(now - timedelta(days=days)), "10.5.0.5", blocked)
            )
        shown = [d["mac"] for d in network.account_devices(c, self.aid)]
        self.assertEqual(
            sorted(shown),
            ["AA:00:00:00:00:01", "AA:00:00:00:00:03"],
            "recent + blocked; the two old unused rows are hidden"
        )
        self.assertEqual(network.hidden_device_count(c, self.aid), 2)
        self.assertEqual(len(network.account_devices(c, self.aid, all_=True)), 4)


class TestWaitingRecordIsKeptOnTransientErrors(Base):
    """Only a permanent refusal (suspended / blocked) may delete the waiting record; everything that can pass keeps it."""
    def setUp(self):
        super().setUp()
        self.e.router.add_host(MAC, IP)
        self.assertRaises(network.ConnectError, self.connect)
        self.assertEqual(len(self.waiting()), 1)
    def run_with_credit(self):
        self.credit()
        return self.work()

    def test_a_router_error_during_login_keeps_the_record(self):
        from unittest import mock
        from wifiyar.routeros.api import RouterOSTrap
        with mock.patch.object(
            type(self.ad), "login", side_effect=RouterOSTrap("failure: something temporary")
        ):
            self.run_with_credit()
        self.assertEqual(len(self.waiting()), 1, "kept for the next try")
        self.assertEqual(len(self.e.router.active), 0)
        self.e.clock.advance(10)
        self.work()
        self.assertEqual(
            len(self.e.router.active),
            1,
            "and the queue's retry connects it as soon as the router answers normally"
        )

    def test_an_ip_change_between_the_two_router_questions_keeps_the_record(self):
        from unittest import mock
        AdapterCls = type(self.ad)
        real = AdapterCls.find_host
        calls = {"n": 0}
        def find_host(me, mac=None, **kw):
            h = real(me, mac=mac, **kw)
            calls["n"] += 1
            return dict(h, ip="10.5.0.99") if h and calls["n"] == 2 else h                  # the 2nd look (inside connect_device) sees another address
        with mock.patch.object(AdapterCls, "find_host", find_host):
            self.run_with_credit()
        self.assertEqual(len(self.waiting()), 1)

    def test_a_suspended_or_blocked_account_forgets_the_waiting_device(self):
        self.e.conn.execute("UPDATE accounts SET status='suspended' WHERE id=?", (self.aid,))
        self.run_with_credit()
        self.assertEqual(self.waiting(), [])

    def test_a_blocked_device_is_forgotten(self):
        self.e.conn.execute(
            "INSERT INTO devices(account_id,mac,first_seen_at,last_seen_at,last_ip,blocked) VALUES(?,?,?,?,?,1)",
            (self.aid, MAC.upper(), util.iso(), util.iso(), IP)
        )
        self.run_with_credit()
        self.assertEqual(self.waiting(), [])

class TestDeviceListQuery(Base):
    def test_the_online_check_uses_an_index_and_never_scans_sessions(self):
        plan = " | ".join(
            r[3] for r in self.e.conn.execute(
                "EXPLAIN QUERY PLAN " + network.DEVICES_SQL,
                {"acc": 1, "all": 0, "cut": "2026-01-01T00:00:00Z"}
            )
        )
        self.assertIn("ix_sessions_device", plan)
        self.assertNotIn("SCAN s", plan, plan)
        plan2 = " | ".join(
            r[3] for r in self.e.conn.execute(
                "EXPLAIN QUERY PLAN " + network.HIDDEN_SQL, {"acc": 1, "cut": "2026-01-01T00:00:00Z"}
            )
        )
        self.assertNotIn("SCAN s", plan2, plan2)
    def test_a_device_with_an_open_session_stays_visible_however_old_its_last_seen(self):
        from datetime import timedelta
        c = self.e.conn
        old = util.iso(util.now() - timedelta(days=90))
        did = c.execute(
            "INSERT INTO devices(account_id,mac,first_seen_at,last_seen_at,last_ip,blocked) VALUES(?,?,?,?,?,0)",
            (self.aid, "AA:00:00:00:00:09", old, old, IP)
        ).lastrowid
        self.assertEqual(network.hidden_device_count(c, self.aid), 1)
        r = self.router
        c.execute(
            "INSERT INTO sessions(router_id,account_id,device_id,hs_user,started_at,last_seen_at) VALUES(?,?,?,?,?,?)",
            (r["id"], self.aid, did, "wy1", old, old)
        )
        self.assertEqual([d["id"] for d in network.account_devices(c, self.aid)], [did])
        self.assertEqual(network.hidden_device_count(c, self.aid), 0)

class TestRetryAndSweepWithoutHelp(Base):
    """Nothing below calls enqueue by hand after the first credit event: the queue's own retry and the worker's regular poll must do the rest."""
    def test_a_router_error_during_login_is_retried_by_the_queue_without_new_credit(self):
        from unittest import mock
        from wifiyar.routeros.api import RouterOSTrap
        self.e.router.add_host(MAC, IP)
        self.assertRaises(network.ConnectError, self.connect)
        AdapterCls = type(self.ad)
        real = AdapterCls.login
        calls = {"n": 0}
        def login(me, *a, **kw):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RouterOSTrap("failure: temporary")
            return real(me, *a, **kw)
        self.credit()                                                                         # the only trigger in this test
        with mock.patch.object(AdapterCls, "login", login):
            self.work()
            cmd = self.e.conn.execute("SELECT * FROM router_commands WHERE kind='connect_waiting'").fetchone()
            self.assertEqual(
                (cmd["status"], cmd["attempts"]), ("pending", 1), "not 'done': the queue will try again"
            )
            self.assertEqual(len(self.waiting()), 1)
            self.assertEqual(len(self.e.router.active), 0)
            self.e.clock.advance(10)
            self.work()
        self.assertEqual(
            len(self.e.router.active),
            1,
            "connected by the retry, with no new credit and nobody pressing anything"
        )
        self.assertEqual(self.waiting(), [])

    def test_an_address_change_between_the_two_router_questions_is_retried(self):
        from unittest import mock
        self.e.router.add_host(MAC, IP)
        self.assertRaises(network.ConnectError, self.connect)
        AdapterCls = type(self.ad)
        real = AdapterCls.find_host
        calls = {"n": 0}
        def find_host(me, mac=None, **kw):
            h = real(me, mac=mac, **kw)
            calls["n"] += 1
            return dict(h, ip="10.5.0.99") if h and calls["n"] == 2 else h
        self.credit()
        with mock.patch.object(AdapterCls, "find_host", find_host):
            self.work()
            self.assertEqual(
                self.e.conn.execute(
                    "SELECT status FROM router_commands WHERE kind='connect_waiting'"
                ).fetchone()["status"],
                "pending"
            )
            self.e.clock.advance(10)
            self.work()
        self.assertEqual(len(self.e.router.active), 1)

    def test_waiting_for_a_slot_needs_no_event_when_the_old_session_becomes_idle_enough(self):
        from wifiyar.sync import reconcile
        self.credit()
        self.e.router.add_host(MAC, IP)
        self.e.router.add_host(MAC2, IP2)
        self.connect(MAC, IP)
        sid = next(iter(self.e.router.active))
        self.e.router.active[sid]["idle"] = 30
        self.assertRaises(network.ConnectError, self.connect, MAC2, IP2)
        reconcile.poll_router(self.e.conn, self.e.cfg, self.ad, self.router)
        self.assertEqual(len(self.e.router.active), 1, "still busy: the old session carries traffic")
        self.e.router.active[sid]["idle"] = 200                                                  # time passes; no kick, no credit, no session end
        reconcile.poll_router(self.e.conn, self.e.cfg, self.ad, self.router)                     # the regular poll
        self.assertEqual([a["mac-address"] for a in self.e.router.active.values()], [MAC2.upper()])

    def test_our_own_tries_do_not_keep_a_waiting_record_alive(self):
        from wifiyar.sync import reconcile
        self.credit()
        self.e.router.add_host(MAC, IP)
        self.e.router.add_host(MAC2, IP2)
        self.connect(MAC, IP)
        self.assertRaises(network.ConnectError, self.connect, MAC2, IP2)
        stamp = self.waiting()[0]["updated_at"]
        sid = next(iter(self.e.router.active))
        for _ in range(5):
            # busy: it can never be replaced
            self.e.clock.advance(5 * 60)
            self.e.router.active[sid]["idle"] = 0
            reconcile.poll_router(self.e.conn, self.e.cfg, self.ad, self.router)
        self.assertEqual(
            self.waiting()[0]["updated_at"], stamp, "the worker's tries must not refresh the record"
        )
        self.e.clock.advance(10 * 60)
        self.assertFalse(
            network.is_waiting(self.e.conn, self.e.cfg, self.aid, self.router["id"], MAC2),
            "after 30 minutes it is no longer waiting"
        )

if __name__ == "__main__":
    unittest.main()
