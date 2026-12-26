"""Local HTTP server that mimics Zarinpal's v4 request/verify endpoints (same JSON shapes, error codes, idempotent verify -> 101).
It is a TEST FIXTURE ONLY: the product has no demo gateway; this lets the real Zarinpal adapter run its real HTTP code path."""
import json, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

class FakeZarinpal:
    def __init__(self, merchant="12345678-1234-1234-1234-123456789012"):
        self.merchant = merchant
        self.txs = {}
        self.n = 0
        self.lock = threading.Lock()
        self.verify_http_failures = 0
        self.verify_errors = []
        self.request_http_failures = 0
        self.unverified_http_failures = 0
        self.unverified_calls = 0
        self.verify_calls = 0
        self.log = []
        outer = self
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass
            def _send(self, code, obj):
                b = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                with outer.lock:
                    outer.log.append((self.path, body))
                    if self.path.endswith("request.json"):
                        return self._send(*outer._request(body))
                    if self.path.endswith("unVerified.json"):
                        return self._send(*outer._unverified(body))
                    if self.path.endswith("verify.json"):
                        return self._send(*outer._verify(body))
                self._send(404, {})
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
    def _err(self, code, msg):
        return 200, {"data": [], "errors": {"code": code, "message": msg, "validations": []}}
    def _request(self, b):
        if self.request_http_failures:
            self.request_http_failures -= 1
            return 503, {}
        if b.get("merchant_id") != self.merchant:
            return self._err(-9, "merchant invalid")
        if int(b.get("amount", 0)) < 10000:
            return self._err(-9, "amount below minimum")
        self.n += 1
        a = "A" + str(self.n).zfill(35)
        self.txs[a] = {
            "amount": int(b["amount"]),
            "callback": b["callback_url"],
            "paid": False,
            "verified": False,
            "ref": None
        }
        return 200, {
            "data": {"code": 100, "message": "Success", "authority": a, "fee_type": "Merchant", "fee": 100},
            "errors": []
        }
    def _verify(self, b):
        self.verify_calls += 1
        if self.verify_http_failures:
            self.verify_http_failures -= 1
            return 503, {}
        # test hook: next verify answers with this error code
        if self.verify_errors:
            return self._err(self.verify_errors.pop(0), "injected")
        t = self.txs.get(b.get("authority"))
        if not t:
            return self._err(-54, "invalid authority")
        if int(b["amount"]) != t["amount"]:
            return self._err(-50, "amount mismatch")
        # real Zarinpal answers an unpaid/cancelled session with -51
        if not t["paid"]:
            return self._err(-51, "not paid")
        if t["verified"]:
            return 200, {
                "data": {
                    "code": 101, "message": "Verified", "ref_id": t["ref"], "card_pan": "603799******1234"
                },
                "errors": []
            }
        t["verified"] = True
        t["ref"] = 7_000_000 + self.n * 13 + len([x for x in self.txs.values() if x["verified"]])
        return 200, {
            "data": {
                "code": 100, "message": "Paid", "ref_id": t["ref"], "card_pan": "603799******1234", "fee": 100
            },
            "errors": []
        }
    def _unverified(self, b):
        self.unverified_calls += 1
        if self.unverified_http_failures:
            self.unverified_http_failures -= 1
            return 503, {}
        if b.get("merchant_id") != self.merchant:
            return self._err(-9, "merchant invalid")
        return 200, {
            "data": {
                "code": 100,
                "message": "Success",
                "authorities": [
                    {"authority": a, "amount": t["amount"], "callback_url": t["callback"], "referer": "", "date": ""}
                    for a, t in self.txs.items()
                    if t["paid"] and not t["verified"]
                ]
            },
            "errors": []
        }
    # test helpers
    def pay(self, authority):
        self.txs[authority]["paid"] = True
    def last_authority(self):
        return list(self.txs)[-1]
    def close(self):
        self.srv.shutdown()
        self.srv.server_close()
