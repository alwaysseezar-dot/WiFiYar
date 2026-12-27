"""End-to-end journeys: HTTP portal/API -> backend -> real RouterOS API protocol -> MikroTik simulator -> usage -> cut-off -> ledger/reports."""
import json, threading, unittest
from tests.support.web import WebEnv
from wifiyar.services import orders, credits, reports, ledger, network
from wifiyar import audit, util

MAC1, IP1 = "aa:bb:cc:00:00:01", "10.5.0.10"
MAC2, IP2 = "aa:bb:cc:00:00:02", "10.5.0.11"

class Base(unittest.TestCase):
    gateway = False
    def setUp(self):
        self.e = WebEnv(gateway=self.gateway)
        self.w = self.e.client()
        for m, i in ((MAC1, IP1), (MAC2, IP2)):
            self.e.router.add_host(m, i)
    def tearDown(self):
        self.e.close()
    def sell_token(self, **plan):
        pid = self.e.plan(**plan)
        o, res, _ = orders.sell_at_cashier(
            self.e.conn, self.e.cfg, self.e.staff(), plan_id=pid, payment_method="cash", kind="token"
        )
        return pid, res["tokens"][0]["code"]
    def user(self, aid):
        return self.e.router.user_by_name(f"wy{aid}")

class TestCashierTokenJourney(Base):
    def test_token_to_internet_to_cutoff_to_reports(self):
        pid, code = self.sell_token(
            time_seconds=600, data_bytes=0, down_kbps=4096, up_kbps=1024, validity_seconds=86400, price=20000
        )
        self.w.portal_entry()
        r = self.w.post("/portal/token-login", {"code": code})
        self.assertEqual(r.status_code, 200)
        aid = self.e.conn.execute("SELECT id FROM accounts").fetchone()["id"]
        # real effects on the router
        u = self.user(aid)
        self.assertEqual(u["limit-uptime"], "10m")
        self.assertEqual(len(self.e.router.active_for(f"wy{aid}")), 1)
        prof = next(p for p in self.e.router.profiles.values() if p["name"] == u["profile"])
        self.assertEqual(prof["rate-limit"], "1024k/4096k")
        self.assertEqual(prof["shared-users"], "1")
        # real consumption (time + bytes) gets booked
        self.e.advance(300, in_bps=2000, out_bps=20000)
        s = credits.summary(self.e.conn, aid)
        self.assertEqual(s["time_left_s"], 300)
        used = self.e.conn.execute(
            "SELECT SUM(seconds) s,SUM(bytes_in+bytes_out) b FROM usage_records"
        ).fetchone()
        self.assertEqual((used["s"], used["b"]), (300, 300 * 22000))
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) n FROM sessions WHERE ended_at IS NULL").fetchone()["n"], 1
        )
        # automatic cut-off at zero
        self.e.advance(400, in_bps=2000, out_bps=20000)
        self.assertEqual(self.e.router.active_for(f"wy{aid}"), [])
        self.assertTrue(self.user(aid)["disabled"])
        self.assertFalse(credits.summary(self.e.conn, aid)["usable"])
        sess = self.e.conn.execute("SELECT * FROM sessions").fetchone()
        self.assertEqual(sess["end_reason"], "credit_exhausted")
        # router refuses a re-login even if someone tries to bypass the portal
        self.assertEqual(self.w.post("/portal/connect").status_code, 302)   # portal says: no credit
        self.assertEqual(self.e.router.active_for(f"wy{aid}"), [])
        # reports: sold vs used, revenue once (token redemption is NOT a second sale)
        sales = reports.sales(self.e.conn, self.e.cfg)
        self.assertEqual(sales["totals"]["net"], 20000)
        self.assertEqual(sales["totals"]["orders"], 1)
        use = reports.usage(self.e.conn, self.e.cfg)
        self.assertEqual(use["time_sold_s"], 600)
        self.assertEqual(use["time_used_s"], 600)
        self.assertEqual(reports.liability(self.e.conn, self.e.cfg)["time_left_s"], 0)
        tb = {r["account"]: r for r in ledger.trial_balance(self.e.conn)}
        self.assertEqual(tb["1100"]["debit"], 20000)
        self.assertEqual(tb["4000"]["credit"], 20000)

    def test_token_single_use_and_wrong_codes(self):
        _, code = self.sell_token()
        self.w.portal_entry()
        self.assertEqual(self.w.post("/portal/token-login", {"code": "AAAA-BBBB-CCCC"}).status_code, 302)
        self.assertEqual(self.w.post("/portal/token-login", {"code": code}).status_code, 200)
        w2 = self.e.client()
        w2.portal_entry(mac=MAC2, ip=IP2)
        r = w2.post("/portal/token-login", {"code": code})     # same code again from another device = voucher login, device limit 1 -> refused
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM accounts").fetchone()["n"], 1)
        self.assertEqual(len(self.e.router.active), 1)

    def test_token_redeem_race_only_one_winner(self):
        _, code = self.sell_token()
        wins = []
        def go():
            import wifiyar.db as db
            c = db.connect(self.e.cfg.DB_PATH)
            try:
                orders.redeem_token(c, self.e.cfg, code)
                wins.append(1)
            except orders.OrderError:
                pass
            finally:
                c.close()
        ts = [threading.Thread(target=go) for _ in range(8)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(len(wins), 1)
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM credit_grants").fetchone()["n"], 1)

class TestLimits(Base):
    def test_data_volume_cut(self):
        _, code = self.sell_token(time_seconds=0, data_bytes=5_000_000, validity_seconds=0)
        self.w.portal_entry()
        self.w.post("/portal/token-login", {"code": code})
        aid = 1
        self.assertEqual(self.user(aid)["limit-bytes-total"], "5000000")
        self.e.advance(60, in_bps=10_000, out_bps=100_000)        # 6.6 MB wanted, only 5 MB allowed
        self.assertEqual(self.e.router.active_for("wy1"), [])
        row = self.e.conn.execute("SELECT * FROM credit_grants").fetchone()
        self.assertEqual(row["status"], "exhausted")
        self.assertEqual(row["data_left_b"], 0)
        used = self.e.conn.execute(
            "SELECT SUM(bytes_in+bytes_out) b FROM usage_records WHERE grant_id IS NOT NULL"
        ).fetchone()["b"]
        self.assertLessEqual(used, 5_000_000 + 110_000)          # router cut within one second of the limit

    def test_router_enforces_even_if_backend_dies(self):
        """Safety net: limits live on the router, so cut-off happens although no worker is running."""
        _, code = self.sell_token(time_seconds=120)
        self.w.portal_entry()
        self.w.post("/portal/token-login", {"code": code})
        self.e.router.advance(130, 100, 100)                      # no worker ticks at all
        self.assertEqual(self.e.router.active_for("wy1"), [])

    def test_device_limit_and_replace(self):
        _, code = self.sell_token(devices=1)
        self.w.portal_entry()
        self.w.post("/portal/token-login", {"code": code})
        self.assertEqual(len(self.e.router.active), 1)
        w2 = self.e.client()
        w2.portal_entry(mac=MAC2, ip=IP2)
        r = w2.post("/portal/token-login", {"code": code})
        self.assertEqual(
            len(self.e.router.active), 1, "second device must NOT get internet on a 1-device plan"
        )
        # customer replaces the old device from the portal, then device 2 connects
        d1 = self.e.conn.execute("SELECT id FROM devices WHERE mac=?", (MAC1.upper(),)).fetchone()["id"]
        self.assertEqual(self.w.post(f"/portal/device/{d1}/kick", page="/portal/account").status_code, 302)
        self.assertEqual(len(self.e.router.active), 0)
        self.assertEqual(w2.post("/portal/connect", page="/portal/account").status_code, 200)
        self.assertEqual([a["mac-address"] for a in self.e.router.active.values()], [MAC2.upper()])

    def test_two_devices_allowed_by_plan_share_credit(self):
        _, code = self.sell_token(devices=2, time_seconds=1000)
        self.w.portal_entry()
        self.w.post("/portal/token-login", {"code": code})
        w2 = self.e.client()
        w2.portal_entry(mac=MAC2, ip=IP2)
        w2.post("/portal/token-login", {"code": code})
        self.assertEqual(len(self.e.router.active), 2)
        # documented policy: device-time
        self.e.advance(150)
        self.assertEqual(credits.summary(self.e.conn, 1)["time_left_s"], 1000 - 300)

    def test_spoofed_mac_ip_pair_rejected(self):
        # IP does not belong to this MAC in the hotspot host table
        _, code = self.sell_token()
        self.w.portal_entry(mac=MAC1, ip="10.5.0.99")
        self.w.post("/portal/token-login", {"code": code})
        self.assertEqual(len(self.e.router.active), 0)

    def test_blocked_device_refused_and_kicked(self):
        _, code = self.sell_token()
        self.w.portal_entry()
        self.w.post("/portal/token-login", {"code": code})
        did = self.e.conn.execute("SELECT id FROM devices").fetchone()["id"]
        self.e.add_staff("sup", "support")
        s = self.e.client()
        s.staff_login("sup")
        self.assertEqual(s.jpost(f"/api/v1/devices/{did}/block", {"blocked": True}).status_code, 200)
        self.assertEqual(len(self.e.router.active), 0)
        self.assertEqual(self.w.post("/portal/connect", page="/portal/account").status_code, 302)
        self.assertEqual(len(self.e.router.active), 0)

    def test_expiry_cuts_connected_user(self):
        _, code = self.sell_token(time_seconds=7200, validity_seconds=300)
        self.w.portal_entry()
        self.w.post("/portal/token-login", {"code": code})
        self.e.advance(240)
        self.assertEqual(len(self.e.router.active), 1)
        self.e.advance(90)
        self.assertEqual(len(self.e.router.active), 0)
        self.assertEqual(
            self.e.conn.execute("SELECT status FROM credit_grants").fetchone()["status"], "expired"
        )
        self.assertGreater(reports.usage(self.e.conn, self.e.cfg)["expired_unused_time_s"], 0)

    def test_two_grants_same_profile_no_cut_between_packs(self):
        _, code = self.sell_token(time_seconds=300)
        self.w.portal_entry()
        self.w.post("/portal/token-login", {"code": code})
        pid = self.e.plan(time_seconds=300)
        orders.sell_at_cashier(
            self.e.conn, self.e.cfg, self.e.staff(), plan_id=pid, payment_method="cash", account_id=1
        )
        from wifiyar.sync import queue
        queue.enqueue_account_sync(self.e.conn, 1)
        self.e.advance(15)
        self.assertEqual(self.user(1)["limit-uptime"], "10m")
        self.e.advance(450)
        self.assertEqual(len(self.e.router.active), 1, "continuous across both packs")
        self.e.advance(200)
        self.assertEqual(len(self.e.router.active), 0)

class TestRouterResilience(Base):
    def test_outage_queue_then_sync(self):
        pid = self.e.plan(time_seconds=600)
        self.w.portal_entry()
        _, code = self.sell_token(time_seconds=600)
        self.w.post("/portal/token-login", {"code": code})
        self.assertEqual(len(self.e.router.active), 1)
        self.e.router.stop()
        self.e.pool.close()
        self.e.app.extensions["wy"].pool.close()
        # purchase while the router is unreachable: sale succeeds, router work is queued
        o, _, _ = orders.sell_at_cashier(
            self.e.conn, self.e.cfg, self.e.staff(), plan_id=pid, payment_method="cash", account_id=1
        )
        from wifiyar.sync import queue
        queue.enqueue_account_sync(self.e.conn, 1)
        self.e.worker.tick()
        st = self.e.conn.execute("SELECT status,last_error FROM routers").fetchone()
        self.assertEqual(st["status"], "down")
        cmd = self.e.conn.execute("SELECT * FROM router_commands WHERE kind='sync_account'").fetchone()
        self.assertIn(cmd["status"], ("pending",))
        self.assertGreaterEqual(cmd["attempts"], 1)
        self.e.clock.advance(120)
        self.e.router.start()
        self.e.worker.tick()
        self.e.clock.advance(120)
        self.e.worker.tick()
        self.assertEqual(self.e.conn.execute("SELECT status FROM routers").fetchone()["status"], "up")
        self.assertEqual(
            self.e.conn.execute(
                "SELECT status FROM router_commands WHERE kind='sync_account' ORDER BY id DESC"
            ).fetchone()["status"],
            "done"
        )
        self.assertEqual(self.user(1)["limit-uptime"][:3], "20m")        # new credit reached the router after recovery

    def test_router_reboot_and_factory_reset_recover(self):
        _, code = self.sell_token(time_seconds=3600)
        self.w.portal_entry()
        self.w.post("/portal/token-login", {"code": code})
        self.e.advance(30)
        left = credits.summary(self.e.conn, 1)["time_left_s"]
        self.e.router.reboot()
        self.e.pool.close()
        self.e.worker.tick()
        ended = self.e.conn.execute("SELECT end_reason FROM sessions").fetchone()["end_reason"]
        self.assertEqual(ended, "router_restart")
        self.assertTrue(
            self.e.conn.execute("SELECT 1 FROM audit_log WHERE action='router.restart_detected'").fetchone()
        )
        self.e.router.reboot(wipe_config=True)
        self.e.pool.close()
        self.e.worker.tick()
        u = self.user(1)
        self.assertIsNotNone(u, "hotspot user recreated after the router lost its config")
        self.assertFalse(u["disabled"])
        self.assertEqual(credits.summary(self.e.conn, 1)["time_left_s"], left)    # no credit lost or double-charged across the reset
        self.assertEqual(self.w.post("/portal/connect", page="/portal/account").status_code, 200)
        self.assertEqual(len(self.e.router.active), 1)

    def test_counter_reset_is_not_double_counted(self):
        _, code = self.sell_token(time_seconds=3600)
        self.w.portal_entry()
        self.w.post("/portal/token-login", {"code": code})
        # counters reset on router
        self.e.advance(100)
        u = self.user(1)
        u["uptime"] = 10
        u["bytes-in"] = u["bytes-out"] = 0
        self.e.advance(15)
        self.assertEqual(credits.summary(self.e.conn, 1)["time_left_s"], 3600 - 100 - 25)

    def test_portal_never_fakes_success_when_router_down(self):
        _, code = self.sell_token()
        self.w.portal_entry()
        self.e.router.stop()
        r = self.w.post("/portal/token-login", {"code": code})
        html = r.get_data(as_text=True)
        self.assertNotIn("اینترنت شما فعال است", html)
        self.e.router.start()

class TestOnlinePayment(Base):
    gateway = True
    def setUp(self):
        super().setUp()
        self.pid = self.e.plan(price=30000, time_seconds=1800, down_kbps=2048, up_kbps=512)
        self.w.portal_entry()
        self.w.post(
            "/portal/register",
            {
                "username": "e2e-sara", "name": "Sara",
                "phone": "09121112233", "password": "customer-pass-1"
            }
        )
    def buy(self, key="k1"):
        r = self.w.post(f"/portal/buy/{self.pid}", {"idem": key}, page="/portal/account")
        self.assertEqual(r.status_code, 303)
        return r
    def cb(self, status="OK", auth=None):
        return self.w.get(
            "/payment/callback/zarinpal",
            query_string={"Authority": auth or self.e.gw.last_authority(), "Status": status}
        )

    def test_happy_path_activates_internet(self):
        r = self.buy()
        self.assertTrue(r.headers["Location"].startswith("https://pay.example/pg/StartPay/A"))
        a = self.e.gw.last_authority()
        self.assertEqual(self.e.gw.txs[a]["amount"], 300000, "Toman -> Rial conversion")
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) n FROM credit_grants").fetchone()["n"],
            0,
            "no credit before verified payment"
        )
        self.e.gw.pay(a)
        r = self.cb()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(
            len(self.e.router.active), 1, "payment verified -> router login happened automatically"
        )
        p = self.e.conn.execute("SELECT * FROM payments").fetchone()
        self.assertEqual(p["status"], "verified")
        self.assertTrue(p["transaction_id"])
        o = self.e.conn.execute("SELECT * FROM orders").fetchone()
        self.assertEqual((o["status"], o["amount"], o["channel"]), ("paid", 30000, "online"))
        tb = {r["account"]: r for r in ledger.trial_balance(self.e.conn)}
        self.assertEqual(tb["1200"]["debit"], 30000)

    def test_callback_replay_is_idempotent(self):
        self.buy()
        a = self.e.gw.last_authority()
        self.e.gw.pay(a)
        for _ in range(4):
            self.assertEqual(self.cb().status_code, 200)
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM credit_grants").fetchone()["n"], 1)
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM ledger_transactions").fetchone()["n"], 1)
        self.assertEqual(self.e.gw.verify_calls, 1, "replays after success never hit the gateway again")

    def test_concurrent_callbacks_single_fulfilment(self):
        self.buy()
        a = self.e.gw.last_authority()
        self.e.gw.pay(a)
        res = []
        def go():
            res.append(
                self.e.client().get(
                    "/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK"}
                ).status_code
            )
        ts = [threading.Thread(target=go) for _ in range(6)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM credit_grants").fetchone()["n"], 1)
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM ledger_transactions").fetchone()["n"], 1)

    def test_cancelled_or_unpaid_never_fulfils(self):
        self.buy()
        self.assertEqual(self.cb("NOK").status_code, 200)
        self.assertEqual(
            self.e.conn.execute("SELECT status FROM orders").fetchone()["status"],
            "awaiting_payment",
            "Status=NOK alone never fails the order"
        )
        # callback says OK but the gateway says "not paid" -> verify fails
        self.buy("k2")
        self.assertEqual(self.cb("OK").status_code, 200)
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM credit_grants").fetchone()["n"], 0)
        self.assertEqual(len(self.e.router.active), 0)

    def test_forged_callback_unknown_authority(self):
        r = self.cb("OK", auth="A" + "9" * 35)
        self.assertIn("نامعتبر", r.get_data(as_text=True))
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM credit_grants").fetchone()["n"], 0)

    def test_double_submit_same_idempotency_key_one_order(self):
        self.buy("same")
        self.buy("same")
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM orders").fetchone()["n"], 1)
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM payments").fetchone()["n"], 1)

    def test_gateway_outage_during_verify_then_reconcile(self):
        self.buy()
        a = self.e.gw.last_authority()
        self.e.gw.pay(a)
        self.e.gw.verify_http_failures = 2
        r = self.cb()
        self.assertIn("در حال تأیید", r.get_data(as_text=True))
        self.assertEqual(
            self.e.conn.execute("SELECT status FROM payments").fetchone()["status"], "verify_pending"
        )
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM credit_grants").fetchone()["n"], 0)
        self.e.worker.gateway = self.e.gateway
        self.e.clock.advance(60)
        self.e.worker.tick(force=True)
        self.e.clock.advance(60)
        self.e.worker.tick(force=True)
        self.assertEqual(self.e.conn.execute("SELECT status FROM payments").fetchone()["status"], "verified")
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM credit_grants").fetchone()["n"], 1)

    def test_paid_but_callback_never_arrived_is_recovered(self):
        self.buy()
        self.e.gw.pay(self.e.gw.last_authority())
        self.e.worker.gateway = self.e.gateway
        self.e.clock.advance(400)
        self.e.worker.tick(force=True)
        self.assertEqual(self.e.conn.execute("SELECT status FROM orders").fetchone()["status"], "paid")

    def test_abandoned_order_expires(self):
        self.buy()
        self.e.worker.gateway = self.e.gateway
        self.e.clock.advance(3 * 3600)
        self.e.worker.tick(force=True)
        self.assertEqual(self.e.conn.execute("SELECT status FROM orders").fetchone()["status"], "expired")

    def test_no_gateway_means_no_online_sale_and_no_demo(self):
        e2 = WebEnv(gateway=False)
        try:
            w = e2.client()
            w.portal_entry()
            w.post(
                "/portal/register",
                {
                    "username": "e2e-a", "name": "A",
                    "phone": "09120000009", "password": "customer-pass-1"
                }
            )
            pid = e2.plan()
            r = w.post(f"/portal/buy/{pid}", {"idem": "x"}, page="/portal/account")
            self.assertEqual(r.status_code, 302)
            self.assertEqual(e2.conn.execute("SELECT COUNT(*) n FROM orders").fetchone()["n"], 0)
            self.assertEqual(e2.conn.execute("SELECT COUNT(*) n FROM credit_grants").fetchone()["n"], 0)
        finally:
            e2.close()

class TestRefundAndAccounting(Base):
    def test_refund_revokes_credit_kicks_and_balances_books(self):
        pid = self.e.plan(price=50000, time_seconds=3600)
        self.e.add_staff("mgr", "manager")
        m = self.e.client()
        m.staff_login("mgr")
        sale = m.jpost(
            "/api/v1/sales",
            {"plan_id": pid, "phone": "09123334455", "name": "Reza", "payment_method": "cash"},
            headers={"Idempotency-Key": "s1"}
        )
        self.assertEqual(sale.status_code, 201)
        oid = sale.get_json()["data"]["id"]
        aid = sale.get_json()["data"]["account_id"]
        self.e.conn.execute("UPDATE accounts SET password_hash=NULL WHERE id=?", (aid,))
        c = self.e.client()
        c.portal_entry()
        from wifiyar import services
        acc = self.e.conn.execute("SELECT * FROM accounts WHERE id=?", (aid,)).fetchone()
        network.connect_device(self.e.conn, self.e.cfg, self.e.adapter(), self.e.routerrow(), acc, MAC1, IP1)
        self.assertEqual(len(self.e.router.active), 1)
        r = m.jpost(f"/api/v1/orders/{oid}/correct", {"reason": "customer asked"})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(len(self.e.router.active), 0, "refund disconnects immediately")
        self.e.worker.tick()
        self.assertFalse(credits.summary(self.e.conn, aid)["usable"])
        self.assertTrue(self.user(aid)["disabled"])
        tb = ledger.trial_balance(self.e.conn)
        self.assertEqual(sum(r["debit"] for r in tb), sum(r["credit"] for r in tb))
        s = reports.sales(self.e.conn, self.e.cfg)
        self.assertEqual((s["totals"]["paid"], s["totals"]["refunds"], s["totals"]["net"]), (50000, 50000, 0))
        self.assertEqual(
            m.jpost(f"/api/v1/orders/{oid}/correct", {"reason": "again"}).status_code,
            422,
            "cannot refund twice"
        )

    def test_partial_refund_keeps_credit(self):
        pid = self.e.plan(price=40000)
        o, _, _ = orders.sell_at_cashier(
            self.e.conn,
            self.e.cfg,
            self.e.staff(),
            plan_id=pid,
            payment_method="pos",
            account_id=self.e.customer()
        )
        orders.refund_order(self.e.conn, o["id"], 10000, "goodwill", "pos", self.e.staff(), True)
        self.assertEqual(
            self.e.conn.execute("SELECT status FROM orders").fetchone()["status"], "partially_refunded"
        )
        self.assertEqual(
            self.e.conn.execute("SELECT status FROM credit_grants").fetchone()["status"], "active"
        )
        with self.assertRaises(orders.OrderError):
            orders.refund_order(self.e.conn, o["id"], 40000, "too much", "pos", self.e.staff(), True)

    def test_sale_idempotency_and_conflict(self):
        pid = self.e.plan()
        s = self.e.client()
        self.e.add_staff("c2", "cashier")
        s.staff_login("c2")
        a = s.jpost(
            "/api/v1/sales",
            {"plan_id": pid, "phone": "09120001111", "payment_method": "cash"},
            headers={"Idempotency-Key": "K"}
        )
        b = s.jpost(
            "/api/v1/sales",
            {"plan_id": pid, "phone": "09120001111", "payment_method": "cash"},
            headers={"Idempotency-Key": "K"}
        )
        self.assertEqual((a.status_code, b.status_code), (201, 200))
        self.assertTrue(b.get_json()["data"]["replayed"])
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM orders").fetchone()["n"], 1)
        c = s.jpost(
            "/api/v1/sales",
            {"plan_id": pid, "phone": "09120001111", "payment_method": "pos"},
            headers={"Idempotency-Key": "K"}
        )
        self.assertEqual(c.status_code, 409)
        self.assertEqual(
            s.jpost(
                "/api/v1/sales", {"plan_id": pid, "phone": "09120001111", "payment_method": "cash"}
            ).status_code,
            400,
            "Idempotency-Key is mandatory"
        )

    def test_accounting_api_incremental_sync_and_webhook(self):
        pid = self.e.plan(price=10000)
        self.e.add_staff("own", "owner")
        o = self.e.client()
        o.staff_login("own")
        key = o.jpost(
            "/api/v1/api-keys", {"name": "accounting", "scopes": ["accounting:read", "orders:read"]}
        ).get_json()["data"]["api_key"]
        H = {"Authorization": f"Bearer {key}"}
        for i in range(3):
            orders.sell_at_cashier(
                self.e.conn,
                self.e.cfg,
                self.e.staff(),
                plan_id=pid,
                payment_method="cash",
                account_id=self.e.customer(f"0912000100{i}")
            )
        c = self.e.client().get("/api/v1/accounting/journal?limit=2", headers=H).get_json()
        self.assertEqual(len(c["data"]), 2)
        c2 = self.e.client().get(
            f"/api/v1/accounting/journal?after_id={c['next_after_id']}", headers=H
        ).get_json()
        self.assertEqual(len(c2["data"]), 1)
        for t in c["data"] + c2["data"]:
            self.assertEqual(sum(l["debit"] for l in t["lines"]), sum(l["credit"] for l in t["lines"]))
        self.assertEqual(
            self.e.client().get("/api/v1/plans", headers=H).status_code, 403, "key without plans:read scope"
        )
        # webhook outbox with HMAC signature
        import http.server, socketserver, hmac, hashlib
        got = []
        class H2(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass
            def do_POST(s):
                b = s.rfile.read(int(s.headers["Content-Length"]))
                got.append((s.headers["X-WifiYar-Signature"], b))
                s.send_response(200)
                s.end_headers()
        srv = socketserver.TCPServer(("127.0.0.1", 0), H2)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.e.cfg.WEBHOOK_PRIVATE_ALLOWLIST = ["127.0.0.1"]
        self.e.app.extensions["wy"].cfg.WEBHOOK_PRIVATE_ALLOWLIST = ["127.0.0.1"]
        wid = o.jpost(
            "/api/v1/webhooks",
            {"name": "acct", "url": f"http://127.0.0.1:{srv.server_address[1]}/hook", "events": "order.paid"}
        ).get_json()["data"]
        orders.sell_at_cashier(
            self.e.conn,
            self.e.cfg,
            self.e.staff(),
            plan_id=pid,
            payment_method="cash",
            account_id=self.e.customer("09129990000")
        )
        self.e.worker.tick(force=True)
        srv.shutdown()
        self.assertEqual(len(got), 1)
        sig, body = got[0]
        t, v = [x.split("=")[1] for x in sig.split(",")]
        self.assertEqual(
            v,
            hmac.new(
                wid["signing_secret"].encode(), f"{t}.{body.decode()}".encode(), hashlib.sha256
            ).hexdigest()
        )
        self.assertEqual(json.loads(body)["type"], "order.paid")

class TestSuspend(Base):
    def test_suspend_kicks_and_blocks(self):
        _, code = self.sell_token()
        self.w.portal_entry()
        self.w.post("/portal/token-login", {"code": code})
        self.e.add_staff("mgr2", "manager")
        m = self.e.client()
        m.staff_login("mgr2")
        self.assertEqual(m.jpost("/api/v1/customers/1/status", {"status": "suspended"}).status_code, 200)
        self.assertEqual(len(self.e.router.active), 0)
        self.e.worker.tick()
        self.assertTrue(self.user(1)["disabled"])
        self.assertEqual(self.w.post("/portal/connect", page="/portal/account").status_code, 302)

if __name__ == "__main__":
    unittest.main()
