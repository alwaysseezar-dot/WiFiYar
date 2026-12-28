import unittest
from datetime import timedelta
from wifiyar import cli, util, settings
from wifiyar.services import accounts, price_grid, reservations, seats, shifts
from tests.test_seats import WebEnv


class TestFloor(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.e.add_staff("cash", "cashier")
        c = self.e.conn
        cli.seed_pi_cafe(c)
        self.cash = c.execute("SELECT * FROM staff WHERE username='cash'").fetchone()
        shifts.open_shift(c, self.e.cfg, self.cash, 0)
        now = util.iso()
        self.item = c.execute(
            "INSERT INTO menu_items(name,price,created_at,updated_at) VALUES('چای',30000,?,?)", (now, now)
        ).lastrowid

    def tearDown(self):
        self.e.close()

    def test_start_order_stop_receipt(self):
        c, db = self.e.client(), self.e.conn
        c.staff_login("cash")
        self.assertIn("نقشهٔ سالن", c.get("/admin/floor").get_data(as_text=True))
        rid = db.execute("SELECT id FROM resources WHERE code='s1'").fetchone()[0]
        c.post(
            "/admin/floor/start",
            {"resource": rid, "people": "1", "planned": "60", "idem": "f1", "force": "1"}
        )
        sid = db.execute("SELECT id FROM seat_sessions").fetchone()[0]
        c.post(f"/admin/floor/{sid}/order", {f"q_{self.item}": "2", "method": "cash", "idem": "o1"})
        self.assertEqual(db.execute("SELECT COUNT(*) FROM seat_orders").fetchone()[0], 1)
        c.post(f"/admin/floor/{sid}/stop", {})
        page = c.get(f"/admin/seats/{sid}/receipt").get_data(as_text=True)
        self.assertIn("سفارش منو", page)
        self.assertIsNone(db.execute("SELECT paid_with FROM food_orders").fetchone()[0])
        c.post(f"/admin/floor/{sid}/pay", {"method": "cash"})
        self.assertEqual(db.execute("SELECT paid_with FROM food_orders").fetchone()[0], "cash")

    def test_staff_walkin_midseat_claims_only_selected_numbered_chairs(self):
        from wifiyar import settings as setting_svc
        setting_svc.set_many(self.e.conn, {"chair_booking_enabled": False}, "test")
        c = self.e.client()
        c.staff_login("cash")
        present_guests = c.get("/admin/seats").get_data(as_text=True)
        self.assertIn('href="/admin/floor"', present_guests)
        resource_id = self.e.conn.execute(
            "SELECT id FROM resources WHERE code='mid-seat'"
        ).fetchone()["id"]
        public_table_id = self.e.conn.execute(
            "SELECT id FROM resources WHERE code='s7'"
        ).fetchone()["id"]
        self.assertNotIn(f'value="{resource_id}"', present_guests)
        self.assertNotIn(f'value="{public_table_id}"', present_guests)

        floor_page = c.get("/admin/floor").get_data(as_text=True)
        self.assertIn(f'<option value="{resource_id}">', floor_page)
        self.assertIn('name="chair" value="5"', floor_page)
        self.assertIn('name="chair" value="6"', floor_page)

        for chair, idem in (("5", "walkin-chair-5"), ("6", "walkin-chair-6")):
            c.post(
                "/admin/floor/start",
                {"resource": resource_id, "people": "1", "chair": [chair], "planned": "60", "idem": idem}
            )
        sessions = self.e.conn.execute(
            "SELECT people,chairs FROM seat_sessions WHERE resource_id=? AND status='active' ORDER BY id",
            (resource_id,)
        ).fetchall()
        self.assertEqual([(row["people"], row["chairs"]) for row in sessions], [(1, "5"), (1, "6")])

        # An entry with no numbered chair must fail closed; an already occupied chair cannot be reused.
        c.post(
            "/admin/floor/start",
            {"resource": resource_id, "people": "1", "planned": "60", "idem": "walkin-no-chair"}
        )
        c.post(
            "/admin/floor/start",
            {"resource": resource_id, "people": "1", "chair": ["5"], "planned": "60", "idem": "walkin-duplicate-chair"}
        )
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) FROM seat_sessions WHERE resource_id=? AND status='active'", (resource_id,)
            ).fetchone()[0],
            2
        )


    def test_global_manager_floor_order_uses_session_branch_and_rejects_other_branch_items(self):
        c, db = self.e.client(), self.e.conn
        now = util.iso()
        branch2 = db.execute(
            "INSERT INTO branches(code,name,created_at) VALUES('floor-b2','شعبهٔ دوم',?)", (now,)
        ).lastrowid
        branch1 = db.execute(
            "SELECT id FROM branches WHERE id<>? ORDER BY id LIMIT 1", (branch2,)
        ).fetchone()["id"]
        rid = db.execute("SELECT id FROM resources WHERE code='s1'").fetchone()["id"]
        db.execute("UPDATE resources SET branch_id=? WHERE id=?", (branch2, rid))
        self.e.add_staff("branch2-cashier", "cashier", branch_id=branch2)
        self.e.add_staff("own", "owner")
        branch_cashier = db.execute(
            "SELECT * FROM staff WHERE username='branch2-cashier'"
        ).fetchone()
        session, _ = seats.start(
            db, self.e.cfg, resource_id=rid, people=1, name="شعبهٔ دوم",
            phone="", note="", staff=branch_cashier
        )
        self.assertEqual(session["branch_id"], branch2)

        item_b2 = db.execute(
            "INSERT INTO menu_items(name,category,price,branch_id,active,created_at,updated_at) "
            "VALUES('قهوهٔ شعبهٔ دوم','نوشیدنی',50000,?,1,?,?)",
            (branch2, now, now)
        ).lastrowid
        item_b1 = db.execute(
            "INSERT INTO menu_items(name,category,price,branch_id,active,created_at,updated_at) "
            "VALUES('چای شعبهٔ اول','نوشیدنی',30000,?,1,?,?)",
            (branch1, now, now)
        ).lastrowid

        c.staff_login("own")
        c.post(
            f"/admin/floor/{session['id']}/order",
            {f"q_{item_b2}": "1", "idem": "global-manager-branch2"},
            page="/admin/"
        )
        order = db.execute("SELECT * FROM food_orders").fetchone()
        self.assertIsNotNone(order)
        self.assertEqual(order["branch_id"], branch2)
        session_branch = db.execute(
            "SELECT branch_id FROM seat_sessions WHERE id=?", (session["id"],)
        ).fetchone()[0]
        self.assertEqual(session_branch, branch2)
        self.assertEqual(
            db.execute("SELECT COUNT(*) FROM seat_orders WHERE order_id=?", (order["id"],)).fetchone()[0],
            1
        )

        # A global manager must still respect the menu ownership of the session's branch.
        c.post(
            f"/admin/floor/{session['id']}/order",
            {f"q_{item_b1}": "1", "idem": "global-manager-wrong-branch"},
            page="/admin/"
        )
        self.assertEqual(db.execute("SELECT COUNT(*) FROM food_orders").fetchone()[0], 1)
        self.assertEqual(order["branch_id"], branch2)

    def test_settle_page_total_includes_open_menu_orders(self):
        c, db = self.e.client(), self.e.conn
        c.staff_login("cash")
        rid = db.execute("SELECT id FROM resources WHERE code='s1'").fetchone()[0]
        c.post(
            "/admin/floor/start",
            {"resource": rid, "people": "1", "planned": "60", "idem": "p1", "force": "1"}
        )
        sid = db.execute("SELECT id FROM seat_sessions").fetchone()[0]
        c.post(f"/admin/floor/{sid}/order", {f"q_{self.item}": "2", "method": "cash", "idem": "o1"})
        db.execute(
            "UPDATE seat_sessions SET started_at=? WHERE id=?",
            (util.iso(util.now() - timedelta(minutes=30)), sid)
        )
        c.post(f"/admin/seats/{sid}/stop", {"next": "settle"})
        time_amount = db.execute("SELECT amount FROM seat_sessions WHERE id=?", (sid,)).fetchone()[0]
        page = c.get(f"/admin/seats/{sid}/settle").get_data(as_text=True)
        self.assertGreater(time_amount, 0)
        self.assertIn(f'<div class="total">{time_amount + 60000:,}', page)

        # time already recorded as paid but an order added to it is still open: the page must still ask for it
        db.execute("UPDATE seat_sessions SET status='paid',paid_with='cash' WHERE id=?", (sid,))
        page = c.get(f"/admin/seats/{sid}/settle").get_data(as_text=True)
        self.assertIn('<div class="total">60,000', page)
        self.assertIn('name="method"', page)

    def test_force_flag_cannot_start_a_second_active_room_from_the_floor(self):
        c, db = self.e.client(), self.e.conn
        c.staff_login("cash")
        rid = db.execute("SELECT id FROM resources WHERE code='s1'").fetchone()[0]
        for key in ("room-a", "room-b"):
            c.post(
                "/admin/floor/start",
                {"resource": rid, "people": "1", "planned": "60", "idem": key, "force": "1"}
            )
        self.assertEqual(
            db.execute(
                "SELECT COUNT(*) FROM seat_sessions WHERE resource_id=? AND status='active'",
                (rid,)
            ).fetchone()[0],
            1,
            "the UI force flag cannot bypass the backend's physical room occupancy invariant"
        )
        self.assertEqual(
            db.execute("SELECT COUNT(*) FROM seat_sessions WHERE resource_id=?", (rid,)).fetchone()[0],
            1
        )

    def test_unpaid_hall_order_is_marked_in_the_kitchen_and_cancels_without_a_refund(self):
        c, db = self.e.client(), self.e.conn
        self.e.add_staff("boss", "manager")
        c.staff_login("cash")
        rid = db.execute("SELECT id FROM resources WHERE code='s1'").fetchone()[0]
        c.post(
            "/admin/floor/start",
            {"resource": rid, "people": "1", "planned": "60", "idem": "f1", "force": "1"}
        )
        sid = db.execute("SELECT id FROM seat_sessions").fetchone()[0]
        c.post(f"/admin/floor/{sid}/order", {f"q_{self.item}": "1", "idem": "o1"})
        fid = db.execute("SELECT id FROM food_orders").fetchone()[0]
        for url in ("/admin/queue", f"/admin/queue/{fid}/label"):
            self.assertIn("پرداخت‌نشده", c.get(url).get_data(as_text=True), url)
        m = self.e.client()
        m.staff_login("boss")
        page = m.post(
            f"/admin/queue/{fid}/cancel", {"reason": "اشتباه"}, follow_redirects=True
        ).get_data(as_text=True)
        self.assertIn("پولی گرفته نشده بود", page)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM food_refunds").fetchone()[0], 0)

    def test_cashier_is_warned_before_a_reservation_on_an_occupied_space(self):
        c, db = self.e.client(), self.e.conn
        c.staff_login("cash")
        ids = dict(db.execute("SELECT code,id FROM resources").fetchall())
        now = util.iso()
        aid = accounts.create_walkin(db, "ن", "09120000000", None)[0]

        def book(code, minutes, chairs=()):
            start = util.now() + timedelta(minutes=minutes)
            rid = db.execute(
                "INSERT INTO reservations(public_id,resource_id,account_id,starts_at,ends_at,status,source,created_at) "
                "VALUES(?,?,?,?,?,'confirmed','site',?)",
                (util.public_id("rsv_"), ids[code], aid, util.iso(start),
                 util.iso(start + timedelta(hours=1)), now)).lastrowid
            for n in chairs:
                db.execute("INSERT INTO reservation_seats VALUES(?,?,?)", (rid, n, now))

        def page():
            return c.get("/admin/floor").get_data(as_text=True)

        c.post(
            "/admin/floor/start",
            {"resource": ids["s1"], "people": "1", "planned": "60", "idem": "w1", "force": "1"}
        )
        book("s1", 40)
        self.assertNotIn('class="due"', page())
        book("s1", 10)
        self.assertIn('class="due"', page())
        settings.set_many(db, {"reservation_warn_minutes": 0})
        self.assertNotIn('class="due"', page())

        settings.set_many(db, {"reservation_warn_minutes": 15, "chair_booking_enabled": 1})
        db.execute("DELETE FROM reservations")
        c.post(
            "/admin/floor/start", {"resource": ids["mid-seat"], "chair": ["3"], "planned": "60", "idem": "w2"}
        )
        book("mid-seat", 10, chairs=(8,))           # other chairs: no clash
        self.assertNotIn('class="due"', page())
        book("mid-seat", 12, chairs=(3,))
        self.assertIn('class="due"', page())

    def test_hourly_price_table_changes_only_the_edited_cells(self):
        c, db = self.e.client(), self.e.conn
        self.e.add_staff("boss", "manager")
        c.staff_login("boss")
        s1 = db.execute("SELECT * FROM resources WHERE code='s1'").fetchone()
        rid = s1["id"]
        before = price_grid.shown(db, s1, price_grid.ALL)
        page = c.get("/admin/pricing/hours").get_data(as_text=True)
        self.assertIn("صندلی‌های میز وسط", page)      # the single-chair rate is editable too

        def put(day, **cells):
            form = {"day": day}
            for h, (old, new) in cells.items():
                form[f"o_{rid}_{h[1:]}"], form[f"p_{rid}_{h[1:]}"] = str(old), str(new)
            self.assertEqual(c.post("/admin/pricing/hours", form).status_code, 302)

        put("all", h12=(before[12], "333,000"), h13=(before[13], "333000"), h14=(before[14], "نه"))
        after = price_grid.shown(db, s1, price_grid.ALL)
        self.assertEqual(after, {**before, 12: 333000, 13: 333000})
        self.assertEqual(
            db.execute("SELECT COUNT(*) FROM price_rules WHERE name=?", (price_grid.NAME,)).fetchone()[0], 1
        )
        put("6", h12=(333000, "400000"))                      # Friday only
        self.assertEqual(price_grid.shown(db, s1, "6")[12], 400000)
        self.assertEqual(price_grid.shown(db, s1, "0")[12], 333000)
        self.assertIsNone(price_grid.shown(db, s1, price_grid.ALL)[12])
        put("6", h12=(400000, ""))
        put("all", h12=(333000, ""), h13=(333000, ""))
        self.assertEqual(price_grid.shown(db, s1, price_grid.ALL), before)

    def test_walkin_chairs_leave_the_others_bookable(self):
        c, db = self.e.client(), self.e.conn
        c.staff_login("cash")
        settings.set_many(db, {"chair_booking_enabled": 1})
        rid = db.execute("SELECT id FROM resources WHERE code='mid-seat'").fetchone()[0]
        table = db.execute("SELECT * FROM resources WHERE code='s7'").fetchone()
        c.post("/admin/floor/start", {"resource": rid, "chair": "3", "planned": "60", "idem": "w1"})
        now, later = util.now(), util.now() + timedelta(minutes=30)
        self.assertFalse(reservations._seat_selection_free(db, table, now, later, [3]))
        self.assertTrue(reservations._seat_selection_free(db, table, now, later, [4]))


class TestChairSafety(TestFloor):
    """Regressions for the review of the walk-in chair code."""

    def start(self, c, key, *chairs, code="mid-seat"):
        rid = self.e.conn.execute("SELECT id FROM resources WHERE code=?", (code,)).fetchone()[0]
        return c.post(
            "/admin/floor/start", {"resource": rid, "chair": list(chairs), "planned": "60", "idem": key}
        )

    def setUp(self):
        super().setUp()
        settings.set_many(self.e.conn, {"chair_booking_enabled": 1})
        self.c = self.e.client()
        self.c.staff_login("cash")

    def rows(self):
        return [r[0] for r in self.e.conn.execute("SELECT chairs FROM seat_sessions ORDER BY id")]

    def test_one_chair_one_customer_even_with_blocking_off(self):
        settings.set_many(self.e.conn, {"seat_block_minutes": 0})
        self.start(self.c, "a", "3")
        self.start(self.c, "b", "3")
        self.start(self.c, "w", code="mid-table")
        self.assertEqual(self.rows(), ["3"])

    def test_replay_changes_nothing_and_bad_numbers_are_refused(self):
        self.start(self.c, "a", "3")
        self.start(self.c, "a", "4")
        self.start(self.c, "b", "99")
        self.start(self.c, "d", "0")
        self.assertEqual(self.rows(), ["3"])

    def test_reopen_cannot_take_a_chair_that_was_given_away(self):
        db = self.e.conn
        self.start(self.c, "a", "3")
        sid = db.execute("SELECT id FROM seat_sessions").fetchone()[0]
        db.execute("UPDATE seat_sessions SET started_at=?", (util.iso(util.now() - timedelta(hours=2)),))
        seats.stop(db, self.e.cfg, sid, self.cash, None)       # two hours, so there is a bill to pay
        self.assertEqual(db.execute("SELECT status FROM seat_sessions").fetchone()[0], "ended")
        self.start(self.c, "b", "3")
        with self.assertRaises(seats.SeatError):
            seats.reopen(db, sid, self.cash, "اشتباه", True)

    def test_two_cash_desks_cannot_claim_the_same_chair_concurrently(self):
        import threading
        from wifiyar import db

        settings.set_many(self.e.conn, {"seat_block_minutes": 0})
        rid = self.e.conn.execute("SELECT id FROM resources WHERE code='mid-seat'").fetchone()[0]
        gate = threading.Barrier(2)
        outcomes, errors = [], []

        def desk(n):
            conn = db.connect(self.e.cfg.DB_PATH, ensure_wal=False)
            try:
                staff = conn.execute("SELECT * FROM staff WHERE username='cash'").fetchone()
                gate.wait(timeout=10)
                try:
                    seats.start(
                        conn,
                        self.e.cfg,
                        resource_id=rid,
                        people=1,
                        name=f"desk-{n}",
                        phone="",
                        note="",
                        staff=staff,
                        idem_key=f"race-{n}",
                        chairs=[3],
                        minutes=60,
                    )
                    outcomes.append("claimed")
                except seats.SeatError:
                    outcomes.append("occupied")
            except BaseException as exc:
                errors.append(exc)
            finally:
                conn.close()

        workers = [threading.Thread(target=desk, args=(n,)) for n in (1, 2)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(30)
        self.assertFalse(any(worker.is_alive() for worker in workers), "chair allocation race hung")
        self.assertEqual(errors, [])
        self.assertEqual(sorted(outcomes), ["claimed", "occupied"])
        rows = self.e.conn.execute(
            "SELECT chairs FROM seat_sessions WHERE status='active' AND chairs IS NOT NULL"
        ).fetchall()
        self.assertEqual([row["chairs"] for row in rows], ["3"])

    def test_another_branch_cannot_replay_a_key(self):
        db = self.e.conn
        self.start(self.c, "a", "3")
        db.execute("UPDATE seat_sessions SET branch_id=NULL")
        other = dict(self.cash)
        other["branch_id"] = 999
        db.execute("PRAGMA foreign_keys=OFF")
        db.execute("UPDATE seat_sessions SET branch_id=1")
        rid = db.execute("SELECT id FROM resources WHERE code='mid-seat'").fetchone()[0]
        with self.assertRaises(seats.SeatError):
            seats.start(db, self.e.cfg, resource_id=rid, people=1, name="", phone="", note="",
                        staff=other, idem_key="a", chairs=[4])
        self.assertEqual(self.rows(), ["3"])


if __name__ == "__main__":
    unittest.main()
