"""A RouterOS API *server* simulator speaking the real binary API protocol, with hotspot semantics:
users, profiles, shared-users, limit-uptime/limit-bytes-total enforcement, counters, active sessions, hosts,
reboot and outage simulation. Used by the end-to-end tests (and usable as a local dev router)."""
import datetime, os, socket, socketserver, ssl, threading, hashlib, binascii, tempfile
from pathlib import Path
from wifiyar.util import ros_duration, parse_ros_duration

def _len(n):
    if n < 0x80:
        return bytes([n])
    if n < 0x4000:
        return (n | 0x8000).to_bytes(2, "big")
    if n < 0x200000:
        return (n | 0xC00000).to_bytes(3, "big")
    return (n | 0xE0000000).to_bytes(4, "big")

def make_self_signed(dirpath):
    from cryptography import x509
    from cryptography.x509.oid import NameOID
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "fake-router")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=30))
        .sign(key, hashes.SHA256())
    )
    cp, kp = os.path.join(dirpath, "c.pem"), os.path.join(dirpath, "k.pem")
    Path(cp).write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    Path(kp).write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption()
        )
    )
    return cp, kp, hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest()

class _Handler(socketserver.BaseRequestHandler):
    def setup(self):
        self.srv = self.server.router
        self.f = self.request.makefile("rb")
        self.authed = False
        self.chal = None
        self.srv._conns.add(self.request)
    def finish(self):
        self.srv._conns.discard(self.request)
    def _rl(self):
        c = self.f.read(1)
        if not c:
            raise EOFError
        c = c[0]
        if c & 0x80 == 0:
            return c
        if c & 0xC0 == 0x80:
            return ((c & 0x3F) << 8) | self.f.read(1)[0]
        if c & 0xE0 == 0xC0:
            return ((c & 0x1F) << 16) | int.from_bytes(self.f.read(2), "big")
        return ((c & 0x0F) << 24) | int.from_bytes(self.f.read(3), "big")
    def _sentence(self):
        w = []
        while True:
            n = self._rl()
            if n == 0:
                return w
            w.append(self.f.read(n).decode())
    def _send(self, kind, attrs=None):
        out = bytearray()
        ws = [kind] + [f"={k}={v}" for k, v in (attrs or {}).items()]
        for x in ws:
            b = x.encode()
            out += _len(len(b)) + b
        self.request.sendall(bytes(out) + b"\x00")
    def handle(self):
        try:
            while True:
                s = self._sentence()
                cmd = s[0]
                attrs = {
                    w[1:].split("=", 1)[0]: w[1:].split("=", 1)[1] for w in s[1:] if w.startswith("=")
                    and "=" in w[1:]
                }
                query = [w[1:] for w in s[1:] if w.startswith("?")]
                self.srv.log.append(cmd)
                if self.srv.hang_after and len(self.srv.log) > self.srv.hang_after:
                    self.request.close()
                    return
                try:
                    if cmd == "/login":
                        rows = self._login(attrs)
                    elif not self.authed:
                        raise ValueError("not logged in")
                    else:
                        with self.srv.lock:
                            rows = self.srv.exec(cmd, attrs, query)
                    if self.srv.drop_after_execute == cmd:
                        # Simulate the command taking effect, then the response disappearing.
                        self.srv.drop_after_execute = None
                        self.request.close()
                        self.f.close()
                        return
                    for r in rows:
                        self._send("!re", r)
                    self._send("!done")
                except ValueError as e:
                    self._send("!trap", {"message": str(e)})
                    self._send("!done")
        except (EOFError, OSError, ssl.SSLError, IndexError):
            pass
    def _login(self, a):
        if a.get("name") != self.srv.username:
            raise ValueError("invalid user name or password (6)")
        if self.srv.legacy_login and "response" not in a:
            self.chal = os.urandom(16)
            return [{"ret": binascii.hexlify(self.chal).decode()}]
        if "response" in a:
            exp = "00" + hashlib.md5(b"\x00" + self.srv.password.encode() + self.chal).hexdigest()
            if a["response"] != exp:
                raise ValueError("invalid user name or password (6)")
        elif a.get("password") != self.srv.password:
            raise ValueError("invalid user name or password (6)")
        self.authed = True
        return []

class FakeRouterOS:
    def __init__(self, username="api", password="s3cret", tls=False, legacy_login=False, tmpdir=None):
        self.username, self.password, self.legacy_login = username, password, legacy_login
        self.lock = threading.RLock()
        self.log = []
        self.hang_after = 0
        self.drop_after_execute = None
        self._conns = set()
        self.users = {}
        self.profiles = {}
        self.active = {}
        self.hosts = {}
        self._id = 0
        self.walled = []
        self.walled_ip = []
        self.no_api_login = False
        self.read_only = False
        self.html_dir = "hotspot"
        self.login_by = "http-pap,http-chap"
        self.boot_uptime = 1000
        self.version = "7.14.1"
        self.board_name = "hAP ac2"
        self.package_update = {"channel": "stable", "mode": "https", "check-certificate": "yes"}
        self.package_entries = []
        self.scheduler_entries = []
        self.script_entries = []
        self.netwatch_entries = []
        self.traffic_monitor_entries = []
        self.cmr_client_entries = []
        self.cmr_upgrade_entries = []
        self.cmr_job_entries = []
        self.cmr_server_entries = []
        self.routerboard_settings = {"auto-upgrade": "no"}
        self.routerboard_firmware = {"current-firmware": "7.14.1", "upgrade-firmware": "7.14.1"}
        self.files = []
        self.tls = tls
        self.fingerprint = None
        self.disk_reject_login = False
        # extra: command -> rows or callable(attrs, query) for read-only commands a test wants to answer
        self._ctx = None
        self.extra = {}
        if tls:
            d = tmpdir or tempfile.mkdtemp()
            cp, kp, self.fingerprint = make_self_signed(d)
            self._ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            self._ctx.load_cert_chain(cp, kp)
        self.port = 0
        self._srv = None
        self.start()

    # ---- lifecycle / chaos ----
    def start(self):
        class S(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True
            def get_request(s2):
                sock, addr = super().get_request()
                return (self._ctx.wrap_socket(sock, server_side=True) if self._ctx else sock), addr
        self._srv = S(("127.0.0.1", self.port), _Handler)
        self._srv.router = self
        self.port = self._srv.server_address[1]
        threading.Thread(target=self._srv.serve_forever, daemon=True).start()
    def stop(self):                       # router unreachable
        if self._srv:
            self._srv.shutdown()
            self._srv.server_close()
            self._srv = None
        self.drop_connections()
    def drop_connections(self):
        for c in list(self._conns):
            try:
                c.shutdown(socket.SHUT_RDWR)
                c.close()
            except OSError:
                pass
    def reboot(self, wipe_config=False):  # sessions vanish, uptime resets, counters/config persist unless wiped
        with self.lock:
            self.active.clear()
            self.boot_uptime = 5
            if wipe_config:
                self.users.clear()
                self.profiles.clear()
        self.drop_connections()
    def close(self):
        self.stop()

    # ---- test helpers ----
    def add_host(self, mac, ip):
        self.hosts[mac.upper()] = {"mac-address": mac.upper(), "address": ip, "authorized": "false"}
    def advance(self, seconds, in_bps=0, out_bps=0):
        """Move router time forward 1s at a time: active sessions accrue uptime and bytes; limits kick sessions."""
        with self.lock:
            for _ in range(int(seconds)):
                self.boot_uptime += 1
                for aid, a in list(self.active.items()):
                    u = self.users.get(a["uid"])
                    if not u:
                        self.active.pop(aid)
                        continue
                    a["uptime"] += 1
                    u["uptime"] += 1
                    a["idle"] = 0 if (in_bps or out_bps) else a.get("idle", 0) + 1
                    a["bytes-in"] += in_bps
                    a["bytes-out"] += out_bps
                    u["bytes-in"] += in_bps
                    u["bytes-out"] += out_bps
                    self._enforce(u)
    def _enforce(self, u):
        lu = parse_ros_duration(u.get("limit-uptime"))
        lb = int(u.get("limit-bytes-total") or 0)
        if (lu and u["uptime"] >= lu) or (lb and u["bytes-in"] + u["bytes-out"] >= lb):
            for aid in [k for k, a in self.active.items() if a["uid"] == u[".id"]]:
                self.active.pop(aid)
    def user_by_name(self, n):
        return next((u for u in self.users.values() if u["name"] == n), None)
    def active_for(self, name):
        return [a for a in self.active.values() if a["user"] == name]

    # ---- command implementation ----
    def _nid(self):
        self._id += 1
        return f"*{self._id:X}"
    def _match(self, row, query):
        for q in query:
            k, _, v = q.partition("=")
            if str(row.get(k)) != v:
                return False
        return True
    def _row_user(self, u):
        r = {k: str(v) for k, v in u.items() if k not in ("uid",)}
        r["uptime"] = ros_duration(u["uptime"])
        r["disabled"] = "true" if u["disabled"] else "false"
        return r
    def exec(self, cmd, a, q):
        if cmd == "/system/resource/print":
            return [
                {
                    "uptime": ros_duration(self.boot_uptime),
                    "version": self.version,
                    "board-name": self.board_name,
                    "cpu-load": "3"
                }
            ]
        if cmd == "/system/package/update/print":
            return [dict(self.package_update)]
        if cmd == "/system/package/print":
            return [dict(row) for row in self.package_entries if self._match(row, q)]
        if cmd == "/system/scheduler/print":
            return [dict(row) for row in self.scheduler_entries if self._match(row, q)]
        if cmd == "/system/script/print":
            return [dict(row) for row in self.script_entries if self._match(row, q)]
        if cmd == "/tool/netwatch/print":
            return [dict(row) for row in self.netwatch_entries if self._match(row, q)]
        if cmd == "/tool/traffic-monitor/print":
            return [dict(row) for row in self.traffic_monitor_entries if self._match(row, q)]
        if cmd == "/cmr/client/print":
            return [dict(row) for row in self.cmr_client_entries if self._match(row, q)]
        if cmd == "/cmr/upgrade/print":
            return [dict(row) for row in self.cmr_upgrade_entries if self._match(row, q)]
        if cmd == "/cmr/upgrade/job/print":
            return [dict(row) for row in self.cmr_job_entries if self._match(row, q)]
        if cmd == "/cmr/print":
            return [dict(row) for row in self.cmr_server_entries if self._match(row, q)]
        if cmd == "/system/routerboard/settings/print":
            return [dict(self.routerboard_settings)]
        if cmd == "/system/routerboard/print":
            return [dict(self.routerboard_firmware)]
        if cmd == "/file/print":
            return [dict(row) for row in self.files if self._match(row, q)]
        if cmd == "/ip/hotspot/print":
            return [{"name": "hotspot1", ".id": "*1", "profile": "wifiyar", "interface": "bridge-guest"}]
        if cmd == "/ip/hotspot/profile/print":
            return [
                {"name": "wifiyar", ".id": "*P1", "html-directory": self.html_dir, "login-by": self.login_by}
            ]
        if cmd == "/ip/hotspot/walled-garden/print":
            return [{"dst-host": h} for h in self.walled]
        # an IP is listed by dst-address, like on a real router
        if cmd == "/ip/hotspot/walled-garden/ip/print":
            return [({"dst-address": h} if h[:1].isdigit() else {"dst-host": h}) for h in self.walled_ip]
        if self.read_only and cmd.endswith(("/add", "/set", "/remove")):
            raise ValueError("not enough permissions (9)")
        if cmd == "/ip/hotspot/user/profile/remove":
            if self.profiles.pop(a[".id"], None) is None:
                raise ValueError("no such item")
            return []
        if cmd == "/ip/hotspot/user/profile/print":
            return [dict(p) for p in self.profiles.values() if self._match(p, q)]
        if cmd == "/ip/hotspot/user/profile/add":
            if any(p["name"] == a["name"] for p in self.profiles.values()):
                raise ValueError("failure: profile with such name already exists")
            i = self._nid()
            self.profiles[i] = {".id": i, **a}
            return []
        if cmd == "/ip/hotspot/user/profile/set":
            p = self.profiles.get(a[".id"])
            if not p:
                raise ValueError("no such item")
            p.update({k: v for k, v in a.items() if k != ".id"})
            return []
        if cmd == "/ip/hotspot/user/print":
            return [self._row_user(u) for u in self.users.values() if self._match(self._row_user(u), q)]
        if cmd == "/ip/hotspot/user/add":
            if self.user_by_name(a["name"]):
                raise ValueError("failure: already have user with this name for this server")
            if a.get("profile") and not any(p["name"] == a["profile"] for p in self.profiles.values()):
                raise ValueError("input does not match any value of profile")
            i = self._nid()
            self.users[i] = {".id": i, "uptime": 0, "bytes-in": 0, "bytes-out": 0, "disabled": False,
                             "profile": "default",
                             "limit-uptime": "0s", "limit-bytes-total": "0",
                             **{k: v for k, v in a.items() if k != "disabled"}}
            self.users[i]["disabled"] = a.get("disabled") == "yes"
            return []
        if cmd == "/ip/hotspot/user/set":
            u = self.users.get(a[".id"])
            if not u:
                raise ValueError("no such item")
            if a.get("profile") and not any(p["name"] == a["profile"] for p in self.profiles.values()):
                raise ValueError("input does not match any value of profile")
            for k, v in a.items():
                if k == ".id":
                    continue
                u[k] = (v == "yes") if k == "disabled" else v
            if u["disabled"]:
                for aid in [k for k, x in self.active.items() if x["uid"] == u[".id"]]:
                    self.active.pop(aid)
            self._enforce(u)
            return []
        if cmd == "/ip/hotspot/user/remove":
            u = self.users.pop(a[".id"], None)
            if not u:
                raise ValueError("no such item")
            for aid in [k for k, x in self.active.items() if x["uid"] == u[".id"]]:
                self.active.pop(aid)
            return []
        if cmd == "/ip/hotspot/active/print":
            return [{".id": i, "user": x["user"], "address": x["address"], "mac-address": x["mac-address"],
                     "uptime": ros_duration(x["uptime"]), "idle-time": ros_duration(x.get("idle", 0)),
                     "bytes-in": str(x["bytes-in"]), "bytes-out": str(x["bytes-out"])} for i,
                    x in self.active.items() if self._match(x, q)]
        if cmd == "/ip/hotspot/active/remove":
            if self.active.pop(a[".id"], None) is None:
                raise ValueError("no such item")
            return []
        if cmd == "/ip/hotspot/active/login":
            if self.no_api_login:
                raise ValueError("no such command")
            return self._hs_login(a)
        if cmd == "/ip/hotspot/host/print":
            return [h for h in self.hosts.values() if self._match(h, q)]
        x = self.extra.get(cmd)
        if x is not None:
            return x(a, q) if callable(x) else [dict(r) for r in x if self._match(r, q)]
        raise ValueError(f"no such command: {cmd}")
    def _hs_login(self, a):
        u = self.user_by_name(a["user"])
        if not u or u.get("password") != a.get("password"):
            raise ValueError("invalid username or password")
        if u["disabled"]:
            raise ValueError("user is disabled")
        lu = parse_ros_duration(u.get("limit-uptime"))
        lb = int(u.get("limit-bytes-total") or 0)
        if lu and u["uptime"] >= lu:
            raise ValueError("uptime limit reached")
        if lb and u["bytes-in"] + u["bytes-out"] >= lb:
            raise ValueError("traffic limit reached")
        mac = a.get("mac-address", "").upper()
        if mac not in self.hosts or self.hosts[mac]["address"] != a.get("ip"):
            raise ValueError("no such host")
        prof = next((p for p in self.profiles.values() if p["name"] == u["profile"]), {})
        if len(
            [x for x in self.active.values() if x["user"] == u["name"]]
        ) >= int(prof.get("shared-users", 1)):
            raise ValueError("simultaneous session limit reached")
        i = self._nid()
        self.active[i] = {
            "uid": u[".id"],
            "user": u["name"],
            "address": a["ip"],
            "mac-address": mac,
            "uptime": 0,
            "bytes-in": 0,
            "bytes-out": 0
        }
        self.hosts[mac]["authorized"] = "true"
        return []
