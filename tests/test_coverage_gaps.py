"""R-005: money and access paths that no test used to run: manual credit, token revoke, staff password reset, the
concurrent-duplicate branch of create_order, and the 'has a reservation right now' warning of the seat page."""
import unittest, uuid
from datetime import timedelta
from tests.support.web import WebEnv
from wifiyar import util, security
from wifiyar.services import accounts, orders, plans, seats, shifts


class Base(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.pid = self.e.plan(price=10000)
        for u, r in (("own", "owner"), ("mg", "manager"), ("c1", "cashier")):
            self.e.add_staff(u, r)
    def tearDown(self):
        self.e.close()
    def login(self, u):
        c = self.e.client()
        c.staff_login(u)
        return c
    def one(self, sql, *a):
        return self.e.conn.execute(sql, a).fetchone()


class TestManualCredit(Base):
    def test_a_manager_gives_credit_by_hand_it_has_no_sale_value_and_is_audited(self):
        aid = self.e.customer()
        ledger_before = self.one("SELECT COUNT(*) FROM ledger_transactions")[0]
        r = self.login("mg").jpost(
            f"/api/v1/customers/{aid}/credit", {"plan_id": self.pid, "note": "apology"}
        )
        self.assertEqual(r.status_code, 201)
        g = self.one("SELECT source, price_paid, note FROM credit_grants WHERE account_id=?", aid)
        self.assertEqual(tuple(g), ("adjustment", 0, "apology"))
        self.assertEqual(
            self.one("SELECT COUNT(*) FROM ledger_transactions")[0], ledger_before, "no money moved"
        )
        self.assertEqual(self.one("SELECT COUNT(*) FROM audit_log WHERE action='credit.adjusted'")[0], 1)

    def test_a_cashier_cannot_and_a_missing_note_or_plan_is_refused(self):
        aid = self.e.customer()
        self.assertEqual(
            self.login("c1").jpost(
                f"/api/v1/customers/{aid}/credit", {"plan_id": self.pid, "note": "x"}
            ).status_code,
            403
        )
        m = self.login("mg")
        self.assertEqual(
            m.jpost(f"/api/v1/customers/{aid}/credit", {"plan_id": self.pid, "note": "  "}).status_code, 422
        )
        self.assertEqual(
            m.jpost(f"/api/v1/customers/{aid}/credit", {"plan_id": 999, "note": "x"}).status_code, 422
        )
        self.assertEqual(self.one("SELECT COUNT(*) FROM credit_grants")[0], 0)


class TestTokenRevoke(Base):
    def sold(self):
        c1 = self.e.staff(self.one("SELECT id FROM staff WHERE username='c1'")["id"])
        shifts.open_shift(self.e.conn, self.e.cfg, c1, 0, "")
        orders.sell_at_cashier(
            self.e.conn,
            self.e.cfg,
            c1,
            plan_id=self.pid,
            payment_method="cash",
            kind="token",
            idem_key=uuid.uuid4().hex
        )
        return self.one("SELECT id FROM tokens")["id"]

    def test_an_unused_token_is_revoked_once_with_a_reason_and_can_no_longer_be_used(self):
        tid = self.sold()
        r = self.login("mg").jpost(f"/api/v1/tokens/{tid}/revoke", {"reason": "lost the paper"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.one("SELECT status FROM tokens WHERE id=?", tid)["status"], "revoked")
        self.assertEqual(self.one("SELECT COUNT(*) FROM audit_log WHERE action='token.revoked'")[0], 1)
        self.assertEqual(
            self.login("mg").jpost(f"/api/v1/tokens/{tid}/revoke", {"reason": "again"}).status_code, 422
        )

    def test_a_cashier_cannot_revoke(self):
        tid = self.sold()
        self.assertEqual(
            self.login("c1").jpost(f"/api/v1/tokens/{tid}/revoke", {"reason": "x"}).status_code, 403
        )
        self.assertEqual(self.one("SELECT status FROM tokens WHERE id=?", tid)["status"], "unused")

    def test_a_redeemed_token_is_refused(self):
        tid = self.sold()
        self.e.conn.execute("UPDATE tokens SET status='redeemed' WHERE id=?", (tid,))
        with self.assertRaises(orders.OrderError):
            orders.revoke_token(self.e.conn, tid, "x")
        with self.assertRaises(orders.OrderError):
            orders.revoke_token(self.e.conn, 9999, "x")


class TestStaffPasswordReset(Base):
    def test_a_reset_sets_a_forced_change_and_ends_old_sessions(self):
        # (the former locked_until assertion went with the dead lockout machinery: the column
        # is never read anywhere — pair-throttling is the brute-force defence, by design)
        sid = self.one("SELECT id FROM staff WHERE username='c1'")["id"]
        old = self.login("c1")
        self.assertEqual(old.get("/admin/").status_code, 200)
        self.e.conn.execute("UPDATE staff SET failed_attempts=5 WHERE id=?", (sid,))
        accounts.reset_staff_password(self.e.conn, self.e.cfg, sid, "another-long-passphrase")
        row = self.one("SELECT * FROM staff WHERE id=?", sid)
        self.assertEqual((row["must_change_password"], row["failed_attempts"]), (1, 0))
        self.assertTrue(security.verify_password("another-long-passphrase", row["password_hash"])[0])
        self.assertFalse(security.verify_password("a-very-long-passphrase", row["password_hash"])[0])
        self.assertNotEqual(old.get("/admin/").status_code, 200, "the old session was revoked")
        self.assertEqual(self.one("SELECT COUNT(*) FROM audit_log WHERE action='staff.password_reset'")[0], 1)

    def test_a_weak_password_is_refused_and_nothing_changes(self):
        sid = self.one("SELECT id FROM staff WHERE username='c1'")["id"]
        before = self.one("SELECT password_hash FROM staff WHERE id=?", sid)[0]
        with self.assertRaises(accounts.AccountError):
            accounts.reset_staff_password(self.e.conn, self.e.cfg, sid, "short")
        self.assertEqual(self.one("SELECT password_hash FROM staff WHERE id=?", sid)[0], before)


class TestConcurrentDuplicate(Base):
    def create(self, conn=None, **kw):
        a = dict(
            channel="cashier",
            plan_id=self.pid,
            payment_method="cash",
            kind="token",
            idem_scope="s",
            idem_key="same-key"
        )
        a.update(kw)
        return orders.create_order(conn or self.e.conn, self.e.cfg, **a)

    def hide_first_lookup(self):
        """Make the idempotency lookup find nothing once, as if the first request had not committed yet."""
        real, state = self.e.conn.execute, {"skip": True}
        def fake(sql, *a, **k):
            if state["skip"] and "FROM orders WHERE idem_scope" in sql:
                state["skip"] = False
                return real("SELECT * FROM orders WHERE 0")
            return real(sql, *a, **k)
        self.e.conn.execute = fake
        return real

    def test_the_loser_of_a_race_gets_the_first_order_back(self):
        first, created = self.create()
        real = self.hide_first_lookup()
        try:
            second, created2 = self.create()
        finally:
            self.e.conn.execute = real
        self.assertEqual((created, created2, second["id"]), (True, False, first["id"]))
        self.assertEqual(self.one("SELECT COUNT(*) FROM orders")[0], 1)

    def test_the_same_key_with_a_different_request_is_still_an_error_in_a_race(self):
        self.create()
        real = self.hide_first_lookup()
        try:
            with self.assertRaises(Exception) as cm:
                self.create(payment_method="pos")
        finally:
            self.e.conn.execute = real
        self.assertIn("UNIQUE", str(cm.exception))
        self.assertEqual(self.one("SELECT COUNT(*) FROM orders")[0], 1)


class TestSeatWarningRightNow(Base):
    def test_a_table_with_a_reservation_that_is_on_now_warns_the_cashier(self):
        c1 = self.e.staff(self.one("SELECT id FROM staff WHERE username='c1'")["id"])
        shifts.open_shift(self.e.conn, self.e.cfg, c1, 0, "")
        rid = self.e.conn.execute(
            "INSERT INTO resources(name,kind,capacity,price_per_hour,whole_only,created_at,updated_at) "
            "VALUES('Room','room',4,1000,1,?,?)",
            (util.iso(), util.iso())
        ).lastrowid
        aid = self.e.customer()
        now = util.now()
        self.e.conn.execute(
            "INSERT INTO reservations(public_id,resource_id,account_id,starts_at,ends_at,people,status,amount,source,created_at) "
            "VALUES('rsv_now',?,?,?,?,1,'confirmed',100000,'cashier',?)",
            (
                rid,
                aid,
                util.iso(now - timedelta(minutes=10)),
                util.iso(now + timedelta(minutes=50)),
                util.iso()
            )
        )
        with self.assertRaises(seats.SeatError) as cm:
            seats.start(
                self.e.conn,
                self.e.cfg,
                resource_id=rid,
                people=1,
                name="",
                phone="",
                note="",
                staff=c1
            )
        self.assertIn("الان رزرو دارد", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
