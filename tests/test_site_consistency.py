"""One source of truth: pricing/policy changes from the panel, the website API or even raw SQL reach every consumer; accounts and money agree everywhere."""
import json, unittest
from tests.support.web import WebEnv
from wifiyar import util, settings
from wifiyar.services import tab, reservations as resv, ledger

class Base(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        [self.e.add_staff(u, r) for u, r in (("own", "owner"), ("mgr", "manager"), ("cash", "cashier"))]
        self.o = self.e.client()
        self.o.staff_login("own")
        self.pid = self.e.plan(name="یک ساعته", price=15000)
        self.key = self.o.jpost(
            "/api/v1/api-keys",
            {
                "name": "site",
                "scopes": [
                    "plans:write",
                    "settings:read",
                    "settings:write",
                    "customers:write",
                    "accounting:read",
                    "accounting:write",
                    "reservations:write",
                    "tab:write",
                    "tab:read"
                ]
            }
        ).get_json()["data"]["api_key"]
        self.H = {"Authorization": f"Bearer {self.key}"}
        self.site = self.e.client()
    def tearDown(self):
        self.e.close()
    def cfg(self, **kw):
        return self.site.get("/api/v1/public/config", **kw)
    def login(self, u):
        c = self.e.client()
        c.staff_login(u)
        return c

class TestConsistency(Base):
    def test_every_change_path_bumps_the_version_and_reaches_the_site(self):
        r = self.cfg()
        v0 = r.get_json()["data"]["version"]
        etag = r.headers["ETag"]
        self.assertEqual(self.cfg(headers={"If-None-Match": etag}).status_code, 304, "unchanged -> cacheable")
        self.assertEqual(r.get_json()["data"]["plans"][0]["price"], 15000)
        # 1) website changes price through the API key
        self.assertEqual(
            self.site.jpost(
                f"/api/v1/plans/{self.pid}", {"price": 18000}, method="patch", headers=self.H
            ).status_code,
            200
        )
        r1 = self.cfg(headers={"If-None-Match": etag})
        self.assertEqual(r1.status_code, 200)
        d1 = r1.get_json()["data"]
        self.assertEqual((d1["plans"][0]["price"], d1["version"] > v0), (18000, True))
        # 2) manager changes the plan in the panel -> website sees it, and so does the cashier's POS
        m = self.login("mgr")
        m.post(
            "/admin/plans",
            {
                "id": self.pid,
                "name": "یک ساعته",
                "price": "21000",
                "time_minutes": "60",
                "data_mb": "0",
                "validity_hours": "24",
                "down_kbps": "2048",
                "sell_cashier": "on",
                "sell_online": "on"
            },
            page="/admin/plans"
        )
        d2 = self.cfg().get_json()["data"]
        self.assertEqual((d2["plans"][0]["price"], d2["version"] > d1["version"]), (21000, True))
        self.assertIn("21,000", self.login("cash").get("/admin/pos").get_data(as_text=True))
        # 3) a script/importer writes straight to the database: triggers still notify everyone
        self.e.conn.execute("UPDATE plans SET price=22000 WHERE id=?", (self.pid,))
        d3 = self.cfg().get_json()["data"]
        self.assertEqual((d3["plans"][0]["price"], d3["version"] > d2["version"]), (22000, True))
        # 4) deactivating a plan removes it from the site immediately
        m.post(f"/admin/plans/{self.pid}/toggle", {}, page="/admin/plans")
        self.assertEqual(self.cfg().get_json()["data"]["plans"], [])

    def test_policy_edited_on_the_site_and_in_the_panel_is_one_set_of_rows(self):
        self.assertEqual(
            self.site.jpost(
                "/api/v1/settings",
                {"cancel_late_fee_percent": 25, "support_phone": "021-123"},
                method="put",
                headers=self.H
            ).status_code,
            200
        )
        page = self.login("mgr").get("/admin/settings").get_data(as_text=True)
        self.assertIn('value="25"', page)
        self.assertIn("021-123", page)
        m = self.login("mgr")
        m.post("/admin/settings",
               {"cancel_late_fee_percent": "40", "open_time": "09:00", "close_time": "22:00",
                "slot_minutes": "30", "min_slots": "2", "max_hours": "8", "max_days_ahead": "30",
                "hold_minutes": "60",
                "noshow_grace_minutes": "30", "noshow_fee_percent": "0",
                "tab_limit": "0", "support_phone": "021-123", "welcome_text": "", "reservation_enabled": "1"},
               page="/admin/settings")
        pol = self.cfg().get_json()["data"]["policies"]
        self.assertEqual((pol["open_time"], pol["close_time"]), ("09:00", "22:00"))
        self.assertNotIn("cancel_free_minutes", pol)
        self.assertNotIn("refund_text", pol)
        self.assertNotIn("cancel_late_fee_percent", pol, "cancellation-fee policy is private")
        values = self.site.get("/api/v1/settings", headers=self.H).get_json()["data"]["values"]
        self.assertNotIn("cancel_free_minutes", values)
        self.assertNotIn("refund_text", values)
        self.assertEqual(values["cancel_late_fee_percent"], 40)
        refreshed_page = m.get("/admin/settings").get_data(as_text=True)
        self.assertIn('value="40"', refreshed_page, "authorized managers can still edit the fee")
        self.assertNotIn("cancel_free_minutes", refreshed_page)
        self.assertNotIn("refund_text", refreshed_page)
        self.assertNotIn("tab_limit", pol, "private policy never leaves")

    def test_invalid_policy_is_rejected_atomically(self):
        v = settings.version(self.e.conn)
        for bad in (
            {"open_time": "25:00"},
            {"slot_minutes": "x"},
            {"open_time": "23:00", "close_time": "08:00"},
            {"cancel_late_fee_percent": 150},
            {"nope": 1},
            {"max_hours": 1, "min_slots": 10, "slot_minutes": 30}
        ):
            self.assertEqual(
                self.site.jpost(
                    "/api/v1/settings",
                    {**bad, "support_phone": "SHOULD-NOT-SAVE"},
                    method="put",
                    headers=self.H
                ).status_code,
                422,
                bad
            )
        self.assertEqual((settings.version(self.e.conn), settings.get(self.e.conn, "support_phone")), (v, ""))
        self.assertTrue(
            self.e.conn.execute("SELECT 1 FROM audit_log WHERE action='settings.changed'").fetchone() is None
        )

    def test_settings_access_control(self):
        self.assertEqual(self.login("cash").get("/admin/settings").status_code, 403)
        self.assertEqual(
            self.login("cash").jpost("/api/v1/settings", {"tab_limit": 1}, method="put").status_code, 403
        )
        self.assertEqual(self.login("mgr").get("/admin/settings").status_code, 200)
        ro = self.o.jpost(
            "/api/v1/api-keys", {"name": "ro", "scopes": ["settings:read"]}
        ).get_json()["data"]["api_key"]
        self.assertEqual(
            self.e.client().jpost(
                "/api/v1/settings", {"tab_limit": 5}, method="put", headers={"Authorization": f"Bearer {ro}"}
            ).status_code,
            403
        )

    def test_subscribers_are_told_once_per_change(self):
        self.e.cfg.WEBHOOK_PRIVATE_ALLOWLIST = ["127.0.0.1"]
        self.e.app.extensions["wy"].cfg.WEBHOOK_PRIVATE_ALLOWLIST = ["127.0.0.1"]
        created = self.o.jpost(
            "/api/v1/webhooks", {"name": "site", "url": "http://127.0.0.1:9/hook", "events": "config.changed"}
        )
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        self.e.worker.tick(force=True)
        n = lambda: self.e.conn.execute(
            "SELECT COUNT(*) n FROM webhook_outbox WHERE event_type='config.changed'"
        ).fetchone()["n"]
        self.assertEqual(n(), 0, "baseline is recorded silently")
        self.site.jpost(f"/api/v1/plans/{self.pid}", {"price": 1}, method="patch", headers=self.H)
        self.site.jpost("/api/v1/settings", {"tab_limit": 5}, method="put", headers=self.H)
        self.e.worker.tick(force=True)
        self.e.worker.tick(force=True)
        self.assertEqual(n(), 1, "two changes before one tick = one notification, never repeated")
        self.e.conn.execute("INSERT INTO menu_items(name,price,created_at,updated_at) VALUES('x',1,'t','t')")
        self.e.worker.tick(force=True)
        self.assertEqual(n(), 2)

    def test_menu_and_resources_appear_on_the_site(self):
        m = self.login("mgr")
        m.post(
            "/admin/menu",
            {"name": "لاته", "category": "نوشیدنی", "price": "75000", "active": "on"},
            page="/admin/menu"
        )
        m.post(
            "/admin/resources",
            {
                "name": "اتاق جلسه",
                "kind": "room",
                "capacity": "6",
                "price_per_hour": "200000",
                "active": "on"
            },
            page="/admin/resources"
        )
        d = self.cfg().get_json()["data"]
        self.assertEqual(
            (
                d["menu"][0]["name"],
                d["menu"][0]["price"],
                d["resources"][0]["name"],
                d["resources"][0]["capacity"]
            ),
            ("لاته", 75000, "اتاق جلسه", 6)
        )
        self.assertEqual(
            self.login("cash").post(
                "/admin/resources", {"name": "x", "price_per_hour": "1"}, page="/admin/"
            ).status_code,
            403
        )

class TestSharedAccounts(Base):
    def test_one_person_one_account_across_site_portal_cafe_and_internet(self):
        a = self.site.jpost(
            "/api/v1/customers/register",
            {"name": "سارا", "phone": "۰۹۱۲۱۲۳۴۵۶۷", "password": "customer-pass-1", "ext_ref": "site-77"},
            headers=self.H
        )
        self.assertEqual(a.status_code, 201)
        aid = a.get_json()["data"]["id"]
        b = self.site.jpost(
            "/api/v1/customers/register",
            {"name": "دیگری", "phone": "09121234567", "password": "hacked-pass-123"},
            headers=self.H
        )
        self.assertEqual(
            (b.status_code, b.get_json()["data"]["id"], b.get_json()["data"]["created"]), (200, aid, False)
        )
        row = self.e.conn.execute("SELECT * FROM accounts WHERE id=?", (aid,)).fetchone()
        self.assertEqual((row["source"], row["ext_ref"], row["name"]), ("site", "site-77", "سارا"))
        w = self.e.client()
        w.portal_entry()
        self.assertEqual(
            w.post("/portal/login", {"phone": "09121234567", "password": "customer-pass-1"}).status_code, 302
        )
        self.assertEqual(w.get("/portal/account").status_code, 200)
        self.assertEqual(
            self.e.client().post(
                "/portal/login", {"phone": "09121234567", "password": "hacked-pass-123"}
            ).status_code,
            302
        )
        self.site.jpost(
            f"/api/v1/customers/{aid}/charges", {"amount": 50000, "description": "کافه"}, headers=self.H
        )
        from wifiyar.services import orders
        orders.sell_at_cashier(
            self.e.conn,
            self.e.cfg,
            self.e.conn.execute("SELECT * FROM staff WHERE username='cash'").fetchone(),
            plan_id=self.pid,
            payment_method="cash",
            account_id=aid
        )
        tok = self.e.client().jpost(
            "/api/v1/customer/login", {"phone": "09121234567", "password": "customer-pass-1"}
        ).get_json()["data"]["access_token"]
        me = self.e.client().get(
            "/api/v1/customer/credit", headers={"Authorization": f"Bearer {tok}"}
        ).get_json()["data"]
        self.assertEqual((me["credit"]["time_left_s"], me["balance_due"]), (3600, 50000))
        self.assertTrue(
            self.e.conn.execute("SELECT 1 FROM audit_log WHERE action='customer.created'").fetchone()
        )
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM accounts").fetchone()["n"], 1)

    def test_bad_registrations_and_scope(self):
        for body in ({"phone": "123"}, {"phone": "09121234567", "password": "short"}, {}):
            self.assertEqual(
                self.site.jpost("/api/v1/customers/register", body, headers=self.H).status_code, 422, body
            )
        ro = self.o.jpost(
            "/api/v1/api-keys", {"name": "ro", "scopes": ["customers:read"]}
        ).get_json()["data"]["api_key"]
        self.assertEqual(
            self.e.client().jpost(
                "/api/v1/customers/register",
                {"phone": "09121234567"},
                headers={"Authorization": f"Bearer {ro}"}
            ).status_code,
            403
        )

class TestAccountingLinks(Base):
    def setUp(self):
        super().setUp()
        self.st = self.e.conn.execute("SELECT * FROM staff WHERE username='cash'").fetchone()
        self.a1 = self.e.customer("09121110001")
        self.a2 = self.e.customer("09121110002")
        self.e.conn.execute(
            "INSERT INTO menu_items(name,price,created_at,updated_at) VALUES('چای',20000,'t','t')"
        )
    def link(self, system, entity, eid, ref, c=None):
        return (c or self.site).jpost(
            f"/api/v1/links/{system}/{entity}/{eid}",
            {"ref": ref},
            method="put",
            headers=self.H if c is None else None
        )

    def test_link_lookup_conflict_and_scopes(self):
        self.assertEqual(self.link("hesabfa", "customer", self.a1, "C-001").status_code, 200)
        self.assertEqual(
            self.link("hesabfa", "customer", self.a1, "C-001B").status_code, 200, "re-link updates"
        )
        self.assertEqual(
            self.link("hesabfa", "customer", self.a2, "C-001B").status_code,
            409,
            "a ref identifies exactly one customer"
        )
        self.assertEqual(
            self.link("other", "customer", self.a2, "C-001B").status_code, 200, "per-system namespaces"
        )
        self.assertEqual(self.link("hesabfa", "customer", 9999, "X").status_code, 404)
        self.assertEqual(self.link("hesabfa", "bogus", 1, "X").status_code, 422)
        look = self.site.get("/api/v1/links/hesabfa/customer?ref=C-001B", headers=self.H).get_json()["data"]
        self.assertEqual(look, [{"entity_id": self.a1, "ref": "C-001B"}])
        self.assertEqual(
            self.login("cash").jpost(
                f"/api/v1/links/hesabfa/customer/{self.a1}", {"ref": "Z"}, method="put"
            ).status_code,
            403
        )
        ro = self.o.jpost(
            "/api/v1/api-keys", {"name": "ro", "scopes": ["accounting:read"]}
        ).get_json()["data"]["api_key"]
        self.assertEqual(self.link("hesabfa", "customer", self.a1, "Q", c=self.e.client()).status_code, 401)
        self.assertEqual(
            self.e.client().jpost(
                f"/api/v1/links/hesabfa/customer/{self.a1}",
                {"ref": "Q"},
                method="put",
                headers={"Authorization": f"Bearer {ro}"}
            ).status_code,
            403
        )

    def test_reconcile_reports_every_gap_then_closes_it(self):
        tab.create_charge(
            self.e.conn, self.e.cfg, account_id=self.a1, items=[{"menu_id": 1, "qty": 3}], staff=self.st
        )
        tab.create_charge(
            self.e.conn, self.e.cfg, account_id=self.a2, amount=10000, description="x", staff=self.st
        )
        from wifiyar.services import orders
        orders.sell_at_cashier(
            self.e.conn, self.e.cfg, self.st, plan_id=self.pid, payment_method="cash", account_id=self.a1
        )
        rec = lambda: self.site.get(
            "/api/v1/accounting/reconcile?system=hesabfa", headers=self.H
        ).get_json()["data"]
        r = rec()
        self.assertEqual(
            (
                r["customers_unlinked"],
                sorted(r["debtors_unlinked"]),
                r["receivables_total"],
                r["receivables_match_ledger"],
                r["balanced"]
            ),
            (2, [self.a1, self.a2], 70000, True, True)
        )
        self.assertEqual(r["journal_unacked"], 3)
        self.link("hesabfa", "customer", self.a1, "C1")
        self.link("hesabfa", "customer", self.a2, "C2")
        r = rec()
        self.assertEqual((r["customers_unlinked"], r["debtors_unlinked"]), (0, []))
        j = self.site.get("/api/v1/accounting/journal", headers=self.H).get_json()
        self.assertEqual([t["kind"] for t in j["data"]], ["charge", "charge", "sale"])
        for t in j["data"]:
            self.assertEqual(sum(l["debit"] for l in t["lines"]), sum(l["credit"] for l in t["lines"]))
        ack = lambda n: self.site.jpost(
            "/api/v1/accounting/ack", {"system": "hesabfa", "up_to_id": n}, headers=self.H
        )
        self.assertEqual(ack(2).get_json()["data"]["journal_acked_id"], 2)
        self.assertEqual(rec()["journal_unacked"], 1)
        self.assertEqual(ack(1).get_json()["data"]["journal_acked_id"], 2, "cursor never moves backwards")
        self.assertEqual(ack(99).status_code, 422, "cannot acknowledge entries that do not exist")
        self.assertEqual(ack(3).status_code, 200)
        self.assertEqual(rec()["journal_unacked"], 0)
        tab.collect(self.e.conn, self.e.cfg, account_id=self.a1, amount=60000, method="cash", staff=self.st)
        r = rec()
        self.assertEqual(
            (r["journal_unacked"], r["receivables_total"], r["receivables_match_ledger"]), (1, 10000, True)
        )

    def test_reservation_revenue_flows_to_the_journal(self):
        rid = self.e.conn.execute(
            "INSERT INTO resources(name,capacity,price_per_hour,created_at,updated_at) VALUES('m',1,30000,'t','t')"
        ).lastrowid
        from datetime import timedelta
        from zoneinfo import ZoneInfo
        d = (util.now().astimezone(ZoneInfo(self.e.cfg.TIMEZONE)).date() + timedelta(days=1)).isoformat()
        row, _ = resv.create(
            self.e.conn,
            self.e.cfg,
            account_id=self.a1,
            resource_id=rid,
            start=f"{d}T10:00",
            hours=2,
            source="cashier",
            staff=self.st
        )
        self.e.clock.t = util.parse(row["starts_at"])       # the guest arrives when the booking starts
        resv.decide(self.e.conn, self.e.cfg, row["id"], "check_in", staff=self.st)
        tb = {r["account"]: r for r in ledger.trial_balance(self.e.conn)}
        self.assertEqual((tb["4020"]["credit"], tb["1300"]["debit"]), (60000, 60000))

if __name__ == "__main__":
    unittest.main()
