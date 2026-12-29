"""Security review follow-up: staff JSON login limited like /admin, 2FA enforced on the JSON API, webhook SSRF, a failing Telegram/webhook must not stall the single
worker, NAT-safe API throttles, durable commits, guest-isolation self-test check, no phone numbers in access logs."""
import json, os, socket, sqlite3, subprocess, tempfile, unittest
from unittest import mock
import requests
from tests.support.web import WebEnv
from wifiyar import db, telegram, util, webhooks
from wifiyar.selftest import _guest_isolated

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()

class TestDeployFiles(unittest.TestCase):
    def test_staff_json_login_has_the_same_allow_list_as_admin(self):
        s = read("deploy/nginx.conf")
        self.assertRegex(s, r"location /api/v1/auth/ \{[^}]*deny all;")
        self.assertRegex(s, r"location /admin \{[^}]*deny all;")
        i = read("deploy/install-server.sh")
        for location in ("location /api/v1/auth/ {", "location /admin {"):
            block = i.split(location, 1)[1].split("\\n  }", 1)[0]
            self.assertIn("${access_lines}${proxy_conf}", block)
        self.assertIn('access_lines+="    deny all;"', i)
        self.assertNotIn("${allow_lines}", i)
    def test_new_installs_require_2fa_for_owner_and_manager(self):
        self.assertIn("REQUIRE_2FA_ROLES=owner,manager", read("deploy/install-server.sh"))
        self.assertIn("REQUIRE_2FA_ROLES=owner,manager", read("deploy/.env.example"))
    def test_access_logs_do_not_carry_the_query_string(self):
        self.assertIn("%(U)s", read("wifiyar/web_supervisor.py"))
        self.assertNotIn("%(r)s", read("wifiyar/web_supervisor.py"))
        self.assertNotIn("%(q)s", read("wifiyar/web_supervisor.py"))
        for rel in ("deploy/nginx.conf", "deploy/install-server.sh"):
            s = read(rel)
            self.assertIn("log_format wifiyar_noquery", s)
            self.assertIn("$uri", s.replace("\\$uri", "$uri"))
            self.assertNotIn(
                "$request ",
                s.replace("\\$request", "$request").split("log_format", 1)[1].split(";", 1)[0] + " "
            )
    def test_systemd_units_are_hardened(self):
        for rel in (
            "deploy/wifiyar-web.service", "deploy/wifiyar-worker.service", "deploy/wifiyar-watchdog.service"
        ):
            s = read(rel)
            for k in (
                "NoNewPrivileges=true",
                "ProtectSystem=strict",
                "ProtectHome=",
                "CapabilityBoundingSet=",
                "RestrictAddressFamilies=",
                "PrivateDevices=true"
            ):
                self.assertIn(k, s, rel)
        worker = read("deploy/wifiyar-worker.service")
        web = read("deploy/wifiyar-web.service")
        self.assertIn("Type=notify", worker)
        self.assertIn("WatchdogSec=660s", worker)
        self.assertIn("RestartPreventExitStatus=3 4", worker)
        self.assertIn("ExecStart=/opt/wifiyar/venv/bin/python -m wifiyar.web_supervisor", web)
        self.assertIn("Type=notify", web)
        self.assertIn("WatchdogSec=60s", web)
        self.assertIn("RestartSec=5", web)
        self.assertIn("StartLimitBurst=5", web)
        self.assertIn("wifiyar-watchdog.timer", read("deploy/install-server.sh"))
        self.assertIn("OnUnitActiveSec=1min", read("deploy/wifiyar-watchdog.timer"))

    def test_the_mikrotik_template_protects_the_guest_bridge(self):
        s = read("mikrotik/wifiyar-setup.rsc")
        self.assertNotIn("bridge-lan", s)
        self.assertIn("chain=forward in-interface=bridge-guest out-interface-list=LAN action=drop", s)
        self.assertIn(
            "in-interface=bridge-guest protocol=tcp dst-port=21,22,23,8291,8728,8729 action=drop", s
        )
        self.assertIn("on-error=", s)      # place-before=0 fails on an empty chain: every rule has a fallback

class TestDurability(unittest.TestCase):
    def test_commits_are_synced_to_disk(self):
        with tempfile.TemporaryDirectory() as d:
            c = db.connect(os.path.join(d, "t.db"))
            try:
                self.assertEqual(c.execute("PRAGMA synchronous").fetchone()[0], 2)      # 2 = FULL
            finally:
                c.close()

class TestGuestIsolationCheck(unittest.TestCase):
    def test_detects_a_forward_drop_from_the_guest_bridge(self):
        drop = {"chain": "forward", "action": "drop", "in-interface": "bridge-guest",
                "out-interface-list": "LAN", "disabled": "false"}
        self.assertTrue(_guest_isolated([drop], "bridge-guest"))
        self.assertFalse(_guest_isolated([dict(drop, disabled="true")], "bridge-guest"))
        self.assertFalse(_guest_isolated([dict(drop, chain="input")], "bridge-guest"))
        self.assertFalse(_guest_isolated([dict(drop, **{"in-interface": "bridge"})], "bridge-guest"))
        self.assertFalse(
            _guest_isolated([{"chain": "forward", "action": "fasttrack-connection"}], "bridge-guest")
        )
        self.assertFalse(_guest_isolated(None, "bridge-guest"))

class Base(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.e.add_staff("own", "owner")
        self.e.add_staff("ca", "cashier")
    def tearDown(self):
        self.e.close()
    @property
    def cfg(self):
        return self.e.app.extensions["wy"].cfg

class TestApiTwoFactor(Base):
    def test_a_required_role_cannot_use_the_json_api_without_2fa(self):
        self.cfg.REQUIRE_2FA_ROLES = ["cashier"]
        ca = self.e.client()
        ca.staff_login("ca")
        r = ca.get("/api/v1/me")
        self.assertEqual(r.status_code, 403)
        self.assertIn("two_factor_required", r.get_data(as_text=True))
        o = self.e.client()
        o.staff_login("own")
        self.assertEqual(o.get("/api/v1/me").status_code, 200, "a role that is not required is not affected")
    def test_nothing_changes_when_no_role_is_required(self):
        self.cfg.REQUIRE_2FA_ROLES = []
        ca = self.e.client()
        ca.staff_login("ca")
        self.assertEqual(ca.get("/api/v1/me").status_code, 200)
    def test_a_required_role_with_2fa_on_is_let_in(self):
        self.cfg.REQUIRE_2FA_ROLES = ["cashier"]
        self.e.conn.execute("UPDATE staff SET totp_enabled=1 WHERE username='ca'")
        ca = self.e.client()
        # sign in is refused without a code (the account has 2FA), so open the session by the database the way
        # the panel would
        from wifiyar import security
        sid = self.e.conn.execute("SELECT id FROM staff WHERE username='ca'").fetchone()[0]
        tok = security.create_session(self.e.conn, "staff", sid, "127.0.0.1", "ua", 3600, None)
        ca.c.set_cookie("wy_staff", tok)
        self.assertEqual(ca.get("/api/v1/me").status_code, 200)

class TestWebhookSsrf(Base):
    def post(self, url):
        if not hasattr(self, "_o"):
            self._o = self.e.client()
            self._o.staff_login("own")
        o = self._o
        return o.jpost("/api/v1/webhooks", {"name": "x", "url": url, "events": "*"})
    def test_internal_addresses_are_refused(self):
        for url in (
            "http://127.0.0.1/hook",
            "http://127.0.0.1:8000/admin",
            "http://localhost/hook",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.99.0.1/hook",
            "http://192.168.88.1/hook",
            "http://[::1]/hook",
            "http://[::ffff:127.0.0.1]/hook",
            "http://0.0.0.0/hook",
            "http://user:pw@8.8.8.8/hook",
            "ftp://8.8.8.8/hook",
            "http:///hook",
        ):
            self.assertEqual(self.post(url).status_code, 422, url)
    def test_a_public_address_is_accepted(self):
        self.assertEqual(self.post("https://8.8.8.8/hook").status_code, 201)
    def test_url_path_and_query_are_not_written_to_audit_or_owner_listing(self):
        secret_path = "/hook/whsec-secret"
        query = "?token=query-secret"
        self.assertEqual(self.post("https://8.8.8.8" + secret_path + query).status_code, 201)
        detail = self.e.conn.execute(
            "SELECT detail FROM audit_log WHERE action='webhook.created' ORDER BY id DESC LIMIT 1"
        ).fetchone()["detail"]
        self.assertNotIn("whsec-secret", detail)
        self.assertNotIn("query-secret", detail)
        self.assertIn("endpoint_name", detail)
        self.assertIn("hostname", detail)
        listing = self._o.get("/api/v1/webhooks").get_json()["data"][-1]["url"]
        self.assertNotIn("whsec-secret", listing)
        self.assertNotIn("query-secret", listing)
    def test_private_accounting_endpoint_requires_explicit_allowlist(self):
        self.cfg.WEBHOOK_ALLOW_PRIVATE = True  # legacy flag is not a global bypass
        self.assertEqual(self.post("http://127.0.0.1:9/hook").status_code, 422)
        self.cfg.WEBHOOK_PRIVATE_ALLOWLIST = ["127.0.0.1"]
        self.assertEqual(self.post("http://127.0.0.1:9/hook").status_code, 201)
        row = self.e.conn.execute("SELECT url FROM webhook_endpoints ORDER BY id DESC LIMIT 1").fetchone()
        self.assertTrue(row["url"].startswith("enc:"), "full endpoint URL is encrypted at rest")
    def test_dns_timeout_does_not_leave_a_resolver_thread_blocked(self):
        row = [[socket.AF_INET, socket.SOCK_STREAM, 6, "", ["93.184.216.34", 443]]]
        completed = subprocess.CompletedProcess(["python"], 0, json.dumps(row), "")
        with mock.patch(
            "wifiyar.webhooks.subprocess.run",
            side_effect=[subprocess.TimeoutExpired("dns", 0.01), completed]
        ) as run:
            with self.assertRaises(webhooks.UnresolvableHost):
                webhooks._resolve("slow.example", 443, wait=0.01)
            result = webhooks._resolve("healthy.example", 443, wait=1)
        self.assertEqual(run.call_count, 2, "each lookup gets a fresh process after a timeout")
        self.assertEqual(result[0][4], ("93.184.216.34", 443))
        self.assertEqual(run.call_args_list[0].kwargs["timeout"], 0.01)

    def test_delivery_connects_to_the_same_addresses_that_were_validated(self):
        from wifiyar import secrets_store
        endpoint_id = self.e.conn.execute(
            "INSERT INTO webhook_endpoints(name,url,secret_ref,created_at) VALUES(?,?,?,?)",
            (
                "pinned",
                "https://hooks.example.test/hook",
                secrets_store.encrypt(self.cfg.MASTER_KEY, "whsec_x"),
                util.iso(),
            )
        ).lastrowid
        self.e.conn.execute(
            "INSERT INTO webhook_outbox(endpoint_id,event_id,event_type,payload,next_attempt_at,created_at) "
            "VALUES(?,?,?,?,?,?)",
            (endpoint_id, "pinned-event", "test", "{}", util.iso(), util.iso())
        )
        resolved = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        ok = mock.Mock(status_code=204)
        with mock.patch("wifiyar.webhooks._resolve", return_value=resolved) as resolve:
            with mock.patch("wifiyar.webhooks._post_validated", return_value=ok) as post:
                result = webhooks.deliver_due(self.e.conn, self.cfg)
        self.assertEqual(result["delivered"], 1)
        self.assertEqual(resolve.call_count, 1, "delivery must not perform an unbound second DNS lookup")
        self.assertEqual(post.call_args.args[0], "https://hooks.example.test/hook")
        self.assertEqual(post.call_args.args[1], ("93.184.216.34",))

    def test_https_pinned_socket_keeps_the_original_hostname(self):
        adapter = webhooks._PinnedAdapter(("93.184.216.34",))
        self.addCleanup(adapter.close)
        pool = adapter.poolmanager.connection_from_url("https://hooks.example.test/hook")
        connection = pool._new_conn()
        self.assertEqual(connection.host, "hooks.example.test")
        with mock.patch("wifiyar.webhooks.create_connection", return_value=object()) as connect:
            connection._new_conn()
        self.assertEqual(connect.call_args.args[0], ("93.184.216.34", 443))

    def test_delivery_rechecks_the_address(self):
        self.cfg.WEBHOOK_PRIVATE_ALLOWLIST = ["127.0.0.1"]
        self.assertEqual(self.post("http://127.0.0.1:9/hook").status_code, 201)
        self.cfg.WEBHOOK_PRIVATE_ALLOWLIST = []
        self.e.conn.execute(
            "INSERT INTO webhook_outbox(endpoint_id,event_id,event_type,payload,next_attempt_at,created_at) VALUES(1,'e1','t','{}',?,?)",
            (util.iso(), util.iso())
        )
        with mock.patch("wifiyar.webhooks.requests.post") as post:
            st = webhooks.deliver_due(self.e.conn, self.cfg)
        post.assert_not_called()
        self.assertEqual(st["retry"], 1)
        self.assertIn(
            "ValueError", self.e.conn.execute("SELECT last_error FROM webhook_outbox").fetchone()[0]
        )

class TestStalledDestinationsDoNotStallTheWorker(Base):
    def test_worker_defers_webhook_io_and_processes_one_event_per_cycle(self):
        order = []
        with mock.patch.object(
            self.e.worker, "config_watch", side_effect=lambda: order.append("config")
        ):
            with mock.patch(
                "wifiyar.worker.webhooks.deliver_due",
                side_effect=lambda *args, **kwargs: order.append("webhooks") or {
                    "delivered": 0, "retry": 0, "dead": 0
                }
            ) as deliver:
                self.e.worker.tick(force=True)
        self.assertEqual(order, ["config", "webhooks"])
        self.assertEqual(deliver.call_count, 1)
        self.assertEqual(deliver.call_args.kwargs["limit"], 1)
        self.assertEqual(deliver.call_args.kwargs["timeout"], 3)

    def add_outbox(self, ep_url="https://8.8.8.8/hook", n=3):
        eid = self.e.conn.execute(
            "INSERT INTO webhook_endpoints(name,url,secret_ref,created_at) VALUES('a',?,'x',?)", (ep_url, util.iso())
        ).lastrowid
        from wifiyar import secrets_store
        self.e.conn.execute(
            "UPDATE webhook_endpoints SET secret_ref=? WHERE id=?", (secrets_store.encrypt(self.cfg.MASTER_KEY, "whsec_x"), eid)
        )
        for i in range(n):
            self.e.conn.execute(
                "INSERT INTO webhook_outbox(endpoint_id,event_id,event_type,payload,next_attempt_at,created_at) VALUES(?,?,?,?,?,?)",
                (eid, f"ev{i}", "t", "{}", util.iso(), util.iso())
            )
        return eid
    def test_an_unreachable_webhook_is_tried_once_per_run(self):
        self.add_outbox(n=5)
        with mock.patch(
            "wifiyar.webhooks._post_validated",
            side_effect=requests.ConnectionError("failed https://8.8.8.8/hook/whsec-path?token=query-secret")
        ) as post:
            st = webhooks.deliver_due(self.e.conn, self.cfg)
        self.assertEqual(post.call_count, 1)
        self.assertEqual(st["retry"], 1)
        saved_error = self.e.conn.execute(
            "SELECT last_error FROM webhook_outbox ORDER BY id LIMIT 1"
        ).fetchone()[0]
        self.assertEqual(saved_error, "ConnectionError: webhook delivery failed")
        self.assertNotIn("whsec-path", saved_error)
        self.assertNotIn("query-secret", saved_error)
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) FROM webhook_outbox WHERE status='pending' AND attempts=0").fetchone()[0], 4,
            "the rest of the queue is untouched, not burned"
        )
    def test_a_slow_endpoint_does_not_block_the_other_one(self):
        self.add_outbox(n=2)
        self.add_outbox("https://1.1.1.1/hook", n=1)
        calls = []
        def fake(url, _pinned_ips, **kw):
            calls.append(url)
            if "8.8.8.8" in url:
                raise requests.Timeout("slow")
            r = mock.Mock()
            r.status_code = 200
            return r
        with mock.patch("wifiyar.webhooks._post_validated", side_effect=fake):
            st = webhooks.deliver_due(self.e.conn, self.cfg)
        self.assertEqual(sorted(calls), ["https://1.1.1.1/hook", "https://8.8.8.8/hook"])
        self.assertEqual((st["delivered"], st["retry"]), (1, 1))
    def test_a_successful_endpoint_still_delivers_everything(self):
        self.add_outbox(n=4)
        ok = mock.Mock()
        ok.status_code = 204
        with mock.patch("wifiyar.webhooks._post_validated", return_value=ok) as post:
            st = webhooks.deliver_due(self.e.conn, self.cfg)
        self.assertEqual((post.call_count, st["delivered"]), (4, 4))
        stored = self.e.conn.execute("SELECT url FROM webhook_endpoints ORDER BY id").fetchall()
        self.assertTrue(all(row["url"].startswith("enc:") for row in stored),
                        "legacy plaintext endpoint URLs are encrypted before delivery")

class TestTelegramCircuitBreaker(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(
            gateway=False, TELEGRAM_TOKEN="TKN", TELEGRAM_CHAT_IDS="-1001", TELEGRAM_API_BASE="http://tg.invalid"
        )
        self.cfg = self.e.app.extensions["wy"].cfg
        for i in range(5):
            telegram.enqueue(self.e.conn, self.cfg, f"m{i}")
    def tearDown(self):
        self.e.close()
    def test_a_network_failure_stops_the_run_and_pauses_polling_too(self):
        with mock.patch("wifiyar.telegram.requests.post", side_effect=requests.ConnectTimeout("t")) as post:
            r = telegram.deliver_due(self.e.conn, self.cfg)
            self.assertEqual((post.call_count, r["retry"]), (1, 1))
            r = telegram.deliver_due(self.e.conn, self.cfg)
            self.assertTrue(r.get("paused"))
            self.assertEqual(telegram.poll(self.e.conn, self.cfg), 0)
            self.assertEqual(post.call_count, 1, "no further call during the pause")
            self.assertEqual(post.call_args.kwargs["timeout"][0], 3, "short connect timeout")
    def test_it_resumes_after_the_pause(self):
        with mock.patch("wifiyar.telegram.requests.post", side_effect=requests.ConnectionError("x")) as post:
            telegram.deliver_due(self.e.conn, self.cfg)
            self.e.conn.execute("DELETE FROM kv_state WHERE key='tg_down_until'")
            telegram.deliver_due(self.e.conn, self.cfg)
            self.assertEqual(post.call_count, 2)
    def test_an_answer_from_telegram_is_not_a_network_failure(self):
        bad = mock.Mock()
        bad.raise_for_status.side_effect = requests.HTTPError(response=mock.Mock(status_code=400))
        with mock.patch("wifiyar.telegram.requests.post", return_value=bad) as post:
            r = telegram.deliver_due(self.e.conn, self.cfg)
        self.assertEqual(
            (post.call_count, r["retry"]), (5, 5), "a message Telegram refuses must not hold back the others"
        )
    def test_a_5xx_counts_as_unreachable(self):
        bad = mock.Mock()
        bad.raise_for_status.side_effect = requests.HTTPError(response=mock.Mock(status_code=502))
        with mock.patch("wifiyar.telegram.requests.post", return_value=bad) as post:
            telegram.deliver_due(self.e.conn, self.cfg)
        self.assertEqual(post.call_count, 1)

class TestNatSafeApiThrottles(Base):
    def login(self, client, phone):
        return client.jpost(
            "/api/v1/customer/login", {"phone": phone, "password": "wrong-password"}
        ).status_code
    def test_many_customers_behind_one_ip_can_all_log_in(self):
        n = self.cfg.LOGIN_RATE[0]
        codes = [self.login(self.e.client(), f"0912111{i:04d}") for i in range(n + 5)]
        self.assertNotIn(429, codes, "different devices and different phones share one public IP")
    def test_one_phone_is_still_limited_whatever_the_device(self):
        n = self.cfg.LOGIN_RATE[0]
        codes = [self.login(self.e.client(), "09121110000") for _ in range(n + 2)]
        self.assertEqual(codes[:n], [401] * n)
        self.assertEqual(codes[n:], [429, 429])
    def test_one_device_is_still_limited_whatever_the_phone(self):
        n = self.cfg.LOGIN_RATE[0]
        c = self.e.client()
        codes = [self.login(c, f"0912222{i:04d}") for i in range(n + 2)]
        self.assertEqual(codes[-2:], [429, 429])
    def test_registration_is_limited_per_device_not_per_cafe(self):
        def reg(client, i):
            return client.jpost(
                "/api/v1/public/register",
                {
                    "username": f"review-customer-{i}",
                    "name": "Ali",
                    "phone": f"0913333{i:04d}",
                    "password": "customer-pass-1",
                },
            ).status_code
        a = self.e.client()
        codes = [reg(a, i) for i in range(12)]
        self.assertEqual(codes[:10], [201] * 10)
        self.assertEqual(codes[10:], [429, 429])
        self.assertEqual(reg(self.e.client(), 50), 201, "another device behind the same IP is not punished")

if __name__ == "__main__":
    unittest.main()
