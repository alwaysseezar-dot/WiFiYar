import unittest
from tests.support.web import WebEnv
from wifiyar.services import orders

class TestTokenDeadline(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.pid = self.e.plan()
        self.e.router.add_host("aa:bb:cc:00:00:01", "10.5.0.10")
    def tearDown(self):
        self.e.close()
    def sell(self, **kw):
        return orders.sell_at_cashier(
            self.e.conn,
            self.e.cfg,
            self.e.staff(),
            plan_id=self.pid,
            payment_method="cash",
            kind="token",
            **kw
        )[1]["tokens"][0]["code"]

    def test_token_unusable_after_deadline_and_marked_expired(self):
        code = self.sell(redeem_days=7)
        self.e.clock.advance(6 * 86400)
        self.e.worker.tick()
        self.assertEqual(self.e.conn.execute("SELECT status FROM tokens").fetchone()["status"], "unused")
        self.e.clock.advance(2 * 86400)
        w = self.e.client()
        w.portal_entry()
        r = w.post("/portal/token-login", {"code": code})
        self.assertEqual(len(self.e.router.active), 0)
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM credit_grants").fetchone()["n"], 0)
        self.assertIn(
            "توکن نامعتبر است.",
            w.get("/portal/").get_data(as_text=True),
            "signed-out callers get one generic message (no code-state oracle); "
            "the precise reason stays in the audit log (token.redeem_failed)"
        )
        self.e.worker.tick()
        self.assertEqual(self.e.conn.execute("SELECT status FROM tokens").fetchone()["status"], "expired")

    def test_token_within_deadline_works_and_default_never_expires(self):
        a = self.sell(redeem_days=7)
        b = self.sell()
        self.e.clock.advance(5 * 86400)
        w = self.e.client()
        w.portal_entry()
        w.post("/portal/token-login", {"code": a})
        self.assertEqual(len(self.e.router.active), 1)
        self.e.clock.advance(400 * 86400)
        w2 = self.e.client()
        w2.portal_entry(mac="aa:bb:cc:00:00:02", ip="10.5.0.11")
        self.e.router.add_host("aa:bb:cc:00:00:02", "10.5.0.11")
        w2.post("/portal/token-login", {"code": b})
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM accounts").fetchone()["n"], 2)

    def test_api_and_validation(self):
        self.e.add_staff("c9", "cashier")
        c = self.e.client()
        c.staff_login("c9")
        r = c.jpost(
            "/api/v1/sales",
            {"plan_id": self.pid, "kind": "token", "payment_method": "cash", "redeem_days": 30},
            headers={"Idempotency-Key": "t1"}
        )
        self.assertEqual(r.status_code, 201)
        t = c.get("/api/v1/tokens").get_json()["data"][0]
        self.assertIsNotNone(t["redeem_by"])
        for bad in (0, -1, 99999):
            self.assertEqual(
                c.jpost(
                    "/api/v1/sales",
                    {"plan_id": self.pid, "kind": "token", "payment_method": "cash", "redeem_days": bad},
                    headers={"Idempotency-Key": f"b{bad}"}
                ).status_code,
                422
            )
        self.assertEqual(
            c.jpost(
                "/api/v1/sales",
                {"plan_id": self.pid, "phone": "09120001234", "payment_method": "cash", "redeem_days": 5},
                headers={"Idempotency-Key": "c1"}
            ).status_code,
            422,
            "redeem_days only for tokens"
        )
        page = c.get("/admin/tokens").get_data(as_text=True)
        self.assertIn("مهلت استفاده", page)

if __name__ == "__main__":
    unittest.main()
