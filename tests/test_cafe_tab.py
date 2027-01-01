"""Café purchases on the customer's tab: priced from the menu, collected later, always in the ledger, never lost."""
import json, unittest
from tests.support.web import WebEnv
from wifiyar import util
from wifiyar.services import tab, ledger, shifts, accounts

class Base(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.e.add_staff("cash", "cashier")
        self.e.add_staff("mgr", "manager")
        self.e.add_staff("own", "owner")
        self.e.add_staff("dev", "developer")
        self.e.add_staff("sup", "support")
        self.tea = self.menu("چای", 20000)
        self.cake = self.menu("کیک", 45000)
        self.aid = self.e.customer("09121110000")
    def tearDown(self):
        self.e.close()
    def menu(self, name, price):
        return self.e.conn.execute(
            "INSERT INTO menu_items(name,category,price,created_at,updated_at) VALUES(?,?,?,?,?)",
            (name, "x", price, util.iso(), util.iso())
        ).lastrowid
    def staff(self, u):
        return self.e.conn.execute("SELECT * FROM staff WHERE username=?", (u,)).fetchone()
    def charge(self, items=None, **kw):
        return tab.create_charge(
            self.e.conn, self.e.cfg, account_id=self.aid, items=items, staff=self.staff("cash"), **kw
        )
    def ar(self):
        return sum(
            r["debit"] - r["credit"] for r in ledger.trial_balance(self.e.conn) if r["account"] == "1300"
        )
    def login(self, u):
        c = self.e.client()
        c.staff_login(u)
        return c

class TestTab(Base):
    def test_charge_snapshot_collect_fifo_and_ledger(self):
        c1, _ = self.charge([{"menu_id": self.tea, "qty": 2}, {"menu_id": self.cake, "qty": 1}])
        self.assertEqual(c1["amount"], 85000)
        self.e.conn.execute("UPDATE menu_items SET price=99999 WHERE id=?",
                            (self.tea,))                       # later price change must not touch recorded debt
        self.assertEqual(
            self.e.conn.execute("SELECT amount FROM charges WHERE id=?", (c1["id"],)).fetchone()["amount"],
            85000
        )
        c2, _ = self.charge(amount=15000, description="شیرینی")
        self.assertEqual(tab.balance(self.e.conn, self.aid), 100000)
        r = tab.collect(
            self.e.conn,
            self.e.cfg,
            account_id=self.aid,
            amount=90000,
            method="cash",
            staff=self.staff("cash")
        )
        self.assertEqual((r["remaining"], [a["amount"] for a in r["applied"]]), (10000, [85000, 5000]))
        st = {x["id"]: (x["status"], x["paid_amount"]) for x in self.e.conn.execute("SELECT * FROM charges")}
        self.assertEqual(st[c1["id"]], ("paid", 85000))
        self.assertEqual(st[c2["id"]], ("open", 5000))
        self.assertEqual(self.ar(), 10000, "ledger receivables == customer balance")
        tb = ledger.trial_balance(self.e.conn)
        self.assertEqual(sum(x["debit"] for x in tb), sum(x["credit"] for x in tb))
        with self.assertRaises(tab.TabError):
            tab.collect(
                self.e.conn,
                self.e.cfg,
                account_id=self.aid,
                amount=10001,
                method="cash",
                staff=self.staff("cash")
            )
        with self.assertRaises(tab.TabError):
            tab.collect(
                self.e.conn,
                self.e.cfg,
                account_id=self.aid,
                amount=0,
                method="cash",
                staff=self.staff("cash")
            )
        with self.assertRaises(tab.TabError):
            tab.collect(
                self.e.conn,
                self.e.cfg,
                account_id=self.aid,
                amount=1,
                method="bitcoin",
                staff=self.staff("cash")
            )

    def test_void_only_when_untouched_and_reverses_ledger(self):
        c, _ = self.charge(amount=30000, description="x")
        tab.void(self.e.conn, c["id"], "اشتباه", self.staff("mgr"))
        self.assertEqual((tab.balance(self.e.conn, self.aid), self.ar()), (0, 0))
        c2, _ = self.charge(amount=30000, description="y")
        tab.collect(
            self.e.conn, self.e.cfg, account_id=self.aid, amount=1000, method="pos", staff=self.staff("cash")
        )
        with self.assertRaises(tab.TabError):
            tab.void(self.e.conn, c2["id"], "late", self.staff("mgr"))
        with self.assertRaises(tab.TabError):
            tab.void(self.e.conn, c2["id"], "", self.staff("mgr"))

    def test_tab_limit_and_manager_override(self):
        self.e.conn.execute("INSERT INTO settings VALUES('tab_limit','100000',?, 't')", (util.iso(),))
        self.charge(amount=80000, description="a")
        with self.assertRaises(tab.TabError):
            self.charge(amount=30000, description="b")
        tab.create_charge(
            self.e.conn,
            self.e.cfg,
            account_id=self.aid,
            amount=30000,
            description="b",
            staff=self.staff("mgr"),
            allow_over_limit=True
        )
        self.assertEqual(tab.balance(self.e.conn, self.aid), 110000)

    def test_idempotent_charge_replay_and_conflict(self):
        a, c1 = self.charge(amount=5000, description="d", idem_key="k1", idem_scope="s")
        b, c2 = self.charge(amount=5000, description="d", idem_key="k1", idem_scope="s")
        self.assertEqual((a["id"] == b["id"], c1, c2), (True, True, False))
        self.assertEqual(tab.balance(self.e.conn, self.aid), 5000)
        with self.assertRaises(tab.TabError):
            self.charge(amount=6000, description="d", idem_key="k1", idem_scope="s")

    def test_collections_count_in_the_cashier_shift(self):
        self.charge(amount=70000, description="d")
        shifts.open_shift(self.e.conn, self.e.cfg, self.staff("cash"), 0)
        tab.collect(
            self.e.conn,
            self.e.cfg,
            account_id=self.aid,
            amount=50000,
            method="cash",
            staff=self.staff("cash")
        )
        cur = shifts.current(self.e.conn, self.staff("cash")["id"])
        self.assertEqual(cur["expected_cash"], 50000)
        row = shifts.close(self.e.conn, self.e.cfg, self.staff("cash"), 50000)
        self.assertEqual(row["difference"], 0)
        self.assertEqual(
            shifts.current(self.e.conn, self.staff("cash")["id"])["expected_cash"],
            0,
            "no open shift: nothing is counted twice"
        )

    def test_inactive_or_unknown_menu_item_refused(self):
        self.e.conn.execute("UPDATE menu_items SET active=0 WHERE id=?", (self.tea,))
        with self.assertRaises(tab.TabError):
            self.charge([{"menu_id": self.tea, "qty": 1}])
        with self.assertRaises(tab.TabError):
            self.charge([{"menu_id": 999, "qty": 1}])
        with self.assertRaises(tab.TabError):
            self.charge()

class TestTabPanelAndApi(Base):
    def test_cashier_flow_through_the_panel(self):
        c = self.login("cash")
        self.assertIn("بدهی و خرید کافه", c.get("/admin/tab").get_data(as_text=True))
        c.post("/admin/tab/new", {"phone": "09125559999", "name": "نو"}, page="/admin/tab")
        aid = self.e.conn.execute("SELECT id FROM accounts WHERE phone='09125559999'").fetchone()["id"]
        r = c.post(
            f"/admin/tab/{aid}/charge",
            {f"qty_{self.tea}": "2", f"qty_{self.cake}": "1", "idem": "z1"},
            page="/admin/tab"
        )
        self.assertEqual(r.status_code, 302)
        # double click
        c.post(
            f"/admin/tab/{aid}/charge",
            {f"qty_{self.tea}": "2", f"qty_{self.cake}": "1", "idem": "z1"},
            page="/admin/tab"
        )
        self.assertEqual(tab.balance(self.e.conn, aid), 85000)
        page = c.get(f"/admin/tab/{aid}").get_data(as_text=True)
        self.assertIn("85,000", page)
        c.post(f"/admin/tab/{aid}/collect", {"amount": "85000", "method": "pos"}, page="/admin/tab")
        self.assertEqual(tab.balance(self.e.conn, aid), 0)

    def test_receivables_total_is_exact_even_when_the_debtor_list_is_limited(self):
        for index, amount in enumerate((1000, 2000, 3000)):
            account_id = self.aid if index == 0 else self.e.customer(f"0912123456{index}")
            tab.create_charge(
                self.e.conn, self.e.cfg, account_id=account_id, amount=amount,
                description=f"debt {index}", staff=self.staff("cash")
            )
        rows, total_due = tab.receivables_summary(self.e.conn, limit=1)
        self.assertEqual(len(tab.receivables(self.e.conn, limit=1)), 1)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["due"], 3000)
        self.assertEqual(total_due, 6000)

    def test_rbac(self):
        for u, can_tab in (("cash", True), ("mgr", True), ("own", True), ("sup", False)):
            self.assertEqual(self.login(u).get("/admin/tab").status_code == 200, can_tab, u)
        ch, _ = self.charge(amount=1000, description="d")
        self.assertEqual(
            self.login("cash").post(
                f"/admin/charges/{ch['id']}/void", {"reason": "x"}, page="/admin/tab"
            ).status_code,
            403
        )
        self.assertEqual(
            self.login("sup").jpost(f"/api/v1/customers/{self.aid}/charges", {"amount": 5}).status_code, 403
        )
        self.assertEqual(self.login("cash").get("/admin/menu").status_code, 403)
        self.assertEqual(self.login("mgr").get("/admin/menu").status_code, 200)
        self.assertEqual(
            self.login("mgr").post(
                f"/admin/charges/{ch['id']}/void", {"reason": "x"}, page="/admin/tab"
            ).status_code,
            302
        )

    def test_developer_can_override_tab_limit_through_api(self):
        self.e.conn.execute("INSERT INTO settings VALUES('tab_limit','100000',?, 't')", (util.iso(),))
        dev = self.login("dev")
        path = f"/api/v1/customers/{self.aid}/charges"
        first = dev.jpost(
            path,
            {"amount": 80000, "description": "first charge"},
            headers={"Idempotency-Key": "developer-limit-1"},
        )
        self.assertEqual(first.status_code, 201, first.get_data(as_text=True))
        second = dev.jpost(
            path,
            {"amount": 30000, "description": "approved over-limit charge", "allow_over_limit": True},
            headers={"Idempotency-Key": "developer-limit-2"},
        )
        self.assertEqual(second.status_code, 201, second.get_data(as_text=True))
        self.assertEqual(tab.balance(self.e.conn, self.aid), 110000)

    def test_api_key_and_customer_views(self):
        o = self.login("own")
        key = o.jpost(
            "/api/v1/api-keys", {"name": "site", "scopes": ["tab:read", "tab:write", "customers:write"]}
        ).get_json()["data"]["api_key"]
        H = {"Authorization": f"Bearer {key}"}
        w = self.e.client()
        r = w.jpost(
            f"/api/v1/customers/{self.aid}/charges",
            {"amount": 12000, "description": "x"},
            headers={**H, "Idempotency-Key": "a1"}
        )
        self.assertEqual(r.status_code, 201)
        api_key_id = self.e.conn.execute("SELECT id FROM api_keys WHERE name='site'").fetchone()["id"]
        charge_id = r.get_json()["data"]["id"]
        self.assertIsNone(
            self.e.conn.execute("SELECT staff_id FROM charges WHERE id=?", (charge_id,)).fetchone()["staff_id"]
        )
        charge_actor = self.e.conn.execute(
            "SELECT actor_type,actor_id FROM audit_log WHERE action='charge.created' AND target_id=? ORDER BY id DESC LIMIT 1",
            (str(charge_id),)
        ).fetchone()
        self.assertEqual((charge_actor["actor_type"], charge_actor["actor_id"]), ("api_key", str(api_key_id)))
        denied_collect = w.jpost(
            f"/api/v1/customers/{self.aid}/collect",
            {"amount": 1000, "method": "cash"},
            headers=H
        )
        self.assertEqual(denied_collect.status_code, 403, denied_collect.get_data(as_text=True))
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) FROM charge_payments").fetchone()[0], 0)
        r2 = w.jpost(
            f"/api/v1/customers/{self.aid}/charges",
            {"amount": 12000, "description": "x"},
            headers={**H, "Idempotency-Key": "a1"}
        )
        self.assertEqual((r2.status_code, r2.get_json()["data"]["replayed"]), (200, True))
        self.assertEqual(
            w.get(f"/api/v1/customers/{self.aid}/tab", headers=H).get_json()["data"]["balance_due"], 12000
        )
        self.assertEqual(
            w.get("/api/v1/reports/sales", headers=H).status_code, 403, "key limited to tab scopes"
        )
        reg = w.jpost(
            "/api/v1/customers/register",
            {"name": "Site User", "phone": "09127776655", "password": "customer-pass-1"},
            headers=H
        ).get_json()["data"]
        tok = self.e.client().jpost(
            "/api/v1/customer/login", {"phone": "09127776655", "password": "customer-pass-1"}
        ).get_json()["data"]["access_token"]
        self.assertEqual(
            self.e.client().get(
                "/api/v1/customer/tab", headers={"Authorization": f"Bearer {tok}"}
            ).get_json()["data"]["balance_due"],
            0
        )
        tok2 = self.e.client().jpost(
            "/api/v1/customer/login", {"phone": "09121110000", "password": "customer-pass-1"}
        ).get_json()["data"]["access_token"]
        self.assertEqual(
            self.e.client().get(
                "/api/v1/customer/tab", headers={"Authorization": f"Bearer {tok2}"}
            ).get_json()["data"]["balance_due"],
            12000,
            "a customer sees only their own tab"
        )

    def test_customer_sees_debt_in_portal(self):
        self.charge(amount=33000, description="کیک")
        w = self.e.client()
        w.portal_entry()
        w.post("/portal/login", {"phone": "09121110000", "password": "customer-pass-1"})
        self.assertIn("33,000", w.get("/portal/account").get_data(as_text=True))

if __name__ == "__main__":
    unittest.main()
