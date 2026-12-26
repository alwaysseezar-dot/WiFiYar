"""v4.5: router calls cache, preflight, alerts/off-site backup, auto-connect, 2FA, shifts, receipts, usage history."""
import os
import unittest
from tests.support.web import WebEnv
from tests.support.env import Env
from wifiyar import preflight, routers

class TestProfileCache(unittest.TestCase):
    def test_profile_lookup_is_cached_but_refreshed_after_reconnect(self):
        e = Env()
        try:
            a = e.adapter()
            a.ensure_profile("pc", 1000, 500, 1)
            n1 = e.router.log.count("/ip/hotspot/user/profile/print")
            for _ in range(20):
                a.ensure_profile("pc", 1000, 500, 1)
            self.assertEqual(
                e.router.log.count("/ip/hotspot/user/profile/print"),
                n1,
                "20 repeated checks cost zero router calls"
            )
            a.ensure_profile("pc", 2000, 500, 1)
            self.assertGreater(
                e.router.log.count("/ip/hotspot/user/profile/print"), n1, "a changed spec is re-applied"
            )
            # the worker's first call every tick: reconnects
            e.router.reboot(wipe_config=True)
            a.system_resource()
            self.assertEqual(
                a.ensure_profile("pc", 2000, 500, 1),
                "created",
                "after reconnect the cache is dropped, profile is recreated"
            )
        finally:
            e.close()

class TestStaleProfileHeals(unittest.TestCase):
    def test_profile_deleted_behind_the_cache_is_healed_by_reconcile(self):
        from wifiyar.services import orders, credits
        from wifiyar.sync import reconcile
        e = Env()
        try:
            pid = e.plan()
            aid = e.customer()
            orders.sell_at_cashier(
                e.conn, e.cfg, e.staff(), plan_id=pid, payment_method="cash", account_id=aid
            )
            # someone deleted it by hand
            reconcile.reconcile_account(
                e.conn, e.cfg, e.adapter(), e.routerrow(), aid, password="p1", create=True
            )
            e.router.profiles.clear()
            e.router.users[next(iter(e.router.users))]["profile"] = "default"
            pid2 = e.plan(down_kbps=999, up_kbps=99)
            orders.sell_at_cashier(
                e.conn, e.cfg, e.staff(), plan_id=pid2, payment_method="cash", account_id=aid
            )
            e.conn.execute("UPDATE credit_grants SET expires_at='2099-01-01T00:00:00Z' WHERE id=1")     # make the 999k pack the head
            r = reconcile.reconcile_account(e.conn, e.cfg, e.adapter(), e.routerrow(), aid)
            self.assertEqual(r["state"], "enabled")
            self.assertTrue(
                any(p["name"] == r["profile"] for p in e.router.profiles.values()),
                "profile recreated and user updated without raising"
            )
        finally:
            e.close()

class TestPreflight(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=True)
        self.e.cfg.PUBLIC_BASE_URL = "https://portal.test"
        self.e.cfg.PAYMENT_GATEWAY = "zarinpal"
    def tearDown(self):
        self.e.close()
    def run_pf(self):
        r = self.e.routerrow()
        a = self.e.adapter()
        return {c["id"]: c for c in preflight.run(a, r, self.e.cfg)}
    def test_clean_router_passes_and_leaves_no_trace(self):
        self.e.router.walled_ip = ["portal.test", "payment.zarinpal.com"]
        c = self.run_pf()
        self.assertEqual(
            {k: v["status"] for k, v in c.items() if k != "tls"},
            {
                "connect": "ok",
                "hotspot": "ok",
                "rights": "ok",
                "login": "ok",
                "walled": "ok",
                "walled_pay": "ok"
            }
        )
        self.assertIsNone(self.e.router.user_by_name("wy_preflight_user"))
        self.assertEqual([p for p in self.e.router.profiles.values() if p["name"] == "wy_preflight"], [])
    def test_detects_missing_walled_garden_readonly_api_and_missing_login_command(self):
        self.e.router.no_api_login = True
        self.e.router.read_only = True
        c = self.run_pf()
        self.assertEqual(c["walled"]["status"], "fail")
        self.assertIn("walled-garden", c["walled"]["hint"])
        self.assertEqual(c["walled_pay"]["status"], "warn")
        self.assertEqual(c["rights"]["status"], "fail")
        self.assertEqual(c["login"]["status"], "warn")
        self.assertIn("فرم", c["login"]["hint"])
    def test_wrong_hotspot_name_unreachable_router_and_panel_page(self):
        self.e.conn.execute("UPDATE routers SET hotspot_server='nope'")
        self.assertEqual(self.run_pf()["hotspot"]["status"], "fail")
        self.e.conn.execute("UPDATE routers SET hotspot_server='hotspot1'")
        self.e.add_staff("own", "owner")
        o = self.e.client()
        o.staff_login("own")
        html = o.get("/admin/routers/1/preflight").get_data(as_text=True)
        self.assertIn("پیش‌بررسی روتر", html)
        self.assertIn("Walled Garden", html)
        self.e.router.stop()
        self.e.app.extensions["wy"].pool.close()
        self.e.pool.close()
        self.assertEqual(self.run_pf()["connect"]["status"], "fail")
        self.assertEqual(self.e.client().get("/admin/routers/1/preflight").status_code, 302)
        self.e.router.start()
        self.e.add_staff("sup9", "support")
        s = self.e.client()
        s.staff_login("sup9")
        self.assertEqual(s.get("/admin/routers/1/preflight").status_code, 403)

if __name__ == "__main__":
    unittest.main()

import http.server, json, os, socketserver, threading, tempfile, shutil
class Sink:
    def __init__(self):
        self.msgs = []
        outer = self
        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass
            def do_POST(s):
                b = json.loads(s.rfile.read(int(s.headers["Content-Length"])))
                outer.msgs.append((s.path, b))
                s.send_response(200)
                s.send_header("Content-Length", "2")
                s.end_headers()
                s.wfile.write(b"{}")
        self.srv = socketserver.TCPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
    def close(self):
        self.srv.shutdown()
        self.srv.server_close()

class TestAlerts(unittest.TestCase):
    def setUp(self):
        self.sink = Sink()
        self.e = Env(
            ALERT_TELEGRAM_TOKEN="TKN",
            ALERT_TELEGRAM_CHAT_ID="42",
            ALERT_TELEGRAM_API_BASE=self.sink.url,
            ALERT_WEBHOOK_URL=self.sink.url + "/hook"
        )
    def tearDown(self):
        self.e.close()
        self.sink.close()
    def tick(self, adv=0):
        self.e.clock.advance(adv)
        self.e.worker.tick(force=True)
    # the reservation bot long-polls the same fake API
    def texts(self):
        return [
            b.get("text") or "" for p,
            b in self.sink.msgs if not p.endswith(
                ("/getUpdates", "/answerCallbackQuery", "/editMessageReplyMarkup")
            )
        ]
    def test_sustained_outage_alerts_once_and_recovery_is_announced(self):
        self.tick()
        self.e.router.stop()
        self.e.pool.close()
        self.tick(120)
        self.tick(50)
        self.assertTrue(any("روتر r1" in t and "از کار افتاده" in t for t in self.texts()))
        n = len([t for t in self.texts() if "روتر r1" in t and "از کار" in t])
        self.assertTrue(any(p == "/botTKN/sendMessage" for p, b in self.sink.msgs))
        self.assertTrue(any(p == "/hook" for p, b in self.sink.msgs), "generic webhook receives it too")
        self.tick(20)
        self.tick(20)
        self.assertEqual(
            len([t for t in self.texts() if "روتر r1" in t and "از کار" in t]), n, "no repeat spam"
        )
        self.e.router.start()
        self.tick(20)
        self.tick(60)
        self.tick(20)
        self.assertTrue(any("دوباره سالم شد" in t and "روتر r1" in t for t in self.texts()))
    def test_short_flap_is_silent(self):
        self.tick()
        self.e.router.stop()
        self.e.pool.close()
        self.tick(120)
        self.e.router.start()
        self.tick(10)
        self.tick(10)
        self.tick(60)
        self.assertEqual(
            [t for t in self.texts() if "روتر r1" in t],
            [],
            "recovered before the alert delay -> nothing sent"
        )
    def test_unconfigured_sends_nothing_and_does_not_pile_up(self):
        e2 = Env()
        try:
            e2.worker.tick(force=True)
            e2.router.stop()
            e2.pool.close()
            e2.clock.advance(120)
            e2.worker.tick(force=True)
            e2.worker.tick(force=True)
            self.assertEqual(
                e2.conn.execute("SELECT COUNT(*) n FROM health_events WHERE notified=0").fetchone()["n"], 0
            )
        finally:
            e2.close()
    def test_alert_endpoint_down_retries_later(self):
        self.tick()
        self.e.router.stop()
        self.e.pool.close()
        self.sink.close()
        self.tick(120)
        self.tick(50)
        self.assertGreater(
            self.e.conn.execute(
                "SELECT COUNT(*) n FROM health_events WHERE notified=0 AND to_status='down'"
            ).fetchone()["n"],
            0,
            "kept for retry"
        )
        self.sink = Sink()
        self.e.cfg.ALERT_TELEGRAM_API_BASE = self.sink.url
        self.e.cfg.ALERT_WEBHOOK_URL = ""
        self.tick(30)
        self.assertTrue(any("از کار افتاده" in t for t in self.texts()))

class TestOffsiteBackup(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)
    @unittest.skipIf(os.name == "nt", "this integration case uses the POSIX cp command")
    def test_copy_dir_and_command_and_failure_visible_in_health(self):
        from wifiyar import backup, health
        e = Env(
            BACKUP_COPY_DIR=os.path.join(self.d, "copy"), BACKUP_COPY_CMD=f"cp {{file}} {self.d}/cmdcopy.db"
        )
        try:
            info = backup.create(e.cfg, "manual", e.conn)
            self.assertEqual(info["offsite"], "ok")
            self.assertTrue(os.path.exists(os.path.join(self.d, "copy", info["filename"])))
            self.assertTrue(os.path.exists(os.path.join(self.d, "cmdcopy.db")))
            e.cfg.BACKUP_COPY_CMD = "false {file}"
            e.clock.advance(5)
            info = backup.create(e.cfg, "manual", e.conn)
            self.assertTrue(info["offsite"].startswith("failed"))
            self.assertTrue(
                os.path.exists(os.path.join(e.cfg.BACKUP_DIR, info["filename"])),
                "local backup is kept even if the copy fails"
            )
            st, comps = health.overall(e.conn, e.cfg)
            self.assertEqual(comps["backup_offsite"]["status"], "degraded")
        finally:
            e.close()
    def test_backup_freshness_health(self):
        from wifiyar import health
        e = Env()
        try:
            e.worker.tick(force=True)
            self.assertEqual(health.overall(e.conn, e.cfg)[1]["backup"]["status"], "ok")
            e.clock.advance(3 * 86400)
            e.worker.tick(force=True)
            self.assertEqual(health.overall(e.conn, e.cfg)[1]["backup"]["status"], "degraded")
        finally:
            e.close()

if __name__ == "__main__":
    unittest.main()

import re
from wifiyar.services import orders, credits, reports
M1, I1 = "aa:bb:cc:00:00:01", "10.5.0.10"
class TestReturningCustomerAndHistory(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.e.router.add_host(M1, I1)
    def tearDown(self):
        self.e.close()
    def test_returning_customer_connects_without_any_click_but_only_via_cookie(self):
        pid = self.e.plan(time_seconds=3600)
        orders.sell_at_cashier(
            self.e.conn,
            self.e.cfg,
            self.e.staff(),
            plan_id=pid,
            payment_method="cash",
            account_id=self.e.customer("09121110000")
        )
        w = self.e.client()
        w.portal_entry()
        w.post("/portal/login", {"phone": "09121110000", "password": "customer-pass-1"})
        self.assertEqual(len(self.e.router.active), 1)
        # customer left and came back later
        self.e.router.active.clear()
        self.e.worker.tick()
        r = w.portal_entry()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(self.e.router.active), 1, "reconnected by the redirect alone")
        stranger = self.e.client()
        self.e.router.active.clear()
        stranger.portal_entry()
        self.assertEqual(len(self.e.router.active), 0, "same MAC, no cookie -> nothing (MAC is spoofable)")
    def test_no_credit_returning_customer_lands_on_account_page_quietly(self):
        self.e.customer("09121110001")
        w = self.e.client()
        w.portal_entry()
        w.post("/portal/login", {"phone": "09121110001", "password": "customer-pass-1"})
        r = w.portal_entry()
        self.assertEqual(r.status_code, 302)
        self.assertIn("/portal/account", r.headers["Location"])
        self.assertEqual(len(self.e.router.active), 0)
    def test_usage_history_shown_to_customer(self):
        pid = self.e.plan(time_seconds=3600)
        orders.sell_at_cashier(
            self.e.conn,
            self.e.cfg,
            self.e.staff(),
            plan_id=pid,
            payment_method="cash",
            account_id=self.e.customer("09121110002")
        )
        w = self.e.client()
        w.portal_entry()
        w.post("/portal/login", {"phone": "09121110002", "password": "customer-pass-1"})
        self.e.advance(120, 1000, 9000)
        self.assertIn("مصرف اخیر", w.get("/portal/account").get_data(as_text=True))

class TestReceiptsExportsPeaks(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.pid = self.e.plan(name="=HYPERLINK", price=7000)
        self.e.add_staff("c1", "cashier")
        self.e.add_staff("c2", "cashier")
        self.e.add_staff("mg", "manager")
        self.c1 = self.e.client()
        self.c1.staff_login("c1")
        r = self.c1.jpost(
            "/api/v1/sales",
            {"plan_id": self.pid, "kind": "token", "payment_method": "cash"},
            headers={"Idempotency-Key": "a"}
        )
        self.oid = r.get_json()["data"]["id"]
    def tearDown(self):
        self.e.close()
    def test_receipt_visible_to_owner_of_sale_manager_but_not_other_cashier(self):
        h = self.c1.get(f"/admin/orders/{self.oid}/receipt").get_data(as_text=True)
        self.assertIn("رسید فروش", h)
        self.assertIn("7,000", h)
        self.assertNotIn("TOKEN", h.upper().replace("توکن", ""))
        c2 = self.e.client()
        c2.staff_login("c2")
        self.assertEqual(c2.get(f"/admin/orders/{self.oid}/receipt").status_code, 404)
        m = self.e.client()
        m.staff_login("mg")
        self.assertEqual(m.get(f"/admin/orders/{self.oid}/receipt").status_code, 200)
        self.assertEqual(self.e.client().get(f"/admin/orders/{self.oid}/receipt").status_code, 302)
    def test_csv_export_is_formula_safe_and_manager_only(self):
        self.assertEqual(self.c1.get("/admin/orders/export.csv").status_code, 403)
        m = self.e.client()
        m.staff_login("mg")
        r = m.get("/admin/orders/export.csv")
        body = r.get_data(as_text=True)
        self.assertEqual(r.mimetype, "text/csv")
        self.assertIn("'=HYPERLINK", body)
        self.assertNotIn(",=HYPERLINK", body)
    def test_peak_hours(self):
        acc = self.e.customer()
        self.e.conn.execute(
            "INSERT INTO router_accounts(router_id,account_id,hs_user,updated_at) VALUES(1,?,'wy1','x')",
            (acc,)
        )
        for ts in ("2026-11-01T14:40:00Z", "2026-11-01T14:50:00Z", "2026-11-01T20:00:00Z"):    # Tehran = UTC+3:30 -> 18:10, 18:20, 23:30
            self.e.conn.execute(
                "INSERT INTO sessions(account_id,router_id,hs_user,started_at,last_seen_at) VALUES(?,1,'wy1',?,?)",
                (acc, ts, ts)
            )
        p = reports.peak_hours(self.e.conn, self.e.cfg, "2026-11-01", "2026-11-01")
        self.assertEqual((p["by_hour"][18], p["by_hour"][23], p["busiest_hour"]), (2, 1, 18))
        m = self.e.client()
        m.staff_login("mg")
        self.assertIn(
            "ساعات شلوغی", m.get("/admin/reports?start=2026-11-01&end=2026-11-01").get_data(as_text=True)
        )
        self.assertEqual(m.get("/api/v1/reports/peak-hours").status_code, 200)

if __name__ == "__main__":
    unittest.main()

from wifiyar import security, secrets_store
class TestTwoFactor(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.e.add_staff("own", "owner")
        self.e.add_staff("ca", "cashier")
    def tearDown(self):
        self.e.close()
    def code(self, uid=None, shift=0):
        row = self.e.conn.execute("SELECT * FROM staff WHERE username='own'").fetchone()
        sec = secrets_store.resolve(self.e.cfg.MASTER_KEY, row["totp_secret"])
        return security.totp_code(sec, int(self.e.clock().timestamp()) // 30 + shift)
    def enable(self, w):
        w.post("/admin/2fa", {"act": "start"}, page="/admin/2fa")
        self.assertIn("کلید", w.get("/admin/2fa").get_data(as_text=True))
        w.post("/admin/2fa", {"act": "enable", "code": self.code()}, page="/admin/2fa")
    def test_rfc6238_vector(self):
        sec = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
        self.assertEqual(security.totp_code(sec, 59 // 30, 8), "94287082")
        self.assertEqual(security.totp_code(sec, 1111111109 // 30, 8), "07081804")
    def test_secret_is_encrypted_at_rest_and_login_requires_code(self):
        w = self.e.client()
        w.staff_login("own")
        self.enable(w)
        raw = self.e.conn.execute(
            "SELECT totp_secret,totp_enabled FROM staff WHERE username='own'"
        ).fetchone()
        self.assertTrue(raw["totp_secret"].startswith("enc:"))
        self.assertEqual(raw["totp_enabled"], 1)
        n = self.e.client()
        self.assertEqual(
            n.jpost(
                "/api/v1/auth/login", {"username": "own", "password": "a-very-long-passphrase"}
            ).status_code,
            401,
            "password alone is not enough"
        )
        self.assertEqual(
            n.jpost(
                "/api/v1/auth/login",
                {"username": "own", "password": "a-very-long-passphrase", "totp": "000000"}
            ).status_code,
            401
        )
        self.e.clock.advance(30)
        good = self.code()
        self.assertEqual(
            n.jpost(
                "/api/v1/auth/login", {"username": "own", "password": "a-very-long-passphrase", "totp": good}
            ).status_code,
            200
        )
        self.assertEqual(
            self.e.client().jpost(
                "/api/v1/auth/login", {"username": "own", "password": "a-very-long-passphrase", "totp": good}
            ).status_code,
            401,
            "a used code cannot be replayed"
        )
        self.e.clock.advance(30)
        h = self.e.client()
        r = h.post(
            "/admin/login",
            {"username": "own", "password": "a-very-long-passphrase", "totp": self.code()},
            page="/admin/login"
        )
        self.assertEqual(r.status_code, 302)
        self.assertEqual(h.get("/admin/").status_code, 200)
    def test_wrong_codes_do_not_lock_the_account_globally_and_other_staff_unaffected(self):
        w = self.e.client()
        w.staff_login("own")
        self.enable(w)
        n = self.e.client()
        for i in range(5):
            n.jpost(
                "/api/v1/auth/login",
                {"username": "own", "password": "a-very-long-passphrase", "totp": f"12345{i}"}
            )
        self.e.clock.advance(30)
        self.assertEqual(
            n.jpost(
                "/api/v1/auth/login",
                {"username": "own", "password": "a-very-long-passphrase", "totp": self.code()}
            ).status_code,
            200,
            "TOTP failures increment diagnostics but do not create account-wide lockout"
        )
        self.assertEqual(
            self.e.client().jpost(
                "/api/v1/auth/login", {"username": "ca", "password": "a-very-long-passphrase"}
            ).status_code,
            200
        )
    def test_disable_needs_password_and_code_and_owner_can_reset(self):
        w = self.e.client()
        w.staff_login("own")
        self.enable(w)
        self.e.clock.advance(30)
        w.post("/admin/2fa", {"act": "disable", "password": "wrong", "code": self.code()}, page="/admin/2fa")
        self.assertEqual(
            self.e.conn.execute("SELECT totp_enabled FROM staff WHERE username='own'").fetchone()[0], 1
        )
        sid = self.e.conn.execute("SELECT id FROM staff WHERE username='own'").fetchone()["id"]
        self.e.conn.execute("UPDATE staff SET totp_enabled=1 WHERE username='ca'")
        self.assertEqual(
            w.post(
                "/admin/staff/%d/2fa-reset" % self.e.conn.execute(
                    "SELECT id FROM staff WHERE username='ca'"
                ).fetchone()["id"],
                {},
                page="/admin/staff"
            ).status_code,
            302
        )
        self.assertEqual(
            self.e.conn.execute("SELECT totp_enabled FROM staff WHERE username='ca'").fetchone()[0], 0
        )
        self.assertTrue(
            self.e.conn.execute("SELECT 1 FROM audit_log WHERE action='staff.2fa_reset'").fetchone()
        )
        ca = self.e.client()
        ca.staff_login("ca")
        self.assertEqual(ca.post("/admin/staff/%d/2fa-reset" % sid, {}, page="/admin/").status_code, 403)
    def test_required_roles_are_forced_to_set_up(self):
        self.e.app.extensions["wy"].cfg.REQUIRE_2FA_ROLES = ["cashier"]
        w = self.e.client()
        w.staff_login("ca")
        r = w.get("/admin/pos")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/admin/2fa", r.headers["Location"])
        self.assertEqual(w.get("/admin/2fa").status_code, 200)
        o = self.e.client()
        o.staff_login("own")
        self.assertEqual(o.get("/admin/pos").status_code, 200)

if __name__ == "__main__":
    unittest.main()

# (the cash-shift tests moved to tests/test_shifts.py when shifts became drawer-based)

if __name__ == "__main__":
    unittest.main()
