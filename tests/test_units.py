import datetime, os, sqlite3, tempfile, unittest, shutil
from datetime import datetime as _tz_datetime, timezone as _tz_timezone
from types import SimpleNamespace as _tz_SimpleNamespace
from zoneinfo import ZoneInfoNotFoundError as _tz_ZoneInfoNotFoundError
from pathlib import Path
from tests.support.env import Env
from tests.support.fake_routeros import FakeRouterOS
from wifiyar import util, security, db, backup, health, cli, audit, secrets_store
from wifiyar.routeros.api import (
    RouterOSClient,
    RouterOSTrap,
    RouterOSConnectionError,
    RouterOSOutcomeUnknown,
    RouterOSError,
    encode_length,
)
from wifiyar.routeros.adapter import RouterOSAdapter, rate_limit_string
from wifiyar.services import credits, plans, ledger, orders, accounts

class TestFormats(unittest.TestCase):
    def test_ros_duration_roundtrip(self):
        for s in (0, 1, 59, 60, 3600, 3661, 86400, 90061, 604800 + 5):
            self.assertEqual(util.parse_ros_duration(util.ros_duration(s)), s)
        self.assertEqual(util.parse_ros_duration("1w2d3h4m5s"), 788645)
        self.assertEqual(util.ros_duration(0), "0s")
    def test_jalali(self):
        self.assertEqual(util.jdate(datetime.date(2026, 10, 30)), "1405/08/08")
        self.assertEqual(util.jdate(datetime.date(2025, 3, 21)), "1404/01/01")
    def test_mac_phone(self):
        self.assertEqual(util.norm_mac("aa-bb-cc-dd-ee-ff"), "AA:BB:CC:DD:EE:FF")
        self.assertIsNone(util.norm_mac("zz:bb"))
        self.assertEqual(util.norm_phone("۰۹۱۲ ۱۲۳-۴۵۶۷"), "09121234567")
    def test_csv_injection(self):
        self.assertEqual(util.safe_csv("=cmd|'/c calc'"), "'=cmd|'/c calc'")
        self.assertEqual(util.safe_csv("ok"), "ok")
    # rx(upload)/tx(download)
    def test_rate_limit_direction(self):
        self.assertEqual(rate_limit_string(down_kbps=4096, up_kbps=1024), "1024k/4096k")
    def test_length_encoding(self):
        self.assertEqual(encode_length(0x7f), b"\x7f")
        self.assertEqual(encode_length(0x80), b"\x80\x80")
        self.assertEqual(len(encode_length(0x4000)), 3)
        self.assertEqual(len(encode_length(0x200000)), 4)
        self.assertEqual(len(encode_length(0x10000000)), 5)

class TestRouterOSClient(unittest.TestCase):
    def test_modern_login_and_trap_resync(self):
        r = FakeRouterOS()
        try:
            with RouterOSClient("127.0.0.1", r.port, "api", "s3cret", use_tls=False) as c:
                with self.assertRaises(RouterOSTrap):
                    c.talk("/ip/hotspot/user/remove", {".id": "*FF"})
                self.assertTrue(
                    c.talk("/system/resource/print")[0]["version"],
                    "stream must stay in sync after a trap"
                )
            with self.assertRaises(RouterOSTrap):
                RouterOSClient("127.0.0.1", r.port, "api", "wrong", use_tls=False).connect()
        finally:
            r.close()

    def test_legacy_routeros_md5_challenge_is_rejected(self):
        r = FakeRouterOS(legacy_login=True)
        c = RouterOSClient("127.0.0.1", r.port, "api", "s3cret", use_tls=False)
        try:
            with self.assertRaisesRegex(RouterOSError, "6.43 or newer"):
                c.connect()
            self.assertEqual(
                r.log.count("/login"), 1,
                "the client must reject the challenge instead of sending an MD5 response"
            )
        finally:
            c.close()
            r.close()

    def test_tls_fingerprint_pinning(self):
        r = FakeRouterOS(tls=True)
        try:
            a = RouterOSAdapter(
                "127.0.0.1", r.port, "api", "s3cret", use_tls=True, tls_fingerprint=r.fingerprint
            )
            self.assertEqual(a.system_resource()["board"], "hAP ac2")
            a.close()
            with self.assertRaises(RouterOSConnectionError):
                RouterOSAdapter(
                    "127.0.0.1", r.port, "api", "s3cret", use_tls=True, tls_fingerprint="00" * 32
                ).system_resource()
            # self-signed + no pin -> refused
            with self.assertRaises(RouterOSConnectionError):
                RouterOSAdapter(
                    "127.0.0.1", r.port, "api", "s3cret", use_tls=True, tls_verify=True
                ).system_resource()
        finally:
            r.close()
    def test_connection_loss_reconnects_once(self):
        r = FakeRouterOS()
        try:
            a = RouterOSAdapter("127.0.0.1", r.port, "api", "s3cret", use_tls=False)
            a.system_resource()
            r.drop_connections()
            self.assertEqual(a.system_resource()["version"], "7.14.1")
            r.stop()
            with self.assertRaises(RouterOSConnectionError):
                a.system_resource()
        finally:
            r.close()
    def test_read_only_print_is_retried_after_response_loss(self):
        r = FakeRouterOS()
        a = RouterOSAdapter("127.0.0.1", r.port, "api", "s3cret", use_tls=False)
        try:
            path = "/system/resource/print"
            r.drop_after_execute = path
            self.assertEqual(a.system_resource()["version"], "7.14.1")
            self.assertEqual(r.log.count(path), 2)
        finally:
            a.close()
            r.close()

    def test_user_add_is_not_replayed_when_its_response_is_lost(self):
        r = FakeRouterOS()
        a = RouterOSAdapter("127.0.0.1", r.port, "api", "s3cret", use_tls=False)
        try:
            a.ensure_profile("p", 1000, 500, 1)
            path = "/ip/hotspot/user/add"
            r.drop_after_execute = path
            with self.assertRaises(RouterOSOutcomeUnknown) as caught:
                a.upsert_user("wy9", "p", 3600, None, False, password="x")
            self.assertEqual(caught.exception.command, path)
            self.assertIsNotNone(r.user_by_name("wy9"))
            self.assertEqual(r.log.count(path), 1)
            self.assertIsNotNone(a.get_user("wy9"))
        finally:
            a.close()
            r.close()

    def test_hotspot_login_is_not_replayed_when_its_response_is_lost(self):
        r = FakeRouterOS()
        a = RouterOSAdapter("127.0.0.1", r.port, "api", "s3cret", use_tls=False)
        try:
            a.ensure_profile("p", 1000, 500, 1)
            a.upsert_user("wy9", "p", 3600, None, False, password="x")
            r.add_host("AA:BB:CC:00:00:01", "10.5.0.10")
            path = "/ip/hotspot/active/login"
            r.drop_after_execute = path
            with self.assertRaises(RouterOSOutcomeUnknown) as caught:
                a.login("wy9", "x", "10.5.0.10", "AA:BB:CC:00:00:01")
            self.assertEqual(caught.exception.command, path)
            self.assertEqual(len(r.active_for("wy9")), 1)
            self.assertEqual(r.log.count(path), 1)
            self.assertEqual(len(a.list_active("wy")), 1)
            self.assertEqual(len(r.active_for("wy9")), 1)
        finally:
            a.close()
            r.close()

    def test_upsert_user_uses_configured_hotspot_server_on_add_and_update(self):
        r = FakeRouterOS()
        first = RouterOSAdapter(
            "127.0.0.1", r.port, "api", "s3cret", use_tls=False, hotspot_server="hotspot1"
        )
        second = None
        try:
            first.ensure_profile("p", 1000, 500, 1)
            first.upsert_user("wy9", "p", 3600, None, False, password="x")
            self.assertEqual(r.user_by_name("wy9")["server"], "hotspot1")

            first.close()
            second = RouterOSAdapter(
                "127.0.0.1", r.port, "api", "s3cret", use_tls=False, hotspot_server="all"
            )
            second.upsert_user("wy9", "p", 3600, None, False)
            self.assertEqual(r.user_by_name("wy9")["server"], "all")
        finally:
            first.close()
            if second:
                second.close()
            r.close()

    def test_adapter_never_unlimits_by_accident(self):
        r = FakeRouterOS()
        a = RouterOSAdapter("127.0.0.1", r.port, "api", "s3cret", use_tls=False)
        try:
            a.ensure_profile("p", 1000, 500, 1)
            a.upsert_user("wy9", "p", 3600, None, False, password="x")
            u = r.user_by_name("wy9")
            self.assertEqual((u["limit-uptime"], u["limit-bytes-total"]), ("1h", "0"))
            self.assertIsNone(a.get_user("wy9")["limit_bytes_total"])
        finally:
            r.close()

class TestCredits(unittest.TestCase):
    def setUp(self):
        self.e = Env()
        self.aid = self.e.customer()
    def tearDown(self):
        self.e.close()
    def snap(self, **k):
        return dict(
            id=None,
            name="t",
            time_seconds=3600,
            data_bytes=0,
            validity_seconds=0,
            down_kbps=1000,
            up_kbps=500,
            devices=1,
            **k
        )
    def test_fifo_by_expiry_and_split(self):
        late = credits.create_grant(
            self.e.conn,
            self.aid,
            dict(self.snap(), validity_seconds=86400, time_seconds=1000),
            source="cashier"
        )
        soon = credits.create_grant(
            self.e.conn,
            self.aid,
            dict(self.snap(), validity_seconds=3600, time_seconds=1000),
            source="cashier"
        )
        credits.allocate_usage(self.e.conn, self.aid, self.e.router_id, 1500, 0, 0)
        g = {
            r["id"]: r["time_left_s"] for r in self.e.conn.execute("SELECT id,time_left_s FROM credit_grants")
        }
        self.assertEqual(g[soon], 0)
        self.assertEqual(g[late], 500)
    def test_any_dimension_exhausts_and_proportional_bytes(self):
        a = credits.create_grant(
            self.e.conn, self.aid, dict(self.snap(), time_seconds=100, data_bytes=10_000), source="cashier"
        )
        b = credits.create_grant(
            self.e.conn, self.aid, dict(self.snap(), time_seconds=0, data_bytes=10_000), source="cashier"
        )
        credits.allocate_usage(self.e.conn, self.aid, self.e.router_id, 200, 1000, 3000)
        ra = self.e.conn.execute("SELECT * FROM credit_grants WHERE id=?", (a,)).fetchone()
        rb = self.e.conn.execute("SELECT * FROM credit_grants WHERE id=?", (b,)).fetchone()
        self.assertEqual((ra["status"], ra["time_left_s"]), ("exhausted", 0))
        self.assertEqual(ra["data_left_b"] + rb["data_left_b"], 20_000 - 4000)
    def test_overrun_is_recorded_not_lost(self):
        credits.create_grant(
            self.e.conn,
            self.aid,
            self.snap(time_seconds=0) if False else dict(self.snap(), time_seconds=100),
            source="cashier"
        )
        r = credits.allocate_usage(self.e.conn, self.aid, self.e.router_id, 160, 0, 0)
        self.assertEqual(r["overrun_seconds"], 60)
        self.assertEqual(self.e.conn.execute("SELECT SUM(seconds) s FROM usage_records").fetchone()["s"], 160)
    def test_effective_limits_merges_same_profile_only(self):
        credits.create_grant(self.e.conn, self.aid, dict(self.snap(), validity_seconds=100), source="cashier")
        credits.create_grant(self.e.conn, self.aid, self.snap(), source="cashier")
        credits.create_grant(
            self.e.conn, self.aid, dict(self.snap(), down_kbps=9000, validity_seconds=0), source="cashier"
        )
        lim = credits.effective_limits(credits.usable_grants(self.e.conn, self.aid))
        self.assertEqual((lim["time_s"], lim["down_kbps"]), (7200, 1000))
    def test_data_ceiling_adds_up_across_same_profile_packs(self):
        """Regression (4.1 bug): the router ceiling must equal what the ledger still allows. A 'max' rule cut paying customers mid-download."""
        credits.create_grant(
            self.e.conn, self.aid, dict(self.snap(), time_seconds=0, data_bytes=5_000_000), source="cashier"
        )
        credits.create_grant(
            self.e.conn, self.aid, dict(self.snap(), time_seconds=0, data_bytes=10_000_000), source="cashier"
        )
        lim = credits.effective_limits(credits.usable_grants(self.e.conn, self.aid))
        self.assertEqual(lim["data_b"], 15_000_000)

    def test_unlimited_dimension_is_none(self):
        credits.create_grant(
            self.e.conn, self.aid, dict(self.snap(), time_seconds=0, data_bytes=5), source="cashier"
        )
        lim = credits.effective_limits(credits.usable_grants(self.e.conn, self.aid))
        self.assertIsNone(lim["time_s"])
        self.assertEqual(lim["data_b"], 5)
    def test_branch_scoped_grants(self):
        self.e.conn.execute("INSERT INTO branches(code,name,created_at) VALUES('b2','B2',?)", (util.iso(),))
        credits.create_grant(self.e.conn, self.aid, self.snap(), source="cashier", branch_id=2)
        self.assertEqual(len(credits.usable_grants(self.e.conn, self.aid, 1)), 0)
        self.assertEqual(len(credits.usable_grants(self.e.conn, self.aid, 2)), 1)

class TestPlansPricing(unittest.TestCase):
    def setUp(self):
        self.e = Env()
    def tearDown(self):
        self.e.close()
    def test_new_package_without_code_change_and_validation(self):
        pid = plans.create(
            self.e.conn,
            dict(code="night", name="Night", price=5000, time_seconds=7200, down_kbps=1000, up_kbps=500)
        )
        self.assertTrue(pid)
        for bad in (
            dict(code="x", name="x", price=1, down_kbps=1, up_kbps=1),
            dict(code="BAD CODE", name="x", price=1, time_seconds=5, down_kbps=1, up_kbps=1),
            dict(code="neg", name="x", price=-1, time_seconds=5, down_kbps=1, up_kbps=1)
        ):
            with self.assertRaises(plans.PlanError):
                plans.create(self.e.conn, bad)
    def test_editing_plan_does_not_rewrite_history(self):
        pid = self.e.plan(price=10000)
        o, _, _ = orders.sell_at_cashier(
            self.e.conn,
            self.e.cfg,
            self.e.staff(),
            plan_id=pid,
            payment_method="cash",
            account_id=self.e.customer()
        )
        plans.update(self.e.conn, pid, {"price": 99999, "time_seconds": 60})
        g = self.e.conn.execute("SELECT * FROM credit_grants").fetchone()
        self.assertEqual(g["time_total_s"], 3600)
        self.assertEqual(self.e.conn.execute("SELECT amount FROM orders").fetchone()["amount"], 10000)
    def test_discounts(self):
        pid = self.e.plan(price=10000)
        plans.create_discount(self.e.conn, dict(name="auto", kind="percent", value=10))
        plans.create_discount(self.e.conn, dict(name="vip", code="VIP", kind="fixed", value=3000))
        a, _ = orders.create_order(
            self.e.conn,
            self.e.cfg,
            channel="cashier",
            plan_id=pid,
            account_id=self.e.customer(),
            payment_method="cash",
            staff=self.e.staff()
        )
        self.assertEqual((a["discount_amount"], a["amount"]), (1000, 9000))
        b, _ = orders.create_order(
            self.e.conn,
            self.e.cfg,
            channel="cashier",
            plan_id=pid,
            account_id=self.e.customer("09120000002"),
            payment_method="cash",
            staff=self.e.staff(),
            discount_code="vip"
        )
        self.assertEqual((b["discount_amount"], b["amount"]), (3000, 7000))
    def test_plan_branch_and_channel_restrictions(self):
        pid = self.e.plan(sell_online=0)
        with self.assertRaises(orders.OrderError):
            orders.create_order(
                self.e.conn,
                self.e.cfg,
                channel="online",
                plan_id=pid,
                account_id=self.e.customer(),
                payment_method="gateway"
            )
    def test_complimentary_has_no_ledger_revenue(self):
        pid = self.e.plan()
        orders.sell_at_cashier(
            self.e.conn,
            self.e.cfg,
            self.e.staff(),
            plan_id=pid,
            payment_method="complimentary",
            account_id=self.e.customer()
        )
        self.assertEqual(ledger.trial_balance(self.e.conn), [])

class TestMigrationsBackupRestore(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.mig = os.path.join(self.d, "mig")
        os.makedirs(self.mig)
    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)
    def test_incremental_migration_with_checksum_lock(self):
        c = db.connect(os.path.join(self.d, "m.db"))
        db.migrate(c)
        base = db.latest_version()
        self.assertEqual(db.schema_version(c), base)
        migration = Path(self.mig, "0900_add_note.sql")
        migration.write_text("ALTER TABLE plans ADD COLUMN badge TEXT;", encoding="utf-8")
        called = []
        self.assertEqual(
            db.migrate(c, self.mig, before_apply=lambda: called.append(1)), ["0900_add_note.sql"]
        )
        self.assertEqual(called, [1], "automatic pre-migration backup hook")
        self.assertEqual(db.schema_version(c), 900)
        c.execute("SELECT badge FROM plans")
        self.assertEqual(db.migrate(c, self.mig), [])
        migration.write_text("ALTER TABLE plans ADD COLUMN other TEXT;", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            db.migrate(c, self.mig)
    def test_failed_migration_rolls_back(self):
        c = db.connect(os.path.join(self.d, "m2.db"))
        db.migrate(c)
        Path(self.mig, "0900_bad.sql").write_text(
            "ALTER TABLE plans ADD COLUMN ok1 TEXT; INSERT INTO nonexistent VALUES(1);",
            encoding="utf-8"
        )
        with self.assertRaises(Exception):
            db.migrate(c, self.mig)
        self.assertEqual(db.schema_version(c), db.latest_version())
        self.assertFalse(c.in_transaction)
        with self.assertRaises(sqlite3.OperationalError):
            c.execute("SELECT ok1 FROM plans")
    def test_backup_restore_roundtrip(self):
        e = Env()
        try:
            pid = e.plan()
            aid = e.customer()
            orders.sell_at_cashier(
                e.conn, e.cfg, e.staff(), plan_id=pid, payment_method="cash", account_id=aid
            )
            info = backup.create(e.cfg, "manual", e.conn)
            self.assertTrue(os.path.exists(os.path.join(e.cfg.BACKUP_DIR, info["filename"])))
            self.assertEqual(
                oct(os.stat(os.path.join(e.cfg.BACKUP_DIR, info["filename"])).st_mode)[-3:], "600"
            )
            orders.sell_at_cashier(
                e.conn, e.cfg, e.staff(), plan_id=pid, payment_method="cash", account_id=aid
            )
            self.assertEqual(e.conn.execute("SELECT COUNT(*) n FROM orders").fetchone()["n"], 2)
            e.conn.close()
            res = backup.restore(e.cfg, os.path.join(e.cfg.BACKUP_DIR, info["filename"]))
            self.assertTrue(res["safety_backup"])
            e.conn = db.connect(e.cfg.DB_PATH)
            self.assertEqual(e.conn.execute("SELECT COUNT(*) n FROM orders").fetchone()["n"], 1)
            self.assertTrue(audit.verify_chain(e.conn)[0])
            # corrupted / tampered backup is refused
            p = os.path.join(e.cfg.BACKUP_DIR, info["filename"])
            data = bytearray(Path(p).read_bytes())
            data[2000] ^= 0xFF
            Path(p).write_bytes(data)
            with self.assertRaises(backup.BackupError):
                backup.restore(e.cfg, p)
            with open(os.path.join(self.d, "junk.db"), "wb") as f:
                f.write(b"not a database")
            with self.assertRaises(backup.BackupError):
                backup.restore(e.cfg, os.path.join(self.d, "junk.db"))
        finally:
            e.close()
    def test_old_backup_is_upgraded_on_restore(self):
        e = Env()
        try:
            info = backup.create(e.cfg, "manual", e.conn)
            Path(self.mig, "0900_x.sql").write_text(
                "ALTER TABLE plans ADD COLUMN badge TEXT;",
                encoding="utf-8"
            )
            e.conn.close()
            res = backup.restore(
                e.cfg, os.path.join(e.cfg.BACKUP_DIR, info["filename"]), extra_migrations=self.mig
            )
            self.assertEqual(res["migrations_applied"], ["0900_x.sql"])
        finally:
            e.conn = db.connect(e.cfg.DB_PATH)
            e.close()
    def test_retention(self):
        e = Env(BACKUP_KEEP="3")
        try:
            for i in range(6):
                e.clock.advance(60)
                backup.create(e.cfg, "manual")
            self.assertEqual(len(backup.list_backups(e.cfg)), 3)
        finally:
            e.close()

class TestHealthAndSecrets(unittest.TestCase):
    def test_health_components_and_transitions(self):
        # a copy of the backups outside the server is configured: without one the overall status is 'degraded'
        # on purpose (see tests/test_offsite_reminder.py), and this test is about routers and the database
        copy_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, copy_dir, True)
        e = Env(BACKUP_COPY_DIR=copy_dir)
        try:
            e.worker.tick(force=True)
            st, comps = health.overall(e.conn, e.cfg)
            self.assertEqual(comps["router:r1"]["status"], "ok")
            self.assertEqual(comps["database"]["status"], "ok")
            self.assertEqual(st, "ok")
            e.router.stop()
            e.pool.close()
            e.clock.advance(120)
            e.worker.tick(force=True)
            st, comps = health.overall(e.conn, e.cfg)
            self.assertEqual(comps["router:r1"]["status"], "down")
            self.assertEqual(st, "down")
            self.assertTrue(
                e.conn.execute(
                    "SELECT 1 FROM health_events WHERE component='router:r1' AND to_status='down'"
                ).fetchone()
            )
            e.clock.advance(health.worker_stale_after(e.cfg) + 1)
            st, comps = health.overall(e.conn, e.cfg)
            self.assertEqual(comps["worker"]["status"], "down", "stale worker heartbeat is reported")
            self.assertEqual(
                health.check_internet(type("C", (), {"INTERNET_PROBES": ["127.0.0.1:9"]})())[0], "down"
            )
        finally:
            e.close()
    def test_worker_is_down_at_the_exact_stale_threshold(self):
        e = Env(BACKUP_COPY_DIR=tempfile.mkdtemp())
        try:
            e.worker.tick(force=True)
            progress = health.worker_progress_at(e.conn, e.cfg)
            self.assertIsNotNone(progress)
            e.clock.t = progress + datetime.timedelta(seconds=health.worker_stale_after(e.cfg))
            _, comps = health.overall(e.conn, e.cfg)
            self.assertEqual(comps["worker"]["status"], "down")
        finally:
            e.close()

    def test_worker_missing_health_row_is_down_at_exact_stale_threshold(self):
        e = Env(BACKUP_COPY_DIR=tempfile.mkdtemp())
        try:
            e.worker.tick(force=True)
            progress = health.worker_progress_at(e.conn, e.cfg)
            self.assertIsNotNone(progress)
            e.conn.execute("DELETE FROM health_state WHERE component='worker'")
            e.clock.t = progress + datetime.timedelta(seconds=health.worker_stale_after(e.cfg))
            _, comps = health.overall(e.conn, e.cfg)
            self.assertEqual(comps["worker"]["status"], "down")
        finally:
            e.close()

    def test_secret_store(self):
        k = secrets_store.encrypt("0" * 43 + "=", "pw") if False else None
        from cryptography.fernet import Fernet
        key = Fernet.generate_key().decode()
        ref = secrets_store.encrypt(key, "pw")
        self.assertEqual(secrets_store.resolve(key, ref), "pw")
        with self.assertRaises(secrets_store.SecretError):
            secrets_store.resolve(Fernet.generate_key().decode(), ref)
        os.environ["WY_T"] = "envpw"
        self.assertEqual(secrets_store.resolve(key, "env:WY_T"), "envpw")
        with self.assertRaises(secrets_store.SecretError):
            secrets_store.resolve(key, "env:NOPE_NOT_SET")

class TestSecurityPrimitives(unittest.TestCase):
    def test_passwords(self):
        h = security.hash_password("correct horse battery")
        self.assertEqual(security.verify_password("correct horse battery", h), (True, False))
        self.assertFalse(security.verify_password("x", h)[0])
        self.assertNotEqual(h, security.hash_password("correct horse battery"))
        self.assertIsNotNone(security.password_problem("short", 12))
        self.assertIsNotNone(security.password_problem("aaaaaaaaaaaaaaaa", 12))
        self.assertIsNone(security.password_problem("a-decent-passphrase", 12))

class TestLegacyImport(unittest.TestCase):
    def test_import_from_v3_prototype_skips_demo_sales(self):
        d = tempfile.mkdtemp()
        old = sqlite3.connect(os.path.join(d, "old.db"))
        import hashlib
        h = lambda pw: (b"0123456789abcdef").hex() + "$" + hashlib.pbkdf2_hmac(
            "sha256", pw.encode(), b"0123456789abcdef", 310000
        ).hex()
        old.executescript("""CREATE TABLE users(id INTEGER PRIMARY KEY,name,phone,password_hash,role,active,failed_attempts,locked_until,created_at,must_change_password);
        CREATE TABLE plans(id INTEGER PRIMARY KEY,name,duration_minutes,data_mb,down_kbps,up_kbps,devices,price,active);
        CREATE TABLE entitlements(id INTEGER PRIMARY KEY,user_id,minutes_added,minutes_remaining,data_mb,data_remaining_mb,source,created_at,active_since,expires_at,status,last_tick);
        CREATE TABLE tokens(id INTEGER PRIMARY KEY,status);""")
        old.execute(
            "INSERT INTO users VALUES(1,'Boss','owner1',?,'owner',1,0,NULL,'x',0)", (h("old-owner-pass"),)
        )
        old.execute(
            "INSERT INTO users VALUES(2,'Cust','09121234567',?,'user',1,0,NULL,'x',0)", (h("old-cust-pass"),)
        )
        old.execute("INSERT INTO plans VALUES(1,'P',60,0,2048,512,1,10000.0,1)")
        old.execute(
            "INSERT INTO entitlements VALUES(1,2,60,45,0,0,'demo','x',NULL,'2027-01-01T00:00:00+00:00','ready',NULL)"
        )
        old.execute("INSERT INTO tokens VALUES(1,'unused')")
        old.commit()
        old.close()
        e = Env()
        try:
            cli.import_legacy(e.conn, e.cfg, os.path.join(d, "old.db"))
            self.assertEqual(
                e.conn.execute("SELECT COUNT(*) n FROM orders").fetchone()["n"],
                0,
                "demo sales never become real revenue"
            )
            st, acc = accounts.customer_login(e.conn, e.cfg, "09121234567", "old-cust-pass")
            self.assertEqual(st, "ok")
            self.assertTrue(
                e.conn.execute(
                    "SELECT password_hash FROM accounts"
                ).fetchone()["password_hash"].startswith("scrypt$"),
                "rehashed at login"
            )
            st, _ = accounts.staff_login(e.conn, e.cfg, "owner1", "old-owner-pass")
            self.assertEqual(st, "ok")
            self.assertEqual(credits.summary(e.conn, acc["id"])["time_left_s"], 45 * 60)
        finally:
            e.close()
            shutil.rmtree(d, ignore_errors=True)


class CafeTimezoneTests(unittest.TestCase):
    def test_timezone_helper_returns_configured_zone_info(self):
        cfg = _tz_SimpleNamespace(TIMEZONE="Asia/Tehran")
        zone = util.cafe_timezone(cfg)

        self.assertEqual(zone.key, "Asia/Tehran")
        self.assertEqual(
            _tz_datetime(2026, 12, 26, 12, tzinfo=_tz_timezone.utc).astimezone(zone).utcoffset().total_seconds(),
            3.5 * 60 * 60,
        )

    def test_invalid_timezone_is_not_silently_replaced(self):
        cfg = _tz_SimpleNamespace(TIMEZONE="Not/A_Real_Zone")
        with self.assertRaises(_tz_ZoneInfoNotFoundError):
            util.cafe_timezone(cfg)


if __name__ == "__main__":
    unittest.main()
