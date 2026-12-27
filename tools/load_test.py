#!/usr/bin/env python3
"""Load test: N virtual phones use the captive portal at the same time (open the page, register, open the account
page, connect, poll the connection state) and the public reservation website API (config and the day grid). Every phone has its own cookies, MAC address and phone number, but all of
them come from ONE address, like the cafe's customers do.

  python tools/load_test.py https://test.example.org --devices 50 --router r1 --yes-this-is-a-test-server

It CREATES customers on the target, so it refuses to run without the flag: use a test server, never the live one.
Criteria (R-107): no 5xx at all, 95% of requests under 2 seconds. Answers 429 are counted apart: they mean a
per-address limit was hit by phones that share one address, which is a finding, not noise - and for the reservation
website steps (site_*) a 429 FAILS the run (R-001: the page refreshes every 30 s, so it is never rare). Those two quick
steps are judged apart and are not mixed into the 2-second p95, so they cannot make the portal look faster."""
import argparse, re, statistics, sys, threading, time, uuid
from datetime import date, timedelta

import requests

CSRF = re.compile(r'name="csrf_token" value="([0-9a-f]+)"')
SITE_STEPS = ("site_config", "site_day")
STEPS = ("entry", "home", "register", "account", "connect", "net_state") + SITE_STEPS


def _csrf(html):
    """The CSRF token of a form page, or '' when the page has none."""
    m = CSRF.search(html or "")
    return m.group(1) if m else ""


class Device(threading.Thread):
    """One virtual phone going through the portal `rounds` times."""

    def __init__(self, base, router, number, run_id, rounds, results, think):
        super().__init__(daemon=True)
        self.base, self.router, self.n = base, router, number
        self.rounds, self.results, self.think = rounds, results, think
        self.mac = "02:%02x:%02x:%02x:%02x:%02x" % (
            number >> 8 & 255, number & 255, int(run_id[:2], 16), int(run_id[2:4], 16), int(run_id[4:6], 16))
        self.phone = "0912%07d" % (int(run_id[:5], 16) % 10 ** 4 * 1000 + number)
        self.s = requests.Session()
        self.day = (date.today() + timedelta(days=1)).isoformat()

    def step(self, name, method, path, **kw):
        """Run one request, record its status and time, and return the response (None on a network error)."""
        t = time.perf_counter()
        try:
            r = self.s.request(method, self.base + path, timeout=15, **kw)
            self.results.append((name, r.status_code, time.perf_counter() - t))
            return r
        except requests.RequestException:
            self.results.append((name, 0, time.perf_counter() - t))
            return None

    def run(self):
        """The flow of one phone."""
        q = {"mac": self.mac, "ip": "10.5.%d.%d" % (self.n // 250, self.n % 250 + 2),
             "link-login-only": "http://10.5.0.1/login", "link-orig": "http://example.com/"}
        for i in range(self.rounds):
            self.step("entry", "GET", f"/portal/r/{self.router}", params=q)
            home = self.step("home", "GET", "/portal/")
            if home is None or home.status_code != 200:
                continue
            if i == 0:
                self.step(
                    "register",
                    "POST",
                    "/portal/register",
                    data={
                        "csrf_token": _csrf(home.text),
                        "username": f"load-{self.n}",
                        "name": f"load {self.n}",
                        "phone": self.phone,
                        "password": "Load2026-" + self.phone[-4:],
                    },
                )
            acc = self.step("account", "GET", "/portal/account")
            if acc is not None and acc.status_code == 200:
                self.step("connect", "POST", "/portal/connect", data={"csrf_token": _csrf(acc.text)})
                self.step("net_state", "GET", "/portal/net-state")
            self.step("site_config", "GET", "/api/v1/public/config")
            self.step("site_day", "GET", "/api/v1/public/day", params={"date": self.day})
            time.sleep(self.think)


def run(base, devices=50, rounds=2, router="r1", think=0.2):
    """Start all phones at once and return {step: [(status, seconds)]}."""
    run_id = uuid.uuid4().hex
    results = []
    phones = [Device(base.rstrip("/"), router, i, run_id, rounds, results, think) for i in range(devices)]
    start = time.perf_counter()
    for d in phones:
        d.start()
    for d in phones:
        d.join()
    out = {s: [] for s in STEPS}
    for name, status, secs in results:
        out[name].append((status, secs))
    out["_seconds"] = time.perf_counter() - start
    return out


def judge(out):
    """Summarise per step and decide: (lines, exit_code). Exit 0 only with no 5xx / network error, portal p95 < 2 s and no
    429 on the reservation website steps."""
    lines, bad, limited, secs, site_limited = [], 0, 0, [], 0
    for s in STEPS:
        rows = out[s]
        if not rows:
            continue
        t = sorted(x[1] for x in rows)
        if s not in SITE_STEPS:
            secs += t
        else:
            site_limited += sum(1 for x in rows if x[0] == 429)
        five = sum(1 for x in rows if x[0] == 0 or x[0] >= 500)
        lim = sum(1 for x in rows if x[0] == 429)
        bad, limited = bad + five, limited + lim
        p95 = t[min(len(t) - 1, int(len(t) * 0.95))]
        lines.append(
            f"{s:<10} n={len(rows):<4} 5xx/err={five:<3} 429={lim:<3} p50={statistics.median(t):.2f}s p95={p95:.2f}s"
        )
    secs.sort()
    p95_all = secs[min(len(secs) - 1, int(len(secs) * 0.95))] if secs else 0
    ok = bad == 0 and p95_all < 2.0 and site_limited == 0
    lines.append(f"all        5xx/err={bad} 429={limited} p95={p95_all:.2f}s in {out['_seconds']:.0f}s -> "
                 + ("PASS" if ok else "FAIL"))
    if limited:
        lines.append("note: 429 answers mean a per-address limit stopped phones that share one address.")
    if site_limited:
        lines.append(
            f"FAIL: {site_limited} answers 429 on the reservation website steps (phones sharing one address are refused)."
        )
    return lines, 0 if ok else 1


def main(argv=None):
    """Command line entry."""
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("base_url")
    a.add_argument("--devices", type=int, default=50)
    a.add_argument("--rounds", type=int, default=2)
    a.add_argument("--router", default="r1")
    a.add_argument("--yes-this-is-a-test-server", action="store_true")
    a = a.parse_args(argv)
    if not a.yes_this_is_a_test_server:
        print(
            "Refusing: this creates customers on the target. Use a test server and add --yes-this-is-a-test-server."
        )
        return 2
    lines, code = judge(run(a.base_url, a.devices, a.rounds, a.router))
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
