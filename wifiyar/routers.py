"""Router registry + adapter factory. Credentials are resolved server-side at connection time and never leave this process."""
import re
import threading
from . import util, secrets_store, audit
from .routeros.adapter import RouterOSAdapter
from .routeros.api import RouterOSConnectionError


def _validate_production_transport(cfg, use_tls, tls_verify, tls_fingerprint):
    """Require encrypted, authenticated RouterOS transport in production."""
    if not getattr(cfg, "PRODUCTION", False):
        return
    if not use_tls:
        raise ValueError("RouterOS TLS is required for production connections")
    fingerprint = (tls_fingerprint or "").replace(":", "").strip()
    if fingerprint and not re.fullmatch(r"[0-9a-fA-F]{64}", fingerprint):
        raise ValueError("RouterOS TLS fingerprint must be a SHA-256 hexadecimal value")
    if not tls_verify and not fingerprint:
        raise ValueError(
            "RouterOS TLS must verify the certificate or use a SHA-256 certificate fingerprint"
        )


def build_adapter(cfg, router):
    """Build a RouterOS adapter, refusing insecure persisted production settings."""
    try:
        _validate_production_transport(
            cfg,
            bool(router["use_tls"]),
            bool(router["tls_verify"]),
            router["tls_fingerprint"]
        )
    except ValueError as e:
        raise RouterOSConnectionError(str(e)) from e
    pw = secrets_store.resolve(cfg.MASTER_KEY, router["secret_ref"])
    return RouterOSAdapter(
        router["host"],
        router["port"],
        router["username"],
        pw,
        use_tls=bool(router["use_tls"]),
        timeout=cfg.ROUTER_TIMEOUT,
        tls_fingerprint=router["tls_fingerprint"],
        tls_verify=bool(router["tls_verify"]),
        hotspot_server=router["hotspot_server"]
    )


class AdapterPool:
    """One lazily-opened adapter per router, reused within a worker tick / request."""
    # shared by the threads of one web worker
    def __init__(self, cfg, factory=None):
        """Keep the config and the adapter factory (default: build_adapter)."""
        self.cfg, self.factory, self._a, self._lock = cfg, factory or build_adapter, {}, threading.Lock()

    @staticmethod
    def _fingerprint(router):
        """Connection settings that must invalidate a cached adapter when changed in the database."""
        return tuple(
            router[key] for key in (
                "host", "port", "username", "secret_ref", "use_tls", "tls_verify",
                "tls_fingerprint", "hotspot_server"
            )
        )

    @staticmethod
    def _close_adapter(adapter):
        """Close one adapter when the transport configuration it represents is obsolete."""
        if adapter and hasattr(adapter, "close"):
            adapter.close()

    def get(self, router):
        """Reuse only an adapter created for this exact persisted connection configuration."""
        fingerprint = self._fingerprint(router)
        with self._lock:
            entry = self._a.get(router["id"])
            if entry and entry[0] == fingerprint:
                return entry[1]
            if entry:
                self._a.pop(router["id"], None)
                self._close_adapter(entry[1])
            adapter = self.factory(self.cfg, router)
            self._a[router["id"]] = (fingerprint, adapter)
            return adapter

    def drop(self, router):
        """Forget the cached adapter of one router, for example after its settings changed."""
        with self._lock:
            entry = self._a.pop(router["id"], None)
        self._close_adapter(entry[1] if entry else None)

    def close(self):
        """Close and forget every cached adapter."""
        with self._lock:
            items = [entry[1] for entry in self._a.values()]
            self._a.clear()
        for adapter in items:
            self._close_adapter(adapter)


def public_view(r):
    """Router row safe for UI/API: no secret_ref contents, no credentials."""
    d = {k: r[k] for k in r.keys() if k not in ("secret_ref",)}
    d["has_secret"] = bool(r["secret_ref"])
    d["secret_kind"] = r["secret_ref"].split(":", 1)[0]
    return d


def update_router_connection(
    conn, cfg, code, *, host, username, password, port=8729, use_tls=True, tls_verify=True,
    tls_fingerprint=None
):
    """Replace address, user, encrypted password and certificate settings in place."""
    r = conn.execute("SELECT id FROM routers WHERE code=?", (code,)).fetchone()
    if not r:
        raise ValueError("unknown router code")
    if not password:
        raise ValueError("password required")
    _validate_production_transport(cfg, use_tls, tls_verify, tls_fingerprint)
    ref = secrets_store.encrypt(cfg.MASTER_KEY, password)
    conn.execute(
        "UPDATE routers SET host=?,port=?,use_tls=?,tls_verify=?,tls_fingerprint=?,username=?,secret_ref=? "
        "WHERE id=?",
        (host, port, int(use_tls), int(tls_verify), tls_fingerprint, username, ref, r["id"])
    )
    audit.log(
        conn,
        "router.connection_updated",
        "router",
        r["id"],
        {"code": code, "host": host, "port": port, "tls": use_tls}
    )
    return r["id"]


def create_router(conn, cfg, *, branch_id, code, name, host, username, password=None, secret_ref=None,
        port=8729, use_tls=True, tls_verify=True, tls_fingerprint=None, hotspot_server="hotspot1",
        login_mode="api", user_prefix="wy"):
    """Register a router with encrypted credentials and a validated production transport."""
    if not (password or secret_ref):
        raise ValueError("password or secret_ref required")
    _validate_production_transport(cfg, use_tls, tls_verify, tls_fingerprint)
    ref = secret_ref or secrets_store.encrypt(cfg.MASTER_KEY, password)
    if not re.fullmatch(r"[a-z0-9-]{2,32}", code):
        raise ValueError("router code must be lowercase letters/digits/-")
    cur = conn.execute(
        """INSERT INTO routers(branch_id,code,name,host,port,use_tls,tls_verify,tls_fingerprint,username,
        secret_ref,hotspot_server,login_mode,user_prefix,created_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (branch_id, code, name, host, port, int(use_tls), int(tls_verify), tls_fingerprint, username, ref,
         hotspot_server, login_mode, user_prefix, util.iso())
    )
    audit.log(
        conn,
        "router.created",
        "router",
        cur.lastrowid,
        {"code": code, "host": host, "port": port, "tls": use_tls, "login_mode": login_mode}
    )
    return cur.lastrowid
