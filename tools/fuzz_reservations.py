"""Random sequences of callbacks / Worker ticks / manager decisions / cancellations / time jumps on a prepaid reservation; after every step the ledger must balance and no money may be lost or posted twice.
   python tools/fuzz_reservations.py 1 100      (first seed, how many; stops after ~4 minutes)"""
import os
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import random, sys, time, traceback
from datetime import timedelta
sys.path.insert(0, ".")
from tests.test_reservation_payment import Base as SiteBase, BACK
from wifiyar import util
from wifiyar.payments import service as ps
from wifiyar.services import reservations as resv, prepay, ledger

class F(SiteBase):
    def runTest(self):
        pass

def check(t, log):
    c = t.e.conn
    errs = []
    tb = ledger.trial_balance(c)
    d = sum(r["debit"] for r in tb)
    cr = sum(r["credit"] for r in tb)
    if d != cr:
        errs.append(f"ledger unbalanced {d} != {cr}")
    for r in c.execute("SELECT * FROM reservations").fetchall():
        h = prepay.held(r)
        if h < 0:
            errs.append(f"held<0 ({h}) for {r['public_id']}")
        if r["paid_amount"] > r["amount"]:
            errs.append("paid>amount")
        rf = c.execute(
            "SELECT COALESCE(SUM(amount),0) s FROM reservation_refunds WHERE reservation_id=?", (r["id"],)
        ).fetchone()["s"]
        if rf != r["refunded_amount"]:
            errs.append(f"refunds sum {rf} != refunded_amount {r['refunded_amount']}")
        if r["status"] in ("cancelled", "rejected", "no_show") and h != 0:
            errs.append(f"terminal {r['status']} but held={h}")
    for p in c.execute("SELECT id,status,reservation_id FROM payments WHERE status='verified'").fetchall():
        n = c.execute(
            "SELECT COUNT(*) n FROM ledger_transactions WHERE kind='deposit' AND ref_type='payment' AND ref_id=?",
            (p["id"],)
        ).fetchone()["n"]
        if n != 1:
            errs.append(f"verified payment {p['id']} has {n} deposit postings")
    return errs

def one(seed):
    rnd = random.Random(seed)
    t = F()
    t.setUp()
    log = []
    try:
        t.settings(prepay_mode=2, deposit_percent=rnd.choice([100, 50]))
        r = t.book(hours=rnd.choice([1, 2]), hour=rnd.choice([10, 14, 18]))
        if r.status_code != 201:
            return None
        log.append("book")
        c = t.e.conn
        for step in range(rnd.randint(3, 9)):
            a = rnd.choice(
                [
                    "pay_ok",
                    "nok",
                    "cb_unpaid",
                    "tick",
                    "age_verifying",
                    "age_payby",
                    "flag_review",
                    "retry",
                    "reject",
                    "accept",
                    "cancel",
                    "staff_confirm",
                    "staff_reject",
                    "late_pay",
                    "start_passed",
                    "noshow_age"
                ]
            )
            log.append(a)
            pay = c.execute("SELECT * FROM payments ORDER BY id DESC LIMIT 1").fetchone()
            res = c.execute("SELECT * FROM reservations ORDER BY id LIMIT 1").fetchone()
            auth = pay["authority"] if pay else None
            try:
                if a == "pay_ok" and auth:
                    t.e.gw.pay(auth)
                    t.site.get("/payment/callback/zarinpal", query_string={"Authority": auth, "Status": "OK"})
                elif a == "nok" and auth:
                    t.site.get(
                        "/payment/callback/zarinpal", query_string={"Authority": auth, "Status": "NOK"}
                    )
                elif a == "cb_unpaid" and auth:
                    t.site.get("/payment/callback/zarinpal", query_string={"Authority": auth, "Status": "OK"})
                elif a == "late_pay" and auth:
                    t.e.gw.pay(auth)
                elif a == "tick":
                    ps.reconcile(c, t.e.cfg, t.e.gateway)
                    resv.sweep(c, t.e.cfg)
                elif a == "age_verifying" and pay and pay["status"] in ("verify_pending", "initiated"):
                    c.execute(
                        "UPDATE payments SET status='verifying',updated_at=? WHERE id=?",
                        (util.iso(util.now() - timedelta(minutes=10)), pay["id"])
                    )
                elif a == "age_payby":
                    c.execute(
                        "UPDATE reservations SET pay_by=? WHERE awaiting_payment=1",
                        (util.iso(util.now() - timedelta(minutes=1)),)
                    )
                elif (
                    a == "flag_review" and pay and pay["status"] in ("verify_pending", "failed", "verifying")
                ):
                    c.execute("UPDATE payments SET needs_review=1,review_reason='x' WHERE id=?", (pay["id"],))
                elif a in ("retry", "reject", "accept") and pay:
                    ps.review_resolve(c, t.e.cfg, t.e.gateway, pay["id"], a, "note ok")
                elif a == "cancel":
                    resv.decide(c, t.e.cfg, res["id"], "cancel", via="site", actor_name="مشتری")
                elif a == "staff_confirm":
                    resv.decide(c, t.e.cfg, res["id"], "confirm", via="panel", actor_name="x")
                elif a == "staff_reject":
                    resv.decide(c, t.e.cfg, res["id"], "reject", via="panel", actor_name="x")
                elif a == "start_passed":
                    c.execute(
                        "UPDATE reservations SET starts_at=?,ends_at=? WHERE id=?",
                        (
                            util.iso(util.now() - timedelta(minutes=5)),
                            util.iso(util.now() + timedelta(minutes=55)),
                            res["id"]
                        )
                    )
                elif a == "noshow_age":
                    c.execute(
                        "UPDATE reservations SET starts_at=?,ends_at=? WHERE id=?",
                        (
                            util.iso(util.now() - timedelta(hours=2)),
                            util.iso(util.now() - timedelta(hours=1)),
                            res["id"]
                        )
                    )
            except (ps.PaymentError, resv.ResError, prepay.PrepayError):
                pass
            errs = check(t, log)
            if errs:
                return (seed, log, errs)
        return None
    except Exception as e:
        return (
            seed,
            log,
            [
                "EXC " + "".join(
                    traceback.format_exception_only(type(e), e)
                ).strip() + " | " + traceback.format_exc().splitlines()[-3].strip()
            ]
        )
    finally:
        try:
            t.tearDown()
        except Exception:
            pass

if __name__ == "__main__":
    start = int(sys.argv[1])
    n = int(sys.argv[2])
    t0 = time.time()
    bad = []
    completed = 0
    for s in range(start, start + n):
        completed += 1
        out = one(s)
        if out:
            bad.append(out)
            print("SEED", out[0], out[1], out[2], flush=True)
        if time.time() - t0 > 240:
            print("time budget reached at seed", s)
            break
    print(f"done {completed}/{n} seeds; {len(bad)} failures")
    # Incomplete seed coverage is not a pass.
    sys.exit(1 if bad or completed != n else 0)
