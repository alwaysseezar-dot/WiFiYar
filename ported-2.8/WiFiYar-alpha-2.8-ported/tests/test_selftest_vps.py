"""R-105: the self-test knows it may be running on a VPS (https address, closed /admin, router behind a tunnel)."""
import json, os, unittest
from tests.test_selftest import Sim
from tests.support.env import Env
from wifiyar import selftest


class TestSelfTestOnAVps(unittest.TestCase):
    def setUp(self):
        self.e = Env(PUBLIC_BASE_URL="https://wifi.example.org")
        self.out = os.path.join(self.e.dir, "st")

    def tearDown(self):
        self.e.close()

    def run_vps(self, admin_code=403, tls=(True, "valid until x"), sections="0,2", interactive=False):
        sim = Sim(self.e)
        hooks = sim.hooks()
        hooks["http_get"] = lambda url, timeout=6: (admin_code if "/admin" in url else 200, url, "ok")
        hooks["tls_check"] = lambda host, port: tls
        hooks["local_ip"] = lambda h: "10.99.0.1"
        code, base = selftest.run(self.e.cfg, self.e.conn, outdir=self.out, vps=True, sections=sections,
                                  interactive=interactive, **hooks)
        with open(base + ".json", encoding="utf-8") as f:
            steps = json.load(f)["steps"]
        return {r["id"]: r["status"] for r in steps}

    def test_a_closed_panel_and_a_valid_certificate_are_fine_on_a_vps(self):
        st = self.run_vps()
        self.assertEqual(st["base_url"], "ok")
        self.assertEqual(st["tls"], "ok")
        self.assertEqual(st["http_admin"], "ok")
        self.assertEqual(st["offsite"], "warn")

    def test_an_open_panel_or_a_bad_certificate_is_reported(self):
        st = self.run_vps(admin_code=200, tls=(False, "SSLError"))
        self.assertEqual(st["http_admin"], "warn")
        self.assertEqual(st["tls"], "fail")

    def test_unplugging_the_modem_only_needs_the_tunnel_to_come_back(self):
        st = self.run_vps(sections="4", interactive=True)
        self.assertEqual(st["t4_wan_back"], "ok")
