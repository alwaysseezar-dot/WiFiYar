"""Adversarial regression tests for edge cases found in the Alpha 2.4 code review.

These tests deliberately use the real service functions, isolated SQLite databases,
and the existing local Zarinpal HTTP fixture. Synchronization barriers/events make
race windows deterministic; no sleeps are used to manufacture concurrency.
"""
import threading
import unittest
from unittest.mock import patch

from tests.test_food_orders import Base as FoodBase
from tests.test_reservation_payment import Base as ReservationBase
from tests.test_guest_internet import Base as GuestBase
from tests.support.web import WebEnv
from wifiyar import db, util
from wifiyar.payments.zarinpal import Zarinpal
from wifiyar.payments import service as payments
from wifiyar.payments.base import GatewayUnavailable
from wifiyar.services import accounts, guest, prepay
from wifiyar.services import reservations as reservations


def connection_for(env):
    return db.connect(env.cfg.DB_PATH)


class TestAmbiguousGatewayInitiation(FoodBase):
    """The gateway may have created a transaction while its answer was lost. The customer was never given its
    address, so it cannot be paid: the start leaves a flagged record, never blocks the customer, and reconcile()
    watches the gateway's paid-but-unverified list in case that assumption is ever wrong."""

    def lose_response(self):
        gateway = self.e.gateway
        original_request = gateway.request

        def create_then_drop_response(*args, **kwargs):
            original_request(*args, **kwargs)
            raise GatewayUnavailable("injected response loss after gateway accepted request")

        gateway.request = create_then_drop_response
        try:
            with self.assertRaises(GatewayUnavailable):
                payments.start_food(self.e.conn, self.e.cfg, gateway, self.fo())
        finally:
            gateway.request = original_request
        return gateway

    def unknown_rows(self):
        return self.e.conn.execute(
            "SELECT * FROM payments WHERE last_error=?", (payments.UNKNOWN_INITIATION,)
        ).fetchall()

    def setUp(self):
        super().setUp()
        self.order()
        self.e.conn.execute("DELETE FROM payments")
        self.before = len(self.e.gw.txs)

    def test_lost_response_leaves_a_flagged_failed_record_and_the_customer_can_retry(self):
        gateway = self.lose_response()
        rows = self.unknown_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["status"], rows[0]["needs_review"]), ("failed", 1))
        self.assertTrue(rows[0]["authority"].startswith(payments.PLACEHOLDER))
        url = payments.start_food(self.e.conn, self.e.cfg, gateway, self.fo())
        self.assertTrue(url.startswith(self.e.gateway.start))
        live = self.e.conn.execute(
            "SELECT COUNT(*) n FROM payments WHERE status IN ('initiated','verify_pending','verifying')"
        ).fetchone()["n"]
        self.assertEqual(live, 1, "the retry is the only live transaction")
        self.assertEqual(len(self.unknown_rows()), 1, "the flagged record is kept")

    def test_reconcile_never_deletes_the_flagged_record(self):
        self.lose_response()
        self.e.clock.advance(300)
        payments.reconcile(self.e.conn, self.e.cfg, self.e.gateway)
        rows = self.unknown_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(
            rows[0]["needs_review"],
            1,
            "still open: the gateway list is clean but it is too early to close it"
        )

    def test_an_abandoned_claim_becomes_a_flagged_record_instead_of_being_deleted(self):
        c = self.e.conn
        fo = self.fo()
        c.execute(
            "INSERT INTO payments(food_order_id,gateway,authority,amount,gateway_amount,status,created_at,updated_at) VALUES(?,?,?,?,?,'initiated',?,?)",
            (fo["id"], "zarinpal", payments.PLACEHOLDER + "c_dead", fo["amount"],
             self.e.gateway.to_gateway_amount(fo["amount"]), util.iso(), util.iso())
        )
        self.e.clock.advance(300)
        payments.reconcile(c, self.e.cfg, self.e.gateway)
        row = c.execute(
            "SELECT * FROM payments WHERE authority=?", (payments.PLACEHOLDER + "c_dead",)
        ).fetchone()
        self.assertIsNotNone(row)
        self.assertEqual((row["status"], row["last_error"]), ("failed", payments.UNKNOWN_INITIATION))

    def test_a_flagged_record_is_closed_after_a_clean_check_not_before(self):
        self.lose_response()
        gw = self.e.gw
        gw.unverified_http_failures = 1
        self.e.clock.advance(60 * (payments.UNKNOWN_CLOSE_AFTER_H * 60 + 1))
        payments.reconcile(self.e.conn, self.e.cfg, self.e.gateway)
        self.assertEqual(
            self.unknown_rows()[0]["needs_review"], 1, "the gateway list could not be read: nothing is closed"
        )
        self.e.clock.advance(60 * (payments.RECHECK_EVERY_MIN + 1))
        payments.reconcile(self.e.conn, self.e.cfg, self.e.gateway)
        row = self.unknown_rows()[0]
        self.assertEqual((row["needs_review"], row["review_reason"]), (0, None))
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) n FROM audit_log WHERE action='payment.initiation_closed'"
            ).fetchone()["n"],
            1
        )

    def test_staff_retry_keeps_the_lost_start_under_watch(self):
        """R-403: the review page's retry button must not switch the automatic check of this record off."""
        self.lose_response()
        row = self.unknown_rows()[0]
        calls = self.e.gw.unverified_calls
        verifies = self.e.gw.verify_calls
        result = payments.review_resolve(
            self.e.conn, self.e.cfg, self.e.gateway, row["id"], "retry", "looking at it"
        )
        self.assertEqual(result, "pending")
        self.assertGreater(self.e.gw.unverified_calls, calls, "retry looks at the gateway's unverified list")
        self.assertEqual(self.e.gw.verify_calls, verifies, "a 'pending:' claim is not a gateway authority")
        self.assertIsNotNone(self.unknown_rows()[0]["next_check_at"], "the check stays scheduled")
        self.e.clock.advance(60 * (payments.UNKNOWN_CLOSE_AFTER_H * 60 + 1))
        payments.reconcile(self.e.conn, self.e.cfg, self.e.gateway)
        self.assertEqual(
            self.unknown_rows()[0]["needs_review"], 0, "closed after a clean list, like without a retry"
        )

    def test_staff_retry_adopts_a_paid_orphan_at_once(self):
        self.lose_response()
        self.e.gw.pay(self.e.gw.last_authority())
        row = self.unknown_rows()[0]
        payments.review_resolve(self.e.conn, self.e.cfg, self.e.gateway, row["id"], "retry", "looking at it")
        payments.reconcile(self.e.conn, self.e.cfg, self.e.gateway)
        self.assertEqual(self.fo()["status"], "paid")

    def test_a_full_list_may_be_cut_off_so_nothing_is_closed(self):
        self.lose_response()
        gateway = self.e.gateway
        gateway.unverified = lambda: [
            {"authority": "A%d" % i, "amount": 1, "callback_url": "x"} for i in range(payments.UNVERIFIED_LIST_LIMIT)
        ]
        self.e.clock.advance(60 * (payments.UNKNOWN_CLOSE_AFTER_H * 60 + 1))
        payments.reconcile(self.e.conn, self.e.cfg, gateway)
        self.assertEqual(
            self.unknown_rows()[0]["needs_review"], 1, "a list of exactly the limit may hide our payment"
        )
        gateway.unverified = lambda: []
        self.e.clock.advance(60 * (payments.RECHECK_EVERY_MIN + 1))
        payments.reconcile(self.e.conn, self.e.cfg, gateway)
        self.assertEqual(self.unknown_rows()[0]["needs_review"], 0)

    def test_a_trailing_slash_in_the_gateways_callback_url_does_not_stop_the_match(self):
        self.lose_response()
        orphan = self.e.gw.last_authority()
        self.e.gw.txs[orphan]["callback"] += "/"
        self.e.gw.pay(orphan)
        self.e.clock.advance(60 * (payments.RECHECK_EVERY_MIN + 1))
        payments.reconcile(self.e.conn, self.e.cfg, self.e.gateway)
        self.assertEqual(self.fo()["status"], "paid")

    def test_a_paid_orphan_is_found_adopted_and_fulfilled(self):
        self.lose_response()
        orphan = self.e.gw.last_authority()
        self.e.gw.pay(orphan)                      # the assumption was wrong: somebody paid it
        self.e.clock.advance(60 * (payments.RECHECK_EVERY_MIN + 1))
        payments.reconcile(self.e.conn, self.e.cfg, self.e.gateway)
        self.assertEqual(self.fo()["status"], "paid")
        row = self.e.conn.execute("SELECT * FROM payments WHERE authority=?", (orphan,)).fetchone()
        self.assertEqual((row["status"], row["needs_review"]), ("verified", 0))
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) n FROM audit_log WHERE action='payment.initiation_found'"
            ).fetchone()["n"],
            1
        )

    def test_a_paid_authority_with_a_foreign_callback_is_handed_to_a_human_not_adopted(self):
        self.lose_response()
        orphan = self.e.gw.last_authority()
        self.e.gw.txs[orphan]["callback"] = "https://other.example/payment/callback/zarinpal"
        self.e.gw.pay(orphan)
        self.e.clock.advance(60 * (payments.RECHECK_EVERY_MIN + 1))
        payments.reconcile(self.e.conn, self.e.cfg, self.e.gateway)
        row = self.unknown_rows()[0]
        self.assertTrue(row["authority"].startswith(payments.PLACEHOLDER), "never adopted on a guess")
        self.assertEqual(row["needs_review"], 1)
        self.assertIn(orphan, row["review_reason"])
        self.assertNotEqual(self.fo()["status"], "paid")


class TestZarinpalUnverifiedList(unittest.TestCase):
    """The shape of the gateway's unVerified.json answer, as documented by Zarinpal."""

    def gateway(self, answer):
        z = Zarinpal("m", "http://api.invalid", "http://pay.invalid")
        z._post = lambda path, body: answer
        return z

    def test_the_documented_answer_is_parsed(self):
        z = self.gateway({
            "data": {
                "code": 100,
                "message": "Success",
                "authorities": [{
                    "authority": "A00000000000000000000000000207288780",
                    "amount": 50500,
                    "callback_url": "https://shop.example/payment/callback/zarinpal",
                    "referer": "https://shop.example/",
                    "date": "2026-12-20 17:33:25"
                }]
            },
            "errors": []
        })
        self.assertEqual(
            z.unverified(),
            [{
                "authority": "A00000000000000000000000000207288780",
                "amount": 50500,
                "callback_url": "https://shop.example/payment/callback/zarinpal"
            }]
        )

    def test_the_code_may_be_a_string_as_in_the_official_docs_sample(self):
        """R-401: Zarinpal's own docs page shows "code": "100" (a string) for unVerified.json."""
        for code in ("100", 100, " 100 "):
            z = self.gateway({
                "data": {
                    "code": code,
                    "message": "Success",
                    "authorities": [{
                        "authority": "A00000000000000000000000000207296508",
                        "amount": 50500,
                        "callback_url": "https://test.com/vpay",
                        "referer": "https://example.com/test-form/",
                        "date": "2020-07-01 18:58:32"
                    }]
                },
                "errors": []
            })
            self.assertEqual(len(z.unverified()), 1, f"code {code!r} means success")

    def test_a_non_success_code_in_any_spelling_is_never_taken_for_a_list(self):
        for code in ("-9", -9, "101", None, ""):
            z = self.gateway({"data": {"code": code, "message": "x", "authorities": []}, "errors": []})
            with self.assertRaises(GatewayUnavailable, msg=f"code {code!r}"):
                z.unverified()

    def test_an_empty_answer_means_nothing_is_unverified(self):
        self.assertEqual(self.gateway({"data": [], "errors": []}).unverified(), [])
        self.assertEqual(
            self.gateway({"data": {"code": 100, "authorities": []}, "errors": []}).unverified(), []
        )

    def test_an_error_answer_is_never_taken_for_an_empty_list(self):
        z = self.gateway({"data": [], "errors": {"code": -9, "message": "validation error"}})
        with self.assertRaises(GatewayUnavailable):
            z.unverified()


class TestAmbiguousReservationPrepay(ReservationBase):
    """Reservations follow the same rule as orders: a lost answer leaves a flagged record and never locks the customer."""

    def test_lost_response_keeps_a_flagged_record_and_allows_a_new_start(self):
        self.book()
        c = self.e.conn
        c.execute("DELETE FROM payments")
        r = self.row()
        amount = r["required_amount"] if r["required_amount"] > 0 else min(r["amount"], 200000)
        gateway = self.e.gateway
        original_request = gateway.request

        def create_then_drop_response(*args, **kwargs):
            original_request(*args, **kwargs)
            raise GatewayUnavailable("injected response loss after gateway accepted request")

        gateway.request = create_then_drop_response
        try:
            with self.assertRaises(GatewayUnavailable):
                prepay.start_ex(c, self.e.cfg, gateway, r, amount)
        finally:
            gateway.request = original_request
        row = c.execute("SELECT * FROM payments").fetchone()
        self.assertEqual(
            (row["status"], row["last_error"], row["needs_review"]), ("failed", payments.UNKNOWN_INITIATION, 1)
        )
        url, asked = prepay.start_ex(c, self.e.cfg, gateway, r, amount)
        self.assertEqual(asked, amount)
        self.assertEqual(
            c.execute("SELECT COUNT(*) n FROM payments WHERE status='initiated'").fetchone()["n"], 1
        )
        self.assertEqual(
            c.execute("SELECT COUNT(*) n FROM payments WHERE last_error=?", (payments.UNKNOWN_INITIATION,)).fetchone()["n"],
            1,
            "the flagged record is kept"
        )


class TestExpiredGatewayClaimRace(FoodBase):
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
        self.assertEqual(
            first.get("/portal/account").status_code,
            200,
            "R-304: the device that changed the password must stay signed in"
        )


class TestReservationPolicyRace(ReservationBase):
    def test_new_active_reservation_cap_is_rechecked_after_policy_changes(self):
        self.settings(max_active_reservations=0)
        first = self.book(hour=18, hours=1)
        self.assertEqual(first.status_code, 201, first.get_data(as_text=True))
        account_id = self.e.conn.execute(
            "SELECT id FROM accounts WHERE phone='09121234567'"
        ).fetchone()["id"]

        entered = threading.Event()
        release = threading.Event()
        guard = threading.Lock()
        paused = {"done": False}
        original_get_all = reservations.settings.get_all
        result = []

        def pause_first_read(conn):
            policy = original_get_all(conn)
            with guard:
                should_pause = not paused["done"]
                paused["done"] = True
            if should_pause:
                entered.set()
                if not release.wait(5):
                    raise AssertionError("policy race test was not released")
            return policy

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

        with patch.object(reservations.settings, "get_all", side_effect=pause_first_read):
            thread = threading.Thread(target=create_second)
            thread.start()
            self.assertTrue(entered.wait(5), "reservation did not reach policy snapshot")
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
        original_login = guest.accounts.voucher_login
        outcomes = []

        def synchronized_login(conn, cfg, code):
            result = original_login(conn, cfg, code)
            barrier.wait(timeout=5)
            return result

        def claim():
            cn = connection_for(self.e)
            try:
                current = cn.execute(
                    "SELECT * FROM guest_orders WHERE order_id=?", (row["order_id"],)
                ).fetchone()
                account = guest.claim(cn, self.e.cfg, current)
                outcomes.append(("ok", account["id"]))
            except Exception as exc:
                outcomes.append(("error", type(exc).__name__, str(exc)))
            finally:
                cn.close()

        with patch.object(guest.accounts, "voucher_login", side_effect=synchronized_login):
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
