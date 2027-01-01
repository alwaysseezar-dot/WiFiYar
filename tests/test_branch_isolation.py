"""Cross-branch authorization regressions for WiFiYar Alpha 2.8 (R-02/R-07)."""
import unittest
from unittest.mock import patch
from datetime import timedelta

from tests.support.web import WebEnv
from wifiyar import security, util, routers
from wifiyar.services import accounts
from wifiyar.sync import reconcile
from wifiyar.db import tx
from wifiyar.services import (
    accounts,
    orders,
    reservations,
    tab,
    network,
    wallet,
    seats,
    ledger,
    withdrawals,
    shifts,
    prepay
)


class BranchIsolation(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.conn = self.e.conn
        self.branch_a = 1
        self.branch_b = self.conn.execute(
            "INSERT INTO branches(code,name,created_at) VALUES('branch-b','Branch B',?)",
            (util.iso(),)
        ).lastrowid

        self.manager_a_id = self.e.add_staff("manager-a", "manager", self.branch_a)
        self.manager_b_id = self.e.add_staff("manager-b", "manager", self.branch_b)
        self.owner_a_id = self.e.add_staff("owner-a", "owner", self.branch_a)
        self.global_owner_id = self.e.add_staff("global-owner", "owner", None)
        self.manager_a = self.conn.execute(
            "SELECT * FROM staff WHERE id=?", (self.manager_a_id,)
        ).fetchone()
        self.manager_b = self.conn.execute(
            "SELECT * FROM staff WHERE id=?", (self.manager_b_id,)
        ).fetchone()

        self.client_a = self.e.client()
        self.client_b = self.e.client()
        self.owner_client_a = self.e.client()
        self.client_a.staff_login("manager-a")
        self.client_b.staff_login("manager-b")
        self.owner_client_a.staff_login("owner-a")

        self.account_a = accounts.register_customer(
            self.conn, self.e.cfg, "Customer A", "09120001001",
            "customer-pass-1", branch_id=self.branch_a
        )
        self.account_b = accounts.register_customer(
            self.conn, self.e.cfg, "Customer B", "09120001002",
            "customer-pass-1", branch_id=self.branch_b
        )
        self.shared_account = accounts.register_customer(
            self.conn, self.e.cfg, "Shared Customer", "09120001003",
            "customer-pass-1", branch_id=None
        )

        self.plan_a = self.e.plan(
            code="branch-a-plan", name="Branch A Plan", branch_id=self.branch_a
        )
        self.plan_b = self.e.plan(
            code="branch-b-plan", name="Branch B Plan", branch_id=self.branch_b
        )
        self.order_a, _, _ = orders.sell_at_cashier(
            self.conn, self.e.cfg, self.manager_a, plan_id=self.plan_a,
            payment_method="cash", account_id=self.account_a
        )
        self.order_b, _, _ = orders.sell_at_cashier(
            self.conn, self.e.cfg, self.manager_b, plan_id=self.plan_b,
            payment_method="cash", account_id=self.account_b
        )
        self.shared_order_a, _, _ = orders.sell_at_cashier(
            self.conn, self.e.cfg, self.manager_a, plan_id=self.plan_a,
            payment_method="cash", account_id=self.shared_account
        )
        self.shared_order_b, _, _ = orders.sell_at_cashier(
            self.conn, self.e.cfg, self.manager_b, plan_id=self.plan_b,
            payment_method="cash", account_id=self.shared_account
        )
        self.token_order_b, delivered_b, _ = orders.sell_at_cashier(
            self.conn, self.e.cfg, self.manager_b, plan_id=self.plan_b,
            payment_method="cash", kind="token", quantity=1
        )
        self.token_b = delivered_b["tokens"][0]
        self.order_refund_b, self.refund_accounts_b = orders.refund_order(
            self.conn, self.order_b["id"], None, "branch B refund", "gateway",
            self.manager_b, cfg=self.e.cfg
        )

        self.router_a = dict(self.e.routerrow())
        self.router_b_id = routers.create_router(
            self.conn, self.e.cfg, branch_id=self.branch_b, code="router-b",
            name="Router B", host="127.0.0.1", port=self.e.router.port,
            use_tls=False, username="api", password="s3cret"
        )
        self.router_b = dict(self.conn.execute(
            "SELECT * FROM routers WHERE id=?", (self.router_b_id,)
        ).fetchone())

        self.resource_a = self._resource("Room A", self.branch_a)
        self.resource_b = self._resource("Room B", self.branch_b)
        start = util.iso(util.now() + timedelta(days=3, hours=2))
        self.reservation_a, _ = reservations.create(
            self.conn, self.e.cfg, account_id=self.account_a,
            resource_id=self.resource_a, start=start, minutes=60, people=1,
            source="cashier", staff=self.manager_a
        )
        self.reservation_b, _ = reservations.create(
            self.conn, self.e.cfg, account_id=self.account_b,
            resource_id=self.resource_b, start=start, minutes=60, people=1,
            source="cashier", staff=self.manager_b
        )

        self.charge_a, _ = tab.create_charge(
            self.conn, self.e.cfg, account_id=self.shared_account,
            amount=1000, description="Branch A tab", staff=self.manager_a
        )
        self.charge_b, _ = tab.create_charge(
            self.conn, self.e.cfg, account_id=self.shared_account,
            amount=2000, description="Branch B tab", staff=self.manager_b
        )
        self.session_a = self._session(self.router_a, "AA:BB:CC:00:00:0A", "10.5.0.10")
        self.session_b = self._session(self.router_b, "AA:BB:CC:00:00:0B", "10.5.0.11")
        self.cross_session = self._session(
            self.router_a, "AA:BB:CC:00:00:0C", "10.5.0.12", account_id=self.account_b
        )

    def tearDown(self):
        self.e.close()

    def _resource(self, name, branch_id):
        now = util.iso()
        cur = self.conn.execute(
            "INSERT INTO resources(name,kind,capacity,price_per_hour,per_person,active,branch_id,"
            "sort_order,description,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (name, "room", 2, 10000, 0, 1, branch_id, 100, "", now, now)
        )
        return cur.lastrowid

    def _session(self, router, mac, ip, account_id=None):
        account_id = account_id or self.shared_account
        reconcile.ensure_ra(self.conn, router, account_id)
        ra = reconcile.get_ra(self.conn, router, account_id)
        device_id = reconcile.touch_device(self.conn, account_id, mac, ip)
        now = util.iso()
        cur = self.conn.execute(
            "INSERT INTO sessions(account_id,device_id,router_id,hs_user,router_session_id,mac,ip,"
            "started_at,last_seen_at,bytes_in,bytes_out,uptime_s) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                account_id, device_id, router["id"], ra["hs_user"],
                "*branch-" + str(router["id"]), mac, ip, now, now, 10, 20, 30
            )
        )
        return cur.lastrowid

    def test_lists_and_customer_details_are_isolated_by_branch(self):
        customers = self.client_a.get("/api/v1/customers").get_json()["data"]
        customer_ids = {row["id"] for row in customers}
        self.assertIn(self.account_a, customer_ids)
        self.assertIn(self.shared_account, customer_ids)
        self.assertNotIn(self.account_b, customer_ids)

        orders_a = self.client_a.get("/api/v1/orders").get_json()["data"]
        self.assertIn(self.order_a["id"], {row["id"] for row in orders_a})
        self.assertIn(self.shared_order_a["id"], {row["id"] for row in orders_a})
        self.assertNotIn(self.order_b["id"], {row["id"] for row in orders_a})
        self.assertNotIn(self.shared_order_b["id"], {row["id"] for row in orders_a})

        sessions_a = self.client_a.get("/api/v1/sessions").get_json()["data"]
        self.assertIn(self.session_a, {row["id"] for row in sessions_a})
        self.assertNotIn(self.session_b, {row["id"] for row in sessions_a})
        self.assertNotIn(self.cross_session, {row["id"] for row in sessions_a})

        reservations_a = self.client_a.get("/api/v1/reservations").get_json()["data"]
        self.assertIn(self.reservation_a["id"], {row["reservation_id"] for row in reservations_a})
        self.assertNotIn(self.reservation_b["id"], {row["reservation_id"] for row in reservations_a})

        routers_a = self.client_a.get("/api/v1/routers").get_json()["data"]
        self.assertIn(self.router_a["id"], {row["id"] for row in routers_a})
        self.assertNotIn(self.router_b_id, {row["id"] for row in routers_a})

        resources_a = self.client_a.get("/api/v1/resources").get_json()["data"]
        self.assertIn(self.resource_a, {row["id"] for row in resources_a})
        self.assertNotIn(self.resource_b, {row["id"] for row in resources_a})

        plans_a = self.client_a.get("/api/v1/plans").get_json()["data"]
        self.assertIn(self.plan_a, {row["id"] for row in plans_a})
        self.assertNotIn(self.plan_b, {row["id"] for row in plans_a})

        tokens_a = self.client_a.get("/api/v1/tokens").get_json()["data"]
        self.assertNotIn(self.token_b["id"], {row["id"] for row in tokens_a})

        refunds_a = self.client_a.get("/api/v1/order-refunds").get_json()["data"]
        self.assertNotIn(self.order_refund_b, {row["id"] for row in refunds_a})

        shared_detail = self.client_a.get(
            f"/api/v1/customers/{self.shared_account}"
        ).get_json()["data"]
        detail_order_ids = {row["id"] for row in shared_detail["orders"]}
        self.assertIn(self.shared_order_a["id"], detail_order_ids)
        self.assertNotIn(self.shared_order_b["id"], detail_order_ids)

    def test_direct_id_reads_and_writes_cannot_cross_branches(self):
        self.assertEqual(
            self.client_a.get(f"/api/v1/customers/{self.account_b}").status_code, 404
        )
        self.assertEqual(
            self.client_a.get(f"/api/v1/orders/{self.order_b['id']}").status_code, 404
        )
        self.assertEqual(
            self.client_a.jpost(
                f"/api/v1/customers/{self.account_b}/status", {"status": "suspended"}
            ).status_code,
            404
        )
        self.assertEqual(
            self.client_a.jpost(
                f"/api/v1/customers/{self.account_b}/password", {"password": "temporary-pass-1"}
            ).status_code,
            404
        )
        before = self.conn.execute("SELECT COUNT(*) n FROM orders").fetchone()["n"]
        response = self.client_a.jpost(
            "/api/v1/sales",
            {
                "account_id": self.account_b,
                "plan_id": self.plan_a,
                "payment_method": "cash",
                "kind": "credit"
            },
            headers={"Idempotency-Key": "branch-cross-sale"}
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) n FROM orders").fetchone()["n"], before)

        self.assertEqual(
            self.client_a.jpost(
                f"/api/v1/orders/{self.order_b['id']}/correct", {"reason": "cross branch"}
            ).status_code,
            404
        )
        self.assertEqual(
            self.client_a.jpost(
                f"/api/v1/reservations/{self.reservation_b['id']}/cancel", {}
            ).status_code,
            404
        )
        self.assertEqual(
            self.client_a.jpost(
                f"/api/v1/order-refunds/{self.order_refund_b}/done", {"method": "gateway"}
            ).status_code,
            404
        )
        self.assertEqual(
            self.conn.execute(
                "SELECT status FROM refunds WHERE id=?", (self.order_refund_b,)
            ).fetchone()["status"],
            "due"
        )

    def test_shared_customer_tab_is_readable_but_collections_stay_branch_local(self):
        tab_view = self.client_a.get(
            f"/api/v1/customers/{self.shared_account}/tab"
        ).get_json()["data"]
        charge_ids = {row["id"] for row in tab_view["charges"]}
        self.assertIn(self.charge_a["id"], charge_ids)
        self.assertNotIn(self.charge_b["id"], charge_ids)
        self.assertEqual(tab_view["balance_due"], 1000)

        response = self.client_a.jpost(
            f"/api/v1/customers/{self.shared_account}/collect",
            {"amount": 1000, "method": "cash"}
        )
        self.assertEqual(response.status_code, 201, response.get_data(as_text=True))
        state_a = self.conn.execute(
            "SELECT status FROM charges WHERE id=?", (self.charge_a["id"],)
        ).fetchone()["status"]
        state_b = self.conn.execute(
            "SELECT status FROM charges WHERE id=?", (self.charge_b["id"],)
        ).fetchone()["status"]
        self.assertEqual(state_a, "paid")
        self.assertEqual(state_b, "open")
        self.assertEqual(
            self.client_a.jpost(
                f"/api/v1/charges/{self.charge_b['id']}/void", {"reason": "cross branch"}
            ).status_code,
            404
        )

    def test_html_charge_void_hides_foreign_branch_charges_and_allows_own(self):
        before_foreign = self.conn.execute(
            "SELECT status,paid_amount FROM charges WHERE id=?", (self.charge_b["id"],)
        ).fetchone()
        foreign = self.owner_client_a.post(
            f"/admin/charges/{self.charge_b['id']}/void",
            {"reason": "cross-branch test"},
            page="/admin/tab"
        )
        self.assertEqual(foreign.status_code, 404)
        after_foreign = self.conn.execute(
            "SELECT status,paid_amount FROM charges WHERE id=?", (self.charge_b["id"],)
        ).fetchone()
        self.assertEqual(dict(after_foreign), dict(before_foreign))

        own = self.owner_client_a.post(
            f"/admin/charges/{self.charge_a['id']}/void",
            {"reason": "same-branch test"},
            page="/admin/tab"
        )
        self.assertEqual(own.status_code, 302)
        own_status = self.conn.execute(
            "SELECT status FROM charges WHERE id=?", (self.charge_a["id"],)
        ).fetchone()["status"]
        self.assertEqual(own_status, "void")

    def test_html_withdrawal_refund_and_token_actions_hide_foreign_branch_rows(self):
        # A known foreign token id must be indistinguishable from a missing token.
        token_before = self.conn.execute(
            "SELECT status FROM tokens WHERE id=?", (self.token_b["id"],)
        ).fetchone()["status"]
        self.assertEqual(token_before, "unused")
        foreign_token = self.owner_client_a.post(
            f"/admin/tokens/{self.token_b['id']}/revoke",
            {"reason": "cross-branch test"},
            page="/admin/tokens"
        )
        self.assertEqual(foreign_token.status_code, 404)
        self.assertEqual(
            self.conn.execute(
                "SELECT status FROM tokens WHERE id=?", (self.token_b["id"],)
            ).fetchone()["status"],
            "unused"
        )

        _, delivered_a, _ = orders.sell_at_cashier(
            self.conn, self.e.cfg, self.manager_a, plan_id=self.plan_a,
            payment_method="cash", kind="token", quantity=1
        )
        token_a = delivered_a["tokens"][0]
        own_token = self.owner_client_a.post(
            f"/admin/tokens/{token_a['id']}/revoke",
            {"reason": "same-branch test"},
            page="/admin/tokens"
        )
        self.assertEqual(own_token.status_code, 302)
        self.assertEqual(
            self.conn.execute(
                "SELECT status FROM tokens WHERE id=?", (token_a["id"],)
            ).fetchone()["status"],
            "revoked"
        )

        # A refund id from Branch B must not disclose its existence or change its status.
        self.assertEqual(
            self.conn.execute(
                "SELECT status FROM refunds WHERE id=?", (self.order_refund_b,)
            ).fetchone()["status"],
            "due"
        )
        foreign_refund = self.owner_client_a.post(
            f"/admin/order-refunds/{self.order_refund_b}/done",
            {"method": "gateway"},
            page="/admin/orders"
        )
        self.assertEqual(foreign_refund.status_code, 404)
        self.assertEqual(
            self.conn.execute(
                "SELECT status FROM refunds WHERE id=?", (self.order_refund_b,)
            ).fetchone()["status"],
            "due"
        )

        own_refund, _ = orders.refund_order(
            self.conn, self.order_a["id"], None, "Branch A refund", "gateway",
            self.manager_a, cfg=self.e.cfg
        )
        own_refund_response = self.owner_client_a.post(
            f"/admin/order-refunds/{own_refund}/done",
            {"method": "gateway"},
            page="/admin/orders"
        )
        self.assertEqual(own_refund_response.status_code, 302)
        self.assertEqual(
            self.conn.execute(
                "SELECT status FROM refunds WHERE id=?", (own_refund,)
            ).fetchone()["status"],
            "done"
        )

        # The request is listed by its current account branch; foreign ids are still hidden.
        credit = wallet._entry(
            self.conn, self.account_a, 100000, "topup_cash",
            staff=self.manager_a, branch_id=self.branch_a
        )
        ledger.post_wallet_topup(self.conn, credit, ledger.METHOD_ACCOUNT["cash"])
        account = self.conn.execute(
            "SELECT * FROM accounts WHERE id=?", (self.account_a,)
        ).fetchone()
        withdrawal = withdrawals.request(self.conn, self.e.cfg, account, 30000)
        before_withdrawal = withdrawals.get(self.conn, withdrawal["id"])["status"]
        self.assertEqual(before_withdrawal, "requested")
        foreign_withdrawal = self.client_b.post(
            f"/admin/withdrawals/{withdrawal['id']}/reject",
            {"reason": "cross-branch test"},
            page="/admin/withdrawals"
        )
        self.assertEqual(foreign_withdrawal.status_code, 404)
        self.assertEqual(
            withdrawals.get(self.conn, withdrawal["id"])["status"],
            "requested"
        )
        own_withdrawal = self.owner_client_a.post(
            f"/admin/withdrawals/{withdrawal['id']}/reject",
            {"reason": "same-branch test"},
            page="/admin/withdrawals"
        )
        self.assertEqual(own_withdrawal.status_code, 302)
        self.assertEqual(
            withdrawals.get(self.conn, withdrawal["id"])["status"],
            "rejected"
        )

    def test_html_customer_tab_and_reservation_actions_hide_foreign_objects(self):
        # Customer status and password are strict branch-owned actions (shared accounts are read-only).
        for aid in (self.account_b, self.shared_account):
            before = self.conn.execute(
                "SELECT status,password_hash FROM accounts WHERE id=?", (aid,)
            ).fetchone()
            status_response = self.owner_client_a.post(
                f"/admin/customers/{aid}/status", {"status": "suspended"},
                page=f"/admin/customers/{aid}"
            )
            password_response = self.owner_client_a.post(
                f"/admin/customers/{aid}/password", {"password": "temporary-pass-1"},
                page=f"/admin/customers/{aid}"
            )
            self.assertEqual(status_response.status_code, 404)
            self.assertEqual(password_response.status_code, 404)
            after = self.conn.execute(
                "SELECT status,password_hash FROM accounts WHERE id=?", (aid,)
            ).fetchone()
            self.assertEqual(dict(after), dict(before))

        # A foreign account id cannot be used to charge, collect, top up or adjust credit.
        charge_count = self.conn.execute("SELECT COUNT(*) n FROM charges").fetchone()["n"]
        wallet_before = wallet.balance(self.conn, self.account_b)
        for suffix, data in (
            ("charge", {"amount": "1000", "description": "cross-branch"}),
            ("collect", {"amount": "1000", "method": "cash"}),
            ("wallet-topup", {"amount": "1000", "method": "cash"}),
            ("wallet-adjust", {"amount": "1000", "reason": "cross-branch"})
        ):
            response = self.owner_client_a.post(
                f"/admin/tab/{self.account_b}/{suffix}", data, page="/admin/tab"
            )
            self.assertEqual(response.status_code, 404, suffix)
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) n FROM charges").fetchone()["n"],
            charge_count
        )
        self.assertEqual(wallet.balance(self.conn, self.account_b), wallet_before)

        # The matching same-branch tab operation remains available.
        own_charge = self.owner_client_a.post(
            f"/admin/tab/{self.account_a}/charge",
            {"amount": "1000", "description": "same-branch"},
            page=f"/admin/tab/{self.account_a}"
        )
        self.assertEqual(own_charge.status_code, 302)
        own_charge_row = self.conn.execute(
            "SELECT branch_id FROM charges WHERE account_id=? ORDER BY id DESC LIMIT 1",
            (self.account_a,)
        ).fetchone()
        self.assertEqual(own_charge_row["branch_id"], self.branch_a)

        # Reservation actions are scoped by BOTH customer and resource branch.
        reservation_status = self.conn.execute(
            "SELECT status FROM reservations WHERE id=?", (self.reservation_b["id"],)
        ).fetchone()["status"]
        foreign_action = self.owner_client_a.post(
            f"/admin/reservations/{self.reservation_b['id']}/confirm", {},
            page="/admin/reservations"
        )
        self.assertEqual(foreign_action.status_code, 404)
        self.assertEqual(
            self.conn.execute(
                "SELECT status FROM reservations WHERE id=?", (self.reservation_b["id"],)
            ).fetchone()["status"],
            reservation_status
        )

        # Create a due refund through the domain helper, then verify the route hides it cross-branch.
        reservation = self.conn.execute(
            "SELECT * FROM reservations WHERE id=?", (self.reservation_b["id"],)
        ).fetchone()
        with tx(self.conn):
            refund_id = prepay._refund(
                self.conn, self.e.cfg, reservation, 1000, "branch isolation test"
            )
        foreign_refund = self.owner_client_a.post(
            f"/admin/reservation-refunds/{refund_id}/done",
            {"method": "gateway"}, page="/admin/reservations"
        )
        self.assertEqual(foreign_refund.status_code, 404)
        self.assertEqual(
            self.conn.execute(
                "SELECT status FROM reservation_refunds WHERE id=?", (refund_id,)
            ).fetchone()["status"],
            "due"
        )
        own_refund = self.client_b.post(
            f"/admin/reservation-refunds/{refund_id}/done",
            {"method": "gateway"}, page="/admin/reservations"
        )
        self.assertEqual(own_refund.status_code, 302)
        self.assertEqual(
            self.conn.execute(
                "SELECT status FROM reservation_refunds WHERE id=?", (refund_id,)
            ).fetchone()["status"],
            "done"
        )

        # Reject a cross-branch resource before creating/upserting a cashier account.
        accounts_before = self.conn.execute("SELECT COUNT(*) n FROM accounts").fetchone()["n"]
        foreign_resource = self.owner_client_a.post(
            "/admin/reservations/new",
            {
                "phone": "09127770077", "name": "Foreign Resource",
                "resource_id": str(self.resource_b),
                "date": util.iso(util.now() + timedelta(days=3)).split("T")[0],
                "time": "10:00", "hours": "1", "people": "1", "idem": "foreign-resource"
            },
            page="/admin/reservations"
        )
        self.assertEqual(foreign_resource.status_code, 404)
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) n FROM accounts").fetchone()["n"],
            accounts_before
        )

    def test_html_shift_actions_hide_foreign_branch_shift_ids(self):
        shift = shifts.open_shift(self.conn, self.e.cfg, self.manager_b, 0)
        closed = shifts.close(
            self.conn, self.e.cfg, self.manager_b, None, "force-close for test",
            None, None, forced=True, shift_id=shift["id"]
        )
        self.assertEqual(closed["status"], "closed")
        review_before = self.conn.execute(
            "SELECT needs_review,review_note FROM cash_shifts WHERE id=?", (shift["id"],)
        ).fetchone()
        foreign_review = self.owner_client_a.post(
            f"/admin/shifts/{shift['id']}/review", {"comment": "cross branch"},
            page="/admin/shifts"
        )
        self.assertEqual(foreign_review.status_code, 404)
        review_after = self.conn.execute(
            "SELECT needs_review,review_note FROM cash_shifts WHERE id=?", (shift["id"],)
        ).fetchone()
        self.assertEqual(dict(review_after), dict(review_before))

        own_review = self.client_b.post(
            f"/admin/shifts/{shift['id']}/review", {"comment": "same branch"},
            page="/admin/shifts"
        )
        self.assertEqual(own_review.status_code, 302)
        self.assertEqual(
            self.conn.execute(
                "SELECT needs_review FROM cash_shifts WHERE id=?", (shift["id"],)
            ).fetchone()["needs_review"],
            0
        )

        open_shift = shifts.open_shift(self.conn, self.e.cfg, self.manager_b, 0)
        foreign_close = self.owner_client_a.post(
            f"/admin/shifts/{open_shift['id']}/force-close",
            {"counted_cash": "0", "note": "cross branch"},
            page="/admin/shifts"
        )
        self.assertEqual(foreign_close.status_code, 404)
        self.assertEqual(
            shifts.get_shift(self.conn, open_shift["id"])["status"],
            "open"
        )
        own_close = self.client_b.post(
            f"/admin/shifts/{open_shift['id']}/force-close",
            {"counted_cash": "0", "note": "same branch"},
            page="/admin/shifts"
        )
        self.assertEqual(own_close.status_code, 302)
        self.assertEqual(
            shifts.get_shift(self.conn, open_shift["id"])["status"],
            "closed"
        )

    def _cafe_service_call(self, resource_id, public_id, device_id):
        now = util.iso()
        cur = self.conn.execute(
            "INSERT INTO cafe_service_calls(public_id,resource_id,note,status,device_id,"
            "idempotency_key,request_hash,created_at) VALUES(?,?,?,'open',?,?,?,?)",
            (public_id, resource_id, "", device_id, "idem-" + public_id, "hash-" + public_id, now)
        )
        return cur.lastrowid

    def test_waiter_call_queue_hides_foreign_branches_and_allows_shared_resources(self):
        shared_resource = self._resource("Shared Room", None)
        call_a = self._cafe_service_call(self.resource_a, "svc_branch_a", "device-branch-a")
        call_b = self._cafe_service_call(self.resource_b, "svc_branch_b", "device-branch-b")
        call_shared = self._cafe_service_call(shared_resource, "svc_shared", "device-shared")

        page_a = self.client_a.get("/admin/service-calls")
        self.assertEqual(page_a.status_code, 200)
        html_a = page_a.get_data(as_text=True)
        self.assertIn("Room A", html_a)
        self.assertIn("Shared Room", html_a)
        self.assertNotIn("Room B", html_a)

        page_b = self.client_b.get("/admin/service-calls")
        self.assertEqual(page_b.status_code, 200)
        html_b = page_b.get_data(as_text=True)
        self.assertIn("Room B", html_b)
        self.assertIn("Shared Room", html_b)
        self.assertNotIn("Room A", html_b)

        foreign_before = dict(self.conn.execute(
            "SELECT status,completed_at,completed_by FROM cafe_service_calls WHERE id=?",
            (call_b,)
        ).fetchone())
        foreign_complete = self.client_a.post(
            f"/admin/service-calls/{call_b}/complete", page="/admin/service-calls"
        )
        self.assertEqual(foreign_complete.status_code, 404)
        foreign_after = dict(self.conn.execute(
            "SELECT status,completed_at,completed_by FROM cafe_service_calls WHERE id=?",
            (call_b,)
        ).fetchone())
        self.assertEqual(foreign_after, foreign_before)

        own_complete = self.client_a.post(
            f"/admin/service-calls/{call_a}/complete", page="/admin/service-calls"
        )
        self.assertEqual(own_complete.status_code, 302)
        own_after = self.conn.execute(
            "SELECT status,completed_by FROM cafe_service_calls WHERE id=?", (call_a,)
        ).fetchone()
        self.assertEqual(own_after["status"], "completed")
        self.assertEqual(own_after["completed_by"], self.manager_a_id)

        shared_complete = self.client_b.post(
            f"/admin/service-calls/{call_shared}/complete", page="/admin/service-calls"
        )
        self.assertEqual(shared_complete.status_code, 302)
        shared_after = self.conn.execute(
            "SELECT status,completed_by FROM cafe_service_calls WHERE id=?", (call_shared,)
        ).fetchone()
        self.assertEqual(shared_after["status"], "completed")
        self.assertEqual(shared_after["completed_by"], self.manager_b_id)

    def test_branch_scoped_html_views_and_global_admin_guards(self):
        customers = self.client_a.get("/admin/customers")
        self.assertEqual(customers.status_code, 200)
        html = customers.get_data(as_text=True)
        self.assertIn("Customer A", html)
        self.assertNotIn("Customer B", html)

        detail_b = self.client_a.get(f"/admin/customers/{self.account_b}")
        self.assertEqual(detail_b.status_code, 404)

        resources = self.client_a.get("/admin/resources")
        self.assertEqual(resources.status_code, 200)
        resource_html = resources.get_data(as_text=True)
        self.assertIn("Room A", resource_html)
        self.assertNotIn("Room B", resource_html)

        reservations_page = self.client_a.get("/admin/reservations?view=upcoming")
        self.assertEqual(reservations_page.status_code, 200)
        reservation_html = reservations_page.get_data(as_text=True)
        self.assertIn("Room A", reservation_html)
        self.assertNotIn("Room B", reservation_html)

        routers_page = self.client_a.get("/admin/routers")
        self.assertEqual(routers_page.status_code, 200)
        router_html = routers_page.get_data(as_text=True)
        self.assertNotIn("router-b", router_html)

        plans_page = self.client_a.get("/admin/plans")
        self.assertEqual(plans_page.status_code, 200)
        plans_html = plans_page.get_data(as_text=True)
        self.assertIn("Branch A Plan", plans_html)
        self.assertNotIn("Branch B Plan", plans_html)

        staff_page = self.owner_client_a.get("/admin/staff")
        self.assertEqual(staff_page.status_code, 200)
        staff_html = staff_page.get_data(as_text=True)
        self.assertIn("manager-a", staff_html)
        self.assertNotIn("manager-b", staff_html)

        for path in ("/admin/settings", "/admin/health", "/admin/audit", "/admin/backups"):
            response = self.owner_client_a.get(path)
            self.assertEqual(response.status_code, 403, path)

    def test_global_api_key_remains_global_but_branch_owner_cannot_use_global_admin_apis(self):
        key = security.create_api_key(
            self.conn, "global-read", {"customers:read"}, self.global_owner_id
        )
        global_client = self.e.client()
        response = global_client.get(
            "/api/v1/customers", headers={"Authorization": "Bearer " + key}
        )
        self.assertEqual(response.status_code, 200)
        global_ids = {row["id"] for row in response.get_json()["data"]}
        self.assertIn(self.account_a, global_ids)
        self.assertIn(self.account_b, global_ids)

        for path in (
            "/api/v1/settings",
            "/api/v1/health",
            "/api/v1/audit",
            "/api/v1/audit/verify",
            "/api/v1/backups",
            "/api/v1/api-keys",
            "/api/v1/webhooks"
        ):
            self.assertEqual(
                self.owner_client_a.get(path).status_code, 403, path
            )

    def test_device_lists_and_customer_details_follow_router_branch(self):
        # The same physical device can have one open session on each branch.
        # Each branch must see its own online count, not the global session count.
        self._session(
            self.router_b, "AA:BB:CC:00:00:0A", "10.5.0.13",
            account_id=self.shared_account
        )
        devices_a = network.account_devices(
            self.conn, self.shared_account, all_=True, branch_id=self.branch_a
        )
        devices_b = network.account_devices(
            self.conn, self.shared_account, all_=True, branch_id=self.branch_b
        )
        self.assertEqual(
            {d["mac"] for d in devices_a}, {"AA:BB:CC:00:00:0A"}
        )
        self.assertEqual(
            {d["mac"] for d in devices_b},
            {"AA:BB:CC:00:00:0A", "AA:BB:CC:00:00:0B"}
        )
        device_a = next(d for d in devices_a if d["mac"] == "AA:BB:CC:00:00:0A")
        device_b = next(d for d in devices_b if d["mac"] == "AA:BB:CC:00:00:0A")
        self.assertEqual(device_a["online"], 1)
        self.assertEqual(device_b["online"], 1)

        detail = self.owner_client_a.get(
            f"/api/v1/customers/{self.shared_account}"
        ).get_json()["data"]
        self.assertEqual(
            {d["mac"] for d in detail["devices"]}, {"AA:BB:CC:00:00:0A"}
        )
        self.assertEqual(
            {s["router_id"] for s in detail["sessions"]}, {self.router_a["id"]}
        )

    def test_branch_accounting_links_cannot_be_written_for_shared_or_foreign_rows(self):
        shared = self.owner_client_a.jpost(
            f"/api/v1/links/erp/customer/{self.shared_account}",
            {"ref": "shared-customer-ref"},
            method="put"
        )
        self.assertEqual(shared.status_code, 404)

        foreign = self.owner_client_a.jpost(
            f"/api/v1/links/erp/customer/{self.account_b}",
            {"ref": "foreign-customer-ref"},
            method="put"
        )
        self.assertEqual(foreign.status_code, 404)

        own = self.owner_client_a.jpost(
            f"/api/v1/links/erp/customer/{self.account_a}",
            {"ref": "branch-a-customer-ref"},
            method="put"
        )
        self.assertEqual(own.status_code, 200, own.get_data(as_text=True))
        stored = self.conn.execute(
            "SELECT ref FROM external_refs WHERE system='erp' "
            "AND entity='customer' AND entity_id=?",
            (self.account_a,)
        ).fetchone()
        self.assertEqual(stored["ref"], "branch-a-customer-ref")
        self.assertIsNone(self.conn.execute(
            "SELECT id FROM external_refs WHERE system='erp' "
            "AND entity='customer' AND entity_id=?",
            (self.shared_account,)
        ).fetchone())

    def test_branch_owner_cannot_change_shared_customer_status_or_password(self):
        before = self.conn.execute(
            "SELECT status,password_hash FROM accounts WHERE id=?",
            (self.shared_account,)
        ).fetchone()

        for path in (
            f"/api/v1/customers/{self.shared_account}/status",
            f"/api/v1/customers/{self.shared_account}/password"
        ):
            payload = (
                {"status": "suspended"}
                if path.endswith("/status")
                else {"password": "Temporary-Pass-2026"}
            )
            response = self.owner_client_a.jpost(path, payload)
            self.assertEqual(response.status_code, 404, path)

        self.owner_client_a.post(
            f"/admin/customers/{self.shared_account}/status",
            {"status": "suspended"},
            page=f"/admin/customers/{self.shared_account}"
        )
        self.owner_client_a.post(
            f"/admin/customers/{self.shared_account}/password",
            {"password": "Temporary-Pass-2026"},
            page=f"/admin/customers/{self.shared_account}"
        )

        after = self.conn.execute(
            "SELECT status,password_hash FROM accounts WHERE id=?",
            (self.shared_account,)
        ).fetchone()
        self.assertEqual(after["status"], before["status"])
        self.assertEqual(after["password_hash"], before["password_hash"])

    def test_branch_device_block_cannot_mutate_cross_branch_or_shared_devices(self):
        cross_device = self.conn.execute(
            "SELECT id,blocked FROM devices WHERE account_id=? AND mac=?",
            (self.account_b, "AA:BB:CC:00:00:0C")
        ).fetchone()
        shared_device = self.conn.execute(
            "SELECT id,blocked FROM devices WHERE account_id=? AND mac=?",
            (self.shared_account, "AA:BB:CC:00:00:0A")
        ).fetchone()
        self.assertIsNotNone(cross_device)
        self.assertIsNotNone(shared_device)

        for device in (cross_device, shared_device):
            html = self.owner_client_a.post(
                f"/admin/devices/{device['id']}/block",
                {"blocked": "1"},
                page=f"/admin/customers/{self.account_a}"
            )
            self.assertEqual(html.status_code, 404)
            self.assertEqual(
                self.conn.execute(
                    "SELECT blocked FROM devices WHERE id=?", (device["id"],)
                ).fetchone()["blocked"],
                0
            )
            api = self.owner_client_a.jpost(
                f"/api/v1/devices/{device['id']}/block", {"blocked": True}
            )
            self.assertEqual(api.status_code, 404)
            self.assertEqual(
                self.conn.execute(
                    "SELECT blocked FROM devices WHERE id=?", (device["id"],)
                ).fetchone()["blocked"],
                0
            )

        own_session = self._session(
            self.router_a, "AA:BB:CC:00:00:0D", "10.5.0.14",
            account_id=self.account_a
        )
        own_device = self.conn.execute(
            "SELECT id FROM devices WHERE account_id=? AND mac=?",
            (self.account_a, "AA:BB:CC:00:00:0D")
        ).fetchone()
        self.assertIsNotNone(own_session)
        allowed = self.owner_client_a.post(
            f"/admin/devices/{own_device['id']}/block",
            {"blocked": "1"},
            page=f"/admin/customers/{self.account_a}"
        )
        self.assertEqual(allowed.status_code, 302)
        self.assertEqual(
            self.conn.execute(
                "SELECT blocked FROM devices WHERE id=?", (own_device["id"],)
            ).fetchone()["blocked"],
            1
        )

    def test_branch_owner_cannot_create_or_activate_staff_outside_branch(self):
        created = self.owner_client_a.jpost(
            "/api/v1/staff",
            {
                "username": "branch-b-forbidden",
                "name": "Forbidden",
                "role": "cashier",
                "password": "Temporary-Pass-2026",
                "branch_id": self.branch_b
            }
        )
        self.assertEqual(created.status_code, 404)
        self.assertIsNone(self.conn.execute(
            "SELECT id FROM staff WHERE username='branch-b-forbidden'"
        ).fetchone())

        api_toggle = self.owner_client_a.jpost(
            f"/api/v1/staff/{self.manager_b_id}/active", {"active": False}
        )
        self.assertEqual(api_toggle.status_code, 404)

        page_create = self.owner_client_a.post(
            "/admin/staff",
            {
                "username": "branch-b-forbidden-page",
                "name": "Forbidden",
                "role": "cashier",
                "password": "Temporary-Pass-2026",
                "branch_id": str(self.branch_b)
            },
            page="/admin/staff"
        )
        self.assertEqual(page_create.status_code, 404)
        page_toggle = self.owner_client_a.post(
            f"/admin/staff/{self.manager_b_id}/active",
            {"active": "0"},
            page="/admin/staff"
        )
        self.assertEqual(page_toggle.status_code, 404)
        active = self.conn.execute(
            "SELECT active FROM staff WHERE id=?", (self.manager_b_id,)
        ).fetchone()["active"]
        self.assertEqual(active, 1)

    def test_withdrawal_rejection_returns_credit_to_the_original_branch(self):
        credit = wallet._entry(
            self.conn, self.account_a, 100000, "topup_cash",
            staff=self.manager_a, branch_id=self.branch_a
        )
        ledger.post_wallet_topup(self.conn, credit, ledger.METHOD_ACCOUNT["cash"])
        account = self.conn.execute(
            "SELECT * FROM accounts WHERE id=?", (self.account_a,)
        ).fetchone()
        request = withdrawals.request(self.conn, self.e.cfg, account, 30000)

        # A customer account may be reassigned while a request is pending.
        # The return must still reverse the hold in the original accounting branch.
        self.conn.execute(
            "UPDATE accounts SET branch_id=? WHERE id=?", (self.branch_b, self.account_a)
        )
        withdrawals.reject(
            self.conn, request["id"], self.manager_b, "branch reassignment test"
        )

        entries = self.conn.execute(
            "SELECT kind,branch_id FROM wallet_entries "
            "WHERE ref_type='withdrawal' AND ref_id=? ORDER BY id",
            (request["id"],)
        ).fetchall()
        self.assertEqual(
            [(e["kind"], e["branch_id"]) for e in entries],
            [("withdraw", self.branch_a), ("withdraw_return", self.branch_a)]
        )
        txns = self.conn.execute(
            "SELECT branch_id FROM ledger_transactions "
            "WHERE kind='wallet_withdrawal' AND ref_type='wallet_entry' "
            "AND ref_id IN (SELECT id FROM wallet_entries WHERE ref_type='withdrawal' AND ref_id=?) "
            "ORDER BY id",
            (request["id"],)
        ).fetchall()
        self.assertEqual([t["branch_id"] for t in txns], [self.branch_a, self.branch_a])
        self.assertEqual(wallet.balance(self.conn, self.account_a), 100000)

    def test_withdrawal_payout_keeps_the_original_hold_branch(self):
        credit = wallet._entry(
            self.conn, self.account_a, 100000, "topup_cash",
            staff=self.manager_a, branch_id=self.branch_a
        )
        ledger.post_wallet_topup(self.conn, credit, ledger.METHOD_ACCOUNT["cash"])
        account = self.conn.execute(
            "SELECT * FROM accounts WHERE id=?", (self.account_a,)
        ).fetchone()
        request = withdrawals.request(self.conn, self.e.cfg, account, 30000)

        self.conn.execute(
            "UPDATE accounts SET branch_id=? WHERE id=?", (self.branch_b, self.account_a)
        )
        withdrawals.approve(self.conn, request["id"], self.manager_b)
        shifts.open_shift(self.conn, self.e.cfg, self.manager_b, 0)
        withdrawals.done(self.conn, self.e.cfg, request["id"], self.manager_b)

        payout = self.conn.execute(
            "SELECT branch_id FROM ledger_transactions "
            "WHERE kind='wallet_payout' AND ref_type='withdrawal' AND ref_id=?",
            (request["id"],)
        ).fetchone()
        self.assertIsNotNone(payout)
        self.assertEqual(payout["branch_id"], self.branch_a)
        self.assertEqual(wallet.balance(self.conn, self.account_a), 70000)

    def test_orders_derive_plan_branch_and_reject_account_plan_mismatch(self):
        order, created = orders.create_order(
            self.conn,
            self.e.cfg,
            channel="cashier",
            plan_id=self.plan_b,
            account_id=self.shared_account,
            payment_method="cash",
            staff=self.manager_b
        )
        self.assertTrue(created)
        self.assertEqual(order["branch_id"], self.branch_b)

        with self.assertRaises(orders.OrderError):
            orders.create_order(
                self.conn,
                self.e.cfg,
                channel="cashier",
                plan_id=self.plan_a,
                account_id=self.account_b,
                payment_method="cash",
                staff=self.manager_a
            )

    def test_reservations_reject_customer_and_resource_from_different_branches(self):
        start = util.iso(util.now() + timedelta(days=4, hours=2))
        with self.assertRaises(reservations.ResError):
            reservations.create(
                self.conn,
                self.e.cfg,
                account_id=self.account_b,
                resource_id=self.resource_a,
                start=start,
                minutes=60,
                people=1,
                source="cashier",
                staff=self.manager_a
            )

    def test_wallet_is_customer_wide_but_entries_keep_their_branch(self):
        credit = wallet._entry(
            self.conn,
            self.shared_account,
            1000,
            "topup_cash",
            staff=self.manager_b,
            branch_id=self.branch_b
        )
        self.assertEqual(credit["branch_id"], self.branch_b)
        self.assertEqual(wallet.balance(self.conn, self.shared_account), 1000)

        debit = wallet._entry(
            self.conn,
            self.shared_account,
            -400,
            "spend_tab",
            staff=self.manager_a,
            branch_id=self.branch_a
        )
        self.assertEqual(debit["branch_id"], self.branch_a)
        self.assertEqual(wallet.balance(self.conn, self.shared_account), 600)

    def test_branch_kick_rejects_an_account_owned_by_another_branch(self):
        class FakePool:
            def __init__(self):
                self.router_ids = []
            def get(self, router):
                self.router_ids.append(router["id"])
                return self
            def kick(self, user=None, mac=None):
                return True
            def drop(self, router):
                return None

        pool = FakePool()
        network.kick(
            self.conn,
            self.e.cfg,
            pool,
            self.account_b,
            reason="cross-branch-account-test",
            branch_id=self.branch_a
        )
        self.assertEqual(pool.router_ids, [])
        cross_session = self.conn.execute(
            "SELECT ended_at FROM sessions WHERE id=?", (self.cross_session,)
        ).fetchone()
        self.assertIsNone(cross_session["ended_at"])

    def test_seat_session_derives_resource_branch_and_rejects_mismatch(self):
        session, created = seats.start(
            self.conn,
            self.e.cfg,
            resource_id=self.resource_b,
            people=1,
            name="Shared Customer",
            phone="09120001003",
            note="shared account in branch B",
            staff=self.manager_b
        )
        self.assertTrue(created)
        self.assertEqual(session["branch_id"], self.branch_b)

        with self.assertRaises(seats.SeatError):
            seats.start(
                self.conn,
                self.e.cfg,
                resource_id=self.resource_a,
                people=1,
                name="Customer B",
                phone="09120001002",
                note="branch isolation test",
                staff=self.manager_a
            )

    def test_router_reconciliation_skips_accounts_from_another_branch(self):
        result = reconcile.reconcile_account(
            self.conn, self.e.cfg, None, self.router_a, self.account_b
        )
        self.assertEqual(result["state"], "skipped")
        self.assertEqual(result["reason"], "branch_mismatch")

    def test_branch_kick_never_disconnects_another_branch_router(self):
        class FakePool:
            def __init__(self):
                self.router_ids = []
            def get(self, router):
                self.router_ids.append(router["id"])
                return self
            def kick(self, user=None, mac=None):
                return True
            def drop(self, router):
                return None

        pool = FakePool()
        network.kick(
            self.conn, self.e.cfg, pool, self.shared_account,
            reason="branch-isolation-test", branch_id=self.branch_a
        )
        self.assertEqual(pool.router_ids, [self.router_a["id"]])
        ended_a = self.conn.execute(
            "SELECT ended_at FROM sessions WHERE id=?", (self.session_a,)
        ).fetchone()["ended_at"]
        ended_b = self.conn.execute(
            "SELECT ended_at FROM sessions WHERE id=?", (self.session_b,)
        ).fetchone()["ended_at"]
        self.assertIsNotNone(ended_a)
        self.assertIsNone(ended_b)


class BranchAccessMissingRows(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.owner_id = self.e.add_staff("global-owner", "owner", branch_id=None)
        self.owner = self.e.client()
        self.owner.staff_login("global-owner")
        self.e.add_staff("branch-owner", "owner", branch_id=1)
        self.branch_owner = self.e.client()
        self.branch_owner.staff_login("branch-owner")

    def tearDown(self):
        self.e.close()

    def test_global_owner_gets_404_for_unknown_router_without_queue_side_effect(self):
        before = self.e.conn.execute(
            "SELECT COUNT(*) AS n FROM router_commands"
        ).fetchone()["n"]

        response = self.owner.jpost("/api/v1/routers/999999/sync", {})

        self.assertEqual(response.status_code, 404, response.get_data(as_text=True))
        after = self.e.conn.execute(
            "SELECT COUNT(*) AS n FROM router_commands"
        ).fetchone()["n"]
        self.assertEqual(after, before, "an unknown router must not enqueue a command")

    def test_global_owner_gets_404_for_unknown_staff(self):
        response = self.owner.jpost("/api/v1/staff/999999/active", {"active": False})

        self.assertEqual(response.status_code, 404, response.get_data(as_text=True))
        self.assertIsNone(
            self.e.conn.execute("SELECT id FROM staff WHERE id=999999").fetchone()
        )

    def test_global_owner_api_key_gets_404_for_unknown_customer(self):
        created = self.owner.jpost(
            "/api/v1/api-keys",
            {"name": "branch-access-regression", "scopes": ["customers:write"]},
        )
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        api_key = created.get_json()["data"]["api_key"]

        client = self.e.client()
        response = client.jpost(
            "/api/v1/customers/999999/status",
            {"status": "suspended"},
            headers={"Authorization": f"Bearer {api_key}"},
        )

        self.assertEqual(response.status_code, 404, response.get_data(as_text=True))
        self.assertIsNone(
            self.e.conn.execute("SELECT id FROM accounts WHERE id=999999").fetchone()
        )

    def test_staff_update_race_is_reported_as_not_found(self):
        target_id = self.e.add_staff("target-staff", "cashier", branch_id=None)

        with patch(
            "wifiyar.web.api_customers.accounts.set_staff_active",
            side_effect=accounts.AccountError("staff not found"),
        ):
            response = self.owner.jpost(
                f"/api/v1/staff/{target_id}/active", {"active": False}
            )

        self.assertEqual(response.status_code, 404, response.get_data(as_text=True))

    def test_branch_scoped_owner_still_gets_404_for_unknown_router_and_staff(self):
        router_response = self.branch_owner.jpost(
            "/api/v1/routers/999999/sync", {}
        )
        staff_response = self.branch_owner.jpost(
            "/api/v1/staff/999999/active", {"active": False}
        )

        self.assertEqual(
            router_response.status_code, 404, router_response.get_data(as_text=True)
        )
        self.assertEqual(
            staff_response.status_code, 404, staff_response.get_data(as_text=True)
        )

    def test_global_owner_can_still_sync_an_existing_router(self):
        response = self.owner.jpost(
            f"/api/v1/routers/{self.e.router_id}/sync", {}
        )

        self.assertEqual(response.status_code, 202, response.get_data(as_text=True))
        queued = self.e.conn.execute(
            "SELECT router_id,kind FROM router_commands ORDER BY id DESC LIMIT 1"
        ).fetchone()
        self.assertEqual((queued["router_id"], queued["kind"]), (self.e.router_id, "full_sync"))


if __name__ == "__main__":
    unittest.main()
