#!/usr/bin/env python3
"""Measure concurrent captive-portal journeys against an isolated fake MikroTik."""
import argparse
import sys
import threading
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from werkzeug.serving import make_server

from tests.support.web import WebEnv
from tools import load_test


def run_benchmark(devices, rounds):
    """Run virtual phones against a local Flask app and a protocol-level fake router."""
    env = WebEnv(gateway=False)
    server = make_server("127.0.0.1", 0, env.app, threaded=True)
    url = f"http://127.0.0.1:{server.server_port}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        results = load_test.run(
            url,
            devices=devices,
            rounds=rounds,
            router="r1",
            think=0,
        )
        lines, code = load_test.judge(results)
        print(f"portal benchmark: devices={devices}, rounds={rounds}")
        print("\n".join(lines))
        return code
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()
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
