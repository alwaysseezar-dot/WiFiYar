"""Payment hardening: (1) a callback's Status is only a hint - the gateway's verify decides; (2) one live gateway transaction per subject even under
concurrency; (3) the wallet cap counts unpaid top-ups; (4) API booleans are parsed strictly."""
import threading, time, unittest
from unittest.mock import patch
from tests.test_food_orders import Base as FoodBase
from tests.test_reservation_payment import Base as SiteBase
from tests.test_wallet import Base as WalletBase
from wifiyar import db, security, util
from wifiyar.payments import service as pay
from wifiyar.payments.common import EXPIRED_UNPAID, PaymentError
from wifiyar.services import wallet

def conn_for(e):
    return db.connect(e.cfg.DB_PATH)

class TestStatusIsOnlyAHint(FoodBase):
    def test_nok_but_really_paid_is_fulfilled(self):
        # baseline: paid and OK
        self.order()
        self.pay(ok=True)
        self.order(name="دوم")
        a = self.e.gw.last_authority()
        self.e.gw.pay(a)
        self.cust.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "NOK"})
        self.assertEqual(self.fo(1)["status"], "paid")
        self.assertEqual(
            self.e.conn.execute("SELECT status FROM payments WHERE authority=?", (a,)).fetchone()["status"],
            "verified"
        )
    def test_nok_calls_the_gateway(self):
        self.order()
        n = self.e.gw.verify_calls
        self.pay(ok=False)
        self.assertGreater(self.e.gw.verify_calls, n, "the callback must be confirmed with the gateway")
    def test_repeated_callback_hits_ask_the_gateway_at_most_thrice_a_minute(self):
        # regression: EVERY hit on the return URL used to become a gateway verify (a POST that
        # can pin a thread for seconds) — a refresh loop amplified 1:1 into gateway calls
        self.order()
        a = self.e.gw.last_authority()
        n0 = self.e.gw.verify_calls
        for _ in range(6):
            self.cust.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "NOK"})
        asked = self.e.gw.verify_calls - n0
        self.assertGreaterEqual(asked, 1)
        self.assertLessEqual(asked, 3, "browser-path asks per payment are bounded per minute")

    def test_throttled_callback_still_reschedules_an_expired_review_payment(self):
        # regression (deep review): the throttle returns 'pending' before _recheck_expired,
        # whose DB-only branch reschedules needs_review expired payments whose next_check_at
        # a manager cleared — the worker only re-asks DATED rows of that class, so a
        # throttled hit must still write the schedule (without asking the gateway)
        self.order()
        a = self.e.gw.last_authority()
        pid = self.e.conn.execute(
            "SELECT id FROM payments WHERE authority=?", (a,)
        ).fetchone()["id"]
        self.e.conn.execute(
            "UPDATE payments SET status='failed',last_error=?,needs_review=1,next_check_at=NULL WHERE id=?",
            (EXPIRED_UNPAID, pid),
        )
        for _ in range(3):      # exhaust the per-payment callback budget
            security.rate_limits(self.e.conn, ((f"cb:{pid}", 3, 60),))
        n0 = self.e.gw.verify_calls
        self.cust.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "NOK"})
        self.assertEqual(self.e.gw.verify_calls, n0, "throttled: no gateway ask")
        nxt = self.e.conn.execute("SELECT next_check_at FROM payments WHERE id=?", (pid,)).fetchone()[0]
        self.assertIsNotNone(nxt, "but the schedule the worker needs is still written")

    def test_duplicate_gateway_transaction_is_flagged_not_a_500(self):
        # regression: _finish_paid raises PaymentError on the ux_payments_txn UNIQUE conflict;
        # uncaught, it 500'd the customer's return page and stranded the payment in 'verifying'
        self.order()
        self.pay(ok=True)
        a1 = self.e.gw.last_authority()
        ref = self.e.conn.execute(
            "SELECT transaction_id FROM payments WHERE authority=?", (a1,)
        ).fetchone()[0]
        self.order(name="دوم")
        a2 = self.e.gw.last_authority()
        self.e.gw.txs[a2].update(paid=True, verified=True, ref=ref)
        resp = self.cust.get("/payment/callback/zarinpal", query_string={"Authority": a2, "Status": "OK"})
        self.assertNotEqual(resp.status_code, 500)
        p2 = self.e.conn.execute(
            "SELECT status,needs_review FROM payments WHERE authority=?", (a2,)
        ).fetchone()
        self.assertEqual(p2["status"], "verify_pending")
        self.assertEqual(p2["needs_review"], 1)

    def test_unrelated_payment_error_is_not_misclassified_as_duplicate_transaction(self):
        self.order()
        authority = self.e.gw.last_authority()
        self.e.gw.pay(authority)
        with patch(
            "wifiyar.payments.verification._finish_paid",
            side_effect=PaymentError("duplicate gateway transaction id: unrelated integrity issue")
        ):
            with self.assertRaises(PaymentError):
                pay.handle_callback(
                    self.e.conn, self.e.cfg, self.e.gateway,
                    {"Authority": authority, "Status": "OK"}
                )
        row = self.e.conn.execute(
            "SELECT status,needs_review FROM payments WHERE authority=?", (authority,)
        ).fetchone()
        self.assertEqual((row["status"], row["needs_review"]), ("verifying", 0))

    def test_crafted_nok_before_payment_does_not_break_the_real_payment(self):
        self.order()
        a = self.e.gw.last_authority()
        self.cust.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "NOK"})       # someone opens a forged link
        self.assertEqual(self.fo()["status"], "awaiting_payment")
        self.e.gw.pay(a)
        self.cust.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK"})
        self.assertEqual(self.fo()["status"], "paid")
    def test_legacy_callback_failed_rows_are_recovered_by_the_worker(self):
        self.order()
        a = self.e.gw.last_authority()
        c = self.e.conn
        # what the old code left behind
        c.execute("UPDATE payments SET status='callback_failed'")
        c.execute("UPDATE food_orders SET status='failed'")
        self.e.gw.pay(a)
        self.e.clock.advance(600)
        self.e.worker.tick(force=True)
        self.assertEqual(c.execute("SELECT status FROM payments").fetchone()["status"], "verified")
        self.assertEqual(self.fo()["status"], "paid")
        self.assertIsNotNone(self.fo()["number"])

class TestOneLiveTransactionPerSubject(FoodBase):
    def test_concurrent_starts_open_a_single_gateway_transaction(self):
        self.order()
        c = self.e.conn
        c.execute("DELETE FROM payments")
        base = len(self.e.gw.txs)
        fo = self.fo()
        gw = self.e.gateway
        real = gw.request
        # widen the race window
        def slow(*a, **k):
            time.sleep(0.4)
            return real(*a, **k)
        gw.request = slow
        outcomes = []
        def go():
            cn = conn_for(self.e)
            try:
                outcomes.append(pay.start_food(cn, self.e.cfg, gw, fo))
            except pay.PaymentError as ex:
                outcomes.append(ex)
            finally:
                cn.close()
        ts = [threading.Thread(target=go) for _ in range(6)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        gw.request = real
        self.assertEqual(len(self.e.gw.txs) - base, 1, "exactly one gateway transaction")
        self.assertEqual(c.execute("SELECT COUNT(*) n FROM payments").fetchone()["n"], 1)
        self.assertEqual(
            c.execute("SELECT COUNT(*) n FROM payments WHERE authority LIKE 'pending:%'").fetchone()["n"], 0
        )
    def test_ambiguous_gateway_http_failure_keeps_a_flagged_record_and_allows_a_new_start(self):
        self.order()
        c = self.e.conn
        c.execute("DELETE FROM payments")
        fo = self.fo()
        self.e.gw.request_http_failures = 1
        with self.assertRaises(Exception):
            pay.start_food(c, self.e.cfg, self.e.gateway, fo)
        row = c.execute("SELECT * FROM payments").fetchone()
        self.assertIsNotNone(
            row, "an HTTP/network failure may happen after the gateway created a transaction"
        )
        self.assertEqual(row["status"], "failed")
        self.assertEqual(row["last_error"], pay.UNKNOWN_INITIATION)
        self.assertEqual(row["needs_review"], 1)
        pay.start_food(c, self.e.cfg, self.e.gateway, fo)        # the customer is not locked out
        self.assertEqual(c.execute("SELECT COUNT(*) n FROM payments").fetchone()["n"], 2)
        self.assertEqual(
            c.execute("SELECT COUNT(*) n FROM payments WHERE status='initiated'").fetchone()["n"],
            1,
            "only the new attempt is live"
        )
    def test_paid_order_cannot_be_started_again(self):
        self.order()
        self.pay()
        with self.assertRaises(pay.PaymentError):
            pay.start_food(self.e.conn, self.e.cfg, self.e.gateway, self.fo())

class TestWalletCapCountsPendingTopups(SiteBase):
    def setUp(self):
        super().setUp()
        r = self.site.jpost(
            "/api/v1/public/register",
            {"username": "payment-hardening-customer", "name": "سارا", "phone": "09125550123", "password": "customer-pass-1"},
            csrf=False
        )
        self.assertEqual(r.status_code, 201)
        self.aid = self.e.conn.execute("SELECT id FROM accounts WHERE phone='09125550123'").fetchone()["id"]
    def test_unpaid_topups_count_against_the_cap(self):
        c, cfg = self.e.conn, self.e.cfg
        wallet.create_online_topup(c, cfg, self.aid, 5_000_000)
        wallet.create_online_topup(c, cfg, self.aid, 5_000_000)
        with self.assertRaises(wallet.WalletError):
            wallet.create_online_topup(c, cfg, self.aid, 5_000_000)
        self.assertEqual(wallet.pending_topups(c, self.aid), 10_000_000)
    def test_concurrent_topups_cannot_exceed_the_cap(self):
        res = []
        def go():
            cn = conn_for(self.e)
            try:
                wallet.create_online_topup(cn, self.e.cfg, self.aid, 5_000_000)
                res.append("ok")
            except wallet.WalletError:
                res.append("refused")
            finally:
                cn.close()
        ts = [threading.Thread(target=go) for _ in range(6)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(res.count("ok"), 2)
        self.assertEqual(wallet.pending_topups(self.e.conn, self.aid), 10_000_000)

class TestStrictBooleans(FoodBase):
    def test_flag_parsing(self):
        from wifiyar.web.api import flag, BadFlag
        for v, want in (
            (True, True),
            (False, False),
            ("false", False),
            ("False", False),
            ("0", False),
            ("true", True),
            (1, True),
            (0, False)
        ):
            self.assertIs(flag({"k": v}, "k"), want, v)
        self.assertIs(flag({}, "k", True), True, "a missing key gives the default")
        for bad in ("maybe", 2, [], {}, "nope", None):
            with self.assertRaises(BadFlag):
                flag({"k": bad}, "k")
    def test_staff_active_and_device_block_with_string_false(self):
        o = self.staffc("own")
        sid = self.e.conn.execute("SELECT id FROM staff WHERE username='sup'").fetchone()["id"]
        r = o.jpost(f"/api/v1/staff/{sid}/active", {"active": "false"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(
            self.e.conn.execute("SELECT active FROM staff WHERE id=?", (sid,)).fetchone()["active"],
            0,
            '"false" must deactivate, not activate'
        )
        r = o.jpost(f"/api/v1/staff/{sid}/active", {"active": "banana"})
        self.assertEqual(r.status_code, 422)

class TestNeedsReviewInsteadOfSilence(FoodBase):
    def test_payment_out_of_attempts_is_flagged_kept_open_and_still_retried(self):
        self.order()
        a = self.e.gw.last_authority()
        c = self.e.conn
        c.execute("UPDATE payments SET status='verify_pending',attempts=20,last_error='-10: injected'")
        # past the order TTL
        self.e.clock.advance(4000)
        self.e.worker.tick(force=True)
        p = c.execute("SELECT * FROM payments").fetchone()
        self.assertEqual((p["needs_review"], p["status"]), (1, "verify_pending"))
        self.assertEqual(
            self.fo()["status"], "awaiting_payment", "the order must not expire while the money is in doubt"
        )
        self.assertTrue(c.execute("SELECT 1 FROM audit_log WHERE action='payment.needs_review'").fetchone())
        # the slow retry finds the money
        self.e.gw.pay(a)
        self.e.clock.advance(7 * 3600)
        self.e.worker.tick(force=True)
        self.assertEqual(c.execute("SELECT status FROM payments").fetchone()["status"], "verified")
        self.assertEqual(self.fo()["status"], "paid")

class TestLatePaymentAfterExpiry(FoodBase):
    def expire(self):
        self.order()
        self.e.clock.advance(61 * 60)
        self.e.worker.tick(force=True)
        self.assertEqual(
            (self.fo()["status"], self.e.conn.execute("SELECT status FROM payments").fetchone()["status"]),
            ("expired", "failed")
        )
    def test_customer_callback_after_expiry_asks_the_gateway(self):
        self.expire()
        a = self.e.gw.last_authority()
        self.e.gw.pay(a)
        self.cust.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK"})
        self.assertEqual(self.fo()["status"], "paid")
        self.assertEqual(self.e.conn.execute("SELECT status FROM payments").fetchone()["status"], "verified")
    def test_unpaid_expired_payment_stays_failed(self):
        self.expire()
        a = self.e.gw.last_authority()
        self.cust.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK"})
        self.assertEqual(
            (self.fo()["status"], self.e.conn.execute("SELECT status FROM payments").fetchone()["status"]),
            ("expired", "failed")
        )
    def test_worker_recheck_finds_a_late_payment_without_any_callback(self):
        self.expire()
        self.e.gw.pay(self.e.gw.last_authority())
        self.e.clock.advance(31 * 60)
        self.e.worker.tick(force=True)
        self.assertEqual(self.fo()["status"], "paid")
    def test_definitive_refusal_is_not_reopened(self):
        self.order()
        self.e.gw.verify_errors = [-51]
        self.pay()
        a = self.e.gw.last_authority()
        self.e.gw.pay(a)
        n = self.e.gw.verify_calls
        self.cust.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK"})
        self.assertEqual(self.e.gw.verify_calls, n)
        self.assertEqual(self.fo()["status"], "failed")

class TestWalletTopupReleasedWhenGatewayIsDown(WalletBase):
    def test_failed_gateway_request_does_not_hold_the_cap(self):
        self.e.gw.request_http_failures = 3
        for _ in range(3):
            self.w.post("/portal/wallet/topup", {"amount": "5000000"}, page="/portal/account")
        c = self.e.conn
        self.assertEqual(
            c.execute("SELECT COUNT(*) n FROM wallet_topups WHERE status='awaiting_payment'").fetchone()["n"],
            0
        )
        self.assertEqual(wallet.pending_topups(c, self.aid), 0)
        # the bank is back: works
        r = self.w.post("/portal/wallet/topup", {"amount": "5000000"}, page="/portal/account")
        self.assertEqual(r.status_code, 303)
        self.assertEqual(
            c.execute("SELECT COUNT(*) n FROM wallet_topups WHERE status='awaiting_payment'").fetchone()["n"],
            1
        )

class TestExpiredRecheckSchedule(TestLatePaymentAfterExpiry):
    def pay_row(self):
        return self.e.conn.execute("SELECT * FROM payments").fetchone()
    def test_transient_errors_never_conclude_unpaid_and_are_not_retried_every_tick(self):
        self.expire()
        self.e.clock.advance(31 * 60)
        self.e.gw.verify_errors = [-10]
        n = self.e.gw.verify_calls
        self.e.worker.tick(force=True)
        p = self.pay_row()
        self.assertEqual(
            (self.e.gw.verify_calls - n, p["attempts"], p["status"], p["needs_review"]), (1, 1, "failed", 0)
        )
        self.assertGreater(p["next_check_at"], util.iso(), "the next check is scheduled")
        # the 30-second worker must not hammer the gateway
        for _ in range(3):
            self.e.worker.tick(force=True)
        self.assertEqual(self.e.gw.verify_calls - n, 1)
    def test_callback_with_transient_error_is_pending_not_failed_and_burns_no_attempt(self):
        self.expire()
        a = self.e.gw.last_authority()
        self.e.gw.verify_errors = [-10]
        st, o, did = pay.handle_callback(
            self.e.conn, self.e.cfg, self.e.gateway, {"Authority": a, "Status": "OK"}
        )
        self.assertEqual(st, "pending")
        self.assertEqual(self.pay_row()["attempts"], 0)
    def test_four_inconclusive_checks_hand_the_payment_to_a_human_and_it_is_still_retried(self):
        self.expire()
        self.e.gw.verify_errors = [-10] * 4
        for _ in range(4):
            self.e.clock.advance(31 * 60)
            self.e.worker.tick(force=True)
        p = self.pay_row()
        self.assertEqual((p["needs_review"], p["status"]), (1, "failed"))
        self.assertTrue(
            self.e.conn.execute("SELECT 1 FROM audit_log WHERE action='payment.needs_review'").fetchone()
        )
        self.e.gw.pay(self.e.gw.last_authority())
        self.e.clock.advance(7 * 3600)
        self.e.worker.tick(force=True)
        self.assertEqual((self.fo()["status"], self.pay_row()["status"]), ("paid", "verified"))
    def test_definitive_unpaid_answers_settle_without_review(self):
        self.expire()
        for _ in range(5):
            self.e.clock.advance(31 * 60)
            self.e.worker.tick(force=True)
        p = self.pay_row()
        self.assertEqual((p["needs_review"], p["status"], p["next_check_at"]), (0, "failed", None))

class TestCallbackNokDisplay(FoodBase):
    def test_nok_with_unreachable_gateway_is_pending_and_with_definitive_refusal_is_failed(self):
        self.order()
        a = self.e.gw.last_authority()
        args = {"Authority": a, "Status": "NOK"}
        c, cfg, gw = self.e.conn, self.e.cfg, self.e.gateway
        self.e.gw.verify_errors = [-10]
        self.assertEqual(pay.handle_callback(c, cfg, gw, args)[0], "pending")
        self.e.gw.verify_http_failures = 1
        self.assertEqual(pay.handle_callback(c, cfg, gw, args)[0], "pending")
        self.assertEqual(pay.handle_callback(c, cfg, gw, args)[0], "failed", "the gateway says: not paid")
        self.assertEqual(
            (self.fo()["status"], c.execute("SELECT status FROM payments").fetchone()["status"]),
            ("awaiting_payment", "failed"),
            "the dead Authority is closed, the order stays open"
        )

class TestStartClaimFollowsGatewayTimeout(FoodBase):
    def test_claim_lifetime_comes_from_the_gateway_timeout(self):
        self.assertEqual(pay._claim_ttl(self.e.gateway), 2 * 12 + 30)
        self.e.gateway.timeout = 90
        self.assertEqual(pay._claim_ttl(self.e.gateway), 210)
    def test_swept_claim_does_not_lose_the_real_transaction(self):
        self.order()
        c = self.e.conn
        c.execute("DELETE FROM payments")
        fo = self.fo()
        gw = self.e.gateway
        real = gw.request
        def swept(*a, **k):
            # a sweeper removed the claim while the bank was answering
            r = real(*a, **k)
            cn = conn_for(self.e)
            cn.execute("DELETE FROM payments WHERE authority LIKE 'pending:%'")
            cn.close()
            return r
        gw.request = swept
        try:
            url = pay.start_food(c, self.e.cfg, gw, fo)
        finally:
            gw.request = real
        a = url.rsplit("/", 1)[1]
        self.assertEqual(
            c.execute("SELECT COUNT(*) n FROM payments WHERE authority=?", (a,)).fetchone()["n"],
            1,
            "the authority the customer was sent to is known"
        )
        self.e.gw.pay(a)
        self.cust.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK"})
        self.assertEqual(self.fo()["status"], "paid")

class TestRetrySchedule(FoodBase):
    def row(self):
        return self.e.conn.execute("SELECT * FROM payments").fetchone()
    def test_ordinary_payment_with_a_future_check_time_is_not_asked_yet(self):
        self.order()
        c = self.e.conn
        c.execute(
            "UPDATE payments SET status='verify_pending',next_check_at=?",
            (util.iso(util.now() + __import__("datetime").timedelta(hours=1)),)
        )
        n = self.e.gw.verify_calls
        self.e.worker.tick(force=True)
        self.assertEqual(self.e.gw.verify_calls, n, "not due yet")
        self.e.clock.advance(61 * 60)
        self.e.worker.tick(force=True)
        self.assertGreater(self.e.gw.verify_calls, n)
    def test_gateway_outage_backs_off_instead_of_asking_every_tick(self):
        self.order()
        c = self.e.conn
        c.execute("UPDATE payments SET status='verify_pending'")
        self.e.gw.verify_http_failures = 99
        n = self.e.gw.verify_calls
        self.e.clock.advance(4 * 60)
        self.e.worker.tick(force=True)
        first = self.e.gw.verify_calls - n
        self.assertGreaterEqual(first, 1)
        for _ in range(4):
            self.e.worker.tick(force=True)
        self.assertEqual(self.e.gw.verify_calls - n, first, "next attempt is scheduled, not immediate")
        p = self.row()
        self.assertEqual(p["attempts"], 1)
        self.assertGreater(p["next_check_at"], util.iso())
    def test_repeated_customer_callbacks_never_consume_the_automatic_attempts(self):
        self.order()
        a = self.e.gw.last_authority()
        self.e.gw.verify_errors = [-10] * 30
        for _ in range(25):
            self.cust.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK"})
        p = self.row()
        self.assertEqual((p["attempts"], p["needs_review"]), (0, 0))
        self.assertEqual(self.fo()["status"], "awaiting_payment")

class TestAmountMismatchNeedsAHuman(FoodBase):
    def mismatch(self):
        self.order()
        a = self.e.gw.last_authority()
        self.e.gw.pay(a)
        self.e.gw.verify_errors = [-50]
        self.cust.get("/payment/callback/zarinpal", query_string={"Authority": a, "Status": "OK"})
        return a
    def row(self):
        return self.e.conn.execute("SELECT * FROM payments").fetchone()
    def test_minus_50_is_not_a_failed_payment(self):
        self.mismatch()
        p = self.row()
        self.assertEqual((p["needs_review"], p["status"]), (1, "verify_pending"))
        self.assertIn("amount mismatch", p["review_reason"])
        self.assertEqual(self.fo()["status"], "awaiting_payment")
        self.assertTrue(
            self.e.conn.execute("SELECT 1 FROM audit_log WHERE action='payment.needs_review'").fetchone()
        )
    def test_staff_accepts_after_checking_the_bank_panel(self):
        self.mismatch()
        o = self.staffc("own")
        self.assertIn("amount mismatch", o.get("/admin/payments/review").get_data(as_text=True))
        o.post(
            f"/admin/payments/{self.row()['id']}/resolve",
            {"action": "accept", "note": "checked the bank panel"},
            page="/admin/payments/review"
        )
        self.assertEqual(
            (self.fo()["status"], self.row()["status"], self.row()["needs_review"]), ("paid", "verified", 0)
        )
        self.assertTrue(
            self.e.conn.execute("SELECT 1 FROM audit_log WHERE action='payment.review_accepted'").fetchone()
        )
    def test_staff_rejects_and_a_note_is_required(self):
        self.mismatch()
        o = self.staffc("own")
        pid = self.row()["id"]
        o.post(
            f"/admin/payments/{pid}/resolve", {"action": "reject", "note": ""}, page="/admin/payments/review"
        )
        self.assertEqual(self.row()["needs_review"], 1)
        o.post(
            f"/admin/payments/{pid}/resolve",
            {"action": "reject", "note": "nothing at the bank"},
            page="/admin/payments/review"
        )
        self.assertEqual(
            (self.row()["status"], self.row()["needs_review"], self.fo()["status"]), ("failed", 0, "failed")
        )
    def test_cashier_cannot_open_the_review_page(self):
        self.assertEqual(self.staffc("cash").get("/admin/payments/review").status_code, 403)
    def test_mismatch_on_a_late_payment_after_expiry_is_flagged_too(self):
        self.order()
        self.e.clock.advance(61 * 60)
        self.e.worker.tick(force=True)
        self.e.gw.verify_errors = [-50]
        self.e.clock.advance(31 * 60)
        self.e.worker.tick(force=True)
        p = self.row()
        self.assertEqual((p["needs_review"], p["status"]), (1, "failed"))
        self.assertIn("amount mismatch", p["review_reason"])

class TestDuplicatePaymentAndWalletCap(FoodBase):
    def test_second_verified_payment_for_a_paid_order_is_flagged_for_refund(self):
        self.order()
        self.pay()
        c = self.e.conn
        fo = self.fo()
        gw = self.e.gateway
        res = gw.request(fo["public_id"], fo["amount"], "dup", "http://x/cb", None)
        self.e.gw.pay(res.authority)
        c.execute(
            "INSERT INTO payments(food_order_id,gateway,authority,amount,gateway_amount,status,created_at,updated_at) VALUES(?,?,?,?,?,'initiated',?,?)",
            (
                fo["id"],
                gw.name,
                res.authority,
                fo["amount"],
                gw.to_gateway_amount(fo["amount"]),
                util.iso(),
                util.iso()
            )
        )
        self.cust.get("/payment/callback/zarinpal", query_string={"Authority": res.authority, "Status": "OK"})
        p = c.execute("SELECT * FROM payments WHERE authority=?", (res.authority,)).fetchone()
        self.assertEqual((p["status"], p["needs_review"]), ("verified", 1))
        self.assertIn("duplicate", p["review_reason"])
        self.assertEqual(
            c.execute("SELECT COUNT(*) n FROM payments WHERE status='verified'").fetchone()["n"], 2
        )
        self.assertEqual(self.fo()["status"], "paid")
        self.staffc("own").post(
            f"/admin/payments/{p['id']}/resolve",
            {"action": "handled", "note": "refunded in the Zarinpal panel"},
            page="/admin/payments/review"
        )
        self.assertEqual(
            c.execute("SELECT needs_review FROM payments WHERE id=?", (p["id"],)).fetchone()["needs_review"],
            0
        )

class TestStuckTopupDoesNotHoldTheCap(SiteBase):
    def test_needs_review_topup_is_not_counted(self):
        r = self.site.jpost(
            "/api/v1/public/register",
            {"username": "payment-hardening-customer", "name": "سارا", "phone": "09125550123", "password": "customer-pass-1"},
            csrf=False
        )
        self.assertEqual(r.status_code, 201)
        aid = self.e.conn.execute("SELECT id FROM accounts WHERE phone='09125550123'").fetchone()["id"]
        c = self.e.conn
        t = wallet.create_online_topup(c, self.e.cfg, aid, 5_000_000)
        self.assertEqual(wallet.pending_topups(c, aid), 5_000_000)
        c.execute(
            "INSERT INTO payments(wallet_topup_id,gateway,authority,amount,gateway_amount,status,needs_review,created_at,updated_at) VALUES(?,?,?,?,?,'verify_pending',1,?,?)",
            (t["id"], "zarinpal", "A-stuck", 5_000_000, 5_000_000, util.iso(), util.iso())
        )
        self.assertEqual(wallet.pending_topups(c, aid), 0)


class TestVerifyErrorCodes(FoodBase):
    def test_transient_verify_error_after_paid_callback_is_retried_and_fulfilled(self):
        # e.g. server IP not allowed yet / temporary merchant problem
        self.order()
        self.e.gw.verify_errors = [-10]
        self.pay()
        p = self.e.conn.execute("SELECT status FROM payments").fetchone()
        self.assertEqual(p["status"], "verify_pending")
        self.assertEqual(self.fo()["status"], "awaiting_payment", "the order must stay open, not failed")
        self.e.worker.tick(force=True)                                    # worker reconciliation: verify again, now it answers normally
        self.assertEqual(self.e.conn.execute("SELECT status FROM payments").fetchone()["status"], "verified")
        self.assertNotIn(self.fo()["status"], ("awaiting_payment", "failed"))
        self.assertIsNotNone(self.fo()["number"])

    def test_definitive_refusal_still_fails_the_order(self):
        self.order()
        self.e.gw.verify_errors = [-51]
        self.pay()
        self.assertEqual(self.e.conn.execute("SELECT status FROM payments").fetchone()["status"], "failed")
        self.assertEqual(self.fo()["status"], "failed")


if __name__ == "__main__":
    unittest.main()
