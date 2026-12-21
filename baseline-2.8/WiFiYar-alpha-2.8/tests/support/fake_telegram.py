"""Local stand-in for api.telegram.org (sendMessage / getUpdates / answerCallbackQuery / editMessageReplyMarkup). TEST FIXTURE ONLY."""
import json, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

class FakeTelegram:
    def __init__(self, token="TKN"):
        self.token = token
        self.calls = []
        self.updates = []
        self.n = 0
        self.fail_send = 0
        outer = self
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
                method = self.path.rsplit("/", 1)[-1]
                with threading.Lock():
                    outer.calls.append((method, body))
                    if method == "sendMessage" and outer.fail_send:
                        outer.fail_send -= 1
                        return self._send({"ok": False, "description": "Too Many Requests"})
                    if method == "sendMessage":
                        outer.n += 1
                        return self._send(
                            {"ok": True, "result": {"message_id": outer.n, "chat": {"id": body["chat_id"]}}}
                        )
                    if method == "getUpdates":
                        off = body.get("offset", 0)
                        return self._send(
                            {"ok": True, "result": [u for u in outer.updates if u["update_id"] >= off]}
                        )
                    self._send({"ok": True, "result": True})
            def _send(self, o):
                b = json.dumps(o).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
    def sent(self):
        return [b for m, b in self.calls if m == "sendMessage"]
    def press(self, chat, data, user="cashier_ali", message_id=1, uid_from=None):
        uid = len(self.updates) + 1
        self.updates.append(
            {
                "update_id": uid,
                "callback_query": {
                    "id": f"cb{uid}",
                    "data": data,
                    "from": (
                        {"id": uid_from, "username": user} if uid_from is not None else {"username": user}
                    ),
                    "message": {"message_id": message_id, "chat": {"id": int(chat)}}
                }
            }
        )
    def close(self):
        self.srv.shutdown()
        self.srv.server_close()
