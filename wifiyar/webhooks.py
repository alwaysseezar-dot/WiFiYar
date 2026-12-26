"""Signed webhook delivery with retry (accounting systems / website / mobile backend subscribe here)."""
import hashlib, hmac, ipaddress, json, logging, socket, subprocess, sys
from datetime import timedelta

from requests.adapters import HTTPAdapter
from urllib3 import PoolManager
from urllib3.connection import HTTPConnection, HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool
from urllib3.util.connection import create_connection
from urllib.parse import urlsplit
import requests
from . import util, secrets_store, audit
from .db import tx

log = logging.getLogger("wifiyar.webhooks")

def sign(secret, ts, body):
    """HMAC-SHA256 signature of '<timestamp>.<body>' with the endpoint secret."""
    return hmac.new(secret.encode(), f"{ts}.{body}".encode(), hashlib.sha256).hexdigest()

class UnresolvableHost(ValueError):
    pass

_RESOLVE_SCRIPT = (
    "import json, socket, sys\n"
    "try:\n"
    "    print(json.dumps(socket.getaddrinfo(sys.argv[1], int(sys.argv[2]), type=socket.SOCK_STREAM)))\n"
    "except OSError:\n"
    "    raise SystemExit(2)\n"
)


def _resolve(host, port, wait=3):
    """Resolve in a disposable child process so a stalled system resolver cannot exhaust permanent threads."""
    try:
        result = subprocess.run(
            [sys.executable, "-c", _RESOLVE_SCRIPT, host, str(port)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=wait,
            check=True,
        )
        rows = json.loads(result.stdout)
        infos = [(int(row[0]), int(row[1]), int(row[2]), row[3], tuple(row[4])) for row in rows]
        if not infos:
            raise ValueError("empty DNS response")
        return infos
    except (OSError, ValueError, UnicodeError, subprocess.SubprocessError):
        raise UnresolvableHost("the host name of the url cannot be resolved")

class _PinnedConnectionMixin:
    """Create sockets only to the IP addresses already approved by webhook validation."""

    def __init__(self, *args, pinned_ips=(), **kwargs):
        """Keep the prevalidated destination addresses for this connection."""
        self.pinned_ips = tuple(pinned_ips)
        if not self.pinned_ips:
            raise ValueError("a validated webhook address is required")
        super().__init__(*args, **kwargs)

    def _new_conn(self):
        """Try only the prevalidated IPs; the HTTP host remains the original DNS name for Host and TLS SNI."""
        errors = []
        for address in self.pinned_ips:
            try:
                return create_connection(
                    (address, self.port),
                    self.timeout,
                    source_address=self.source_address,
                    socket_options=self.socket_options,
                )
            except OSError as exc:
                errors.append(exc)
        raise errors[-1]


class _PinnedHTTPConnection(_PinnedConnectionMixin, HTTPConnection):
    """HTTP connection whose TCP destination is pinned to a validated IP."""


class _PinnedHTTPSConnection(_PinnedConnectionMixin, HTTPSConnection):
    """HTTPS connection pinned by IP while retaining the original hostname for TLS."""


class _PinnedHTTPConnectionPool(HTTPConnectionPool):
    """HTTP pool that creates connections with prevalidated destination addresses."""

    ConnectionCls = _PinnedHTTPConnection


class _PinnedHTTPSConnectionPool(HTTPSConnectionPool):
    """HTTPS pool that preserves the requested hostname while connecting to validated IPs."""

    ConnectionCls = _PinnedHTTPSConnection


class _PinnedPoolManager(PoolManager):
    """Pool manager that supplies the validated IP set to every connection."""

    def __init__(self, *args, pinned_ips, **kwargs):
        """Store the verified addresses and install the pinned HTTP(S) pool classes."""
        self._pinned_ips = tuple(pinned_ips)
        super().__init__(*args, **kwargs)
        self.pool_classes_by_scheme = dict(self.pool_classes_by_scheme)
        self.pool_classes_by_scheme.update({
            "http": _PinnedHTTPConnectionPool,
            "https": _PinnedHTTPSConnectionPool,
        })

    def _new_pool(self, scheme, host, port, request_context=None):
        """Inject only addresses validated for this request, without changing its hostname."""
        context = dict(request_context or {})
        context["pinned_ips"] = self._pinned_ips
        return super()._new_pool(scheme, host, port, context)


class _PinnedAdapter(HTTPAdapter):
    """Requests adapter that routes HTTP(S) sockets to prevalidated IP addresses."""

    def __init__(self, pinned_ips):
        """Initialize the adapter with the resolved IP allow-list for one webhook request."""
        self._pinned_ips = tuple(pinned_ips)
        super().__init__(max_retries=0)

    def init_poolmanager(self, connections, maxsize, block=False, **pool_kwargs):
        """Build a pool manager using the pinned connection classes."""
        self.poolmanager = _PinnedPoolManager(
            num_pools=connections,
            maxsize=maxsize,
            block=block,
            pinned_ips=self._pinned_ips,
            **pool_kwargs,
        )


def _post_validated(url, pinned_ips, **kwargs):
    """POST without environment proxies and connect only to addresses returned by check_url."""
    if not pinned_ips:
        raise UnresolvableHost("the host name of the webhook URL cannot be resolved")
    session = requests.Session()
    session.trust_env = False
    session.mount("http://", _PinnedAdapter(pinned_ips))
    session.mount("https://", _PinnedAdapter(pinned_ips))
    try:
        return session.post(url, **kwargs)
    finally:
        session.close()


def _normalise_address(value):
    """Return an IP object with IPv4-mapped IPv6 addresses normalized to IPv4."""
    address = value if isinstance(
        value, (ipaddress.IPv4Address, ipaddress.IPv6Address)
    ) else ipaddress.ip_address(value)
    return address.ipv4_mapped if getattr(address, "ipv4_mapped", None) else address


def _private_allowlisted(host, address, cfg):
    """Whether a private destination matches an explicit owner-configured hostname or network."""
    for entry in getattr(cfg, "WEBHOOK_PRIVATE_ALLOWLIST", []):
        entry = entry.strip().lower()
        if not entry:
            continue
        if host.lower() == entry:
            return True
        try:
            if address in ipaddress.ip_network(entry, strict=False):
                return True
        except ValueError:
            pass
    return False


def _url_parts(url):
    """Parse and validate the URL scheme, hostname and optional port."""
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except (TypeError, ValueError):
        raise ValueError("invalid webhook URL")
    if (
        parts.scheme not in ("https", "http")
        or not host
        or parts.username is not None
        or parts.password is not None
    ):
        raise ValueError("webhook URL must be HTTP(S), with no embedded credentials")
    return parts, host.lower(), port


def check_url(url, cfg):
    """Validate a webhook URL and return the exact IP addresses safe to connect to."""
    if not isinstance(url, str) or len(url) > 4096:
        raise ValueError("invalid webhook URL")
    parts, host, port = _url_parts(url)
    infos = _resolve(host, port or (443 if parts.scheme == "https" else 80))
    if not infos:
        raise UnresolvableHost("the host name of the webhook URL cannot be resolved")
    private_seen = False
    addresses = []
    for info in infos:
        try:
            ip = _normalise_address(info[4][0].split("%")[0])
        except ValueError:
            raise UnresolvableHost("the host name of the webhook URL returned an invalid address")
        if not ip.is_global:
            private_seen = True
            if not _private_allowlisted(host, ip, cfg):
                suffix = " Add the exact hostname or IP/CIDR to WEBHOOK_PRIVATE_ALLOWLIST for an approved LAN accounting endpoint."
                if getattr(cfg, "WEBHOOK_ALLOW_PRIVATE", False):
                    suffix += " WEBHOOK_ALLOW_PRIVATE is a legacy flag and no longer bypasses this allowlist."
                raise ValueError("webhook destination resolves to a private or reserved address." + suffix)
        address = str(ip)
        if address not in addresses:
            addresses.append(address)
    if parts.scheme == "http" and not private_seen:
        raise ValueError("public webhook destinations must use HTTPS")
    if parts.scheme == "http":
        if not all(
            not ipaddress.ip_address(address).is_global
            and _private_allowlisted(host, ipaddress.ip_address(address), cfg)
            for address in addresses
        ):
            raise ValueError("HTTP is allowed only for an explicitly allowlisted private webhook destination")
    return tuple(addresses)


def display_url(cfg, stored_url):
    """Safe owner-facing display: scheme, host and port only; never expose a path or query credential."""
    try:
        url = secrets_store.resolve(
            cfg.MASTER_KEY, stored_url
        ) if stored_url.startswith("enc:") else stored_url
        parts, host, port = _url_parts(url)
        shown_host = f"[{host}]" if ":" in host and not host.startswith("[") else host
        shown_port = f":{port}" if port else ""
        suffix = "/…" if parts.path or parts.query else "/"
        return f"{parts.scheme}://{shown_host}{shown_port}{suffix}"
    except Exception:
        return "(encrypted endpoint)"

def create_endpoint(conn, cfg, name, url, events="*"):
    """Create an encrypted webhook destination; the signing secret is shown only once."""
    if not isinstance(name, str):
        raise ValueError("endpoint name must be text")
    name = name.strip()
    if not name or len(name) > 80 or any(ord(ch) < 32 or ord(ch) == 127 for ch in name):
        raise ValueError("endpoint name must be 1–80 printable characters")
    check_url(url, cfg)
    parts, host, _ = _url_parts(url)
    if parts.query:
        log.warning(
            "webhook endpoint %s includes query parameters; keep credentials in the signature header",
            name[:80]
        )
    secret = "whsec_" + __import__("secrets").token_urlsafe(24)
    encrypted_url = secrets_store.encrypt(cfg.MASTER_KEY, url)
    cur = conn.execute(
        "INSERT INTO webhook_endpoints(name,url,secret_ref,events,created_at) VALUES(?,?,?,?,?)",
        (name, encrypted_url, secrets_store.encrypt(cfg.MASTER_KEY, secret), events, util.iso())
    )
    endpoint_id = cur.lastrowid
    audit.log(conn, "webhook.created", "webhook", endpoint_id,
              {"endpoint_id": endpoint_id, "endpoint_name": name, "hostname": host, "events": events})
    return endpoint_id, secret

def deliver_due(conn, cfg, timeout=8, limit=50, on_progress=None):
    """Deliver pending outbox events with retries; skip further events for unreachable endpoints.

    on_progress, when supplied, is called after each examined event so a long batch
    keeps the independent worker heartbeat fresh.
    """
    now = util.now()
    stats = {"delivered": 0, "retry": 0, "dead": 0}
    down = set()

    def progress():
        """Notify the Worker after one webhook event has been examined."""
        if on_progress:
            try:
                on_progress()
            except Exception:
                log.exception("webhook progress callback failed")

    for o in conn.execute(
        "SELECT * FROM webhook_outbox WHERE status='pending' AND next_attempt_at<=? ORDER BY id LIMIT ?",
        (util.iso(now), limit)
    ).fetchall():
        try:
            if o["endpoint_id"] in down:
                continue
            ep = conn.execute("SELECT * FROM webhook_endpoints WHERE id=?", (o["endpoint_id"],)).fetchone()
            try:
                stored_url = ep["url"]
                if stored_url.startswith("enc:"):
                    target_url = secrets_store.resolve(cfg.MASTER_KEY, stored_url)
                elif stored_url.startswith(("https://", "http://")):
                    # Encrypt legacy plaintext before delivery so a crash cannot leave it plaintext.
                    target_url = stored_url
                    encrypted = secrets_store.encrypt(cfg.MASTER_KEY, target_url)
                    with tx(conn):
                        conn.execute("UPDATE webhook_endpoints SET url=? WHERE id=? AND url=?",
                                     (encrypted, ep["id"], stored_url))
                    audit.log(conn, "webhook.url_encrypted", "webhook", ep["id"],
                              {"endpoint_name": ep["name"], "hostname": _url_parts(target_url)[1]})
                else:
                    raise ValueError("unsupported stored webhook URL reference")
                pinned_ips = check_url(target_url, cfg)
                secret = secrets_store.resolve(cfg.MASTER_KEY, ep["secret_ref"])
                ts = str(int(now.timestamp()))
                response = _post_validated(
                    target_url,
                    pinned_ips,
                    data=o["payload"].encode(),
                    timeout=(3, timeout),
                    allow_redirects=False,
                    headers={
                        "Content-Type": "application/json",
                        "X-WifiYar-Event": o["event_type"],
                        "X-WifiYar-Event-Id": o["event_id"],
                        "X-WifiYar-Signature": f"t={ts},v1={sign(secret, ts, o['payload'])}",
                    },
                )
                if 200 <= response.status_code < 300:
                    conn.execute(
                        "UPDATE webhook_outbox SET status='delivered',delivered_at=?,attempts=attempts+1,last_error=NULL WHERE id=?",
                        (util.iso(), o["id"])
                    )
                    stats["delivered"] += 1
                    continue
                err = f"HTTP {response.status_code}"
            except Exception as exc:
                err = type(exc).__name__ + ": webhook delivery failed"
                if isinstance(exc, (requests.ConnectionError, requests.Timeout, UnresolvableHost)):
                    down.add(o["endpoint_id"])
            att = o["attempts"] + 1
            dead = att >= 10
            conn.execute(
                "UPDATE webhook_outbox SET status=?,attempts=?,last_error=?,next_attempt_at=? WHERE id=?",
                ("dead" if dead else "pending", att, err,
                 util.iso(now + timedelta(seconds=min(3600, 30 * 2 ** att))), o["id"])
            )
            stats["dead" if dead else "retry"] += 1
        finally:
            progress()
    return stats
