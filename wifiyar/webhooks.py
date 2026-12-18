"""Signed webhook delivery with retry (accounting systems / website / mobile backend subscribe here)."""
import hashlib, hmac, ipaddress, json, logging, socket
from concurrent.futures import ThreadPoolExecutor, TimeoutError as _LookupTimeout
from datetime import timedelta
from urllib.parse import urlsplit
import requests
from . import util, secrets_store, audit

log = logging.getLogger("wifiyar.webhooks")

def sign(secret, ts, body):
    """HMAC-SHA256 signature of '<timestamp>.<body>' with the endpoint secret."""
    return hmac.new(secret.encode(), f"{ts}.{body}".encode(), hashlib.sha256).hexdigest()

class UnresolvableHost(ValueError):
    pass

_DNS = ThreadPoolExecutor(max_workers=2, thread_name_prefix="wy-dns")
def _resolve(host, port, wait=3):
    """getaddrinfo has no timeout of its own; a slow DNS server must not hold the single worker loop."""
    try:
        return _DNS.submit(socket.getaddrinfo, host, port, type=socket.SOCK_STREAM).result(timeout=wait)
    except (socket.gaierror, UnicodeError, _LookupTimeout):
        raise UnresolvableHost("the host name of the url cannot be resolved")

def check_url(url, cfg):
    """A webhook is posted to by the SERVER, so its address must not be able to reach the server itself or the network behind it (cloud metadata 169.254.169.254, the
    loopback panel, the WireGuard tunnel, the cafe router). Every address the host name resolves to must be a public one, unless WEBHOOK_ALLOW_PRIVATE=1.
    Raises ValueError. Checked when the endpoint is created AND before each delivery (the DNS answer can change)."""
    if not isinstance(url, str) or not url.startswith(("https://", "http://")):
        raise ValueError("invalid url")
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        raise ValueError("invalid url")
    if not host or parts.username is not None or parts.password is not None:
        raise ValueError("invalid url")
    if getattr(cfg, "WEBHOOK_ALLOW_PRIVATE", False):
        return
    infos = _resolve(host, port or (443 if parts.scheme == "https" else 80))
    if not infos:
        raise UnresolvableHost("the host name of the url cannot be resolved")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if getattr(ip, "ipv4_mapped", None):
            ip = ip.ipv4_mapped
        if not ip.is_global:
            raise ValueError(
                "the url points to a private or internal address (set WEBHOOK_ALLOW_PRIVATE=1 only if that is really intended)"
            )

def create_endpoint(conn, cfg, name, url, events="*"):
    """Create a webhook endpoint after checking its URL; returns (id, secret), and the secret (stored
    encrypted) is shown only this once."""
    check_url(url, cfg)
    secret = "whsec_" + __import__("secrets").token_urlsafe(24)
    cur = conn.execute(
        "INSERT INTO webhook_endpoints(name,url,secret_ref,events,created_at) VALUES(?,?,?,?,?)",
        (name, url, secrets_store.encrypt(cfg.MASTER_KEY, secret), events, util.iso())
    )
    audit.log(conn, "webhook.created", "webhook", cur.lastrowid, {"url": url, "events": events})
    return cur.lastrowid, secret          # secret is shown once

def deliver_due(conn, cfg, timeout=8, limit=50):
    """Deliver the pending outbox events that are due (at most `limit`) with retries and dead-lettering;
    returns counts {delivered, retry, dead}, and an unreachable endpoint is skipped for the rest of the
    run."""
    now = util.now()
    stats = {"delivered": 0, "retry": 0, "dead": 0}
    # endpoints that could not be reached in this run: the rest of their queue would only wait for the same
    # timeout
    down = set()
    for o in conn.execute(
        "SELECT * FROM webhook_outbox WHERE status='pending' AND next_attempt_at<=? ORDER BY id LIMIT ?",
        (util.iso(now), limit)
    ).fetchall():
        if o["endpoint_id"] in down:
            continue
        ep = conn.execute("SELECT * FROM webhook_endpoints WHERE id=?", (o["endpoint_id"],)).fetchone()
        try:
            check_url(ep["url"], cfg)
            secret = secrets_store.resolve(cfg.MASTER_KEY, ep["secret_ref"])
            ts = str(int(now.timestamp()))
            r = requests.post(ep["url"], data=o["payload"].encode(), timeout=(3, timeout), allow_redirects=False,
                              headers={"Content-Type": "application/json",
                                       "X-WifiYar-Event": o["event_type"], "X-WifiYar-Event-Id": o["event_id"],
                                       "X-WifiYar-Signature": f"t={ts},v1={sign(secret, ts, o['payload'])}"})
            if 200 <= r.status_code < 300:
                conn.execute(
                    "UPDATE webhook_outbox SET status='delivered',delivered_at=?,attempts=attempts+1,last_error=NULL WHERE id=?",
                    (util.iso(), o["id"])
                )
                stats["delivered"] += 1
                continue
            err = f"HTTP {r.status_code}"
        except Exception as e:
            err = type(e).__name__ + ": " + str(e)[:150]
            if isinstance(e, (requests.ConnectionError, requests.Timeout, UnresolvableHost)):
                down.add(o["endpoint_id"])
        att = o["attempts"] + 1
        dead = att >= 10
        conn.execute("UPDATE webhook_outbox SET status=?,attempts=?,last_error=?,next_attempt_at=? WHERE id=?",
                     ("dead" if dead else "pending", att, err,
                      util.iso(now + timedelta(seconds=min(3600, 30 * 2 ** att))), o["id"]))
        stats["dead" if dead else "retry"] += 1
    return stats
