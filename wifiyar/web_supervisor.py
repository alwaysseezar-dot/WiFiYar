"""Supervise Gunicorn and feed systemd only while the web liveness route responds."""
import ipaddress
import logging
import os
import signal
import subprocess
import sys
import time
from urllib.parse import urlsplit

import requests

from .systemd_notify import notify

log = logging.getLogger("wifiyar.web_supervisor")
DEFAULT_WEB_BIND = "127.0.0.1:8000"
PROBE_INTERVAL_S = 10
PROBE_TIMEOUT_S = 4
FAILED_PROBES_BEFORE_STALL = 3


def _parse_web_bind(value):
    """Validate a loopback IP:port and return Gunicorn bind, host, and port."""
    if not isinstance(value, str):
        raise ValueError("WIFIYAR_WEB_BIND must be a loopback IP address and port")

    candidate = value.strip()
    try:
        parsed = urlsplit(f"//{candidate}")
        host = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise ValueError(
            "WIFIYAR_WEB_BIND must be a loopback IP address and port, "
            "for example 127.0.0.1:8000"
        ) from exc

    if (
        not candidate
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
        or not host
        or port is None
        or not 1 <= port <= 65535
    ):
        raise ValueError(
            "WIFIYAR_WEB_BIND must be a loopback IP address and port, "
            "for example 127.0.0.1:8000"
        )

    try:
        address = ipaddress.ip_address(host)
    except ValueError as exc:
        raise ValueError("WIFIYAR_WEB_BIND must use a loopback IP address") from exc
    if not address.is_loopback:
        raise ValueError("WIFIYAR_WEB_BIND must use a loopback IP address")

    bind_host = f"[{address.compressed}]" if address.version == 6 else str(address)
    return f"{bind_host}:{port}", bind_host, port


def web_bind():
    """Return the configured loopback Gunicorn bind; preserve the production default."""
    configured = os.environ.get("WIFIYAR_WEB_BIND") or DEFAULT_WEB_BIND
    return _parse_web_bind(configured)[0]


def web_live_url(bind=None):
    """Build the liveness URL from the same bind used by Gunicorn."""
    configured_bind = web_bind() if bind is None else bind
    _, host, port = _parse_web_bind(configured_bind)
    return f"http://{host}:{port}/live"


# Keep the default URL available for callers/tests that inspect the production default.
HEALTH_URL = web_live_url()


def gunicorn_command(bind=None):
    """Return the production Gunicorn command, optionally using a validated loopback bind."""
    access_format = (
        '%(h)s %(l)s %(u)s %(t)s "%(m)s %(U)s %(H)s" '
        '%(s)s %(b)s "%(a)s"'
    )
    configured_bind = web_bind() if bind is None else _parse_web_bind(bind)[0]
    return [
        sys.executable,
        "-m",
        "gunicorn",
        "--no-control-socket",
        "-w",
        "3",
        "--worker-class",
        "gthread",
        "--threads",
        "8",
        "--timeout",
        "60",
        "-b",
        configured_bind,
        "--access-logfile",
        "-",
        "--access-logformat",
        access_format,
        "wsgi:app",
    ]


def _is_live(url=None, timeout=PROBE_TIMEOUT_S):
    """Return True only when the selected local Flask liveness route responds with HTTP 200."""
    try:
        response = requests.get(url or web_live_url(), timeout=timeout, allow_redirects=False)
        return response.status_code == 200
    except requests.RequestException:
        return False


def _stop_child(child):
    """Ask Gunicorn to stop gracefully, then kill it if it ignores the shutdown."""
    if child.poll() is not None:
        return
    child.terminate()
    try:
        child.wait(timeout=15)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=5)


def run():
    """Run Gunicorn, reporting READY/watchdog pings only while its matching liveness probe succeeds."""
    stopping = False

    def request_stop(_signum, _frame):
        """Mark that systemd requested the supervisor to stop."""
        nonlocal stopping
        stopping = True

    old_term = signal.signal(signal.SIGTERM, request_stop)
    old_int = signal.signal(signal.SIGINT, request_stop)
    child = None
    try:
        bind = web_bind()
        health_url = web_live_url(bind)
        child = subprocess.Popen(gunicorn_command(bind), close_fds=True)
        ready = False
        failures = 0
        log.info("Gunicorn supervisor started (pid=%s, bind=%s)", child.pid, bind)

        while not stopping:
            exit_code = child.poll()
            if exit_code is not None:
                log.error("Gunicorn exited with status %s", exit_code)
                return exit_code

            live = _is_live(health_url)
            if live:
                failures = 0
                if not ready:
                    notify("READY=1\\nWATCHDOG=1\\nSTATUS=WifiYar web/API ready")
                    ready = True
                    log.info("Gunicorn liveness probe passed; service is ready")
                else:
                    notify("WATCHDOG=1")
            else:
                failures += 1
                log.warning("web liveness probe failed (%s/%s)", failures, FAILED_PROBES_BEFORE_STALL)
                if ready and failures < FAILED_PROBES_BEFORE_STALL:
                    # Allow two transient probe failures; a persistent failure stops watchdog pings.
                    notify("WATCHDOG=1")
                elif failures >= FAILED_PROBES_BEFORE_STALL:
                    log.error("web API is not responding; waiting for systemd watchdog recovery")

            time.sleep(PROBE_INTERVAL_S)

        notify("STOPPING=1")
        return 0
    finally:
        if child is not None:
            _stop_child(child)
        signal.signal(signal.SIGTERM, old_term)
        signal.signal(signal.SIGINT, old_int)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    raise SystemExit(run())
