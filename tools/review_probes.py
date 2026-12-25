#!/usr/bin/env python3
"""Regression probes for the findings of the alpha-2.3 review (REVIEW_2026-12-18_alpha-2.3_Claude.md).

READ-ONLY: it changes nothing in the project. It builds throw-away test servers/databases, tries to reproduce each
finding and prints PASS / FAIL / INFO / ERROR per probe. Since alpha-2.4 every probe must PASS.

  FAIL  = a problem from the review has come back (or is not fixed yet).
  PASS  = the behaviour is right.
  INFO  = a measurement to read, not a verdict.
  ERROR = the probe itself broke (send the traceback, do not guess).

  python tools/review_probes.py --out review_probes_report.json

Run from the repository root. Exit code is 0 unless --strict is given (then 1 when any probe FAILs or ERRORs).
tests/test_alpha_2_4.py runs the verdict probes with --strict.
"""
import argparse, contextlib, io, json, os, platform, re, subprocess, sys, threading, time, traceback
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

PROBES = []


def probe(pid, title):
    """Register a probe function: it returns (status, detail)."""
    def deco(fn):
        PROBES.append((pid, title, fn))
        return fn
    return deco


def quiet():
    """Silence the noise the test environment prints while it builds a server."""
    return contextlib.redirect_stdout(io.StringIO())


# ------------------------------------------------------------------ R-001
@probe("R-001", "70 visitors behind one address must not get 429 on the public reservation API")
def r001():
    from tests.test_site_public_api import Base

    class P(Base):
        def runTest(self):
            pass
    t = P()
    with quiet():
        t.setUp()
    try:
        d = (date.today() + timedelta(days=1)).isoformat()
        result = {}
        for n in (60, 70):
            t.e.conn.execute("DELETE FROM rate_limits")
            codes = {}
            for _ in range(n):
                c = t.e.client()
                for _ in range(2):          # the page refreshes config and day every 30 s: two rounds = one minute
                    for path in ("/api/v1/public/config", f"/api/v1/public/day?date={d}"):
                        s = c.get(path).status_code
                        codes[s] = codes.get(s, 0) + 1
            result[n] = codes
        bad = result[70].get(429, 0) + sum(v for k, v in result[70].items() if k >= 500)
        return ("PASS" if bad == 0 else "FAIL"), f"requests by status code: {result}"
    finally:
        t.tearDown()


# ------------------------------------------------------------------ R-002
def _race(case):
    """Close the shift from a second connection right after the shift check; return (acted, recorded, text)."""
    from tests.test_money_rules import Money
    from wifiyar import db
    from wifiyar.services import orders, shifts, withdrawals

    class P(Money):
        def runTest(self):
            pass
    t = P()
    with quiet():
        t.setUp()
    real = shifts.require_open
    try:
        if case == "withdrawal":
            a = t.customer()
            t.top_up(a, 100000)
            w = withdrawals.request(t.e.conn, t.e.cfg, t.acc(a), 30000)
            withdrawals.approve(t.e.conn, w["id"], t.c1)
        elif case == "topup":
            a = t.customer()
        state = {}

        def patched(*args, **kw):
            s = real(*args, **kw)
            shifts.require_open = real          # only the first check is intercepted

            def closer():
                cc = db.connect(t.e.cfg.DB_PATH)
                try:
                    for _try in range(4):       # fixed code makes the close wait; its count may then be stale, so recount
                        try:
                            exp = shifts.current(cc, t.c1id)["expected_cash"]
                            shifts.close(cc, t.e.cfg, t.c1, exp, "")
                            t.e.clock.advance(5)
                            state["closed"] = True
                            break
                        except shifts.ShiftError as ex:
                            state["err"] = repr(ex)
                except Exception as ex:
                    state["err"] = repr(ex)
                finally:
                    cc.close()
            th = threading.Thread(target=closer)
            th.start()
            state["th"] = th
            time.sleep(0.6)                      # unfixed code holds no lock here, so the close wins; fixed code makes it wait
            return s
        shifts.require_open = patched
        acted = True
        try:
            if case == "sale":
                t.sell()
            elif case == "topup":
                t.top_up(a, 50000)
            else:
                withdrawals.done(t.e.conn, t.e.cfg, w["id"], t.c1)
        except Exception:
            acted = False
        shifts.require_open = real
        if "th" in state:
            state["th"].join(30)
        if not state.get("closed"):
            return acted, None, "inconclusive, the shift could not be closed in the probe: " + str(
                state.get("err")
            )
        closed = t.e.conn.execute("SELECT * FROM cash_shifts ORDER BY id DESC").fetchone()
        sm = shifts.summary(t.e.conn, closed)
        if case == "sale":
            money = t.e.conn.execute(
                "SELECT COALESCE(SUM(amount),0) FROM orders WHERE payment_method='cash' AND status='paid'").fetchone()[0]
            seen = sm["expected_cash"] - (closed["opening_cash"] if "opening_cash" in closed.keys() else 0)
            return acted, (
                not acted
            ) or seen >= money, f"cash taken {money}, counted in the closed shift {seen}"
        if case == "topup":
            money = t.e.conn.execute(
                "SELECT COALESCE(SUM(amount),0) FROM wallet_entries WHERE kind='topup_cash'").fetchone()[0]
            seen = sm["expected_cash"] - (closed["opening_cash"] if "opening_cash" in closed.keys() else 0)
            return acted, (
                not acted
            ) or seen >= money, f"cash taken {money}, counted in the closed shift {seen}"
        status = t.e.conn.execute("SELECT status FROM wallet_withdrawals").fetchone()[0]
        out = -sm["expected_transfer"]
        return acted, (
            not acted
        ) or out >= 30000, f"withdrawal status {status}, transfer counted out in the closed shift {out}"
    finally:
        shifts.require_open = real
        t.tearDown()


def _r002(case):
    acted, recorded, text = _race(case)
    if recorded is None:
        return "ERROR", text
    return ("PASS" if (not acted or recorded) else "FAIL"), (
        "action refused: " if not acted else "action done: "
    ) + text


@probe("R-002a", "cash sale made while the shift is being closed must land in a shift (or be refused)")
def r002a():
    return _r002("sale")


@probe("R-002b", "cash top-up made while the shift is being closed must land in a shift (or be refused)")
def r002b():
    return _r002("topup")


@probe(
    "R-002c", "withdrawal payout made while the shift is being closed must land in a shift (or be refused)"
)
def r002c():
    return _r002("withdrawal")


# ------------------------------------------------------------------ R-201
@probe("R-201", "after a deliberate SECRET_KEY change the owner must have a way to accept the new key")
def r201():
    import tempfile
    from wifiyar import db, security
    with tempfile.TemporaryDirectory(prefix="wifiyar-review-r201-") as temp_dir:
        p = os.path.join(temp_dir, "probe.db")
        c = db.connect(p)
        try:
            db.migrate(c)
            a = security.check_key_fingerprint(c, "A" * 40)[0]
            b = security.check_key_fingerprint(c, "B" * 40)[0]
        finally:
            c.close()
    out = subprocess.run(
        [sys.executable, "-m", "wifiyar.cli", "--help"], capture_output=True, text=True, timeout=60
    )
    text = out.stdout + out.stderr
    has = re.search(r"accept-key|key-fingerprint|reset-key|accept_key", text) is not None
    return (
        "PASS" if has else "FAIL"
    ), f"key A -> {a}, key B -> {b}; a CLI command to accept the new key: {has}"


# ------------------------------------------------------------------ R-205
@probe(
    "R-205a",
    "staff HTML login page: fake names do not hard-lock, 10 wrong attempts throttle that IP/username pair, including a correct password"
)
def r205a():
    from tests.test_login_lock import LoginLock
    t = LoginLock()
    with quiet():
        t.setUp()
    try:
        c = t.e.client()

        def post(user, pw):
            h = c.get("/admin/login").get_data(as_text=True)
            tok = re.search(r'name="csrf_token" value="([0-9a-f]+)"', h).group(1)
            return c.post(
                "/admin/login", data={"username": user, "password": pw, "csrf_token": tok}
            ).status_code
        fake = sorted(set(post("ghost%d" % i, "x") for i in range(30)))
        wrong = [post("boss", "wrong-pass-123") for _ in range(12)]
        locked = post("boss", "anything")
        ok = fake == [200] and wrong[:10] == [200] * 10 and wrong[10:] == [429, 429] and locked == 429
        return (
            "PASS" if ok else "FAIL"
        ), f"30 fake names -> {fake}; 12 wrong -> {wrong}; right password while locked -> {locked}"
    finally:
        t.tearDown()


@probe("R-205b", "API: new_plan_id=true must be refused (422), not taken as plan number 1")
def r205b():
    from tests.test_money_rules import Money

    class P(Money):
        def runTest(self):
            pass
    t = P()
    with quiet():
        t.setUp()
    try:
        o = t.sell()
        r = t.login("mg").jpost(f"/api/v1/orders/{o['id']}/correct", {"reason": "x", "new_plan_id": True})
        return ("PASS" if r.status_code == 422 else "FAIL"), f"HTTP {r.status_code}"
    finally:
        t.tearDown()


# ------------------------------------------------------------------ measurements
@probe("INFO-health", "which health components are not ok on a fresh install (the earlier 'degraded')")
def info_health():
    from tests.support.web import WebEnv
    from wifiyar import health
    with quiet():
        e = WebEnv(gateway=False)
    try:
        health.heartbeat(e.conn)
        health.run_checks(e.conn, e.cfg, internet=False)
        st, comps = health.overall(e.conn, e.cfg)
        bad = {k: (v["status"], v["detail"]) for k, v in comps.items() if v["status"] != "ok"}
        return "INFO", f"overall={st}; not ok: {bad}  (router:* is the fake test router)"
    finally:
        e.close()


@probe(
    "INFO-load",
    "70 phones from one address through the portal: 5xx, 429 and timing (timing here is NOT a VPS result)"
)
def info_load():
    from werkzeug.serving import make_server
    from tests.support.web import WebEnv
    from tools import load_test
    with quiet():
        e = WebEnv(gateway=False)
    srv = make_server("127.0.0.1", 0, e.app, threaded=True)
    url = f"http://127.0.0.1:{srv.server_port}"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with quiet():
            out = load_test.run(url, devices=70, rounds=2, router="r1", think=0.2)
        lines, code = load_test.judge(out)
        total = sum(1 for k in load_test.STEPS for s, _ in out[k] if s >= 500 or s == 0)
        text = " | ".join(lines) if isinstance(lines, list) else str(lines)
        return (
            "FAIL" if total else "INFO"
        ), f"server errors/network failures: {total}; judge exit code {code}; {text}"
    finally:
        srv.shutdown()
        e.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="review_probes_report.json")
    ap.add_argument("--only", default="", help="comma list of probe ids, e.g. R-001,R-002a")
    ap.add_argument("--strict", action="store_true", help="exit 1 when any probe FAILs or ERRORs")
    a = ap.parse_args(argv)
    want = {x.strip() for x in a.only.split(",") if x.strip()}
    try:
        sha = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10
        ).stdout.strip()
    except Exception:
        sha = ""
    try:
        from wifiyar import __version__ as version
    except Exception:
        version = "?"
    report = {"version": version, "commit": sha, "python": platform.python_version(), "cpus": os.cpu_count(),
              "platform": platform.platform(), "probes": []}
    print(
        f"WiFiYar review probes - version {version} - commit {sha[:12] or '?'} - python {report['python']} - {report['cpus']} CPU"
    )
    print("-" * 100)
    for pid, title, fn in PROBES:
        if want and pid not in want:
            continue
        t0 = time.time()
        try:
            status, detail = fn()
        except Exception:
            status, detail = "ERROR", traceback.format_exc(limit=6)[-1500:]
        sec = round(time.time() - t0, 1)
        report["probes"].append(
            {"id": pid, "title": title, "status": status, "detail": detail, "seconds": sec}
        )
        print(f"[{status:5}] {pid:11} {title}  ({sec}s)\n         {detail}")
    counts = {}
    for p in report["probes"]:
        counts[p["status"]] = counts.get(p["status"], 0) + 1
    report["counts"] = counts
    print("-" * 100)
    print("SUMMARY:", counts)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("report written to", a.out)
    return 1 if a.strict and (counts.get("FAIL") or counts.get("ERROR")) else 0


if __name__ == "__main__":
    sys.exit(main())
