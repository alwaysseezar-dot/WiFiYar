"""The panel must stay easy: one-tap token sale, plan editing without API, safe defaults."""
import re, unittest
from tests.support.web import WebEnv
from wifiyar.services import credits

class TestSimplePanel(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.pid = self.e.plan(name="یک ساعته", price=15000)
        self.e.add_staff("cash", "cashier")
        self.e.add_staff("own", "owner")
        self.e.add_staff("mg", "manager")
    def tearDown(self):
        self.e.close()

    def test_cashier_sells_a_token_with_plan_and_payment_only(self):
        c = self.e.client()
        c.staff_login("cash")
        html = c.get("/admin/pos").get_data(as_text=True)
        self.assertIn('name="plan_id"', html)
        self.assertEqual(len(re.findall(r'<input[^>]+type="radio"[^>]+name="plan_id"', html)), 1)
        r = c.post(
            "/admin/pos",
            {"plan_id": self.pid, "method": "cash", "kind": "token", "quantity": "1", "idem": "i1"},
            page="/admin/pos"
        )
        code = re.search(
            r'class="code">([A-Z0-9]{4}-[A-Z0-9]{4}(?:-[A-Z0-9]{4})?)<', r.get_data(as_text=True)
        )
        self.assertTrue(code, "printed code shown once")
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM tokens").fetchone()["n"], 1)
        r2 = c.post(
            "/admin/pos",
            {"plan_id": self.pid, "method": "pos", "kind": "credit", "phone": "09125550101", "idem": "i2"},
            page="/admin/pos"
        )
        self.assertEqual(credits.summary(self.e.conn, 1)["time_left_s"], 3600)
        r3 = c.post(
            "/admin/pos",
            {"plan_id": self.pid, "method": "cash", "kind": "credit", "phone": "", "idem": "i3"},
            page="/admin/pos"
        )
        self.assertIn("شماره تلفن معتبر نیست", r3.get_data(as_text=True))

    def test_portal_home_leads_with_the_token_box_and_hides_other_forms(self):
        h = self.e.client().get("/portal/").get_data(as_text=True)
        self.assertLess(h.index("token-login"), h.index("/portal/login"))
        self.assertEqual(h.count("<details"), 3, "login, reservation-code login, register: all folded")
        self.assertNotIn("<details open", h)

    def test_owner_edits_plan_from_the_panel_and_history_is_untouched(self):
        o = self.e.client()
        o.staff_login("own")
        page = o.get(f"/admin/plans?edit={self.pid}").get_data(as_text=True)
        self.assertIn("ویرایش بسته", page)
        self.assertIn('value="15000"', page)
        from wifiyar.services import orders
        orders.sell_at_cashier(
            self.e.conn,
            self.e.cfg,
            self.e.staff(),
            plan_id=self.pid,
            payment_method="cash",
            account_id=self.e.customer()
        )
        o.post(
            "/admin/plans",
            {
                "id": self.pid,
                "name": "یک ساعته ویژه",
                "price": "20000",
                "time_minutes": "90",
                "data_mb": "0",
                "validity_hours": "24",
                "down_kbps": "4096",
                "sell_cashier": "on"
            },
            page="/admin/plans"
        )
        p = self.e.conn.execute("SELECT * FROM plans").fetchone()
        self.assertEqual(
            (p["name"], p["price"], p["time_seconds"], p["down_kbps"], p["up_kbps"], p["sell_online"]),
            ("یک ساعته ویژه", 20000, 5400, 4096, 2048, 0)
        )
        self.assertEqual(
            self.e.conn.execute("SELECT time_total_s FROM credit_grants").fetchone()["time_total_s"],
            3600,
            "old purchases keep their terms"
        )
        # no code, no upload speed needed
        o.post(
            "/admin/plans",
            {
                "name": "ساده",
                "price": "5000",
                "time_minutes": "30",
                "down_kbps": "1024",
                "sell_cashier": "on"
            },
            page="/admin/plans"
        )
        n = self.e.conn.execute("SELECT * FROM plans WHERE name='ساده'").fetchone()
        self.assertTrue(n["code"].startswith("p"))
        self.assertEqual(n["up_kbps"], 512)

    def test_only_owner_manages_plans_branches_via_panel(self):
        for u in ("cash", "mg"):
            c = self.e.client()
            c.staff_login(u)
            if u == "cash":
                self.assertEqual(
                    c.post(
                        "/admin/plans", {"id": self.pid, "name": "x", "price": "1"}, page="/admin/"
                    ).status_code,
                    403
                )
            self.assertEqual(
                c.post("/admin/branches", {"code": "b2", "name": "B2"}, page="/admin/").status_code, 403
            )
        o = self.e.client()
        o.staff_login("own")
        o.post("/admin/branches", {"code": "b2", "name": "شعبه دو"}, page="/admin/routers")
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) n FROM branches WHERE code='b2'").fetchone()["n"], 1
        )
        o.post("/admin/branches", {"code": "b2", "name": "again"}, page="/admin/routers")
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM branches").fetchone()["n"], 2)

    def test_dashboard_shows_only_relevant_shortcuts(self):
        c = self.e.client()
        c.staff_login("cash")
        h = c.get("/admin/").get_data(as_text=True)
        quick = re.search(r'class="quick">(.*?)</div>', h, re.S).group(1)
        self.assertIn("/admin/pos", quick)
        self.assertNotIn("/admin/reports", quick)
        self.assertNotIn("/admin/sessions", quick)

if __name__ == "__main__":
    unittest.main()

class TestRouterButtons(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.e.add_staff("own", "owner")
        self.e.add_staff("sup", "support")
    def tearDown(self):
        self.e.close()
    def test_test_button_reports_success_failure_and_wrong_hotspot(self):
        o = self.e.client()
        o.staff_login("own")
        r = o.post("/admin/routers/1/test", {}, page="/admin/routers")
        self.assertEqual(r.status_code, 302)
        self.assertIn("اتصال موفق", o.get("/admin/routers").get_data(as_text=True))
        self.e.conn.execute("UPDATE routers SET hotspot_server='nope'")
        o.post("/admin/routers/1/test", {}, page="/admin/routers")
        self.assertIn("هات‌اسپاتی به نام", o.get("/admin/routers").get_data(as_text=True))
        self.e.router.stop()
        self.e.app.extensions["wy"].pool.close()
        o.post("/admin/routers/1/test", {}, page="/admin/routers")
        self.assertIn("اتصال برقرار نشد", o.get("/admin/routers").get_data(as_text=True))
        self.e.router.start()
    def test_login_mode_toggle_is_owner_only_and_audited(self):
        s = self.e.client()
        s.staff_login("sup")
        self.assertEqual(
            s.post("/admin/routers/1/login-mode", {"mode": "form"}, page="/admin/").status_code, 403
        )
        o = self.e.client()
        o.staff_login("own")
        o.post("/admin/routers/1/login-mode", {"mode": "form"}, page="/admin/routers")
        self.assertEqual(
            self.e.conn.execute("SELECT login_mode FROM routers").fetchone()["login_mode"], "form"
        )
        self.assertEqual(
            o.post("/admin/routers/1/login-mode", {"mode": "x"}, page="/admin/routers").status_code, 400
        )
        self.assertTrue(
            self.e.conn.execute("SELECT 1 FROM audit_log WHERE action='router.login_mode_changed'").fetchone()
        )

class TestCspSafeTemplates(unittest.TestCase):
    def test_no_inline_style_or_handler_anywhere(self):
        """The CSP forbids inline CSS/JS, so such markup silently does nothing in a real browser (it hid the quantity boxes once)."""
        import glob
        for f in glob.glob("wifiyar/web/templates/**/*.html", recursive=True):
            s = open(f, encoding="utf-8").read()
            self.assertIsNone(re.search(r'\sstyle="', s), f"inline style in {f}")
            self.assertIsNone(
                re.search(r'\son(click|change|submit|load|input)="', s), f"inline handler in {f}"
            )
            self.assertIsNone(re.search(r"<script(?![^>]*\ssrc=)", s), f"inline <script> in {f}")

class TestLocalTimesOnBoard(unittest.TestCase):
    def test_reservation_board_shows_local_start_and_end(self):
        from datetime import timedelta
        from zoneinfo import ZoneInfo
        from wifiyar import util
        from wifiyar.services import reservations as resv
        e = WebEnv(gateway=False)
        try:
            e.add_staff("cash", "cashier")
            rid = e.conn.execute(
                "INSERT INTO resources(name,capacity,price_per_hour,created_at,updated_at) VALUES('m',1,1000,'t','t')"
            ).lastrowid
            aid = e.customer()
            d = (util.now().astimezone(ZoneInfo(e.cfg.TIMEZONE)).date() + timedelta(days=1)).isoformat()
            resv.create(
                e.conn, e.cfg, account_id=aid, resource_id=rid, start=f"{d}T10:00", hours=2, source="site"
            )
            c = e.client()
            c.staff_login("cash")
            h = c.get("/admin/reservations").get_data(as_text=True)
            self.assertIn("10:00", h)
            self.assertIn("12:00", h)
            self.assertNotIn("(UTC)", h)
        finally:
            e.close()
