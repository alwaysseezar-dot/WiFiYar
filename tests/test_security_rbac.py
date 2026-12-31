import json, re, unittest
from tests.support.web import WebEnv
from wifiyar import rbac, audit, security
from wifiyar.services import orders

ROLES = ("owner", "developer", "manager", "cashier", "support")
# Hand-written policy (independent of rbac.py): page -> roles that may open it.
PAGES = {
    "/admin/": ROLES,
    "/admin/pos": ("owner", "developer", "manager", "cashier"),
    "/admin/customers": ROLES,
    "/admin/sessions": ("owner", "developer", "manager", "support"),
    "/admin/orders": ("owner", "developer", "manager", "cashier"),
    "/admin/tokens": ROLES,
    "/admin/plans": ("owner", "developer", "manager", "cashier"),
    "/admin/reports": ("owner", "developer", "manager"),
    "/admin/routers": ("owner", "developer", "manager", "support"),
    "/admin/health": ("owner", "developer", "manager", "support"),
    "/admin/audit": ("owner", "developer", "manager"),
    "/admin/staff": ("owner", "developer"),
    "/admin/backups": ("owner", "developer"),
    "/admin/reports/export.csv": ("owner", "developer", "manager"),
}
API_GET = {
    "/api/v1/plans": ("owner", "developer", "manager", "cashier"),
    "/api/v1/customers": ROLES,
    "/api/v1/sessions": ("owner", "developer", "manager", "support"),
    "/api/v1/orders": ("owner", "developer", "manager", "cashier"),
    "/api/v1/tokens": ROLES,
    "/api/v1/reports/sales": ("owner", "developer", "manager"),
    "/api/v1/reports/usage": ("owner", "developer", "manager"),
    "/api/v1/reports/liability": ("owner", "developer", "manager"),
    "/api/v1/accounting/journal": ("owner", "developer", "manager"),
    "/api/v1/accounting/trial-balance": ("owner", "developer", "manager"),
    "/api/v1/routers": ("owner", "developer", "manager", "support"),
    "/api/v1/health": ("owner", "developer", "manager", "support"),
    "/api/v1/audit": ("owner", "developer", "manager"),
    "/api/v1/audit/verify": ("owner", "developer", "manager"),
    "/api/v1/staff": ("owner", "developer"),
    "/api/v1/api-keys": ("owner", "developer"),
    "/api/v1/backups": ("owner", "developer"),
    "/api/v1/webhooks": ("owner", "developer"),
    "/api/v1/me": ROLES,
}
class RBAC(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.e = WebEnv(gateway=False)
        cls.e.plan()
        cls.clients = {}
        for r in ROLES:
            cls.e.add_staff("u_" + r, r)
            c = cls.e.client()
            c.staff_login("u_" + r)
            cls.clients[r] = c
    @classmethod
    def tearDownClass(cls):
        cls.e.close()

    def test_every_admin_and_api_route_declares_protection(self):
        app = self.e.app
        missing = []
        for rule in app.url_map.iter_rules():
            if rule.rule.startswith(("/admin", "/api/v1")):
                fn = app.view_functions[rule.endpoint]
                if not hasattr(fn, "_kind"):
                    missing.append(rule.rule)
        self.assertEqual(missing, [], "unprotected routes")
        public = sorted(
            r.rule for r in app.url_map.iter_rules()
            if r.rule.startswith(("/admin", "/api/v1"))
            and app.view_functions[r.endpoint]._kind in ("public",)
            or (
                r.rule.startswith("/api/v1")
                and getattr(app.view_functions[r.endpoint], "_public", False)
            )
        )
        self.assertEqual(
            set(public),
            {
                "/admin/login", "/admin/logout", "/api/v1/csrf",
                "/api/v1/auth/login", "/api/v1/auth/logout",
                "/api/v1/public/plans", "/api/v1/public/config",
                "/api/v1/public/availability",
                "/api/v1/public/availability/summary", "/api/v1/public/quote",
                "/api/v1/public/reservations",
                "/api/v1/public/reservations/<public_id>",
                "/api/v1/public/reservations/<public_id>/cancel",
                "/api/v1/public/reservations/<public_id>/pay",
                "/api/v1/public/day", "/api/v1/public/login",
                "/api/v1/public/register", "/api/v1/public/service-calls",
                "/api/v1/customer/login",
            },
        )

    def test_admin_page_matrix(self):
        for path, allowed in PAGES.items():
            for role in ROLES:
                code = self.clients[role].get(path).status_code
                self.assertEqual(code == 200, role in allowed, f"{role} GET {path} -> {code}")
                if role not in allowed:
                    self.assertEqual(code, 403)

    def test_api_matrix(self):
        for path, allowed in API_GET.items():
            for role in ROLES:
                code = self.clients[role].get(path).status_code
                self.assertEqual(code == 200, role in allowed, f"{role} GET {path} -> {code}")
                if role not in allowed:
                    self.assertEqual(code, 403)

    def test_developer_is_not_forced_to_use_2fa_by_default(self):
        cfg = self.e.app.extensions["wy"].cfg
        original_required_roles = cfg.REQUIRE_2FA_ROLES
        try:
            cfg.REQUIRE_2FA_ROLES = ["owner", "manager"]
            developer = self.clients["developer"]
            self.assertEqual(developer.get("/admin/staff").status_code, 200)
            self.assertEqual(developer.get("/api/v1/me").status_code, 200)
            self.assertIn("توسعه‌دهنده", developer.get("/admin/staff").get_data(as_text=True))
        finally:
            cfg.REQUIRE_2FA_ROLES = original_required_roles

    def test_write_actions_by_role(self):
        pid = self.e.conn.execute("SELECT id FROM plans").fetchone()["id"]
        o, _, _ = orders.sell_at_cashier(
            self.e.conn,
            self.e.cfg,
            self.e.staff(),
            plan_id=pid,
            payment_method="cash",
            account_id=self.e.customer("09120007777")
        )
        k = lambda r: self.clients[r]
        # correcting a sale needs sales.correct (not support); the old refund route is gone for everyone
        self.assertEqual(
            k("support").jpost(f"/api/v1/orders/{o['id']}/correct", {"reason": "x"}).status_code, 403
        )
        # Developer has the same unrestricted sale-correction authority as owner/manager.
        self.assertEqual(
            k("developer").jpost(
                f"/api/v1/orders/{o['id']}/correct", {"reason": "developer correction"}
            ).status_code,
            201,
        )
        for r in ("cashier", "support"):
            self.assertEqual(k(r).jpost(f"/api/v1/orders/{o['id']}/refund", {"reason": "x"}).status_code, 404)
        # plans, routers, staff, api keys, backups
        for r in ("cashier", "support"):
            self.assertEqual(
                k(r).jpost(
                    "/api/v1/plans",
                    {"code": "zz", "name": "z", "price": 1, "time_seconds": 60, "down_kbps": 1, "up_kbps": 1}
                ).status_code,
                403
            )
        for r in ("manager", "cashier", "support"):
            self.assertEqual(
                k(r).jpost(
                    "/api/v1/staff",
                    {"username": "x" + r, "name": "x", "role": "owner", "password": "a-very-long-passphrase"}
                ).status_code,
                403
            )
            self.assertEqual(
                k(r).jpost("/api/v1/api-keys", {"name": "k", "scopes": ["plans:read"]}).status_code, 403
            )
            self.assertEqual(k(r).jpost("/api/v1/backups").status_code, 403)
            self.assertEqual(
                k(r).jpost(
                    "/api/v1/routers",
                    {"branch_id": 1, "code": "rx", "name": "x", "host": "h", "username": "u", "password": "p"}
                ).status_code,
                403
            )
        # sell: cashier yes, support no ; manager can't adjust credit? (manager can) ; cashier cannot adjust
        # credit
        self.assertEqual(
            k("support").jpost(
                "/api/v1/sales",
                {"plan_id": pid, "phone": "09120009999", "payment_method": "cash"},
                headers={"Idempotency-Key": "a"}
            ).status_code,
            403
        )
        self.assertEqual(
            k("cashier").jpost(
                "/api/v1/sales",
                {"plan_id": pid, "phone": "09120009999", "payment_method": "cash"},
                headers={"Idempotency-Key": "b"}
            ).status_code,
            201
        )
        self.assertEqual(
            k("cashier").jpost("/api/v1/customers/1/credit", {"plan_id": pid, "note": "n"}).status_code, 403
        )
        self.assertEqual(k("support").jpost("/api/v1/customers/1/kick", {}).status_code, 200)
        self.assertEqual(k("cashier").jpost("/api/v1/customers/1/kick", {}).status_code, 403)
        self.assertEqual(
            k("support").jpost("/api/v1/customers/1/status", {"status": "suspended"}).status_code, 403
        )
        # HTML POSTs enforce too (not just hidden buttons)
        for r in ("cashier", "support"):
            self.assertEqual(
                k(r).post(
                    "/admin/plans",
                    {
                        "code": "q1",
                        "name": "q",
                        "price": "1",
                        "time_minutes": "5",
                        "down_kbps": "1",
                        "up_kbps": "1"
                    },
                    page="/admin/"
                ).status_code,
                403
            )
        self.assertEqual(
            k("manager").post(
                "/admin/staff",
                {"username": "evil", "name": "e", "role": "owner", "password": "a-very-long-passphrase"},
                page="/admin/"
            ).status_code,
            403
        )
        # Developer can create a separately auditable staff account.
        staff_page = k("developer").get("/admin/staff")
        self.assertEqual(staff_page.status_code, 200)
        self.assertIn("value=\"developer\">توسعه‌دهنده", staff_page.get_data(as_text=True))
        created = k("developer").post(
            "/admin/staff",
            {
                "username": "created_by_dev",
                "name": "Developer-created staff",
                "role": "developer",
                "password": "another-long-passphrase",
            },
            page="/admin/staff",
        )
        self.assertEqual(created.status_code, 302)
        self.assertEqual(
            self.e.conn.execute(
                "SELECT role FROM staff WHERE username='created_by_dev'"
            ).fetchone()["role"],
            "developer",
        )
        # cashier sees only own sales
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) n FROM orders WHERE staff_id IS NOT NULL"
            ).fetchone()["n"] >= 2,
            True
        )
        mine = k("cashier").get("/api/v1/orders").get_json()["data"]
        self.assertTrue(
            all(
                x["staff_id"] == self.e.conn.execute(
                    "SELECT id FROM staff WHERE username='u_cashier'"
                ).fetchone()["id"] for x in mine
            )
        )
        self.assertIn("sales.refund", sorted(rbac.ROLES["manager"]))
        self.assertNotIn("sales.refund", rbac.ROLES["cashier"])



    def test_full_role_matrix_matches_reviewed_grants(self):
        expected = {
            "manager": {
                "dashboard.view", "plans.view", "plans.manage", "discounts.manage",
                "sales.create", "sales.view", "sales.view_all", "sales.refund", "sales.correct",
                "wallet.payout", "tokens.view", "tokens.revoke", "customers.view", "customers.manage",
                "customers.reset_password", "credit.adjust", "sessions.view", "sessions.kick",
                "devices.manage", "reports.view", "reports.export", "accounting.view", "accounting.export",
                "audit.view", "routers.view", "health.view", "shifts.close", "shifts.view_all", "shifts.manage",
                "tab.manage", "tab.void", "menu.manage", "reservations.view", "reservations.manage",
                "resources.manage", "settings.manage", "accounting.manage", "queue.manage", "food.cancel",
                "wallet.adjust", "seats.manage", "seats.cancel", "payments.review"
            },
            "cashier": {
                "sales.correct", "wallet.payout", "dashboard.view", "plans.view", "sales.create",
                "sales.view", "tokens.view", "customers.view", "shifts.close", "tab.manage",
                "reservations.view", "reservations.manage", "queue.manage", "seats.manage"
            },
            "support": {
                "dashboard.view", "customers.view", "customers.reset_password", "sessions.view",
                "sessions.kick", "devices.manage", "tokens.view", "routers.view", "health.view",
                "reservations.view"
            },
        }
        for role, grants in expected.items():
            self.assertEqual(rbac.ROLES[role], grants, f"reviewed permission drift for {role}")
        self.assertEqual(rbac.ROLES["owner"], rbac.PERMS)
        self.assertEqual(rbac.ROLES["developer"], rbac.PERMS)

    def test_sensitive_role_boundaries_are_explicit(self):
        owner_only = {"staff.manage", "backup.manage", "api_keys.manage", "webhooks.manage", "routers.manage"}
        self.assertEqual(rbac.ROLES["owner"], rbac.PERMS)
        self.assertEqual(rbac.ROLES["developer"], rbac.PERMS)
        for role in ("manager", "cashier", "support"):
            self.assertFalse(owner_only & rbac.ROLES[role], role)

        manager_only = {
            "plans.manage", "customers.manage", "credit.adjust", "sales.refund",
            "wallet.adjust", "settings.manage", "accounting.manage", "shifts.manage"
        }
        for role in ("cashier", "support"):
            self.assertFalse(manager_only & rbac.ROLES[role], role)

        # These operational powers are intentional and must remain visible during owner review.
        self.assertTrue(
            {"sales.create", "sales.correct", "wallet.payout", "reservations.manage", "seats.manage"}
            <= rbac.ROLES["cashier"]
        )
        self.assertTrue(
            {"customers.reset_password", "sessions.kick", "devices.manage"} <= rbac.ROLES["support"]
        )
        support_financial = {
            "sales.create", "sales.refund", "wallet.payout", "credit.adjust", "wallet.adjust"
        }
        self.assertFalse(support_financial & rbac.ROLES["support"])
        self.assertTrue(rbac.SCOPES)
        self.assertNotIn("*", rbac.SCOPES)

    def test_anonymous_and_customer_cannot_reach_admin_or_staff_api(self):
        a = self.e.client()
        for p in PAGES:
            self.assertEqual(a.get(p).status_code, 302, p)
            self.assertIn("/admin/login", a.get(p).headers["Location"])
        for p in API_GET:
            self.assertEqual(a.get(p).status_code, 401, p)
        c = self.e.client()
        c.portal_entry()
        c.post(
            "/portal/register",
            {
                "username": "rbac-customer", "name": "N",
                "phone": "09125550000", "password": "customer-pass-1"
            }
        )
        for p in list(PAGES)[:5]:
            self.assertEqual(c.get(p).status_code, 302, "customer cookie must not open admin")
        r = c.jpost("/api/v1/auth/login", {"username": "u_owner", "password": "bad"})
        self.assertEqual(r.status_code, 401)
        tok = c.jpost(
            "/api/v1/customer/login", {"username": "rbac-customer", "password": "customer-pass-1"}
        ).get_json()["data"]["access_token"]
        b = self.e.client()
        for p in (
            "/api/v1/customers", "/api/v1/orders", "/api/v1/reports/sales", "/api/v1/accounting/journal"
        ):
            self.assertEqual(b.get(p, headers={"Authorization": f"Bearer {tok}"}).status_code, 403, p)
        self.assertEqual(
            b.get("/api/v1/customer/credit", headers={"Authorization": f"Bearer {tok}"}).status_code, 200
        )
        self.assertEqual(
            b.get("/api/v1/customers", headers={"Authorization": "Bearer garbage"}).status_code, 401
        )

class Hardening(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.e.add_staff("own", "owner")
        self.e.plan()
    def tearDown(self):
        self.e.close()

    def test_csrf_enforced(self):
        w = self.e.client()
        w.staff_login("own")
        self.assertEqual(w.c.post("/admin/logout").status_code, 403)
        self.assertEqual(w.c.post("/admin/logout", data={"csrf_token": "0" * 64}).status_code, 403)
        self.assertEqual(
            w.c.post("/api/v1/plans", data="{}", content_type="application/json").status_code, 403
        )
        self.assertEqual(
            w.c.post(
                "/admin/logout",
                data={"csrf_token": w.csrf("/admin/")},
                headers={"Origin": "http://evil.example"}
            ).status_code,
            403
        )
        self.assertEqual(
            self.e.client().c.post("/portal/login", data={"phone": "1", "password": "x"}).status_code,
            403,
            "login CSRF"
        )
        other = self.e.client()
        t_other = other.csrf("/admin/login")
        self.assertEqual(
            w.c.post("/admin/logout", data={"csrf_token": t_other}).status_code,
            403,
            "token from another session is useless"
        )

    def test_login_rate_limit_is_scoped_to_ip_and_username_pair(self):
        w = self.e.client()

        def attempt(ip, username, password):
            token = w.c.get(
                "/api/v1/csrf", environ_overrides={"REMOTE_ADDR": ip}
            ).get_json()["data"]["csrf_token"]
            return w.c.post(
                "/api/v1/auth/login",
                data=json.dumps({"username": username, "password": password}),
                content_type="application/json",
                headers={"X-CSRF-Token": token},
                environ_overrides={"REMOTE_ADDR": ip}
            )

        attacker_ip = "198.51.100.51"
        for i in range(10):
            self.assertEqual(attempt(attacker_ip, "own", f"wrong-{i}").status_code, 401)
        self.assertEqual(
            attempt(attacker_ip, "own", "a-very-long-passphrase").status_code, 429,
            "the same IP/username pair is throttled"
        )
        self.assertEqual(
            attempt("198.51.100.52", "own", "a-very-long-passphrase").status_code, 200,
            "a failed-login flood from another IP must not lock the staff account"
        )

        w2 = self.e.client()
        codes = [
            w2.jpost("/api/v1/auth/login", {"username": "nobody", "password": "x"}).status_code
            for _ in range(12)
        ]
        self.assertEqual(codes[-1], 429, "invented usernames receive the same pair-scoped throttle")
        self.assertIn(401, codes)

    def test_token_bruteforce_rate_limited(self):
        w = self.e.client()
        w.portal_entry()
        codes = [w.post("/portal/token-login", {"code": f"AAAA-BBBB-{i:04d}"}).status_code for i in range(13)]
        self.assertIn(429, codes)

    def test_session_lifecycle(self):
        w = self.e.client()
        before = w.c.get("/admin/login").headers.get("Set-Cookie", "")
        w.staff_login("own")
        old = w.c.get_cookie("wy_staff").value
        self.assertEqual(w.get("/admin/").status_code, 200)
        self.e.clock.advance(31 * 60)
        self.assertEqual(w.get("/admin/").status_code, 302, "idle timeout")
        w.staff_login("own")
        first = w.c.get_cookie("wy_staff").value
        self.assertNotEqual(first, old)
        w.jpost("/api/v1/auth/logout")
        self.assertEqual(w.get("/admin/").status_code, 302)
        w.c.set_cookie("wy_staff", first)
        self.assertEqual(w.get("/admin/").status_code, 302, "old cookie is dead server-side")
        w.staff_login("own")
        sid = self.e.add_staff("tmp", "cashier")
        t = self.e.client()
        t.staff_login("tmp")
        self.assertEqual(t.get("/admin/pos").status_code, 200)
        w.jpost(f"/api/v1/staff/{sid}/active", {"active": False})
        self.assertEqual(t.get("/admin/pos").status_code, 302, "deactivated staff is cut off immediately")
        self.assertEqual(
            t.jpost(
                "/api/v1/auth/login", {"username": "tmp", "password": "a-very-long-passphrase"}
            ).status_code,
            401
        )

    def test_password_change_revokes_sessions_and_forced_change(self):
        sid = self.e.add_staff("newbie", "cashier")
        self.e.conn.execute("UPDATE staff SET must_change_password=1 WHERE id=?", (sid,))
        w = self.e.client()
        w.staff_login("newbie")
        r = w.get("/admin/pos")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/admin/password", r.headers["Location"])
        self.assertEqual(w.get("/api/v1/plans").status_code, 403)
        r = w.post(
            "/admin/password", {"old": "a-very-long-passphrase", "new": "short"}, page="/admin/password"
        )
        self.assertIn("حداقل", r.get_data(as_text=True))
        w.post(
            "/admin/password",
            {"old": "a-very-long-passphrase", "new": "another-long-passphrase!"},
            page="/admin/password"
        )
        self.assertEqual(w.get("/admin/pos").status_code, 302)
        w.staff_login("newbie", "another-long-passphrase!")
        self.assertEqual(w.get("/admin/pos").status_code, 200)

    def test_cookie_flags_and_host_prefix(self):
        from wifiyar.web import create_app
        app = create_app(
            {"DB_PATH": self.e.cfg.DB_PATH, "SECRET_KEY": self.e.cfg.SECRET_KEY, "COOKIE_SECURE": "1"}, env={}
        )
        c = app.test_client()
        r = c.get("/admin/login", base_url="https://x.test")
        ck = r.headers.get_all("Set-Cookie")
        self.assertTrue(
            ck
            and all(
                "HttpOnly" in x
                and "Secure" in x
                and "SameSite=Lax" in x
                and x.startswith("__Host-") for x in ck
            ),
            ck
        )
        self.assertIn("max-age=31536000", r.headers.get("Strict-Transport-Security", "").lower())
        w = self.e.client()
        r = w.get("/admin/login")
        h = r.headers
        self.assertIn("frame-ancestors 'none'", h["Content-Security-Policy"])
        self.assertNotIn("unsafe-inline", h["Content-Security-Policy"])
        self.assertEqual(h["X-Frame-Options"], "DENY")
        self.assertEqual(h["X-Content-Type-Options"], "nosniff")

    def test_production_refuses_weak_config(self):
        from wifiyar.config import Config
        with self.assertRaises(RuntimeError):
            Config(env={"APP_ENV": "production"})
        with self.assertRaises(RuntimeError):
            Config(env={"APP_ENV": "production", "SECRET_KEY": "short", "MASTER_KEY": "x"})


    def test_production_rejects_the_development_secret_key_family(self):
        from cryptography.fernet import Fernet
        from wifiyar.config import Config
        with self.assertRaisesRegex(RuntimeError, "development key"):
            Config(env={
                "APP_ENV": "production",
                "SECRET_KEY": "dev-" + "x" * 64,
                "MASTER_KEY": Fernet.generate_key().decode()
            })

    def test_no_secret_leaves_the_backend(self):
        w = self.e.client()
        w.staff_login("own")
        pid = self.e.conn.execute("SELECT id FROM plans").fetchone()["id"]
        o, res, _ = orders.sell_at_cashier(
            self.e.conn,
            self.e.cfg,
            self.e.staff(self.e.conn.execute("SELECT id FROM staff WHERE username='own'").fetchone()["id"]),
            plan_id=pid,
            payment_method="cash",
            kind="token"
        )
        code = res["tokens"][0]["code"]
        self.e.worker.tick(force=True)
        w.jpost(
            "/api/v1/routers",
            {
                "branch_id": 1,
                "code": "r2",
                "name": "x",
                "host": "10.9.9.9",
                "username": "api",
                "password": "TOPSECRET-PW-123"
            }
        )
        bodies = []
        for p in list(PAGES) + list(API_GET) + [
            "/api/v1/tokens", "/api/v1/customers/1", "/api/v1/routers", "/api/v1/audit?limit=500"
        ]:
            r = w.get(p)
            if r.status_code == 200:
                bodies.append((p, r.get_data(as_text=True)))
        for p, b in bodies:
            for needle in (
                "s3cret",
                "TOPSECRET-PW-123",
                "secret_ref",
                "code_hash",
                "password_hash",
                "scrypt$",
                code,
                self.e.cfg.SECRET_KEY,
                self.e.cfg.MASTER_KEY
            ):
                self.assertNotIn(needle, b, f"{needle!r} leaked in {p}")
        dump = "\n".join(self.e.conn.iterdump())
        for needle in ("s3cret", "TOPSECRET-PW-123", code):
            self.assertNotIn(needle, dump, "plaintext secret/token stored in DB")
        r = self.e.conn.execute("SELECT secret_ref FROM routers").fetchone()["secret_ref"]
        self.assertTrue(r.startswith("enc:"))
        h = self.e.conn.execute("SELECT password_hash FROM staff").fetchone()["password_hash"]
        self.assertTrue(h.startswith("scrypt$"))

    def test_audit_covers_sensitive_actions_and_detects_tampering(self):
        w = self.e.client()
        w.staff_login("own")
        pid = self.e.conn.execute("SELECT id FROM plans").fetchone()["id"]
        w.jpost(
            "/api/v1/plans",
            {"code": "aud", "name": "A", "price": 5, "time_seconds": 60, "down_kbps": 1, "up_kbps": 1}
        )
        s = w.jpost(
            "/api/v1/sales",
            {"plan_id": pid, "phone": "09120002222", "payment_method": "cash"},
            headers={"Idempotency-Key": "z"}
        ).get_json()["data"]
        w.jpost(f"/api/v1/orders/{s['id']}/correct", {"reason": "audit test"})
        w.jpost("/api/v1/api-keys", {"name": "k", "scopes": ["plans:read"]})
        w.jpost("/api/v1/backups")
        w.jpost(
            "/api/v1/staff",
            {"username": "zed", "name": "z", "role": "cashier", "password": "a-very-long-passphrase"}
        )
        self.e.client().jpost("/api/v1/auth/login", {"username": "own", "password": "bad"})
        low = self.e.client()
        self.e.add_staff("lowly", "support")
        low.staff_login("lowly")
        low.jpost("/api/v1/plans", {})
        acts = {r["action"] for r in self.e.conn.execute("SELECT action FROM audit_log")}
        for a in (
            "staff.login",
            "staff.login_failed",
            "plan.created",
            "order.paid",
            "order.refunded",
            "api_key.created",
            "backup.created",
            "staff.created",
            "access.denied"
        ):
            self.assertIn(a, acts)
        ok, n = audit.verify_chain(self.e.conn)
        self.assertTrue(ok)
        with self.assertRaises(Exception):
            self.e.conn.execute("UPDATE audit_log SET action='x' WHERE id=1")
        with self.assertRaises(Exception):
            self.e.conn.execute("DELETE FROM audit_log")
        with self.assertRaises(Exception):
            self.e.conn.execute("UPDATE ledger_lines SET debit=1")
        d = self.e.conn.execute(
            "SELECT detail FROM audit_log WHERE action='api_key.created'"
        ).fetchone()["detail"]
        self.assertNotIn("wyk_", d)
        # attacker with raw DB access
        self.e.conn.execute("DROP TRIGGER trg_audit_noupdate")
        self.e.conn.execute("UPDATE audit_log SET detail='{\"amount\":1}' WHERE action='order.paid'")
        self.assertFalse(audit.verify_chain(self.e.conn)[0], "hash chain must expose the edit")

    def test_api_key_lifecycle(self):
        w = self.e.client()
        w.staff_login("own")
        k = w.jpost(
            "/api/v1/api-keys", {"name": "web", "scopes": ["plans:read"]}
        ).get_json()["data"]["api_key"]
        self.assertEqual(w.jpost("/api/v1/api-keys", {"name": "bad", "scopes": ["root"]}).status_code, 422)
        c = self.e.client()
        H = {"Authorization": f"Bearer {k}"}
        self.assertEqual(c.get("/api/v1/plans", headers=H).status_code, 200)
        self.assertEqual(c.get("/api/v1/orders", headers=H).status_code, 403)
        self.assertEqual(
            c.get("/api/v1/plans", headers={"Authorization": f"Bearer {k[:-3]}xyz"}).status_code, 401
        )
        self.assertNotIn(
            k.split(".")[1], self.e.conn.execute("SELECT secret_hash FROM api_keys").fetchone()["secret_hash"]
        )
        kid = self.e.conn.execute("SELECT id FROM api_keys").fetchone()["id"]
        w.jpost(f"/api/v1/api-keys/{kid}", method="delete")
        self.assertEqual(c.get("/api/v1/plans", headers=H).status_code, 401)

    def test_public_health_hides_internals(self):
        r = self.e.client().get("/health")
        self.assertEqual(set(r.get_json()), {"status"})

    def test_codebase_has_no_demo_payment_remnants(self):
        import pathlib
        bad = [
            p.name for p in pathlib.Path("wifiyar").rglob("*") if p.is_file()
            and p.suffix in (".py", ".html", ".sql")
            and re.search(
                r"demo_paid|recognized_demo|simulate_payment|fake_gateway", p.read_text(encoding="utf-8")
            )
        ]
        self.assertEqual(bad, [])

class RouterSecretRef(unittest.TestCase):
    def test_web_api_refuses_file_and_env_secret_references(self):
        e = WebEnv(gateway=False)
        e.add_staff("own", "owner")
        w = e.client()
        w.staff_login("own")
        try:
            for ref in ("file:/etc/passwd", "env:MASTER_KEY", "env:SECRET_KEY"):
                r = w.jpost(
                    "/api/v1/routers",
                    {
                        "branch_id": 1,
                        "code": "rz",
                        "name": "x",
                        "host": "10.9.9.9",
                        "username": "api",
                        "secret_ref": ref
                    }
                )
                self.assertEqual(r.status_code, 422, ref)
            self.assertIsNone(e.conn.execute("SELECT 1 FROM routers WHERE code='rz'").fetchone())
        finally:
            e.close()

if __name__ == "__main__":
    unittest.main()
