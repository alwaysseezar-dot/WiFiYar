"""Re-running the router wizard must not crash: the router script re-creates the API user with a NEW password and a new certificate,
so the existing router row has to be updated in place (same id) instead of failing on the UNIQUE router code."""
import os, unittest
from tests.support.web import WebEnv
from wifiyar import routers, secrets_store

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

    def test_update_of_unknown_router_fails_clearly(self):
        with self.assertRaises(ValueError):
            routers.update_router_connection(
                self.e.conn, self.e.cfg, "nope", host="1.2.3.4", username="u", password="p"
            )

    def test_cli_has_update_flag_and_wizard_uses_it(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.assertIn('"--update"', open(os.path.join(root, "wifiyar", "cli.py"), encoding="utf-8").read())
        self.assertIn(
            "--update", open(os.path.join(root, "windows", "Setup-Router.ps1"), encoding="ascii").read()
        )

if __name__ == "__main__":
    unittest.main()
