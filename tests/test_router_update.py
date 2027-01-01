"""Re-running the router wizard must not crash: the router script re-creates the API user with a NEW password and a new certificate,
so the existing router row has to be updated in place (same id) instead of failing on the UNIQUE router code."""
import os, unittest
from tests.support.web import WebEnv
from wifiyar import routers, secrets_store
from wifiyar.routeros.api import RouterOSConnectionError

class TestRouterUpdate(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.bid = self.e.conn.execute("SELECT id FROM branches ORDER BY id").fetchone()["id"]
    def tearDown(self):
        self.e.close()

    def make(self):
        return routers.create_router(self.e.conn, self.e.cfg, branch_id=self.bid, code="main", name="main",
            host="192.168.88.1", username="wifiyar",
                                     password="old-password", tls_fingerprint="aa" * 32)

    def test_update_replaces_connection_but_keeps_identity(self):
        rid = self.make()
        before = self.e.conn.execute("SELECT COUNT(*) c FROM routers").fetchone()["c"]
        rid2 = routers.update_router_connection(
            self.e.conn,
            self.e.cfg,
            "main",
            host="192.168.88.2",
            username="wifiyar",
            password="new-password",
            tls_fingerprint="bb" * 32
        )
        self.assertEqual(rid, rid2)
        r = self.e.conn.execute("SELECT * FROM routers WHERE code='main'").fetchone()
        self.assertEqual((r["host"], r["tls_fingerprint"]), ("192.168.88.2", "bb" * 32))
        self.assertTrue(r["secret_ref"].startswith("enc:"))
        self.assertEqual(secrets_store.resolve(self.e.cfg.MASTER_KEY, r["secret_ref"]), "new-password")
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) c FROM routers").fetchone()["c"], before)   # updated in place, no new row
        self.assertTrue(
            self.e.conn.execute("SELECT 1 FROM audit_log WHERE action='router.connection_updated'").fetchone()
        )

    def test_adapter_pool_rebuilds_cached_transport_after_db_connection_update(self):
        created = []

        class FakeAdapter:
            def __init__(self, router):
                self.host = router["host"]
                self.closed = False
            def close(self):
                self.closed = True

        def factory(cfg, router):
            adapter = FakeAdapter(router)
            created.append(adapter)
            return adapter

        pool = routers.AdapterPool(self.e.cfg, factory)
        try:
            old_row = self.e.conn.execute("SELECT * FROM routers WHERE id=?", (self.e.router_id,)).fetchone()
            first = pool.get(old_row)
            routers.update_router_connection(
                self.e.conn, self.e.cfg, "r1", host="192.168.88.44", username="wifiyar",
                password="rotated-password", tls_fingerprint="cc" * 32
            )
            new_row = self.e.conn.execute("SELECT * FROM routers WHERE id=?", (self.e.router_id,)).fetchone()
            second = pool.get(new_row)
            self.assertIsNot(first, second)
            self.assertTrue(first.closed)
            self.assertEqual(second.host, "192.168.88.44")
            self.assertIs(pool.get(new_row), second)
            self.assertEqual(len(created), 2)
        finally:
            pool.close()
        self.assertTrue(second.closed)

    def test_update_of_unknown_router_fails_clearly(self):
        with self.assertRaises(ValueError):
            routers.update_router_connection(
                self.e.conn, self.e.cfg, "nope", host="1.2.3.4", username="u", password="p"
            )

    def test_production_rejects_plain_router_on_create_update_and_adapter_build(self):
        self.e.cfg.PRODUCTION = True
        existing = self.e.conn.execute("SELECT * FROM routers WHERE id=?", (self.e.router_id,)).fetchone()
        with self.assertRaisesRegex(RouterOSConnectionError, "TLS"):
            routers.build_adapter(self.e.cfg, existing)
        with self.assertRaisesRegex(ValueError, "TLS"):
            routers.update_router_connection(
                self.e.conn, self.e.cfg, "r1", host="192.168.88.2", username="api",
                password="new-password", use_tls=False
            )
        before = self.e.conn.execute("SELECT COUNT(*) n FROM routers").fetchone()["n"]
        with self.assertRaisesRegex(ValueError, "TLS"):
            routers.create_router(
                self.e.conn, self.e.cfg, branch_id=self.bid, code="plain-prod", name="plain",
                host="192.168.88.3", username="api", password="secret", use_tls=False
            )
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM routers").fetchone()["n"], before)

    def test_production_requires_certificate_validation_or_a_pin(self):
        self.e.cfg.PRODUCTION = True
        with self.assertRaisesRegex(ValueError, "certificate"):
            routers.create_router(
                self.e.conn, self.e.cfg, branch_id=self.bid, code="unverified", name="unverified",
                host="192.168.88.3", username="api", password="secret",
                use_tls=True, tls_verify=False
            )
        rid = routers.create_router(
            self.e.conn, self.e.cfg, branch_id=self.bid, code="pinned", name="pinned",
            host="192.168.88.4", username="api", password="secret",
            use_tls=True, tls_verify=False, tls_fingerprint="ab" * 32
        )
        self.assertEqual(
            self.e.conn.execute("SELECT tls_verify FROM routers WHERE id=?", (rid,)).fetchone()["tls_verify"],
            0
        )
        with self.assertRaisesRegex(ValueError, "certificate"):
            routers.update_router_connection(
                self.e.conn, self.e.cfg, "pinned", host="192.168.88.5", username="api",
                password="new-secret", use_tls=True, tls_verify=False
            )
        routers.update_router_connection(
            self.e.conn, self.e.cfg, "pinned", host="192.168.88.5", username="api",
            password="new-secret", use_tls=True, tls_verify=False, tls_fingerprint="cd" * 32
        )
        row = self.e.conn.execute("SELECT * FROM routers WHERE code='pinned'").fetchone()
        self.assertEqual((row["tls_verify"], row["tls_fingerprint"]), (0, "cd" * 32))

    def test_cli_has_update_flag_and_wizard_uses_it(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.assertIn('"--update"', open(os.path.join(root, "wifiyar", "cli.py"), encoding="utf-8").read())
        self.assertIn(
            "--update", open(os.path.join(root, "windows", "Setup-Router.ps1"), encoding="ascii").read()
        )

if __name__ == "__main__":
    unittest.main()
