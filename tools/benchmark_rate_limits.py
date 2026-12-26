#!/usr/bin/env python3
"""Compare the old two-statement and new RETURNING-based fixed-window rate limiter under concurrent load.

This is a local SQLite microbenchmark, not an end-to-end WiFiYar performance claim.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import statistics
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from wifiyar import db, security, util
from wifiyar.db import tx


def legacy_rate_limits(conn, checks):
    """Reproduce the previous INSERT/UPSERT + SELECT implementation."""
    now = int(util.now().timestamp())
    with tx(conn):
        for key, limit, window_s in checks:
            window_start = now // window_s * window_s
            conn.execute(
                "INSERT INTO rate_limits(key,window_start,count) VALUES(?,?,1) "
                "ON CONFLICT(key,window_start) DO UPDATE SET count=count+1",
                (key, window_start),
            )
            count = conn.execute(
                "SELECT count FROM rate_limits WHERE key=? AND window_start=?",
                (key, window_start),
            ).fetchone()["count"]
            if count > limit:
                return False
    return True


def measure(path, implementation, requests, workers):
    """Each virtual request opens a fresh request-like SQLite connection."""
    counts = [requests // workers] * workers
    for i in range(requests % workers):
        counts[i] += 1

    def run(worker, count):
        samples = []
        for index in range(count):
            conn = db.connect(path, ensure_wal=False)
            try:
                checks = [
                    (f"device:{worker}:{index}", 100, 60),
                    (f"phone:{worker}:{index}", 100, 60),
                    ("ip:shared-test", requests + 1, 60),
                ]
                started = time.perf_counter()
                allowed = implementation(conn, checks)
                samples.append((time.perf_counter() - started) * 1000)
                if not allowed:
                    raise RuntimeError("benchmark hit an unexpected rate limit")
            finally:
                conn.close()
        return samples

    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        groups = list(pool.map(lambda item: run(*item), enumerate(counts)))
    elapsed = time.perf_counter() - started
    values = sorted(value for group in groups for value in group)
    return {
        "requests": requests,
        "workers": workers,
        "elapsed_seconds": round(elapsed, 3),
        "throughput_per_second": round(requests / elapsed, 2),
        "p50_ms": round(statistics.median(values), 3),
        "p95_ms": round(values[min(len(values) - 1, int((len(values) - 1) * 0.95))], 3),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", type=int, default=800)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args(argv)
    if args.requests < 1 or args.workers < 1:
        parser.error("--requests and --workers must be positive")

    with tempfile.TemporaryDirectory(prefix="wifiyar-ratelimit-") as tmp:
        baseline_path = os.path.join(tmp, "baseline.sqlite3")
        optimized_path = os.path.join(tmp, "optimized.sqlite3")
        # Build each temporary database from the real project schema before benchmarking.
        for path in (baseline_path, optimized_path):
            conn = db.connect(path, ensure_wal=True)
            try:
                db.migrate(conn)
            finally:
                conn.close()
        baseline = measure(baseline_path, legacy_rate_limits, args.requests, args.workers)
        optimized = measure(optimized_path, security.rate_limits, args.requests, args.workers)

    print("Fixed-window rate-limiter microbenchmark (not end-to-end)")
    print("legacy INSERT + SELECT :", baseline)
    print("RETURNING optimization:", optimized)
    print("throughput ratio       :", round(
        optimized["throughput_per_second"] / max(0.001, baseline["throughput_per_second"]), 3
    ), "x")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
