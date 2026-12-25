"""RouterOS API client (binary protocol; plain login on RouterOS 6.43+), TLS with pinning."""
import hashlib, socket, ssl

class RouterOSError(Exception):
    pass
class RouterOSConnectionError(RouterOSError):
    pass
class RouterOSOutcomeUnknown(RouterOSConnectionError):
    def __init__(self, command):
        """A non-read command may have taken effect although its response was lost."""
        self.command = command
        super().__init__(f"RouterOS command {command!r} may have executed; its response was lost")
class RouterOSTrap(RouterOSError):
    def __init__(self, message, category=None):
        """Keep the router's error message and its category."""
        super().__init__(message)
        self.message = message
        self.category = category

def encode_length(n):
    """Encode a word length in the RouterOS API's variable-length format (1 to 5 bytes)."""
    if n < 0x80:
        return bytes([n])
    if n < 0x4000:
        return (n | 0x8000).to_bytes(2, "big")
    if n < 0x200000:
        return (n | 0xC00000).to_bytes(3, "big")
    if n < 0x10000000:
        return (n | 0xE0000000).to_bytes(4, "big")
    return b"\xf0" + n.to_bytes(4, "big")

def encode_sentence(words):
    """Encode words as an API sentence: length-prefixed UTF-8 words ended by an empty word."""
    out = bytearray()
    for w in words:
        b = w.encode("utf-8")
        out += encode_length(len(b)) + b
    return bytes(out) + b"\x00"

class RouterOSClient:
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
        ca_file=None
    ):
        """Keep the connection settings: host, port, credentials, TLS options (including a pinned
        certificate fingerprint) and timeout."""
        self.host, self.port, self.username, self.password = host, int(port), username, password
        self.use_tls, self.timeout, self.fp, self.verify, self.ca_file = use_tls, timeout, (
            tls_fingerprint or ""
        ).replace(":", "").lower(), tls_verify, ca_file
        self.sock = None
        self._tag = 0

    # ---- transport ----
    def connect(self):
        """Open the socket (TLS 1.2 or newer, optionally pinned to a certificate fingerprint), log in and
        return the client; failures raise RouterOSConnectionError."""
        try:
            raw = socket.create_connection((self.host, self.port), timeout=self.timeout)
            raw.settimeout(self.timeout)
            if self.use_tls:
                ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                ctx.minimum_version = ssl.TLSVersion.TLSv1_2
                if self.fp:                       # certificate pinning (works with RouterOS self-signed certs)
                    ctx.check_hostname = False
                    ctx.verify_mode = ssl.CERT_NONE
                elif self.verify:
                    ctx.load_default_certs()
                    if self.ca_file:
                        ctx.load_verify_locations(self.ca_file)
                else:
                    # explicit opt-out per router
                    ctx.check_hostname = False
                    ctx.verify_mode = ssl.CERT_NONE
                self.sock = ctx.wrap_socket(raw, server_hostname=self.host)
                if self.fp:
                    got = hashlib.sha256(self.sock.getpeercert(binary_form=True)).hexdigest()
                    if got != self.fp:
                        raise RouterOSConnectionError("TLS certificate fingerprint mismatch")
            else:
                self.sock = raw
            self._login()
        except RouterOSError:
            self.close()
            raise
        except (OSError, ssl.SSLError) as e:
            self.close()
            raise RouterOSConnectionError(f"cannot connect to {self.host}:{self.port}: {e}") from e
        return self

    def close(self):
        """Close the socket, ignoring errors."""
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass
        self.sock = None
    def __enter__(self):
        """Connect and return the client."""
        return self.connect()
    def __exit__(self, *a):
        """Close the connection."""
        self.close()

    def _read_exact(self, n):
        """Read exactly `n` bytes; a closed or failed connection raises RouterOSConnectionError."""
        buf = bytearray()
        while len(buf) < n:
            try:
                chunk = self.sock.recv(n - len(buf))
            except (OSError, ssl.SSLError) as e:
                raise RouterOSConnectionError(f"read failed: {e}") from e
            if not chunk:
                raise RouterOSConnectionError("connection closed by router")
            buf += chunk
        return bytes(buf)
    def _read_length(self):
        """Decode one word length in the API's variable-length format."""
        c = self._read_exact(1)[0]
        if c & 0x80 == 0:
            return c
        if c & 0xC0 == 0x80:
            return ((c & 0x3F) << 8) | self._read_exact(1)[0]
        if c & 0xE0 == 0xC0:
            return ((c & 0x1F) << 16) | int.from_bytes(self._read_exact(2), "big")
        if c & 0xF0 == 0xE0:
            return ((c & 0x0F) << 24) | int.from_bytes(self._read_exact(3), "big")
        if c == 0xF0:
            return int.from_bytes(self._read_exact(4), "big")
        raise RouterOSError("invalid length prefix")
    def _read_sentence(self):
        """Read words up to the empty word that ends a sentence."""
        words = []
        while True:
            n = self._read_length()
            if n == 0:
                return words
            words.append(self._read_exact(n).decode("utf-8", "replace"))
    def _send(self, words):
        """Send one sentence; write errors raise RouterOSConnectionError."""
        try:
            self.sock.sendall(encode_sentence(words))
        except (OSError, ssl.SSLError) as e:
            raise RouterOSConnectionError(f"write failed: {e}") from e

    # ---- protocol ----
    def _login(self):
        """Use the plain-password login supported by RouterOS 6.43 and newer.

        Older routers request the legacy MD5 challenge-response. WiFiYar intentionally
        rejects that protocol instead of silently enabling a deprecated authentication path.
        """
        replies = self._talk_raw(["/login", f"=name={self.username}", f"=password={self.password}"])
        ret = next((row.get("ret") for row in replies if "ret" in row), None)
        if ret:
            raise RouterOSError(
                "RouterOS legacy MD5 challenge-response is not supported; use RouterOS 6.43 or newer"
            )

    def _talk_raw(self, words):
        """Send a command's words and read the reply sentences until it is finished."""
        self._send(words)
        replies = []
        while True:
            s = self._read_sentence()
            if not s:
                continue
            kind, attrs = s[0], {}
            for w in s[1:]:
                if w.startswith("="):
                    k, _, v = w[1:].partition("=")
                    attrs[k] = v
                elif w.startswith("."):
                    k, _, v = w.partition("=")
                    attrs[k] = v
            if kind == "!re":
                replies.append(attrs)
            elif kind == "!done":
                if attrs:
                    replies.append(attrs)
                return replies
            # NB: !done follows; connection is re-synced below
            elif kind == "!trap":
                raise RouterOSTrap(attrs.get("message", "trap"), attrs.get("category"))
            elif kind == "!fatal":
                self.close()
                raise RouterOSConnectionError("fatal: " + " ".join(s[1:]))

    def talk(self, path, attrs=None, query=None, proplist=None):
        """Run one command. attrs -> '=k=v'; query -> ['name=x'] -> '?name=x'. Returns list of dict rows."""
        if not self.sock:
            raise RouterOSConnectionError("not connected")
        words = [path]
        for k, v in (attrs or {}).items():
            words.append(f"={k}={v}")
        if proplist:
            words.append("=.proplist=" + ",".join(proplist))
        for q in (query or []):
            words.append("?" + q)
        try:
            return self._talk_raw(words)
        except RouterOSTrap:
            self._drain_done()
            raise
    def _drain_done(self):
        """After a !trap read up to RouterOS's closing !done so the stream stays in sync."""
        # after !trap RouterOS always sends !done; consume it so the stream stays in sync
        try:
            while True:
                s = self._read_sentence()
                if s and s[0] == "!done":
                    return
        except RouterOSConnectionError:
            pass
