"""Adversarial regression tests for edge cases found in the Alpha 2.4 code review.

These tests deliberately use the real service functions, isolated SQLite databases,
and the existing local Zarinpal HTTP fixture. Synchronization barriers/events make
race windows deterministic; no sleeps are used to manufacture concurrency.
"""
import threading
import unittest
from contextlib import contextmanager
from unittest.mock import patch

from tests.test_food_orders import Base as FoodBase
from tests.test_reservation_payment import Base as ReservationBase
from tests.test_guest_internet import Base as GuestBase
from tests.support.web import WebEnv
from wifiyar import db, util
from wifiyar.payments import service as payments
from wifiyar.payments.base import GatewayUnavailable
from wifiyar.services import accounts, guest
from wifiyar.services import reservations as reservations


def connection_for(env):
    return db.connect(env.cfg.DB_PATH)


class TestAmbiguousGatewayInitiation(FoodBase):
    def test_retry_after_gateway_created_transaction_but_response_was_lost_does_not_create_another(self):
        """A timeout after the gateway side effect is not proof that no transaction exists."""
        self.order()
        self.e.conn.execute("DELETE FROM payments")
        gateway = self.e.gateway
        original_request = gateway.request
        before = len(self.e.gw.txs)

        def create_then_drop_response(*args, **kwargs):
            original_request(*args, **kwargs)
            raise GatewayUnavailable("injected response loss after gateway accepted request")

        gateway.request = create_then_drop_response
        try:
            with self.assertRaises(GatewayUnavailable):
                payments.start_food(self.e.conn, self.e.cfg, gateway, self.fo())
        finally:
            gateway.request = original_request

        self.assertEqual(len(self.e.gw.txs) - before, 1, "the fake bank accepted exactly one initiation")
        # A retry must reconcile/reuse the unknown initiation, not blindly create a second authority.
        with self.assertRaises(payments.PaymentError):
            payments.start_food(self.e.conn, self.e.cfg, gateway, self.fo())
        payment = self.e.conn.execute("SELECT * FROM payments WHERE food_order_id=?", (self.fo()["id"],)).fetchone()
        self.assertEqual(payment["needs_review"], 1)
        self.assertIn("outcome unknown", payment["review_reason"])
        self.assertEqual(
            len(self.e.gw.txs) - before,
            1,
            "retry created a second bank transaction after an ambiguous first response"
        )
        with self.assertRaises(payments.PaymentError):
            payments.review_resolve(self.e.conn, self.e.cfg, gateway, payment["id"], "retry", "")


class TestExpiredGatewayClaimRace(FoodBase):
    def test_worker_does_not_expire_an_unresolved_gateway_start_placeholder(self):
        self.order()
        food_order = self.fo()
        now = util.iso()
        self.e.conn.execute(
            "INSERT INTO payments(food_order_id,gateway,authority,amount,gateway_amount,status,created_at,updated_at) "
            "VALUES(?,?,?,?,?,'initiated',?,?)",
            (food_order["id"], self.e.gateway.name, "pending:crash-recovery-test",
             food_order["amount"], self.e.gateway.to_gateway_amount(food_order["amount"]), now, now)
        )
        self.e.clock.advance(1)
        with patch.object(payments, "_claim_ttl", return_value=0):
            payments.reconcile(self.e.conn, self.e.cfg, self.e.gateway)
            row = self.e.conn.execute(
                "SELECT * FROM payments WHERE authority='pending:crash-recovery-test'"
            ).fetchone()
            self.assertIsNotNone(row, "reconcile deleted an unresolved initiation claim")
            self.assertEqual(row["status"], "initiated", "reconcile must not mark an unknown start as unpaid")
            with self.assertRaises(payments.PaymentError):
                payments.start_food(self.e.conn, self.e.cfg, self.e.gateway, food_order)
        row = self.e.conn.execute(
            "SELECT * FROM payments WHERE authority='pending:crash-recovery-test'"
        ).fetchone()
        self.assertEqual(row["needs_review"], 1, "stale unresolved claims must move to manual review")

    def test_slow_first_gateway_request_and_second_start_never_leave_two_live_authorities(self):
        self.order()
        self.e.conn.execute("DELETE FROM payments")
        gateway = self.e.gateway
        original_request = gateway.request
        first_entered = threading.Event()
        release_first = threading.Event()
        calls_lock = threading.Lock()
        calls = {"n": 0}
        outcomes = []

        def controlled_request(*args, **kwargs):
            with calls_lock:
                calls["n"] += 1
                number = calls["n"]
            if number == 1:
                first_entered.set()
                if not release_first.wait(10):
                    raise AssertionError("test did not release first gateway request")
            return original_request(*args, **kwargs)

        gateway.request = controlled_request
        food_order = self.fo()  # read on the main thread; SQLite connections are thread-bound
        first = None
        second = None
        try:
            with patch.object(payments, "_claim_ttl", return_value=0):
                def start_first():
                    cn = connection_for(self.e)
                    try:
                        outcomes.append(("first", payments.start_food(cn, self.e.cfg, gateway, food_order)))
                    except Exception as exc:  # captured for assertion in the parent thread
                        outcomes.append(("first-error", exc))
                    finally:
                        cn.close()

                first = threading.Thread(target=start_first)
                first.start()
                self.assertTrue(first_entered.wait(5), "first request never reached the gateway")
                self.e.clock.advance(1)  # make the first placeholder older than the injected zero-second TTL

                cn2 = connection_for(self.e)
                try:
                    try:
                        outcomes.append(("second", payments.start_food(cn2, self.e.cfg, gateway, food_order)))
                    except Exception as exc:
                        outcomes.append(("second-error", exc))
                finally:
                    cn2.close()
                release_first.set()
                first.join(10)
                self.assertFalse(first.is_alive(), "first gateway request did not finish")
        finally:
            release_first.set()
            gateway.request = original_request
            if first and first.is_alive():
                first.join(2)

        live = self.e.conn.execute(
            "SELECT COUNT(*) n FROM payments WHERE food_order_id=? "
            "AND status IN ('initiated','verify_pending','verifying')",
            (self.fo()["id"],)
        ).fetchone()["n"]
        self.assertEqual(
            live, 1,
            f"one subject must never have two live authorities; outcomes={outcomes!r}"
        )
        self.assertEqual(calls["n"], 1, "the second caller must not create another gateway transaction")
        self.assertEqual(len([x for x in outcomes if x[0] == "second-error"]), 1)
        row = self.e.conn.execute(
            "SELECT authority,needs_review FROM payments WHERE food_order_id=? AND status='initiated'",
            (food_order["id"],)
        ).fetchone()
        self.assertFalse(row["authority"].startswith("pending:"))
        self.assertEqual(row["needs_review"], 0, "a successful late response should settle its own stale claim")


class TestConcurrentExternalAccountCreation(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)

    def tearDown(self):
        self.e.close()

    def test_same_phone_race_returns_one_account_instead_of_leaking_unique_error(self):
        barrier = threading.Barrier(2)
        original_hash = accounts.security.hash_password
        results = []
        failures = []

        def synchronized_hash(password):
            # Both calls have already completed their SELECT and found no account.
            barrier.wait(timeout=5)
            return original_hash(password)

        def create():
            cn = connection_for(self.e)
            try:
                results.append(
                    accounts.upsert_external(
                        cn, self.e.cfg, "Concurrent Customer", "09123334455",
                        password="customer-pass-1", source="race-test"
                    )
                )
            except Exception as exc:
                failures.append(exc)
            finally:
                cn.close()

        with patch.object(accounts.security, "hash_password", side_effect=synchronized_hash):
            threads = [threading.Thread(target=create) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(10)

        self.assertTrue(all(not thread.is_alive() for thread in threads), "account race hung")
        self.assertEqual(
            failures, [],
            f"concurrent create leaked an exception instead of resolving the unique-phone race: {failures!r}"
        )
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0][0], results[1][0], "both callers must resolve to the same account")
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) n FROM accounts WHERE phone='09123334455'").fetchone()["n"],
            1
        )

    def test_concurrent_walkin_creation_returns_the_same_account(self):
        barrier = threading.Barrier(2)
        results = []
        failures = []

        def create():
            cn = connection_for(self.e)
            try:
                barrier.wait(timeout=5)
                results.append(accounts.create_walkin(cn, "Walk-in", "09124445566"))
            except Exception as exc:
                failures.append(exc)
            finally:
                cn.close()

        threads = [threading.Thread(target=create) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)

        self.assertTrue(all(not thread.is_alive() for thread in threads), "walk-in race hung")
        self.assertEqual(failures, [])
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0][0], results[1][0])
        self.assertEqual(sum(1 for _ in results if _[1]), 1, "only one caller may create the account")
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) n FROM accounts WHERE phone='09124445566'").fetchone()["n"],
            1
        )


class TestCustomerPasswordSessionRevocation(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.aid = self.e.customer("09123456789")

    def tearDown(self):
        self.e.close()

    def test_changing_password_invalidates_other_existing_customer_sessions(self):
        first = self.e.client()
        second = self.e.client()
        for client in (first, second):
            client.portal_entry()
            client.post(
                "/portal/login",
                {"phone": "09123456789", "password": "customer-pass-1"},
                page="/portal/"
            )
            self.assertEqual(client.get("/portal/account").status_code, 200)

        changed = first.post(
            "/portal/password",
            {"old": "customer-pass-1", "new": "brand-new-pass-1"},
            page="/portal/account"
        )
        self.assertIn(changed.status_code, (302, 303), changed.get_data(as_text=True))

        self.assertNotEqual(
            second.get("/portal/account").status_code,
            200,
            "the second device kept its pre-password-change authenticated session"
        )


class TestReservationPolicyRace(ReservationBase):
    def test_idempotent_replay_returns_original_booking_after_resource_is_disabled(self):
        self.settings(max_active_reservations=0)
        account_id = self.e.conn.execute(
            "SELECT id FROM accounts WHERE phone='09121234567'"
        ).fetchone()
        if account_id is None:
            self.book(hour=18, hours=1)
            account_id = self.e.conn.execute(
                "SELECT id FROM accounts WHERE phone='09121234567'"
            ).fetchone()
        row, created = reservations.create(
            self.e.conn, self.e.cfg,
            account_id=account_id["id"],
            resource_id=self.room,
            start=self.at(20),
            minutes=60,
            people=1,
            source="site",
            idem_scope="edge-test",
            idem_key="stable-replay-key"
        )
        self.assertTrue(created)
        self.e.conn.execute("UPDATE resources SET active=0 WHERE id=?", (self.room,))
        replay, replay_created = reservations.create(
            self.e.conn, self.e.cfg,
            account_id=account_id["id"],
            resource_id=self.room,
            start=self.at(20),
            minutes=60,
            people=1,
            source="site",
            idem_scope="edge-test",
            idem_key="stable-replay-key"
        )
        self.assertFalse(replay_created)
        self.assertEqual(replay["id"], row["id"])

    def test_new_active_reservation_cap_is_rechecked_after_policy_changes(self):
        self.settings(max_active_reservations=0)
        first = self.book(hour=18, hours=1)
        self.assertEqual(first.status_code, 201, first.get_data(as_text=True))
        account_id = self.e.conn.execute(
            "SELECT id FROM accounts WHERE phone='09121234567'"
        ).fetchone()["id"]

        entered = threading.Event()
        release = threading.Event()
        result = []
        real_tx = db.tx

        @contextmanager
        def pause_before_write_lock(conn):
            # Pause before BEGIN IMMEDIATE, allowing the manager to commit the new policy first.
            entered.set()
            if not release.wait(5):
                raise AssertionError("policy race test was not released")
            with real_tx(conn):
                yield conn

        def create_second():
            cn = connection_for(self.e)
            try:
                result.append(
                    reservations.create(
                        cn, self.e.cfg,
                        account_id=account_id,
                        resource_id=self.room,
                        start=self.at(20),
                        minutes=60,
                        people=1,
                        source="site"
                    )
                )
            except Exception as exc:
                result.append(exc)
            finally:
                cn.close()

        with patch.object(reservations, "tx", side_effect=pause_before_write_lock):
            thread = threading.Thread(target=create_second)
            thread.start()
            self.assertTrue(entered.wait(5), "reservation did not reach transaction boundary")
            try:
                self.settings(max_active_reservations=1)
            finally:
                release.set()
            thread.join(10)

        self.assertFalse(thread.is_alive(), "reservation policy race hung")
        self.assertEqual(len(result), 1)
        self.assertIsInstance(
            result[0], reservations.ResError,
            "reservation used stale unlimited policy after the active-reservation cap was enabled"
        )


class TestConcurrentGuestClaim(GuestBase):
    def test_two_simultaneous_claims_resolve_to_the_same_voucher_account(self):
        self.buy()
        authority = self.e.gw.last_authority()
        self.e.gw.pay(authority)
        self.e.clock.advance(240)
        self.e.worker.tick(force=True)
        row = self.e.conn.execute("SELECT * FROM guest_orders").fetchone()
        self.assertIsNotNone(row["code_enc"])
        self.assertIsNone(row["claimed_at"])

        barrier = threading.Barrier(2)
        outcomes = []

        def claim():
            cn = connection_for(self.e)
            try:
                current = cn.execute(
                    "SELECT * FROM guest_orders WHERE order_id=?", (row["order_id"],)
                ).fetchone()
                barrier.wait(timeout=5)  # release both callers together; the service serializes the critical section
                account = guest.claim(cn, self.e.cfg, current)
                outcomes.append(("ok", account["id"]))
            except Exception as exc:
                outcomes.append(("error", type(exc).__name__, str(exc)))
            finally:
                cn.close()

        threads = [threading.Thread(target=claim) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)

        self.assertTrue(all(not thread.is_alive() for thread in threads), "guest claim race hung")
        self.assertEqual(
            len([x for x in outcomes if x[0] == "ok"]), 2,
            f"repeat claim should resolve to the same account, not fail as already used: {outcomes!r}"
        )
        self.assertEqual(outcomes[0][1], outcomes[1][1])
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) n FROM accounts WHERE kind='voucher'").fetchone()["n"],
            1
        )
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) n FROM tokens WHERE status='redeemed'").fetchone()["n"],
            1
        )


if __name__ == "__main__":
    unittest.main()
