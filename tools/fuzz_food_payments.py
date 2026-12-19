"""Same idea for café-order payments (callbacks, Worker, review queue, late payments).
   python tools/fuzz_food_payments.py 1 100"""
import os
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import random, sys, time, traceback
from datetime import timedelta
sys.path.insert(0, ".")
from tests.test_food_orders import Base as FoodBase
from wifiyar import util
from wifiyar.payments import service as ps
from wifiyar.services import ledger

class F(FoodBase):
    def runTest(self):
        pass

def check(t):
    c = t.e.conn
    errs = []
    tb = ledger.trial_balance(c)
    d = sum(r["debit"] for r in tb)
    cr = sum(r["credit"] for r in tb)
    if d != cr:
        errs.append(f"ledger unbalanced {d} != {cr}")
    for r in c.execute(
        "SELECT kind,ref_type,ref_id,COUNT(*) n FROM ledger_transactions WHERE ref_id IS NOT NULL GROUP BY kind,ref_type,ref_id HAVING n>1"
    ).fetchall():
        errs.append(f"double posting {r['kind']}/{r['ref_type']}/{r['ref_id']} x{r['n']}")
    for p in c.execute("SELECT * FROM payments WHERE status='verified'").fetchall():
        subj = ("food_orders", p["food_order_id"]) if p["food_order_id"] else None
        if subj:
            s = c.execute(f"SELECT status FROM {subj[0]} WHERE id=?", (subj[1],)).fetchone()
            if s and s["status"] in ("awaiting_payment", "pending_payment", "expired", "failed"):
                errs.append(f"verified payment {p['id']} but food order {s['status']}")
    return errs

def one(seed):
    rnd = random.Random(seed)
    t = F()
    t.setUp()
    log = []
    try:
        r = t.order()
        if r.status_code not in (200, 302, 303):
            return None
        c = t.e.conn
        if not c.execute("SELECT 1 FROM payments").fetchone():
            return None
        log.append("order")
        for step in range(rnd.randint(3, 9)):
            a = rnd.choice(
                [
                    "pay_ok",
                    "nok",
                    "cb_ok",
                    "tick",
                    "age_verifying",
                    "age_created",
                    "flag_review",
                    "retry",
                    "reject",
                    "accept",
                    "handled",
                    "late_pay"
                ]
            )
            log.append(a)
            pay = c.execute("SELECT * FROM payments ORDER BY id DESC LIMIT 1").fetchone()
            auth = pay["authority"]
            try:
                if a == "pay_ok":
                    t.e.gw.pay(auth)
                    t.cust.c.get(
                        "/payment/callback/zarinpal", query_string={"Authority": auth, "Status": "OK"}
                    )
                elif a == "nok":
                    t.cust.c.get(
                        "/payment/callback/zarinpal", query_string={"Authority": auth, "Status": "NOK"}
                    )
                elif a == "cb_ok":
                    t.cust.c.get(
                        "/payment/callback/zarinpal", query_string={"Authority": auth, "Status": "OK"}
                    )
                elif a == "late_pay":
                    t.e.gw.pay(auth)
                elif a == "tick":
                    ps.reconcile(c, t.e.cfg, t.e.gateway)
                elif a == "age_verifying" and pay["status"] in ("verify_pending", "initiated"):
                    c.execute(
                        "UPDATE payments SET status='verifying',updated_at=? WHERE id=?",
                        (util.iso(util.now() - timedelta(minutes=10)), pay["id"])
                    )
                elif a == "age_created":
                    c.execute(
                        "UPDATE payments SET created_at=?,updated_at=? WHERE id=?",
                        (
                            util.iso(util.now() - timedelta(hours=3)),
                            util.iso(util.now() - timedelta(hours=3)),
                            pay["id"]
                        )
                    )
                elif a == "flag_review" and pay["status"] in ("verify_pending", "failed", "verifying"):
                    c.execute("UPDATE payments SET needs_review=1,review_reason='x' WHERE id=?", (pay["id"],))
                elif a in ("retry", "reject", "accept", "handled"):
                    ps.review_resolve(c, t.e.cfg, t.e.gateway, pay["id"], a, "note ok")
            except (ps.PaymentError,):
                pass
            errs = check(t)
            if errs:
                return (seed, log, errs)
        return None
    except Exception as e:
        return (seed, log, ["EXC " + repr(e)[:200] + " | " + traceback.format_exc().splitlines()[-3].strip()])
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
