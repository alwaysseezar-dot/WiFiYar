"""R-102 / R-103: cash leaves only through a wallet withdrawal; a mistaken sale is corrected only while the
credit is completely unused."""
import unittest, uuid
from tests.test_refunds import Base
from wifiyar.services import orders, wallet, withdrawals, ledger, accounts, shifts


class Money(Base):
    def customer(self, phone="09120000001"):
        a = accounts.register_customer(self.e.conn, self.e.cfg, "Ali", phone, "Test2026ab-pass")
        return a if isinstance(a, int) else a["id"]

    def acc(self, aid):
        return self.e.conn.execute("SELECT * FROM accounts WHERE id=?", (aid,)).fetchone()

    def top_up(self, aid, amount=100000):
        wallet.topup_counter(self.e.conn, self.e.cfg, account_id=aid, amount=amount, method="cash",
                             staff=self.c1)

    def sell(self, account_id=None, kind="token", staff=None):
        return orders.sell_at_cashier(self.e.conn, self.e.cfg, staff or self.c1, plan_id=self.pid,
                                      payment_method="cash", kind=kind, account_id=account_id,
                                      idem_key=uuid.uuid4().hex)[0]

    def correct(self, oid, staff=None, **kw):
        return orders.correct_sale(self.e.conn, self.e.cfg, oid, "wrong plan", staff or self.c1, **kw)

    def balanced(self):
        rows = ledger.trial_balance(self.e.conn)
        self.assertEqual(sum(r["debit"] for r in rows), sum(r["credit"] for r in rows))

    def test_branch_reports_include_shared_null_branch_entries(self):
        # regression: journal/trial_balance promised "one branch plus shared entries" but
        # filtered branch_id exactly, silently dropping every NULL-branch (shared) entry
        branch = self.e.conn.execute("SELECT id FROM branches ORDER BY id LIMIT 1").fetchone()["id"]
        ledger.post(
            self.e.conn, "test", "test", 1, [("1300", 500, 0), ("4010", 0, 500)],
            None, "shared-entry", "IRT"
        )
        ledger.post(
            self.e.conn, "test", "test", 2, [("1300", 700, 0), ("4010", 0, 700)],
            branch, "branch-entry", "IRT"
        )
        self.assertEqual(
            {t["memo"] for t in ledger.journal(self.e.conn, branch_id=branch + 999)}, {"shared-entry"}
        )
        self.assertEqual(
            {t["memo"] for t in ledger.journal(self.e.conn, branch_id=branch)},
            {"shared-entry", "branch-entry"},
        )
        tb = {r["account"]: r for r in ledger.trial_balance(self.e.conn, branch_id=branch)}
        self.assertEqual(tb["1300"]["debit"], 1200)
        tb_other = {r["account"]: r for r in ledger.trial_balance(self.e.conn, branch_id=branch + 999)}
        self.assertEqual(tb_other["1300"]["debit"], 500)

    def test_a_withdrawal_holds_the_money_at_once_and_is_paid_after_approval(self):
        a = self.customer()
        self.top_up(a)
        w = withdrawals.request(self.e.conn, self.e.cfg, self.acc(a), 60000)
        self.assertEqual(wallet.balance(self.e.conn, a), 40000)
        with self.assertRaises(withdrawals.WithdrawalError):
            withdrawals.done(self.e.conn, self.e.cfg, w["id"], self.c1)
        withdrawals.approve(self.e.conn, w["id"], self.c1)
        withdrawals.done(self.e.conn, self.e.cfg, w["id"], self.c1)
        with self.assertRaises(withdrawals.WithdrawalError):
            withdrawals.done(self.e.conn, self.e.cfg, w["id"], self.c1)
        self.assertEqual(self.net("1120", "credit"), 60000)
        self.assertEqual(self.net("2130", "credit"), 0)
        sm = shifts.summary(self.e.conn, shifts.get_open(self.e.conn, 0))
        self.assertEqual(sm["expected_transfer"], -60000)
        self.balanced()

    def test_a_rejected_request_gives_the_money_back_and_only_one_can_be_open(self):
        a = self.customer()
        self.top_up(a)
        w = withdrawals.request(self.e.conn, self.e.cfg, self.acc(a), 10000)
        with self.assertRaises(withdrawals.WithdrawalError):
            withdrawals.request(self.e.conn, self.e.cfg, self.acc(a), 10000)
        withdrawals.reject(self.e.conn, w["id"], self.c1, "not him")
        self.assertEqual(wallet.balance(self.e.conn, a), 100000)
        self.balanced()

    def test_gift_credit_is_spent_first_and_never_withdrawn(self):
        a = self.customer()
        self.top_up(a, 50000)
        wallet.adjust(self.e.conn, self.e.cfg, account_id=a, amount=30000, reason="gift", staff=self.mg)
        self.assertEqual(withdrawals.withdrawable(self.e.conn, a), 50000)
        with self.assertRaises(withdrawals.WithdrawalError):
            withdrawals.request(self.e.conn, self.e.cfg, self.acc(a), 50001)
        o = orders.pay_from_wallet(self.e.conn, self.e.cfg, self.acc(a), plan_id=self.pid,
                                   idem_key=uuid.uuid4().hex)[0]
        self.assertEqual(withdrawals.withdrawable(self.e.conn, a), 50000)
        self.correct(o["id"], self.mg)                       # the gift goes back as a gift
        self.assertEqual(wallet.balance(self.e.conn, a), 80000)
        self.assertEqual(withdrawals.withdrawable(self.e.conn, a), 50000)

    def test_a_password_set_by_staff_blocks_a_withdrawal(self):
        a = self.customer()
        self.top_up(a)
        self.e.conn.execute("UPDATE accounts SET pw_reset_pending=1 WHERE id=?", (a,))
        with self.assertRaises(withdrawals.WithdrawalError):
            withdrawals.request(self.e.conn, self.e.cfg, self.acc(a), 1000)

    def test_an_unused_sale_to_a_customer_goes_back_to_the_wallet(self):
        a = self.customer()
        o = self.sell(account_id=a, kind="credit")
        self.correct(o["id"])
        self.assertEqual(wallet.balance(self.e.conn, a), 10000)
        self.assertEqual(withdrawals.withdrawable(self.e.conn, a), 10000)
        self.balanced()

    def test_used_credit_is_never_given_back(self):
        a = self.customer()
        o = self.sell(account_id=a, kind="credit")
        self.e.conn.execute(
            "UPDATE credit_grants SET time_left_s=time_left_s-60 WHERE order_id=?", (o["id"],)
        )
        with self.assertRaises(orders.OrderError):
            self.correct(o["id"], self.mg)
        self.assertEqual(wallet.balance(self.e.conn, a), 0)

    def test_a_sale_without_an_account_is_only_exchanged_for_another_pass(self):
        o = self.sell()
        with self.assertRaises(orders.OrderError):
            self.correct(o["id"])
        other = self.e.plan(price=15000)
        out = self.correct(o["id"], new_plan_id=other)
        self.assertEqual(out["order"]["amount"], 15000)
        self.assertEqual(len(out["tokens"]), 1)
        sm = shifts.summary(self.e.conn, shifts.get_open(self.e.conn, 0))
        self.assertEqual(sm["expected_cash"], 15000)
        self.balanced()

    def test_a_cashier_corrects_only_their_own_sale(self):
        o = self.sell(staff=self.mg, account_id=self.customer(), kind="credit")
        with self.assertRaises(orders.OrderError):
            self.correct(o["id"])

    def test_the_panel_has_no_refund_button_or_route(self):
        o = self.sell()
        c = self.login("mg")
        page = c.get("/admin/orders")
        self.assertEqual(page.status_code, 200)
        self.assertNotIn("/refund\"", page.get_data(as_text=True))
        self.assertIn("/correct\"", page.get_data(as_text=True))
        self.assertEqual(c.jpost(f"/api/v1/orders/{o['id']}/refund", {"reason": "x"}).status_code, 404)
