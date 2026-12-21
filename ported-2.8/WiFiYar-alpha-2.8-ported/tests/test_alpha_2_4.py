"""alpha-2.4: the findings of REVIEW_2026-12-18_alpha-2.3_Claude.md.

R-001 the public reservation API is NAT-safe; R-002 money taken at the counter checks the shift and writes under one
lock; R-201 a deliberate SECRET_KEY change can be accepted; R-204 withdrawal history and the reason shown to the
customer; R-205 the plan number of a correction must be a whole number, the load test judges the website steps.
"""
import ast, contextlib, glob, io, os, tempfile, unittest, uuid
from datetime import date, timedelta
from unittest import mock

from tests.support.web import WebEnv
from tests.test_order_refund_status import Base as RefundBase
from tests.test_site_public_api import Base as SiteBase
from tests.test_wallet import Base as WalletBase
from tools import load_test, review_probes
from wifiyar import cli, db, security
from wifiyar.db import atomic
from wifiyar.services import orders, wallet, withdrawals

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestPublicApiBehindOneAddress(SiteBase):
    def test_a_hundred_visitors_sharing_one_address_are_never_refused(self):
        day = (date.today() + timedelta(days=1)).isoformat()
        codes = set()
        for _ in range(100):
            c = self.e.client()
            for _ in range(2):
                for path in ("/api/v1/public/config", f"/api/v1/public/day?date={day}"):
                    codes.add(c.get(path).status_code)
        self.assertEqual(codes, {200})

    def test_one_device_that_hammers_the_api_is_still_limited(self):
        c = self.e.client()
        codes = [c.get("/api/v1/public/config").status_code for _ in range(125)]
        self.assertEqual(codes[:120], [200] * 120)
        self.assertIn(429, codes[120:])
        self.assertEqual(
            self.e.client().get("/api/v1/public/config").status_code, 200, "another phone is not affected"
        )


class TestAtomic(unittest.TestCase):
    def test_atomic_runs_everything_in_one_transaction_and_rolls_it_all_back(self):
        c = db.connect(":memory:")
        c.execute("CREATE TABLE t(x)")
        seen = []

        @atomic
        def put(conn, value, fail=False):
            seen.append(conn.in_transaction)
            conn.execute("INSERT INTO t VALUES(?)", (value,))
            if fail:
                raise ValueError("boom")

        put(c, 1)
        with self.assertRaises(ValueError):
            put(c, 2, fail=True)
        self.assertEqual(seen, [True, True])
        self.assertEqual([r[0] for r in c.execute("SELECT x FROM t")], [1])

    def test_every_shift_check_sits_under_the_same_lock_as_its_write(self):
        bad = []
        for path in sorted(glob.glob(os.path.join(ROOT, "wifiyar", "services", "*.py"))):
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            parents = {c: n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}
            for n in ast.walk(tree):
                if not (
                    isinstance(n, ast.Call)
                    and isinstance(n.func, ast.Attribute)
                    and n.func.attr == "require_open"
                ):
                    continue
                p, safe = n, False
                while p in parents:
                    p = parents[p]
                    if isinstance(p, ast.With) and any("tx" in ast.dump(i.context_expr) for i in p.items):
                        safe = True
                    if isinstance(p, ast.FunctionDef) and any(
                            isinstance(d, ast.Name) and d.id == "atomic" for d in p.decorator_list):
                        safe = True
                if not safe:
                    bad.append(f"{os.path.basename(path)}:{n.lineno}")
        self.assertEqual(
            bad, [], "require_open outside a transaction: a shift can be closed between check and write"
        )


class TestProbePack(unittest.TestCase):
    def test_the_review_probes_all_pass(self):
        out = os.path.join(tempfile.mkdtemp(), "report.json")
        only = "R-001,R-002a,R-002b,R-002c,R-201,R-205a,R-205b"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = review_probes.main(["--only", only, "--strict", "--out", out])
        self.assertEqual(code, 0, buf.getvalue())
        self.assertEqual(buf.getvalue().count("[PASS "), 7, buf.getvalue())


class TestAcceptTheNewKey(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)

    def tearDown(self):
        self.e.close()

    def test_a_deliberate_change_can_be_accepted_and_the_warning_ends(self):
        c = self.e.conn
        self.assertEqual(security.check_key_fingerprint(c, "A" * 40)[0], "ok")
        st, d = security.check_key_fingerprint(c, "B" * 40)
        self.assertEqual(st, "degraded")
        self.assertIn("accept-key", d["note"])
        self.assertTrue(security.accept_key_fingerprint(c, "B" * 40))
        self.assertEqual(security.check_key_fingerprint(c, "B" * 40)[0], "ok")
        self.assertFalse(security.accept_key_fingerprint(c, "B" * 40), "nothing left to accept")
        self.assertEqual(
            security.check_key_fingerprint(c, "A" * 40)[0], "degraded", "the old key is now the odd one"
        )

    def test_the_command_needs_yes_and_leaves_an_audit_row(self):
        path = os.path.join(tempfile.mkdtemp(), "k.db")
        env = {"DB_PATH": path, "SECRET_KEY": "K" * 40}
        with mock.patch.dict(os.environ, env):
            c = db.connect(path)
            db.migrate(c)
            security.check_key_fingerprint(c, "O" * 40)
            c.close()
            with self.assertRaises(SystemExit) as refused:
                cli.main(["accept-key"])
            self.assertIn("--yes", str(refused.exception))
            with contextlib.redirect_stdout(io.StringIO()):
                cli.main(["accept-key", "--yes"])
            c = db.connect(path)
            self.assertEqual(security.check_key_fingerprint(c, "K" * 40)[0], "ok")
            self.assertEqual(c.execute("SELECT COUNT(*) FROM audit_log WHERE action='system.secret_key_accepted'")
                             .fetchone()[0], 1)
            c.close()


class TestWithdrawalPages(WalletBase):
    def test_history_and_the_reason_a_customer_sees(self):
        cash = self.e.conn.execute("SELECT * FROM staff WHERE username='cash'").fetchone()
        wallet.topup_counter(
            self.e.conn, self.e.cfg, account_id=self.aid, amount=100000, method="cash", staff=cash
        )
        r = self.w.post("/portal/wallet/withdraw", {"amount": "40000"}, page="/portal/account")
        self.assertIn(r.status_code, (302, 303))
        page = self.w.get("/portal/account").get_data(as_text=True)
        self.assertIn("درخواست‌های برداشت", page)
        self.assertIn(withdrawals.STATUS_FA["requested"], page)
        wid = self.e.conn.execute("SELECT id FROM wallet_withdrawals").fetchone()["id"]
        mgr = self.staffc("mgr")
        mgr.post(
            f"/admin/withdrawals/{wid}/reject", {"reason": "شماره کارت درست نبود"}, page="/admin/withdrawals"
        )
        page = self.w.get("/portal/account").get_data(as_text=True)
        self.assertIn("علت رد: شماره کارت درست نبود", page)
        self.assertIn(withdrawals.STATUS_FA["rejected"], page)
        self.assertEqual(wallet.balance(self.e.conn, self.aid), 100000, "the held money came back")
        # a second request, paid this time: both finished ones are listed for the staff, newest first
        self.w.post("/portal/wallet/withdraw", {"amount": "30000"}, page="/portal/account")
        wid2 = self.e.conn.execute("SELECT id FROM wallet_withdrawals ORDER BY id DESC").fetchone()["id"]
        mgr.post(f"/admin/withdrawals/{wid2}/approve", {}, page="/admin/withdrawals")
        mgr.post(f"/admin/withdrawals/{wid2}/done", {}, page="/admin/withdrawals")
        rows = withdrawals.history(self.e.conn)
        self.assertEqual([r["status"] for r in rows], ["done", "rejected"])
        html = mgr.get("/admin/withdrawals").get_data(as_text=True)
        self.assertIn("آخرین درخواست‌های تمام‌شده", html)
        self.assertIn("علت: شماره کارت درست نبود", html)
        self.assertIn(withdrawals.STATUS_FA["done"], html)


class TestCorrectionPlanNumber(RefundBase):
    def test_the_new_plan_must_be_a_whole_number(self):
        o = orders.sell_at_cashier(self.e.conn, self.e.cfg, self.c1, plan_id=self.pid, payment_method="cash",
                                   kind="token", idem_key=uuid.uuid4().hex)[0]
        m = self.login("mg")
        for bad in (True, "abc", [1], {"a": 1}, 1.5, -1):
            r = m.jpost(f"/api/v1/orders/{o['id']}/correct", {"reason": "x", "new_plan_id": bad})
            self.assertEqual(r.status_code, 422, f"{bad!r} -> {r.status_code}")
        self.assertEqual(
            self.e.conn.execute("SELECT status FROM orders WHERE id=?", (o["id"],)).fetchone()[0], "paid"
        )
        ok = m.jpost(f"/api/v1/orders/{o['id']}/correct", {"reason": "x", "new_plan_id": self.pid})
        self.assertEqual(ok.status_code, 201, ok.get_data(as_text=True))


class TestLoadToolJudgesTheWebsiteSteps(unittest.TestCase):
    def rows(self, **kw):
        out = {s: [] for s in load_test.STEPS}
        out["_seconds"] = 1.0
        out["home"] = [(200, 0.1)] * 10
        out.update(kw)
        return out

    def test_a_429_on_the_site_steps_fails_the_run(self):
        lines, code = load_test.judge(self.rows(site_day=[(200, 0.01)] * 3 + [(429, 0.01)]))
        self.assertEqual(code, 1)
        self.assertTrue(any("reservation website" in line for line in lines))

    def test_the_site_steps_do_not_make_the_portal_look_faster(self):
        slow_portal = [(200, 3.0)] * 10
        fast_site = [(200, 0.001)] * 100
        lines, code = load_test.judge(self.rows(home=slow_portal, site_config=fast_site))
        self.assertEqual(code, 1, "p95 of the portal steps alone is 3 s")

    def test_clean_site_steps_pass(self):
        self.assertEqual(load_test.judge(self.rows(site_day=[(200, 0.01)] * 5))[1], 0)


if __name__ == "__main__":
    unittest.main()
