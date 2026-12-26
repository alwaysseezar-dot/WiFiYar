#!/usr/bin/env python3
"""Measure concurrent captive-portal journeys with the production Gunicorn settings."""
import argparse
import json
import os
import shlex
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import requests
from tests.support.web import WebEnv
from tools import load_test


def build_server_command(port):
    """Reuse the actual systemd Gunicorn arguments, changing only bind and WSGI target."""
    service_path = PROJECT_ROOT / "deploy" / "wifiyar-web.service"
    service = service_path.read_text(encoding="utf-8")
    exec_line = next(
        (line for line in service.splitlines() if line.startswith("ExecStart=")),
        None,
    )
    if exec_line is None:
        raise RuntimeError(f"No ExecStart found in {service_path}")

    production = shlex.split(exec_line.partition("=")[2])
    if not production or not production[0].endswith("/gunicorn"):
        raise RuntimeError("Production ExecStart does not use Gunicorn")

    args = []
    replaced_bind = False
    replaced_wsgi = False
    for arg in production[1:]:
        if arg == "127.0.0.1:8000":
            args.append(f"127.0.0.1:{port}")
            replaced_bind = True
        elif arg == "wsgi:app":
            args.append("portal_benchmark_server:app")
            replaced_wsgi = True
        else:
            args.append(arg)

    if not replaced_bind or not replaced_wsgi:
        raise RuntimeError("Could not locate production bind address and WSGI target")

    # Use the current interpreter's Gunicorn installation while keeping every
    # production worker/thread/timeout/logging option intact.
    return [sys.executable, "-m", "gunicorn", *args]


def _free_port():
    """Ask the OS for an unused local TCP port."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _child_logs(log_file):
    """Read the captured Gunicorn output without changing the open file descriptor."""
    log_file.flush()
    log_file.seek(0)
    return log_file.read().decode("utf-8", errors="replace")


def _wait_for_server(process, url, log_file, timeout=30):
    """Wait for Gunicorn to serve the portal or fail with its startup logs."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status = process.poll()
        if status is not None:
            raise RuntimeError(
                f"Gunicorn exited during startup (exit={status}):\n{_child_logs(log_file)}"
            )
        try:
            response = requests.get(url + "/portal/", timeout=1)
            if response.status_code in (200, 302):
                return
        except requests.RequestException:
            pass
        time.sleep(0.1)
    raise TimeoutError(
        f"Gunicorn did not become ready within {timeout}s:\n{_child_logs(log_file)}"
    )


def run_benchmark(devices, rounds):
    """Run virtual phones against Gunicorn and a protocol-level fake router."""
    env = WebEnv(gateway=False)
    port = _free_port()
    url = f"http://127.0.0.1:{port}"
    config = {
        "APP_ENV": "development",
        "DB_PATH": env.cfg.DB_PATH,
        "BACKUP_DIR": env.cfg.BACKUP_DIR,
        "SECRET_KEY": env.cfg.SECRET_KEY,
        "MASTER_KEY": env.cfg.MASTER_KEY,
        "INTERNET_PROBES": "",
        "PUBLIC_BASE_URL": "http://portal.test",
        "SHIFT_REQUIRED": "0",
        "PAYMENT_GATEWAY": "",
    }

    process = None
    try:
        with tempfile.TemporaryDirectory(prefix="wifiyar-portal-load-") as temp_dir:
            config_path = Path(temp_dir) / "app-config.json"
            config_path.write_text(json.dumps(config), encoding="utf-8")
            child_env = os.environ.copy()
            child_env["WIFIYAR_PORTAL_BENCHMARK_CONFIG"] = str(config_path)
            child_env["PYTHONPATH"] = (
                str(PROJECT_ROOT)
                + os.pathsep
                + child_env.get("PYTHONPATH", "")
            )
            child_env["PYTHONUNBUFFERED"] = "1"

            with tempfile.TemporaryFile(mode="w+b") as log_file:
                command = build_server_command(port)
                process = subprocess.Popen(
                    command,
                    cwd=PROJECT_ROOT,
                    env=child_env,
                    stdout=log_file,
                    stderr=subprocess.STDOUT,
                )
                _wait_for_server(process, url, log_file)
                results = load_test.run(
                    url,
                    devices=devices,
                    rounds=rounds,
                    router="r1",
                    think=0,
                )
                lines, code = load_test.judge(results)
                print(
                    f"portal benchmark: devices={devices}, rounds={rounds}, "
                    "server=Gunicorn (production service configuration)"
                )
                print("\n".join(lines))
                if code:
                    print("--- Gunicorn server log (tail) ---")
                    print("\n".join(_child_logs(log_file).splitlines()[-120:]))
                return code
    finally:
        if process is not None:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
        env.close()


def main(argv=None):
    """Run a safe local portal load test; no production URL or real router is used."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--devices", type=int, default=100)
    parser.add_argument("--rounds", type=int, default=1)
    args = parser.parse_args(argv)
    if args.devices < 1 or args.rounds < 1:
        parser.error("--devices and --rounds must be positive")
    return run_benchmark(args.devices, args.rounds)


if __name__ == "__main__":
    raise SystemExit(main())
