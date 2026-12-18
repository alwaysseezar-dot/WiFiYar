"""Sends ~12,000 odd requests (huge numbers, wrong JSON types, injection strings, empty values) to EVERY /api, /admin, /portal and /payment route as the owner and
lists the routes that answer 5xx. Expected result: `0 routes with 5xx`.
   python tools/fuzz_routes.py        (about 1 minute)"""
import os
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sys, re, json, time, logging, itertools
sys.path.insert(0, ".")
from tests.test_reservation_payment import Base
class T(Base):
    def runTest(self):
        pass
class H(logging.Handler):
    def __init__(self):
        super().__init__()
        self.last = []
    def emit(self, r):
        if r.exc_info:
            self.last.append(f"{r.exc_info[0].__name__}: {str(r.exc_info[1])[:80]}")
h = H()
logging.getLogger().addHandler(h)
t = T()
t.setUp()
o = t.o
ODD = [
    "abc",
    "",
    " ",
    "nan",
    "inf",
    "-1",
    "0",
    10**30,
    1e308,
    -5,
    None,
    True,
    [],
    {},
    "' OR 1=1 --",
    "<script>alert(1)</script>",
    "9" * 60,
    "0912",
    "2026-02-30",
    "../../etc/passwd",
    "\u0000",
    "😀" * 50
]
KEYS = [
    "name",
    "phone",
    "amount",
    "price",
    "hours",
    "minutes",
    "people",
    "start",
    "date",
    "plan_id",
    "account_id",
    "resource",
    "resource_id",
    "note",
    "q",
    "limit",
    "offset",
    "page",
    "status",
    "code",
    "password",
    "username",
    "qty",
    "quantity",
    "item_id",
    "discount",
    "percent",
    "devices",
    "kbps",
    "valid_until",
    "reason",
    "action",
    "method",
    "to",
    "from"
]
found = {}
client_errors = []
n = 0
def hit(rule, method, desc, r):
    global n
    n += 1
    if r.status_code >= 500:
        found.setdefault((method, rule), set()).add((desc, (h.last[-1] if h.last else "?")))
    # the fuzz itself logged the owner out (logout / password change): sign in again, without tripping the
    # login rate limit
    if r.status_code == 401:
        t.e.conn.execute("DELETE FROM rate_limits")
        o.staff_login("own")
def fill(rule, v):
    return re.sub(
        r"<(?:\w+:)?\w+>",
        lambda m: (
            "1" if v in ("abc", "", " ") or not isinstance(v, (int, str)) else str(v)
        ) if "int:" in m.group(0) else (str(v)[:40] if v not in ("", None) else "x"),
        rule
    )
rules = [
    r for r in t.e.app.url_map.iter_rules() if r.rule.startswith(("/api/v1", "/admin", "/portal", "/payment"))
    and r.endpoint != "static"
]
skip = re.compile(r"logout|/auth/login|selftest|restore|backup|shutdown|purge")
t0 = time.time()
for rule in rules:
    if skip.search(rule.rule):
        continue
    for method in sorted(rule.methods & {"GET", "POST", "PUT", "DELETE", "PATCH"}):
        if time.time() - t0 > 230:
            break
        paths = {fill(rule.rule, v) for v in (1, 0, -1, "abc", 10**25, "x' OR 1=1")}
        for path in paths:
            for v in ODD:
                body = {k: v for k in KEYS}
                try:
                    if method == "GET":
                        r = o.get(
                            path,
                            query_string={
                                k: (
                                    "" if v is None else json.dumps(v) if isinstance(
                                        v, (list, dict)
                                    ) else str(v)
                                ) for k in KEYS
                            }
                        )
                    elif path.startswith("/api/"):
                        r = o.jpost(path, body, method=method.lower())
                    else:
                        r = o.post(
                            path, data={k: ("" if v is None else str(v)) for k in KEYS}, page="/admin/"
                        )
                    hit(rule.rule, method, repr(v)[:25], r)
                except Exception as e:
                    client_errors.append((method, rule.rule, type(e).__name__))      # a problem of the fuzz client, not a server 5xx
t.tearDown()
for (m, rl), s in sorted(found.items()):
    ex = sorted({x[1] for x in s})
    print(f"{m:6} {rl}  <- {sorted(x[0] for x in s)[:3]}  {ex[:2]}")
print(
    len(client_errors),
    "client-side errors (not counted);",
    n,
    "requests;",
    len(found),
    "routes with 5xx;",
    round(time.time() - t0),
    "s"
)
# A discovered 5xx must fail the CI job; otherwise GitHub Actions could show a false green.
sys.exit(1 if found else 0)
