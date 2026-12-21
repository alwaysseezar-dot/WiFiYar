"""v5.8.2: finished hotspot users are removed from the router after ROUTER_USER_KEEP_DAYS; DB rows stay; a new purchase re-creates the user."""
import unittest
from tests.support.env import Env
from wifiyar.services import orders, credits
from wifiyar.sync import reconcile

def _sell_and_connect(e, pid, phone):
    aid = e.customer(phone)
    orders.sell_at_cashier(e.conn, e.cfg, e.staff(), plan_id=pid, payment_method="cash", account_id=aid)
    reconcile.reconcile_account(e.conn, e.cfg, e.adapter(), e.routerrow(), aid, password="p1", create=True)
    return aid

def _poll(e):
    return reconcile.poll_router(e.conn, e.cfg, e.adapter(), e.routerrow())

def _ra(e, aid):
    return e.conn.execute("SELECT * FROM router_accounts WHERE account_id=?", (aid,)).fetchone()

class TestRouterUserPurge(unittest.TestCase):
    def setUp(self):
        self.e = Env(ROUTER_USER_KEEP_DAYS="14")
        self.pid = self.e.plan()
    def tearDown(self):
        self.e.close()

    def _finish(self, aid):
        credits.revoke_grants(self.e.conn, account_id=aid)
        reconcile.reconcile_account(self.e.conn, self.e.cfg, self.e.adapter(), self.e.routerrow(), aid)

    def test_finished_user_is_kept_until_the_limit_then_removed_but_db_stays(self):
        e = self.e
        aid = _sell_and_connect(e, self.pid, "09120000001")
        name = _ra(e, aid)["hs_user"]
        self._finish(aid)
        self.assertEqual(_ra(e, aid)["state"], "disabled")
        self.assertIsNotNone(_ra(e, aid)["disabled_since"])
        e.clock.advance(13 * 86400)
        r = _poll(e)
        self.assertEqual(r["purged"], 0)
        self.assertIsNotNone(e.router.user_by_name(name), "still within the keep window")
        e.clock.advance(2 * 86400)
        r = _poll(e)
        self.assertEqual(r["purged"], 1)
        self.assertIsNone(e.router.user_by_name(name), "removed from the router")
        self.assertEqual(_ra(e, aid)["state"], "purged")
        self.assertIsNotNone(
            e.conn.execute("SELECT 1 FROM accounts WHERE id=?", (aid,)).fetchone(), "account stays"
        )
        self.assertGreaterEqual(e.conn.execute("SELECT COUNT(*) c FROM orders").fetchone()["c"], 1)
        self.assertEqual(_poll(e)["purged"], 0, "second poll: nothing more to do")

    def test_user_with_credit_or_live_session_is_never_purged(self):
        e = self.e
        a1 = _sell_and_connect(e, self.pid, "09120000001")
        a2 = _sell_and_connect(e, self.pid, "09120000002")
        n2 = _ra(e, a2)["hs_user"]
        self._finish(a2)
        e.router.add_host("AA:BB:CC:00:00:01", "10.5.0.20")
        e.router.active["*S1"] = {
            "uid": e.router.user_by_name(n2)[".id"],
            "user": n2,
            "address": "10.5.0.20",
            "mac-address": "AA:BB:CC:00:00:01",
            "uptime": 60,
            "bytes-in": 0,
            "bytes-out": 0
        }
        e.clock.advance(30 * 86400)
        # a1 still has credit (it was sold 30 days ago; its time is unused because nobody connected) -> its
        # grant may have expired by time, so give it fresh credit
        orders.sell_at_cashier(
            e.conn, e.cfg, e.staff(), plan_id=self.pid, payment_method="cash", account_id=a1
        )
        r = _poll(e)
        self.assertEqual(r["purged"], 0, "a2 is finished but still had a live session in this poll")
        self.assertEqual(_ra(e, a2)["state"], "disabled")
        r = _poll(e)
        self.assertEqual(_ra(e, a1)["state"], "enabled")
        self.assertEqual(r["purged"], 1, "only the finished one (a2), once its session is gone")
        self.assertEqual(_ra(e, a2)["state"], "purged")
        self.assertIsNotNone(e.router.user_by_name(_ra(e, a1)["hs_user"]))

    def test_new_purchase_after_purge_recreates_the_router_user(self):
        e = self.e
        aid = _sell_and_connect(e, self.pid, "09120000001")
        name = _ra(e, aid)["hs_user"]
        self._finish(aid)
        e.clock.advance(15 * 86400)
        _poll(e)
        self.assertIsNone(e.router.user_by_name(name))
        orders.sell_at_cashier(
            e.conn, e.cfg, e.staff(), plan_id=self.pid, payment_method="cash", account_id=aid
        )
        r = reconcile.reconcile_account(e.conn, e.cfg, e.adapter(), e.routerrow(), aid, password="p2")
        self.assertEqual(r["state"], "enabled")
        u = e.router.user_by_name(name)
        self.assertIsNotNone(u)
        self.assertEqual(_ra(e, aid)["state"], "enabled")
        self.assertIsNone(_ra(e, aid)["disabled_since"])

    def test_zero_disables_purging(self):
        e = self.e
        e.cfg.ROUTER_USER_KEEP_DAYS = 0
        aid = _sell_and_connect(e, self.pid, "09120000001")
        name = _ra(e, aid)["hs_user"]
        self._finish(aid)
        e.clock.advance(400 * 86400)
        self.assertEqual(_poll(e)["purged"], 0)
        self.assertIsNotNone(e.router.user_by_name(name))

    def test_idle_finished_users_cost_no_extra_router_calls_per_poll(self):
        e = self.e
        for i in range(5):
            aid = _sell_and_connect(e, self.pid, "0912000010%d" % i)
            self._finish(aid)
        n0 = e.router.log.count("/ip/hotspot/active/print")
        _poll(e)
        calls = e.router.log.count("/ip/hotspot/active/print") - n0
        self.assertLessEqual(
            calls, 3, "active table is read a constant number of times, not once per finished user"
        )

if __name__ == "__main__":
    unittest.main()
