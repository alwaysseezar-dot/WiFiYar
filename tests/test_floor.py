import unittest
from datetime import timedelta
from wifiyar import cli, util, settings
from wifiyar.services import accounts, price_grid, reservations, shifts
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


if __name__ == "__main__":
    unittest.main()
