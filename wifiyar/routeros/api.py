"""RouterOS API client (binary protocol; plain login on RouterOS 6.43+), TLS with pinning."""
import hashlib, socket, ssl, time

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
        self._deadline = None
        self._budget = None


# Bounds include generous headroom for bulk hotspot-user print responses.
MAX_WORD_BYTES = 1 * 1024 * 1024
MAX_SENTENCE_BYTES = 16 * 1024 * 1024
MAX_SENTENCE_WORDS = 4096
MAX_COMMAND_BYTES = 64 * 1024 * 1024
MAX_COMMAND_WORDS = 250000
MAX_COMMAND_SENTENCES = 100000

def encode_length(n):
    """Encode a non-negative uint32 word length in RouterOS variable-length format."""
    if isinstance(n, bool) or not isinstance(n, int) or n < 0 or n > 0xFFFFFFFF:
        raise ValueError("RouterOS word length must be between 0 and 0xFFFFFFFF")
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
    """Encode one bounded API sentence without first allocating an unbounded payload."""
    out = bytearray()
    count = 0
    for w in words:
        b = w.encode("utf-8")
        count += 1
        if len(b) > MAX_WORD_BYTES:
            raise ValueError("RouterOS outbound word exceeds maximum size")
        if count > MAX_SENTENCE_WORDS:
            raise ValueError("RouterOS outbound sentence exceeds word count limit")
        if len(out) + len(b) + 5 > MAX_SENTENCE_BYTES:
            raise ValueError("RouterOS outbound sentence exceeds maximum size")
        if len(out) + len(b) + 5 > MAX_COMMAND_BYTES:
            raise ValueError("RouterOS outbound command exceeds byte limit")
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

    def _remaining(self, deadline):
        """Return the command time remaining or raise when its absolute deadline expires."""
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise RouterOSConnectionError("RouterOS command deadline exceeded")
        return remaining

    def _read_exact(self, n, deadline=None, budget=None):
        """Read exactly n bytes under the absolute command deadline and response budgets."""
        if isinstance(n, bool) or not isinstance(n, int) or n < 0 or n > MAX_WORD_BYTES:
            raise RouterOSConnectionError("RouterOS announced an invalid or oversized read")
        if budget is not None:
            if budget["bytes"] + n > MAX_COMMAND_BYTES:
                raise RouterOSConnectionError("RouterOS command response exceeded byte limit")
        buf = bytearray()
        original_timeout = self.sock.gettimeout() if hasattr(self.sock, "gettimeout") else None
        try:
            while len(buf) < n:
                if deadline is not None:
                    self.sock.settimeout(self._remaining(deadline))
                try:
                    chunk = self.sock.recv(n - len(buf))
                except (OSError, ssl.SSLError) as e:
                    if (
                        isinstance(e, (socket.timeout, TimeoutError))
                        or (deadline is not None and time.monotonic() >= deadline)
                    ):
                        raise RouterOSConnectionError("RouterOS command deadline exceeded") from e
                    raise RouterOSConnectionError(f"read failed: {e}") from e
                if not chunk:
                    raise RouterOSConnectionError("connection closed by router")
                buf += chunk
            if budget is not None:
                budget["bytes"] += n
            return bytes(buf)
        finally:
            if self.sock is not None and hasattr(self.sock, "settimeout"):
                try:
                    self.sock.settimeout(original_timeout)
                except OSError:
                    pass

    def _read_length(self, deadline=None, budget=None):
        """Decode a bounded word length; only 0xF0 is the five-byte marker."""
        c = self._read_exact(1, deadline, budget)[0]
        if c & 0x80 == 0:
            return c
        if c & 0xC0 == 0x80:
            return ((c & 0x3F) << 8) | self._read_exact(1, deadline, budget)[0]
        if c & 0xE0 == 0xC0:
            return ((c & 0x1F) << 16) | int.from_bytes(self._read_exact(2, deadline, budget), "big")
        if c & 0xF0 == 0xE0:
            return ((c & 0x0F) << 24) | int.from_bytes(self._read_exact(3, deadline, budget), "big")
        if c == 0xF0:
            return int.from_bytes(self._read_exact(4, deadline, budget), "big")
        raise RouterOSConnectionError(f"invalid RouterOS length prefix 0x{c:02x}")

    def _read_sentence(self, deadline=None, budget=None):
        """Read one sentence while bounding bytes and word counts before allocation."""
        words = []
        sentence_bytes = 0
        while True:
            n = self._read_length(deadline, budget)
            if n == 0:
                if budget is not None:
                    budget["sentences"] += 1
                    if budget["sentences"] > MAX_COMMAND_SENTENCES:
                        raise RouterOSConnectionError("RouterOS command exceeded sentence count limit")
                return words
            if n > MAX_WORD_BYTES:
                raise RouterOSConnectionError("RouterOS word exceeds maximum size")
            if sentence_bytes + n > MAX_SENTENCE_BYTES:
                raise RouterOSConnectionError("RouterOS sentence exceeds maximum size")
            if len(words) >= MAX_SENTENCE_WORDS:
                raise RouterOSConnectionError("RouterOS sentence exceeds word count limit")
            if budget is not None and budget["words"] >= MAX_COMMAND_WORDS:
                raise RouterOSConnectionError("RouterOS command exceeded word count limit")
            word = self._read_exact(n, deadline, budget).decode("utf-8", "replace")
            sentence_bytes += n
            words.append(word)
            if budget is not None:
                budget["words"] += 1

    def _send(self, words, deadline=None):
        """Send one bounded sentence under the command deadline."""
        try:
            payload = encode_sentence(words)
        except (ValueError, UnicodeError) as exc:
            raise RouterOSConnectionError(f"invalid outbound RouterOS command: {exc}") from exc
        original_timeout = self.sock.gettimeout() if hasattr(self.sock, "gettimeout") else None
        try:
            if deadline is not None:
                self.sock.settimeout(self._remaining(deadline))
            try:
                self.sock.sendall(payload)
            except (OSError, ssl.SSLError) as e:
                if (
                    isinstance(e, (socket.timeout, TimeoutError))
                    or (deadline is not None and time.monotonic() >= deadline)
                ):
                    raise RouterOSConnectionError("RouterOS command deadline exceeded") from e
                raise RouterOSConnectionError(f"write failed: {e}") from e
        finally:
            if self.sock is not None and hasattr(self.sock, "settimeout"):
                try:
                    self.sock.settimeout(original_timeout)
                except OSError:
                    pass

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

    def _talk_raw(self, words, deadline=None, budget=None):
        """Run one bounded command with one absolute deadline covering send and all replies."""
        if deadline is None:
            deadline = time.monotonic() + float(self.timeout)
        if budget is None:
            budget = {"bytes": 0, "words": 0, "sentences": 0}
        self._send(words, deadline)
        replies = []
        try:
            while True:
                s = self._read_sentence(deadline, budget)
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
                elif kind == "!trap":
                    exc = RouterOSTrap(attrs.get("message", "trap"), attrs.get("category"))
                    exc._deadline = deadline
                    exc._budget = budget
                    raise exc
                elif kind == "!fatal":
                    self.close()
                    raise RouterOSConnectionError("fatal: " + " ".join(s[1:]))
        except RouterOSConnectionError:
            self.close()
            raise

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
        except RouterOSTrap as exc:
            try:
                self._drain_done(exc._deadline, exc._budget)
            except RouterOSConnectionError:
                self.close()
                raise
            raise
        except RouterOSConnectionError:
            self.close()
            raise

    def _drain_done(self, deadline=None, budget=None):
        """Consume the !done following !trap using the same command deadline and budgets."""
        try:
            while True:
                s = self._read_sentence(deadline, budget)
                if s and s[0] == "!done":
                    return
        except RouterOSConnectionError:
            self.close()
            raise
