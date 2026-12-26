"""Supervise Gunicorn and feed systemd only while the web liveness route responds."""
import logging
import os
import signal
import subprocess
import sys
import time

import requests

from .systemd_notify import notify

log = logging.getLogger("wifiyar.web_supervisor")
HEALTH_URL = os.environ.get("WIFIYAR_WEB_LIVE_URL", "http://127.0.0.1:8000/live")
PROBE_INTERVAL_S = 10
PROBE_TIMEOUT_S = 4
FAILED_PROBES_BEFORE_STALL = 3


def gunicorn_command():
    """Return the production Gunicorn command used by the systemd web service."""
    access_format = (
        '%(h)s %(l)s %(u)s %(t)s "%(m)s %(U)s %(H)s" '
        '%(s)s %(b)s "%(a)s"'
    )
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
        "127.0.0.1:8000",
        "--access-logfile",
        "-",
        "--access-logformat",
        access_format,
        "wsgi:app",
    ]


def _is_live(url=HEALTH_URL, timeout=PROBE_TIMEOUT_S):
    """Return True only when the local Flask liveness route responds with HTTP 200."""
    try:
        response = requests.get(url, timeout=timeout, allow_redirects=False)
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
    """Run Gunicorn, reporting READY/watchdog pings only while its HTTP liveness probe succeeds."""
    stopping = False

    def request_stop(_signum, _frame):
        """Mark that systemd requested the supervisor to stop."""
        nonlocal stopping
        stopping = True

    old_term = signal.signal(signal.SIGTERM, request_stop)
    old_int = signal.signal(signal.SIGINT, request_stop)
    child = None
    try:
        child = subprocess.Popen(gunicorn_command(), close_fds=True)
        ready = False
        failures = 0
        log.info("Gunicorn supervisor started (pid=%s)", child.pid)

        while not stopping:
            exit_code = child.poll()
            if exit_code is not None:
                log.error("Gunicorn exited with status %s", exit_code)
                return exit_code

            live = _is_live()
            if live:
                failures = 0
                if not ready:
                    notify("READY=1\nWATCHDOG=1\nSTATUS=WifiYar web/API ready")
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
