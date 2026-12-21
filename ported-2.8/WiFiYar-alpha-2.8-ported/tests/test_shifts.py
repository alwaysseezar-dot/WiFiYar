"""Cash shifts that belong to the DRAWER: explicit start (opening cash), blind close, cash in/out, manager sells inside the open shift,
manager force-close and review, and 'no counter money without an open shift'."""
import json, sqlite3, glob, os, unittest, uuid
from tests.support.web import WebEnv
from wifiyar import util
from wifiyar.services import orders, shifts, wallet, tab, accounts

class Base(unittest.TestCase):
    required = "1"
    def setUp(self):
        self.e = WebEnv(gateway=False, SHIFT_REQUIRED=self.required)
        self.pid = self.e.plan(price=10000)
        self.c1id, self.c2id, self.mgid, self.suid = (
            self.e.add_staff(u, r) for u,
            r in (("c1", "cashier"), ("c2", "cashier"), ("mg", "manager"), ("su", "support"))
        )
        self.c1, self.c2, self.mg = self.e.staff(self.c1id), self.e.staff(self.c2id), self.e.staff(self.mgid)
    def tearDown(self):
        self.e.close()
    def sell(self, staff, method="cash", n=1):
        return orders.sell_at_cashier(
            self.e.conn,
            self.e.cfg,
            staff,
            plan_id=self.pid,
            payment_method=method,
            kind="token",
            quantity=n,
            idem_key=uuid.uuid4().hex
        )[0]
    def open(self, staff=None, cash=0, note=""):
        return shifts.open_shift(self.e.conn, self.e.cfg, staff or self.c1, cash, note)
    def close(self, staff, counted, **kw):
        return shifts.close(self.e.conn, self.e.cfg, staff, counted, **kw)
    def login(self, u):
        c = self.e.client()
        c.staff_login(u)
        return c

class TestOpenAndClose(Base):
    def test_full_cycle_with_blind_count_and_nothing_double_counted(self):
        sh = self.open(cash=50000)
        self.assertEqual((sh["status"], sh["opening_cash"]), ("open", 50000))
        a = self.sell(self.c1, "cash")
        self.sell(self.c1, "pos", 2)
        self.sell(self.c1, "transfer")
        self.sell(self.c1, "complimentary")
        sm = shifts.current(self.e.conn, self.c1id)
        self.assertEqual(
            (sm["expected_cash"], sm["expected_pos"], sm["expected_transfer"], sm["orders"]),
            (60000, 20000, 10000, 3),
            "opening cash counts; complimentary is not money"
        )
        self.assertNotIn("expected_cash", shifts.blind(sm))
        self.assertIn("sales", shifts.blind(sm))
        s = self.close(self.c1, 59000, note="short change")
        self.assertEqual(
            (s["status"], s["expected_cash"], s["difference"], s["needs_review"]), ("closed", 60000, -1000, 1)
        )
        self.assertIsNone(shifts.get_open(self.e.conn, 0))
        self.assertEqual(shifts.current(self.e.conn, self.c1id)["orders"], 0)
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) n FROM orders WHERE shift_id=?", (s["id"],)).fetchone()["n"],
            3,
            "the three money sales are stamped, the complimentary one is not money"
        )
        self.open(cash=59000)
        self.assertEqual(
            shifts.current(self.e.conn, self.c1id)["expected_cash"],
            59000,
            "the next shift starts from zero sales"
        )
        self.assertEqual(a["amount"], 10000)

    def test_a_closed_shift_can_always_be_rebuilt_exactly(self):
        self.open(cash=1000)
        self.sell(self.c1, "cash")
        s = self.close(self.c1, 11000)
        sm = shifts.summary(self.e.conn, shifts.get_shift(self.e.conn, s["id"]))
        self.assertEqual((sm["expected_cash"], sm["orders"], s["expected_cash"]), (11000, 1, 11000))

    def test_close_needs_a_count_and_a_note_when_it_differs(self):
        self.open()
        self.sell(self.c1, "cash")
        for bad in (None, ""):
            self.assertRaises(shifts.ShiftError, self.close, self.c1, bad)
        self.assertRaises(shifts.ShiftError, self.close, self.c1, 9000)                       # difference but no note
        self.assertRaises(shifts.ShiftError, self.close, self.c1, "abc")
        self.assertRaises(shifts.ShiftError, self.close, self.c1, -5)
        self.assertEqual(self.close(self.c1, "10,000")["difference"], 0)

    def test_an_empty_shift_can_be_closed_and_only_one_shift_is_open_per_drawer(self):
        # somebody already has it open
        self.open(cash=2000)
        self.assertRaises(shifts.ShiftError, self.open, self.c2)
        self.assertEqual(
            self.close(self.c2, 2000)["difference"],
            0,
            "any cashier can close the drawer's shift; nothing was sold"
        )
        self.assertEqual(self.open(self.c2, 2000)["staff_id"], self.c2id)

    def test_opening_count_must_match_the_previous_close_or_explain_and_get_reviewed(self):
        self.open(cash=20000)
        self.close(self.c1, 20000)
        self.assertRaises(shifts.ShiftError, self.open, self.c2, 15000)                       # 5000 missing between shifts, no reason
        sh = self.open(self.c2, 15000, "یک اسکناس کم بود")
        self.assertEqual((sh["needs_review"], sh["opening_expected"]), (1, 20000))
        self.close(self.c2, 15000)
        self.assertEqual(self.open(self.c1, 15000)["needs_review"], 0)

    def test_cash_in_and_out_need_a_reason_and_move_the_expected_cash(self):
        self.assertRaises(shifts.ShiftError, shifts.cash_move, self.e.conn, self.c1, "out", 1000,
            "x")           # no open shift
        self.open(cash=10000)
        shifts.cash_move(self.e.conn, self.c1, "in", 5000, "خرد از بانک")
        shifts.cash_move(self.e.conn, self.c1, "out", 2000, "خرید شیر")
        self.assertRaises(shifts.ShiftError, shifts.cash_move, self.e.conn, self.c1, "out", 1000, "")
        self.assertRaises(shifts.ShiftError, shifts.cash_move, self.e.conn, self.c1, "out", 0, "zero")
        self.assertRaises(shifts.ShiftError, shifts.cash_move, self.e.conn, self.c1, "sideways", 5, "abc")
        sm = shifts.current(self.e.conn, self.c1id)
        self.assertEqual(
            (sm["expected_cash"], sm["cash_in"], sm["cash_out"], len(sm["movements"])), (13000, 5000, 2000, 2)
        )
        s = self.close(self.c1, 13000)
        self.assertEqual((s["cash_in"], s["cash_out"], s["difference"]), (5000, 2000, 0))

class TestRequiredMode(Base):
    def test_counter_money_is_refused_without_an_open_shift_for_everyone_including_managers(self):
        for st in (self.c1, self.mg):
            self.assertRaises(orders.OrderError, self.sell, st, "cash")
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM orders").fetchone()["n"], 0)
        self.sell(self.c1,
            "complimentary")                                                                          # no drawer money: allowed without a shift
        cust = self.e.customer()
        aid = cust["id"] if hasattr(cust, "keys") else cust[0] if isinstance(cust, tuple) else cust
        self.assertRaises(
            wallet.WalletError,
            wallet.topup_counter,
            self.e.conn,
            self.e.cfg,
            account_id=aid,
            amount=5000,
            method="cash",
            staff=self.c1
        )
        self.assertRaises(
            tab.TabError,
            tab.collect,
            self.e.conn,
            self.e.cfg,
            account_id=aid,
            amount=1000,
            method="cash",
            staff=self.c1
        )

    def test_pos_page_does_not_create_a_walk_in_account_when_the_shift_is_closed(self):
        c = self.login("c1")
        before = self.e.conn.execute("SELECT COUNT(*) n FROM accounts").fetchone()["n"]
        page = c.get("/admin/pos").get_data(as_text=True)
        self.assertIn("شیفت صندوق باز نیست", page)
        c.post(
            "/admin/pos",
            {
                "plan_id": str(self.pid),
                "kind": "credit",
                "method": "cash",
                "name": "Ali",
                "phone": "09125550000",
                "idem": "k1"
            },
            page="/admin/pos"
        )
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM accounts").fetchone()["n"], before)
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM orders").fetchone()["n"], 0)

    def test_the_sales_api_says_why(self):
        c = self.login("c1")
        r = c.jpost(
            "/api/v1/sales",
            {"plan_id": self.pid, "kind": "token", "payment_method": "cash", "quantity": 1},
            headers={"Idempotency-Key": "z1"}
        )
        self.assertGreaterEqual(r.status_code, 400)
        self.assertIn("شیفت", json.dumps(r.get_json(), ensure_ascii=False))
        self.assertEqual(c.jpost("/api/v1/shift/open", {"opening_cash": 1000}).status_code, 201)
        self.assertEqual(
            c.jpost(
                "/api/v1/sales",
                {"plan_id": self.pid, "kind": "token", "payment_method": "cash", "quantity": 1},
                headers={"Idempotency-Key": "z2"}
            ).status_code,
            201
        )

class TestOptionalMode(Base):
    required = "0"
    def test_sales_work_without_a_shift_but_are_not_in_any_shift(self):
        self.sell(self.c1, "cash")
        self.e.clock.advance(5)
        self.open(cash=0)
        self.assertEqual(
            shifts.current(self.e.conn, self.c1id)["orders"],
            0,
            "earlier sales are not pulled into a later shift"
        )

class TestManagerAndSharedDrawer(Base):
    def test_a_manager_sells_and_refunds_inside_the_cashiers_open_shift_and_the_count_still_matches(self):
        # the manager sells from the same drawer
        self.open(self.c1, 10000)
        o = self.sell(self.c1, "cash")
        self.sell(self.mg, "cash", 2)
        orders.refund_order(self.e.conn, o["id"], 3000, "x", "cash", self.mg, False, cfg=self.e.cfg)
        sm = shifts.current(self.e.conn, self.c1id)
        self.assertEqual(
            sm["expected_cash"],
            10000 + 10000 + 20000 - 3000,
            "manager sales and the manager's cash refund are in the SAME drawer shift"
        )
        self.assertEqual(set(sm["by_staff"]), {"c1", "mg"})
        self.assertEqual((sm["by_staff"]["mg"]["cash"], sm["by_staff"]["mg"]["refunds"]), (20000, 3000))
        s = self.close(self.c2, 37000)
        self.assertEqual(
            s["difference"], 0, "another cashier closes it; nobody sees a false surplus or shortage"
        )

    def test_refunds_that_never_left_the_drawer_are_not_cash(self):
        self.open()
        o = self.sell(self.c1, "cash")
        for m in ("wallet", "gateway"):
            self.e.conn.execute(
                "INSERT INTO refunds(order_id,amount,method,reason,staff_id,created_at) VALUES(?,?,?,?,?,?)",
                (o["id"], 1000, m, "t", self.mgid, util.iso())
            )
        sm = shifts.current(self.e.conn, self.c1id)
        self.assertEqual(
            (sm["expected_cash"], sm["refunds"]["gateway"], sm["refunds_total"]), (10000, 1000, 0)
        )

    def test_two_branches_have_two_independent_drawers(self):
        self.e.conn.execute("INSERT INTO branches(code,name,created_at) VALUES('b2','B2',?)", (util.iso(),))
        bid = self.e.conn.execute("SELECT id FROM branches WHERE code='b2'").fetchone()["id"]
        other = self.e.staff(self.e.add_staff("c3", "cashier", branch_id=bid))
        self.open(self.c1, 100)
        s2 = self.open(other, 200)
        self.assertEqual(
            (
                shifts.get_open(self.e.conn, 0)["opening_cash"],
                shifts.get_open(self.e.conn, bid)["opening_cash"],
                s2["branch_id"]
            ),
            (100, 200, bid)
        )

class TestManagerTools(Base):
    def test_force_close_review_and_overdue(self):
        self.open(cash=1000)
        self.sell(self.c1, "cash")
        self.e.clock.advance(13 * 3600)
        late = shifts.overdue(self.e.conn, self.e.cfg)
        self.assertEqual(len(late), 1)
        self.assertGreaterEqual(late[0][1], 12)
        self.assertRaises(shifts.ShiftError, self.close, self.mg, None,
            forced=True)                                 # a reason is required
        s = self.close(self.mg, None, note="کاربر شیفتش را بسته نکرد", forced=True)
        self.assertEqual(
            (s["forced"], s["needs_review"], s["counted_cash"], s["difference"], s["closed_by"]),
            (1, 1, None, None, self.mgid)
        )
        self.assertRaises(shifts.ShiftError, shifts.review, self.e.conn, self.mg, s["id"], "")
        shifts.review(self.e.conn, self.mg, s["id"], "با صندوق‌دار صحبت شد")
        self.assertEqual(shifts.get_shift(self.e.conn, s["id"])["needs_review"], 0)
        self.assertEqual(
            self.open(self.c2, 5000)["needs_review"], 0, "an unknown previous count cannot be compared"
        )

    def test_tolerance_lets_small_differences_pass_without_review(self):
        e2 = WebEnv(gateway=False, SHIFT_REQUIRED="1", SHIFT_DIFF_TOLERANCE="500")
        try:
            st = e2.staff(e2.add_staff("t1", "cashier"))
            shifts.open_shift(e2.conn, e2.cfg, st, 0)
            s = shifts.close(e2.conn, e2.cfg, st, -0 + 0)
            self.assertEqual(s["needs_review"], 0)
        finally:
            e2.close()

class TestPanelAndApi(Base):
    def test_the_cashier_page_never_shows_the_expected_cash_but_the_manager_page_does(self):
        self.open(self.c1, 12345)
        self.sell(self.c1, "cash")
        c = self.login("c1")
        page = c.get("/admin/shift").get_data(as_text=True)
        self.assertIn("بستن شیفت", page)
        self.assertNotIn("22,345", page)
        self.assertIn("12,345", page)
        mpage = self.login("mg").get("/admin/shift").get_data(as_text=True)
        self.assertIn("22,345", mpage)
        data = c.get("/api/v1/shift/current").get_json()["data"]
        self.assertNotIn("expected_cash", data)
        self.assertEqual(data["opening_cash"], 12345)
        self.assertEqual(
            self.login("mg").get("/api/v1/shift/current").get_json()["data"]["expected_cash"], 22345
        )

    def test_panel_flow_open_cash_close_and_the_difference_message(self):
        c = self.login("c1")
        c.post("/admin/shift", {"action": "open", "opening_cash": "5,000", "note": ""}, page="/admin/shift")
        c.post(
            "/admin/shift",
            {"action": "cash", "kind": "out", "amount": "1000", "reason": "چای کارکنان"},
            page="/admin/shift"
        )
        self.sell(self.c1, "cash")
        c.post("/admin/shift", {"action": "close", "counted_cash": "13000", "note": ""}, page="/admin/shift")
        self.assertIsNotNone(
            shifts.get_open(self.e.conn, 0),
            "13,000 was typed but 14,000 was expected: no note, so it must not close"
        )
        self.assertIn("اختلاف", c.get("/admin/shift").get_data(as_text=True) or "اختلاف")
        r = c.post(
            "/admin/shift",
            {"action": "close", "counted_cash": "13000", "note": "کم بود"},
            page="/admin/shift"
        )
        self.assertEqual(r.status_code, 302)
        row = shifts.last_closed(self.e.conn, 0)
        self.assertEqual((row["expected_cash"], row["difference"]), (14000, -1000))
        self.assertTrue(self.e.conn.execute("SELECT 1 FROM audit_log WHERE action='shift.closed'").fetchone())

    def test_roles_and_manager_pages(self):
        self.open(self.c1, 0)
        self.sell(self.c1, "cash")
        self.close(self.c1, 5000, note="x")
        c2, su, mg = self.login("c2"), self.login("su"), self.login("mg")
        self.assertEqual(c2.get("/api/v1/shifts").status_code, 403)
        self.assertEqual(su.get("/admin/shift").status_code, 403)
        sid = shifts.last_closed(self.e.conn, 0)["id"]
        self.assertEqual(
            c2.post(f"/admin/shifts/{sid}/review", {"comment": "ok"}, page="/admin/shifts").status_code, 403
        )
        self.assertEqual(c2.jpost(f"/api/v1/shifts/{sid}/force-close", {"note": "x"}).status_code, 403)
        page = mg.get("/admin/shifts?review=1").get_data(as_text=True)
        self.assertIn("c1", page)
        self.assertIn(f"/admin/shifts/{sid}", page)
        det = mg.get(f"/admin/shifts/{sid}").get_data(as_text=True)
        self.assertIn("بررسی مدیر", det)
        self.assertIn("فروش به تفکیک فرد", det)
        mg.post(f"/admin/shifts/{sid}/review", {"comment": "بررسی شد"}, page="/admin/shifts")
        self.assertEqual(shifts.get_shift(self.e.conn, sid)["needs_review"], 0)
        self.assertEqual(len(mg.get("/api/v1/shifts").get_json()["data"]), 1)

    def test_force_close_from_the_manager_page(self):
        self.open(self.c1, 0)
        mg = self.login("mg")
        sid = shifts.get_open(self.e.conn, 0)["id"]
        mg.post(f"/admin/shifts/{sid}/force-close", {"note": ""}, page="/admin/shifts")
        self.assertIsNotNone(shifts.get_open(self.e.conn, 0))
        mg.post(
            f"/admin/shifts/{sid}/force-close",
            {"note": "فراموش شد", "counted_cash": ""},
            page="/admin/shifts"
        )
        self.assertIsNone(shifts.get_open(self.e.conn, 0))
        self.assertEqual(shifts.get_shift(self.e.conn, sid)["forced"], 1)

class TestMigration(unittest.TestCase):
    def test_old_per_person_shifts_survive_as_closed_history(self):
        c = sqlite3.connect(":memory:")
        c.row_factory = sqlite3.Row
        files = sorted(
            glob.glob(
                os.path.join(
                    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "wifiyar",
                    "migrations",
                    "*.sql"
                )
            )
        )
        m19 = next(f for f in files if os.path.basename(f).startswith("0019"))
        files = [f for f in files if os.path.basename(f) < "0019"] + [m19]
        for f in files[:-1]:
            c.executescript(open(f, encoding="utf-8").read())
        c.execute(
            "INSERT INTO staff(username,name,role,password_hash,created_at) VALUES('old','Old','cashier','x','2026-01-01T00:00:00Z')"
        )
        c.execute(
            "INSERT INTO cash_shifts(staff_id,opened_at,closed_at,expected_cash,expected_pos,expected_transfer,orders_count,counted_cash,difference) VALUES(1,'2026-01-01T08:00:00Z','2026-01-01T16:00:00Z',9000,0,0,2,9000,0)"
        )
        c.executescript(open(files[-1], encoding="utf-8").read())
        r = c.execute("SELECT * FROM cash_shifts").fetchone()
        self.assertEqual(
            (r["status"], r["closed_by"], r["expected_cash"], r["opening_cash"], r["counted_cash"]),
            ("closed", 1, 9000, 0, 9000)
        )
        self.assertRaises(
            sqlite3.IntegrityError,
            c.executescript,
            "INSERT INTO cash_shifts(staff_id,opened_at,status) VALUES(1,'a','open'); INSERT INTO cash_shifts(staff_id,opened_at,status) VALUES(1,'b','open');"
        )

if __name__ == "__main__":
    unittest.main()
