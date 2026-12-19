"""Random wallet / tab / top-up / refund sequences; after every step the wallet entries must equal ledger account 2120, open charges must equal account 1300,
no balance may go negative and the ledger must balance.
   python tools/fuzz_wallet.py 1 100      (first seed, how many; stops after ~4 minutes)"""
import os
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import random, sys, time, traceback
sys.path.insert(0, ".")
from tests.test_wallet import Base
from wifiyar import util, settings
from wifiyar.services import ledger, tab, wallet, shifts

class F(Base):
    def runTest(self):
        pass

def net(t, code):
    r = {x["account"]: x for x in ledger.trial_balance(t.e.conn)}.get(code, {"debit": 0, "credit": 0})
    return r["debit"] - r["credit"]

def check(t):
    c = t.e.conn
    errs = []
    tb = ledger.trial_balance(c)
    if sum(r["debit"] for r in tb) != sum(r["credit"] for r in tb):
        errs.append("ledger unbalanced")
    w = c.execute("SELECT COALESCE(SUM(amount),0) s FROM wallet_entries").fetchone()["s"]
    if -net(t, "2120") != w:
        errs.append(f"wallet entries {w} != ledger 2120 {-net(t,'2120')}")
    owed = c.execute(
        "SELECT COALESCE(SUM(amount-paid_amount),0) s FROM charges WHERE status='open'"
    ).fetchone()["s"]
    if net(t, "1300") != owed:
        errs.append(f"open charges {owed} != ledger 1300 {net(t,'1300')}")
    for r in c.execute("SELECT account_id, SUM(amount) s FROM wallet_entries GROUP BY account_id"):
        if r["s"] < 0:
            errs.append("negative wallet")
    for ch in c.execute("SELECT * FROM charges").fetchall():
        if ch["paid_amount"] > ch["amount"] or ch["paid_amount"] < 0:
            errs.append(f"charge {ch['id']} paid {ch['paid_amount']} of {ch['amount']}")
        if ch["status"] == "paid" and ch["paid_amount"] != ch["amount"]:
            errs.append("paid status mismatch")
    return errs

def one(seed):
    rnd = random.Random(seed)
    t = F()
    t.setUp()
    log = []
    try:
        c = t.e.conn
        cfg = t.e.cfg
        staff = c.execute("SELECT * FROM staff WHERE username='cash'").fetchone()
        mgr = c.execute("SELECT * FROM staff WHERE username='mgr'").fetchone()
        settings.set_many(c, {"wallet_enabled": 1}, "t")
        for step in range(rnd.randint(4, 14)):
            a = rnd.choice(
                [
                    "topup",
                    "topup",
                    "adjust+",
                    "adjust-",
                    "charge",
                    "charge",
                    "items",
                    "collect_cash",
                    "collect_wallet",
                    "void",
                    "pay_all_wallet"
                ]
            )
            amt = rnd.choice([1, 500, 10000, 12345, 90000, 250000, 1000000])
            log.append((a, amt))
            try:
                if a == "topup":
                    wallet.topup_counter(
                        c,
                        cfg,
                        account_id=t.aid,
                        amount=amt,
                        method=rnd.choice(["cash", "pos", "transfer"]),
                        staff=staff
                    )
                elif a == "adjust+":
                    wallet.adjust(c, cfg, account_id=t.aid, amount=amt, reason="goodwill", staff=mgr)
                elif a == "adjust-":
                    wallet.adjust(c, cfg, account_id=t.aid, amount=-amt, reason="correction", staff=mgr)
                elif a == "charge":
                    tab.create_charge(
                        c,
                        cfg,
                        account_id=t.aid,
                        amount=amt,
                        description="x",
                        staff=staff,
                        allow_over_limit=True
                    )
                elif a == "items":
                    tab.create_charge(
                        c,
                        cfg,
                        account_id=t.aid,
                        items=[{"menu_id": t.latte, "qty": rnd.randint(1, 3)}],
                        staff=staff,
                        allow_over_limit=True
                    )
                elif a == "collect_cash":
                    tab.collect(
                        c,
                        cfg,
                        account_id=t.aid,
                        amount=amt,
                        method=rnd.choice(["cash", "pos", "transfer"]),
                        staff=staff
                    )
                elif a == "collect_wallet":
                    tab.collect(c, cfg, account_id=t.aid, amount=amt, method="wallet", staff=staff)
                elif a == "pay_all_wallet":
                    tab.collect(
                        c, cfg, account_id=t.aid, amount=tab.balance(c, t.aid), method="wallet", staff=staff
                    )
                elif a == "void":
                    ch = c.execute(
                        "SELECT id FROM charges WHERE status='open' ORDER BY RANDOM() LIMIT 1"
                    ).fetchone()
                    if ch:
                        tab.void(c, ch["id"], "mistake", mgr)
            except (
                wallet.WalletError,
                tab.TabError,
                shifts.ShiftError if hasattr(shifts, "ShiftError") else tab.TabError
            ):
                pass
            errs = check(t)
            if errs:
                return (seed, log, errs)
        return None
    except Exception as e:
        return (seed, log, ["EXC " + repr(e)[:160] + " | " + traceback.format_exc().splitlines()[-3].strip()])
    finally:
        try:
            t.tearDown()
        except Exception:
            pass

if __name__ == "__main__":
    start, n = int(sys.argv[1]), int(sys.argv[2])
    t0 = time.time()
    bad = []
    completed = 0
    for s in range(start, start + n):
        completed += 1
        out = one(s)
        if out:
            bad.append(out)
            print("SEED", out[0], out[1][-6:], out[2], flush=True)
        if time.time() - t0 > 230:
            print("time budget reached at seed", s)
            break
    print(f"done {completed}/{n} seeds; {len(bad)} failures")
    # Incomplete seed coverage is not a pass.
    sys.exit(1 if bad or completed != n else 0)
