"""alpha-2.9.1 regression tests (review of alpha-2.8-ported).

1. Guest reservation limits must not lock out a whole food court that shares one NAT address.
2. nat_limited must use ONE transaction per request (not up to three commits).
3. A command that moves to 'running' must carry a fresh lease timestamp (not the start of the whole run).
4. Every ID-addressed route must either enforce the branch scope or be in an explicit, reviewed allow-list.
5. Harmless lost-response payment starts must not fill the manager's review queue (or the 24 h health count).
"""
import inspect
import re
import unittest
from contextlib import contextmanager
from datetime import timedelta
from unittest.mock import patch

from tests.support.env import Env
from tests.support.web import WebEnv
from tests.test_edge_case_regressions import TestAmbiguousGatewayInitiation as _UnknownStart
from tests.test_food_orders import Base as FoodBase
from wifiyar import health, security, util
from wifiyar.payments import service as payments
from wifiyar.sync import queue

FAKE = "res_fake"


class TestGuestLimitsBehindOneAddress(unittest.TestCase):
    """Hundreds of people share the food court's address: strict per phone / per device, generous per address."""

    def setUp(self):
        self.e = WebEnv(gateway=False)

    def tearDown(self):
        self.e.close()

    def guest(self, i):
        return self.e.client(), {"X-Wifiyar-Device": f"device-number-{i:04d}-abcdefgh"}

    def codes(self, fn, n):
        return [fn(i) for i in range(n)]

    def test_forty_guests_can_all_pay(self):
        def go(i):
            cl, h = self.guest(i)
            return cl.jpost(
                f"/api/v1/public/reservations/{FAKE}{i}/pay", {"phone": f"0912111{i:04d}"}, headers=h
            ).status_code
        codes = self.codes(go, 40)
        self.assertNotIn(429, codes, codes)

    def test_seventy_guests_can_all_check_status(self):
        def go(i):
            cl, h = self.guest(i)
            return cl.get(
                f"/api/v1/public/reservations/{FAKE}{i}?phone=0912222{i:04d}", headers=h
            ).status_code
        codes = self.codes(go, 70)
        self.assertNotIn(429, codes, codes)

    def test_seventy_guests_can_all_cancel(self):
        def go(i):
            cl, h = self.guest(i)
            return cl.jpost(
                f"/api/v1/public/reservations/{FAKE}{i}/cancel", {"phone": f"0912333{i:04d}"}, headers=h
            ).status_code
        codes = self.codes(go, 70)
        self.assertNotIn(429, codes, codes)

    def test_seventy_guests_can_all_send_a_request(self):
        def go(i):
            cl, h = self.guest(i)
            return cl.jpost("/api/v1/public/reservations", {"phone": "bad"}, headers=h).status_code
        codes = self.codes(go, 70)
        self.assertNotIn(429, codes, codes)

    def test_one_device_hammering_pay_is_still_limited(self):
        cl, h = self.guest(1)
        codes = [cl.jpost(f"/api/v1/public/reservations/{FAKE}x/pay", {"phone": f"0912444{i:04d}"}, headers=h).status_code
                 for i in range(14)]
        self.assertIn(429, codes)
        self.assertEqual(codes[:5], [404] * 5)

    def test_one_phone_from_many_devices_is_still_limited(self):
        def go(i):
            cl, h = self.guest(i)
            return cl.jpost(
                f"/api/v1/public/reservations/{FAKE}{i}/pay", {"phone": "09125550000"}, headers=h
            ).status_code
        codes = self.codes(go, 16)
        self.assertIn(429, codes)
        self.assertEqual(codes[:5], [404] * 5)

    def test_the_address_flood_ceiling_remains(self):
        def go(i):
            cl, h = self.guest(i)
            return cl.jpost(
                f"/api/v1/public/reservations/{FAKE}{i}/pay", {"phone": f"0912666{i:04d}"}, headers=h
            ).status_code
        codes = self.codes(go, 320)
        self.assertIn(429, codes)
        self.assertGreaterEqual(
            codes.index(429), 100, "the ceiling must be far above one honest food court's use"
        )


class TestNatLimitedUsesOneTransaction(unittest.TestCase):
    def test_one_commit_per_request(self):
        e = WebEnv(gateway=False)
        try:
            from wifiyar.web import api_common
            calls = []
            real_tx = security.tx

            @contextmanager
            def counting_tx(conn):
                calls.append(1)
                with real_tx(conn) as x:
                    yield x

            with e.app.test_request_context("/"):
                from flask import g
                g.conn = e.conn
                g.device = "h:device-number-0001-abcdefgh"
                with patch.object(security, "tx", counting_tx):
                    self.assertFalse(api_common.nat_limited("t", (5, 60), ident="09120000000"))
            self.assertEqual(len(calls), 1, "device, identifier and address counters share one transaction")
        finally:
            e.close()


class StepClock:
    """Every reading is one second later than the one before."""

    def __init__(self, start):
        self.t = start

    def __call__(self):
        v = self.t
        self.t += timedelta(seconds=1)
        return v


class TestLeaseIsFreshWhenTheCommandStarts(unittest.TestCase):
    def test_running_command_carries_its_own_start_time(self):
        env = Env()
        try:
            account_id = env.customer()
            router = dict(env.routerrow())
            queue.enqueue(env.conn, router["id"], "sync_account", account_id)
            step = StepClock(env.clock.t)
            util.set_clock(step)
            run_started = step.t
            seen = {}
            real = queue._execute

            def spy(conn, cfg, pool, router_row, cmd):
                row = conn.execute(
                    "SELECT status,updated_at FROM router_commands WHERE id=?", (cmd["id"],)
                ).fetchone()
                seen["status"], seen["updated_at"] = row["status"], row["updated_at"]
                return real(conn, cfg, pool, router_row, cmd)

            with patch.object(queue, "_execute", spy):
                queue.run_due(env.conn, env.cfg, env.pool)
            self.assertEqual(seen.get("status"), "running")
            self.assertGreater(util.parse(seen["updated_at"]), run_started,
                               "the lease must be stamped when the command starts, not when the run started")
        finally:
            env.close()


# Routes whose handler body never mentions the branch but are safe, with the reason. A NEW id-addressed route
# that is not listed here fails the test below: either enforce the branch scope in it or review and list it.
# Staff routes: the branch is enforced inside the service layer (food.py / seats.py / the generic CRUD
# helper).
BRANCH_REVIEWED = {
    "seats.seats_settle",  # read-only page; loads the session through _mine() (404 for another branch)
    "kitchen.queue_status", "kitchen.queue_cancel", "kitchen.queue_refund_done", "kitchen.queue_soldout",
    "api.menu_update", "api.resources_update",
    "seats.seats_cancel", "seats.seats_fix_method", "seats.seats_pay", "seats.seats_receipt",
    "seats.seats_reopen", "seats.seats_reprice", "seats.seats_stop",
    "seats.floor_pay", "seats.floor_stop",      # both call _mine() first
}
# Customer-facing routes: protected by the customer's own account, or by an unguessable public id (plus the
# phone
# for guest reservations); portal.buy_wallet is checked in orders.create ("plan not available at this
# branch").
CUSTOMER_OR_PUBLIC_REVIEWED = {
    "api.c_res_cancel", "api.c_res_pay", "api.c_res_pay_wallet",
    "api.public_reservation_cancel", "api.public_reservation_pay", "api.public_reservation_status",
    "order.order_state", "order.order_status",
    "portal.buy_wallet", "portal.kick_device", "portal.order_status",
}


def _id_routes_without_branch_text(app):
    out = {}
    for rule in app.url_map.iter_rules():
        if rule.endpoint == "static":
            continue
        if not re.search(r"<(int:)?\w*id\w*>|<\w*code\w*>", rule.rule):
            continue
        try:
            src = inspect.getsource(app.view_functions[rule.endpoint])
        except (OSError, TypeError):
            src = ""
        if not re.search(r"branch|_bs\(|_own_|_order_for|_resource_for", src):
            out[rule.endpoint] = rule.rule
    return out


class TestBranchRouteInventory(unittest.TestCase):
    def test_every_id_route_is_enforced_or_reviewed(self):
        e = WebEnv(gateway=False)
        try:
            found = _id_routes_without_branch_text(e.app)
        finally:
            e.close()
        reviewed = BRANCH_REVIEWED | CUSTOMER_OR_PUBLIC_REVIEWED
        unreviewed = sorted(set(found) - reviewed)
        self.assertEqual(
            unreviewed,
            [],
            "new id-addressed routes without a branch check: enforce the scope or review and list them"
        )
        stale = sorted(reviewed - set(found))
        self.assertEqual(
            stale,
            [],
            "listed routes that now enforce the branch themselves (or no longer exist): remove them from the list"
        )


class TestUnknownStartDoesNotNoisyTheManager(FoodBase):
    lose_response = _UnknownStart.lose_response
    unknown_rows = _UnknownStart.unknown_rows

    def setUp(self):
        super().setUp()
        self.order()
        self.e.conn.execute("DELETE FROM payments")

    def test_harmless_lost_start_is_hidden_from_the_review_queue_and_health(self):
        self.lose_response()
        self.assertEqual(len(self.unknown_rows()), 1)
        self.assertEqual(payments.review_list(self.e.conn), [], "a timeout alone is not a manager decision")
        health.run_checks(self.e.conn, self.e.cfg, internet=False)
        detail = health.overall(self.e.conn, self.e.cfg)[1]
        state = detail["payment_review"]
        self.assertEqual(state["status"], "ok")
        self.assertEqual(state["detail"]["waiting_for_manager"], 0)
        row = self.unknown_rows()[0]
        self.assertEqual(row["needs_review"], 1, "the record itself is kept")

    def test_it_is_shown_when_the_gateway_reported_something(self):
        self.lose_response()
        row = self.unknown_rows()[0]
        payments._flag_review(
            self.e.conn, row, "the gateway lists a paid transaction that may belong to this start", {}
        )
        listed = payments.review_list(self.e.conn)
        self.assertEqual([r["id"] for r in listed], [row["id"]])


del _UnknownStart, FoodBase     # imported only for reuse: keep the runner from collecting them twice


if __name__ == "__main__":
    unittest.main()
