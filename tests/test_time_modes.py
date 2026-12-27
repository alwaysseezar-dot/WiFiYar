"""v4.2: continuous time from activation, first-use validity, suspension pause, upgrade path, plus 4.1 regression tests."""
import os, sqlite3, tempfile, shutil, unittest
from tests.support.web import WebEnv
from wifiyar import db, util
from wifiyar.services import orders, credits, accounts, reports
from wifiyar.sync import queue

M1, I1, M2, I2 = "aa:bb:cc:00:00:01", "10.5.0.10", "aa:bb:cc:00:00:02", "10.5.0.11"

class Base(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.w = self.e.client()
        for m, i in ((M1, I1), (M2, I2)):
            self.e.router.add_host(m, i)
    def tearDown(self):
        self.e.close()
    def token(self, **plan):
        pid = self.e.plan(**plan)
        o, res, _ = orders.sell_at_cashier(
            self.e.conn, self.e.cfg, self.e.staff(), plan_id=pid, payment_method="cash", kind="token"
        )
        return res["tokens"][0]["code"]
    def login(self, code, client=None, mac=M1, ip=I1):
        c = client or self.w
        c.portal_entry(mac=mac, ip=ip)
        return c.post("/portal/token-login", {"code": code})
    def grant(self):
        return self.e.conn.execute("SELECT * FROM credit_grants ORDER BY id").fetchone()
    def user(self):
        return self.e.router.user_by_name("wy1")

class TestContinuousTime(Base):
    def test_clock_starts_at_first_connect_not_at_purchase_or_redeem(self):
        code = self.token(time_seconds=3600, time_mode="continuous", validity_seconds=0)
        self.e.clock.advance(7200)                                       # two hours pass before first use
        r = self.e.client()
        r.portal_entry()
        r.post("/portal/token-login", {"code": code})
        g = self.grant()
        self.assertIsNotNone(g["activated_at"])
        self.assertEqual(
            util.parse(g["time_deadline"]),
            util.parse(g["activated_at"]) + __import__("datetime").timedelta(seconds=3600)
        )
        self.assertEqual(credits.summary(self.e.conn, 1)["time_left_s"], 3600)

    def test_keeps_running_while_offline_and_closes_at_deadline(self):
        self.login(self.token(time_seconds=1800, time_mode="continuous"))
        self.e.advance(300, in_bps=100, out_bps=100)
        self.assertEqual(credits.summary(self.e.conn, 1)["time_left_s"], 1500)
        # customer leaves; clock keeps running
        self.e.router.active.clear()
        self.e.advance(900, step=60)
        self.assertEqual(credits.summary(self.e.conn, 1)["time_left_s"], 600)
        self.assertEqual(self.grant()["status"], "active")
        self.e.advance(660, step=60)
        self.assertEqual(self.grant()["status"], "exhausted")
        self.assertTrue(self.user()["disabled"])
        self.assertEqual(self.w.post("/portal/connect", page="/portal/account").status_code, 302)
        self.assertEqual(len(self.e.router.active), 0)

    def test_single_device_router_limit_is_remaining_wall_clock_and_cuts_without_backend(self):
        self.login(self.token(time_seconds=600, time_mode="continuous", devices=1))
        self.assertEqual(self.user()["limit-uptime"], "10m")
        self.e.router.advance(620, 10, 10)
        self.assertEqual(
            self.e.router.active_for("wy1"), [], "router enforces the deadline itself on 1-device plans"
        )

    def test_multi_device_not_double_charged_and_worker_enforces(self):
        code = self.token(time_seconds=600, time_mode="continuous", devices=2)
        self.login(code)
        self.login(code, self.e.client(), M2, I2)
        self.assertEqual(len(self.e.router.active), 2)
        self.assertEqual(
            self.user()["limit-uptime"], "0s", "uptime runs N times faster than wall-clock -> no router limit"
        )
        self.e.advance(300, 100, 100)
        self.assertEqual(
            credits.summary(self.e.conn, 1)["time_left_s"], 300, "2 devices for 300s costs 300s, not 600s"
        )
        self.e.advance(330, step=30)
        self.assertEqual(len(self.e.router.active), 0)

    def test_data_limit_still_applies_to_continuous_pack(self):
        self.login(self.token(time_seconds=3600, data_bytes=2_000_000, time_mode="continuous"))
        self.e.advance(60, 5_000, 45_000)
        self.assertEqual(self.grant()["status"], "exhausted")
        self.assertEqual(len(self.e.router.active), 0)
        self.assertEqual(self.grant()["time_left_s"], 3600, "continuous packs are not debited by uptime")

    def test_connected_mode_unchanged(self):
        self.login(self.token(time_seconds=1000))
        self.e.advance(60, 1, 1)
        self.e.router.active.clear()
        self.e.advance(300)
        self.assertEqual(
            credits.summary(self.e.conn, 1)["time_left_s"], 940, "offline time is free in connected mode"
        )

class TestFirstUseValidity(Base):
    def test_validity_starts_at_first_use(self):
        code = self.token(time_seconds=0, data_bytes=10 ** 9, validity_seconds=86400, start_mode="first_use")
        self.e.clock.advance(3 * 86400)                                   # idle for 3 days: a purchase-start 1-day pack would already be dead
        self.login(code)
        g = self.grant()
        self.assertEqual(g["status"], "active")
        self.assertEqual(len(self.e.router.active), 1)
        self.assertEqual(
            util.parse(g["expires_at"]) - util.parse(g["activated_at"]),
            __import__("datetime").timedelta(seconds=86400)
        )
        self.e.router.active.clear()
        self.e.advance(86400 + 120, step=3600)
        self.assertEqual(self.grant()["status"], "expired")
        self.assertTrue(self.user()["disabled"])

    def test_not_activated_until_used_and_purchase_mode_starts_at_creation(self):
        pid = self.e.plan(time_seconds=3600, validity_seconds=86400, start_mode="first_use")
        acc = self.e.customer()
        orders.sell_at_cashier(
            self.e.conn, self.e.cfg, self.e.staff(), plan_id=pid, payment_method="cash", account_id=acc
        )
        g = self.grant()
        self.assertIsNone(g["expires_at"])
        self.assertIsNone(g["activated_at"])
        self.assertTrue(credits.summary(self.e.conn, acc)["pending_activation"])
        pid2 = self.e.plan(time_seconds=3600, validity_seconds=86400)
        orders.sell_at_cashier(
            self.e.conn, self.e.cfg, self.e.staff(), plan_id=pid2, payment_method="cash", account_id=acc
        )
        g2 = self.e.conn.execute("SELECT * FROM credit_grants ORDER BY id DESC").fetchone()
        self.assertEqual(
            g2["expires_at"], util.iso(util.now() + __import__("datetime").timedelta(seconds=86400))
        )

class TestSuspensionPause(Base):
    def staff_suspend(self, status):
        self.e.add_staff("mg" + status, "manager") if not self.e.conn.execute(
            "SELECT 1 FROM staff WHERE username=?", ("mg" + status,)
        ).fetchone() else None
        m = self.e.client()
        m.staff_login("mg" + status)
        self.assertEqual(m.jpost("/api/v1/customers/1/status", {"status": status}).status_code, 200)

    def test_suspension_freezes_continuous_time_and_validity(self):
        code = self.token(time_seconds=3600, time_mode="continuous", validity_seconds=7200)
        self.login(code)
        self.e.advance(1200, 10, 10)
        left_before = credits.summary(self.e.conn, 1)["time_left_s"]
        self.assertEqual(left_before, 2400)
        self.staff_suspend("suspended")
        self.assertEqual(len(self.e.router.active), 0)
        self.e.advance(5 * 3600, step=1800)                              # 5 hours suspended: longer than both clocks
        self.assertEqual(self.grant()["status"], "active", "frozen, not expired")
        self.staff_suspend("active")
        self.assertEqual(
            self.e.conn.execute("SELECT suspended_at FROM accounts").fetchone()["suspended_at"], None
        )
        self.assertEqual(
            credits.summary(self.e.conn, 1)["time_left_s"], 2400, "paid time was not lost to the suspension"
        )
        self.assertEqual(
            self.w.post("/portal/connect", page="/portal/account").status_code,
            302,
            "suspension also revoked the customer's web session"
        )
        self.login(code)
        self.assertEqual(len(self.e.router.active), 1)
        self.e.advance(600, 10, 10)
        self.assertEqual(credits.summary(self.e.conn, 1)["time_left_s"], 1800)

    def test_connected_mode_validity_also_pauses(self):
        self.login(self.token(time_seconds=3600, validity_seconds=3600))
        self.staff_suspend("suspended")
        self.e.advance(4 * 3600, step=1800)
        self.staff_suspend("active")
        self.assertEqual(self.grant()["status"], "active")
        self.assertGreater(util.parse(self.grant()["expires_at"]), util.now())

class TestRegressions(Base):
    def test_paid_data_is_never_cut_early_by_a_lower_router_ceiling(self):
        """4.1 regression: two 5 MB packs = 10 MB. A heavy 6 MB download inside one poll interval must NOT be cut by the router."""
        code = self.token(time_seconds=0, data_bytes=5_000_000, validity_seconds=0)
        self.login(code)
        pid = self.e.plan(time_seconds=0, data_bytes=5_000_000)
        orders.sell_at_cashier(
            self.e.conn, self.e.cfg, self.e.staff(), plan_id=pid, payment_method="cash", account_id=1
        )
        queue.enqueue_account_sync(self.e.conn, 1)
        self.e.advance(15)
        self.assertEqual(self.user()["limit-bytes-total"], "10000000")
        self.e.router.advance(60, 10_000, 90_000)
        self.assertEqual(len(self.e.router.active_for("wy1")), 1, "6 MB of 10 MB used -> still online")

    def test_connect_in_the_gap_after_expiry_is_refused(self):
        """Previously a pack past expires_at stayed usable until the next worker tick."""
        self.w.portal_entry()
        self.w.post(
            "/portal/register",
            {
                "username": "time-mode-guest", "name": "G",
                "phone": "09127776655", "password": "customer-pass-1"
            }
        )
        pid = self.e.plan(time_seconds=3600, validity_seconds=300)
        orders.sell_at_cashier(
            self.e.conn, self.e.cfg, self.e.staff(), plan_id=pid, payment_method="cash", account_id=1
        )
        self.e.clock.advance(400)                                          # expired, but the worker has NOT run yet
        self.assertEqual(self.w.post("/portal/connect", page="/portal/account").status_code, 302)
        self.assertEqual(len(self.e.router.active), 0)
        self.assertFalse(credits.summary(self.e.conn, 1)["usable"])

    def test_café_nat_many_customers_one_source_ip_not_locked_out(self):
        for i in range(14):                                               # 14 different devices behind one NAT address
            mac = f"aa:bb:cc:01:00:{i:02x}"
            c = self.e.client()
            c.portal_entry(mac=mac, ip=f"10.5.1.{i}")
            r = c.post(
                "/portal/register",
                {
                    "username": f"time-mode-{i}", "name": f"N{i}",
                    "phone": f"0912000{i:04d}", "password": "customer-pass-1"
                }
            )
            self.assertEqual(r.status_code, 302, f"customer {i} blocked")
        c = self.e.client()
        c.portal_entry(mac="aa:bb:cc:02:00:01", ip="10.5.2.1")
        codes = [
            c.post(
                "/portal/login", {"phone": "09120000000", "password": "bad"}
            ).status_code for _ in range(12)
        ]
        self.assertIn(429, codes, "one device hammering is still throttled")
        c2 = self.e.client()
        c2.portal_entry(mac="aa:bb:cc:02:00:02", ip="10.5.2.2")
        self.assertEqual(
            [
                c2.post(
                    "/portal/login", {"phone": "09120000001", "password": "bad"}
                ).status_code for _ in range(1)
            ],
            [302]
        )

    def test_password_spraying_one_phone_from_many_devices_throttled(self):
        accounts.register_customer(self.e.conn, self.e.cfg, "V", "09125551212", "customer-pass-1")
        codes = []
        for i in range(14):
            c = self.e.client()
            c.portal_entry(mac=f"aa:bb:cc:03:00:{i:02x}", ip=f"10.5.3.{i}")
            codes.append(
                c.post("/portal/login", {"phone": "09125551212", "password": f"guess-{i}"}).status_code
            )
        self.assertIn(429, codes)

class TestUpgradePath(unittest.TestCase):
    def test_v1_database_upgrades_in_place_keeping_data(self):
        d = tempfile.mkdtemp()
        try:
            c = db.connect(os.path.join(d, "v1.db"))
            c.execute(
                "CREATE TABLE schema_migrations(version INTEGER PRIMARY KEY, name TEXT NOT NULL, checksum TEXT NOT NULL, applied_at TEXT NOT NULL)"
            )
            import hashlib
            f = os.path.join(db.MIGRATIONS_DIR, "0001_initial.sql")
            sql = open(f, encoding="utf-8").read()
            c.executescript(sql)
            c.execute(
                "INSERT INTO schema_migrations VALUES(1,'0001_initial.sql',?,?)",
                (hashlib.sha256(sql.encode()).hexdigest(), util.iso())
            )
            c.execute("INSERT INTO accounts(name,created_at) VALUES('a',?)", (util.iso(),))
            c.execute(
                "INSERT INTO credit_grants(account_id,source,plan_name,time_total_s,time_left_s,down_kbps,up_kbps,devices,created_at,expires_at) VALUES(1,'cashier','old',60,60,1,1,1,'2026-01-01T00:00:00Z','2026-01-02T00:00:00Z')"
            )
            hooks = []
            import glob
            later = sorted(
                os.path.basename(f) for f in glob.glob(os.path.join(db.MIGRATIONS_DIR, "*.sql"))
            )[1:]
            self.assertEqual(db.migrate(c, before_apply=lambda: hooks.append(1)), later)
            self.assertEqual(hooks, [1])
            g = c.execute("SELECT * FROM credit_grants").fetchone()
            self.assertEqual(
                (g["time_mode"], g["start_mode"], g["validity_s"]), ("connected", "purchase", 86400)
            )
        finally:
            shutil.rmtree(d, ignore_errors=True)

if __name__ == "__main__":
    unittest.main()
