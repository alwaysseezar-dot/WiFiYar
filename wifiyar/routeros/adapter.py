"""RouterAdapter: the only code that knows RouterOS command names. Everything above talks to this interface."""
import logging, threading, time
from ..util import ros_duration, parse_ros_duration, to_int
from .api import (
    RouterOSClient, RouterOSTrap, RouterOSConnectionError, RouterOSOutcomeUnknown, RouterOSError
)

log = logging.getLogger("wifiyar.router")
HS_USER = "/ip/hotspot/user"
HS_PROFILE = "/ip/hotspot/user/profile"
HS_ACTIVE = "/ip/hotspot/active"
HS_HOST = "/ip/hotspot/host"

def rate_limit_string(down_kbps, up_kbps):
    """RouterOS rate-limit text 'up/down' (rx is the client's upload from the router's point of view)."""
    # RouterOS rate-limit is rx/tx from the ROUTER's view: rx = client upload, tx = client download.
    return f"{int(up_kbps)}k/{int(down_kbps)}k"

def _already_exists(e):
    """RouterOS answers a duplicate add with a trap such as 'failure: already have user with this name for this server' / '... already exists'."""
    m = str(e).lower()
    return "already have" in m or "already exist" in m or "same name" in m

class RouterOSAdapter:
    def __init__(
        self,
        host,
        port,
        username,
        password,
        use_tls=True,
        timeout=6.0,
        tls_fingerprint=None,
        tls_verify=True,
        hotspot_server="hotspot1"
    ):
        """Keep the connection settings and the hotspot server; the connection itself is opened on first
        use."""
        self._kw = dict(
            host=host,
            port=port,
            username=username,
            password=password,
            use_tls=use_tls,
            timeout=timeout,
            tls_fingerprint=tls_fingerprint,
            tls_verify=tls_verify
        )
        # profile name -> (spec, monotonic expiry)
        self.server = hotspot_server
        self._c = None
        self._prof_ok = {}
        # ONE socket per router, shared by every thread of the web worker (gthread): API sentences of two
        # requests must never interleave
        self._lock = threading.RLock()
    # connection is opened lazily and re-opened once if the router dropped it
    def _client(self):
        """The live connection, opened when needed; a fresh connection clears the profile cache because the
        router may have restarted."""
        if self._c is None or self._c.sock is None:
            # a fresh connection may mean the router restarted/was reset: re-verify profiles
            self._c = RouterOSClient(**self._kw).connect()
            self._prof_ok.clear()
        return self._c
    def _talk(self, *a, **kw):
        """Retry reads only; a lost mutation response has an unknown outcome and must not be replayed."""
        path = a[0] if a else kw.get("path", "<unknown>")
        with self._lock:
            try:
                client = self._client()
            except RouterOSConnectionError:
                # The command has not been sent yet, so reconnecting is safe.
                self.close()
                client = self._client()
            try:
                return client.talk(*a, **kw)
            except RouterOSConnectionError as error:
                self.close()
                if isinstance(path, str) and path.endswith("/print"):
                    # Replaying a read-only print cannot duplicate an external side effect.
                    try:
                        return self._client().talk(*a, **kw)
                    except RouterOSConnectionError:
                        self.close()
                        raise
                raise RouterOSOutcomeUnknown(path) from error
    def close(self):
        """Close the connection."""
        with self._lock:
            if self._c:
                self._c.close()
            self._c = None

    # ---- system ----
    def system_resource(self):
        """The router's uptime in seconds, version, board name and CPU load."""
        r = self._talk("/system/resource/print")[0]
        return {
            "uptime_s": parse_ros_duration(r.get("uptime")),
            "version": r.get("version"),
            "board": r.get("board-name"),
            "cpu_load": to_int(r.get("cpu-load"))
        }
    def hotspot_servers(self):
        """Names of the router's hotspot servers."""
        return [r.get("name") for r in self._talk("/ip/hotspot/print")]

    # ---- profiles ----
    def ensure_profile(self, name, down_kbps, up_kbps, shared_users):
        """Make sure a hotspot profile with this speed limit and shared-users exists; checked at most once
        per 5 minutes per profile and connection ('cached' when skipped)."""
        want = {"rate-limit": rate_limit_string(down_kbps, up_kbps), "shared-users": str(int(shared_users))}
        spec = (want["rate-limit"], want["shared-users"])
        hit = self._prof_ok.get(name)
        # at most one profile lookup per profile per 5 min per connection
        if hit and hit[0] == spec and hit[1] > time.monotonic():
            return "cached"
        res = self._ensure_profile(name, want)
        self._prof_ok[name] = (spec, time.monotonic() + 300)
        return res
    def invalidate_profiles(self):
        """Forget the profile check cache so the next call verifies again."""
        self._prof_ok.clear()
    def _ensure_profile(self, name, want):
        """Create or correct the profile on the router; the read and the write happen under the lock, and a
        duplicate made by another process is handled."""
        # read + write as ONE step for the threads of this process; another process is covered by the
        # duplicate handling below
        with self._lock:
            for attempt in (1, 2):
                rows = self._talk(HS_PROFILE + "/print", query=[f"name={name}"])
                if not rows:
                    try:
                        self._talk(HS_PROFILE + "/add", {"name": name, **want})
                        return "created"
                    except RouterOSTrap as e:
                        # someone else created it between our read and write: read again and fall through to
                        # the update
                        if attempt == 1 and _already_exists(e):
                            continue
                        raise
                cur = rows[0]
                if any(cur.get(k) != v for k, v in want.items()):
                    self._talk(HS_PROFILE + "/set", {".id": cur[".id"], **want})
                    return "updated"
                return "ok"

    # ---- users ----
    @staticmethod
    def _user(r):
        """A hotspot user row as a dict: id, name, profile, disabled, uptime, bytes and limits."""
        return {"id": r.get(".id"), "name": r.get("name"), "profile": r.get("profile"),
            "disabled": r.get("disabled") == "true",
                "uptime_s": parse_ros_duration(r.get("uptime")), "bytes_in": to_int(r.get("bytes-in")),
                "bytes_out": to_int(r.get("bytes-out")),
                "limit_uptime_s": parse_ros_duration(r.get("limit-uptime")) or None,
                "limit_bytes_total": to_int(r.get("limit-bytes-total")) or None}
    def list_users(self, prefix):
        """Hotspot users whose name starts with `prefix`, keyed by name."""
        return {
            u["name"]: u for u in (self._user(r) for r in self._talk(HS_USER + "/print")) if u["name"]
            and u["name"].startswith(prefix)
        }
    def get_user(self, name):
        """One hotspot user by name, or None."""
        rows = self._talk(HS_USER + "/print", query=[f"name={name}"])
        return self._user(rows[0]) if rows else None
    def upsert_user(
        self, name, profile, limit_uptime_s, limit_bytes_total, disabled, password=None, comment=None
    ):
        """limit_* are ABSOLUTE values compared by RouterOS with its cumulative counters; None = unlimited (sent as 0)."""
        attrs = {
            "profile": profile,
            # Use this router's configured HotSpot; an explicit "all" remains supported.
            "server": self.server,
            "limit-uptime": ros_duration(limit_uptime_s) if limit_uptime_s else "0s",
            "limit-bytes-total": str(int(limit_bytes_total or 0)),
            "disabled": "yes" if disabled else "no"
        }
        if password is not None:
            attrs["password"] = password
        if comment is not None:
            attrs["comment"] = comment
        # check-then-act as one step for the threads of this process; another process is covered by the
        # duplicate handling below
        with self._lock:
            for attempt in (1, 2):
                cur = self.get_user(name)
                if cur is None:
                    if password is None:
                        raise RouterOSError("password required to create user")
                    try:
                        self._talk(HS_USER + "/add", {"name": name, "server": "all", **attrs})
                        return True
                    except RouterOSTrap as e:
                        # lost the race: the user exists now, so read it again and update it (idempotent)
                        if attempt == 1 and _already_exists(e):
                            continue
                        raise
                self._talk(HS_USER + "/set", {".id": cur["id"], **attrs})
                return False
    def remove_user(self, name):
        """Remove a hotspot user; True when it existed."""
        with self._lock:
            cur = self.get_user(name)
            if cur:
                self._talk(HS_USER + "/remove", {".id": cur["id"]})
                return True
            return False

    # ---- sessions ----
    def list_active(self, prefix):
        """Active hotspot sessions of users starting with `prefix`, with id, user, ip, MAC and uptime."""
        out = []
        for r in self._talk(HS_ACTIVE + "/print"):
            u = r.get("user", "")
            if u.startswith(prefix):
                out.append({"id": r.get(".id"), "user": u, "ip": r.get("address"),
                    "mac": (r.get("mac-address") or "").upper(),
                            "uptime_s": parse_ros_duration(r.get("uptime")),
                            "idle_s": parse_ros_duration(r.get("idle-time")),
                            "bytes_in": to_int(r.get("bytes-in")), "bytes_out": to_int(r.get("bytes-out"))})
        return out
    def kick(self, user=None, mac=None):
        """Disconnect the active sessions of a user and/or a MAC address; returns how many were removed."""
        n = 0
        for a in self.list_active(""):
            if (user and a["user"] == user) or (mac and a["mac"] == mac.upper()):
                try:
                    self._talk(HS_ACTIVE + "/remove", {".id": a["id"]})
                    n += 1
                # already gone
                except RouterOSTrap:
                    pass
        return n
    def login(self, user, password, ip, mac):
        """Log a user in on the hotspot for the given ip and MAC (the API login of api mode)."""
        self._talk(HS_ACTIVE + "/login", {"user": user, "password": password, "ip": ip, "mac-address": mac})
    def find_host(self, mac=None, ip=None):
        """Find a hotspot host by MAC or IP: {mac, ip, authorized}, or None."""
        q = [f"mac-address={mac}"] if mac else [f"address={ip}"]
        rows = self._talk(HS_HOST + "/print", query=q)
        return {
            "mac": rows[0].get("mac-address", "").upper(),
            "ip": rows[0].get("address"),
            "authorized": rows[0].get("authorized") == "true"
        } if rows else None

    # ---- used by preflight ----
    def remove_profile(self, name):
        """Remove a hotspot profile if it exists and forget its cache entry."""
        rows = self._talk(HS_PROFILE + "/print", query=[f"name={name}"])
        if rows:
            self._talk(HS_PROFILE + "/remove", {".id": rows[0][".id"]})
        self._prof_ok.pop(name, None)
    def hotspot_info(self, server):
        """Details of one hotspot server and its profile, or None when the server does not exist."""
        h = next((r for r in self._talk("/ip/hotspot/print") if r.get("name") == server), None)
        if not h:
            return None
        prof = (
            self._talk("/ip/hotspot/profile/print", query=[f"name={h.get('profile', 'default')}"]) or [{}]
        )[0]
        return {
            "profile": h.get("profile"),
            "html_directory": prof.get("html-directory"),
            "login_by": prof.get("login-by")
        }
    def walled_garden_hosts(self):
        """All hosts and addresses in the router's walled garden (host and IP lists)."""
        hosts = set()
        for path in ("/ip/hotspot/walled-garden/print", "/ip/hotspot/walled-garden/ip/print"):
            # an IP portal is listed by dst-address
            try:
                hosts |= {r.get(k) for r in self._talk(path) for k in ("dst-host", "dst-address") if r.get(k)}
            except RouterOSTrap:
                pass
        return hosts
    # ---- firewall: hotspot speed limits are queues, and queues do not see FastTracked connections ----
    FILTER = "/ip/firewall/filter"
    def fasttrack_rules(self, guest_if="bridge-guest"):
        """Enabled FastTrack rules: [{'id', 'safe', 'manual'}]. safe = already skips the guest bridge in both directions;
        manual = the rule has interface conditions of its own, which this code does not rewrite."""
        out, neg = [], "!" + guest_if
        for r in self._talk(self.FILTER + "/print", query=["action=fasttrack-connection"]):
            if r.get("disabled") == "true":
                continue
            safe = r.get("in-interface") == neg and r.get("out-interface") == neg
            own = any(
                r.get(k) for k in ("in-interface", "out-interface", "in-interface-list", "out-interface-list")
            )
            out.append({"id": r.get(".id"), "safe": safe, "manual": own and not safe})
        return out
    def exclude_guest_from_fasttrack(self, guest_if="bridge-guest"):
        """Makes FastTrack skip the guest bridge (in AND out, otherwise the return traffic still fast-tracks the whole connection) so the hotspot speed
        limits work. Staff / cabled traffic stays fast-tracked. Only rules without interface conditions are changed. Returns (changed ids, manual ids)."""
        changed, manual = [], []
        for r in self.fasttrack_rules(guest_if):
            if r["safe"]:
                continue
            if r["manual"]:
                manual.append(r["id"])
                continue
            self._talk(
                self.FILTER + "/set",
                {".id": r["id"], "in-interface": "!" + guest_if, "out-interface": "!" + guest_if}
            )
            changed.append(r["id"])
        return changed, manual
    def api_login_supported(self):
        """True if /ip/hotspot/active/login exists on this RouterOS (any error other than 'no such command' proves it exists)."""
        try:
            self._talk(
                HS_ACTIVE + "/login",
                {
                    "user": "wy_preflight_nouser",
                    "password": "x",
                    "ip": "0.0.0.0",
                    "mac-address": "00:00:00:00:00:00"
                }
            )
            return True
        except RouterOSTrap as e:
            return not any(
                k in e.message.lower() for k in (
                    "no such command", "unknown command", "bad command", "expected end of command"
                )
            )
