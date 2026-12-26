#!/usr/bin/env python3
"""Reproducible SQLite connection-setup microbenchmark.

Compares the legacy/startup path (ensure_wal=True) with the request path
(ensure_wal=False) against the same already-initialized WAL database.
This isolates connection setup only; it is NOT an HTTP/API or whole-system
performance benchmark.
"""
import argparse
import concurrent.futures
import os
from pathlib import Path
import statistics
import sys
import tempfile
import time

# Running this file directly sets sys.path[0] to tools/, not the repository
# root. Add the project root so the local wifiyar package is importable both
# from a checkout and from the GitHub Actions workflow.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wifiyar import db


def percentile(values, p):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int((len(ordered) - 1) * p))]


def measure(path, ensure_wal, iterations, workers):
    def one(_):
        start = time.perf_counter()
        conn = db.connect(path, ensure_wal=ensure_wal)
        try:
            conn.execute("SELECT 1").fetchone()
        finally:
            conn.close()
        return (time.perf_counter() - start) * 1000

    start = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        samples = list(pool.map(one, range(iterations)))
    elapsed = time.perf_counter() - start
    return {
        "requests": iterations,
        "workers": workers,
        "elapsed_seconds": round(elapsed, 4),
        "throughput_per_second": round(iterations / elapsed, 2),
        "p50_ms": round(statistics.median(samples), 3),
        "p95_ms": round(percentile(samples, 0.95), 3),
        "p99_ms": round(percentile(samples, 0.99), 3),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    if args.iterations < 1 or args.workers < 1:
        parser.error("--iterations and --workers must be positive")

    with tempfile.TemporaryDirectory(prefix="wifiyar-bench-") as tmp:
        path = os.path.join(tmp, "bench.sqlite3")
        conn = db.connect(path, ensure_wal=True)
        conn.execute("CREATE TABLE IF NOT EXISTS benchmark_probe (id INTEGER PRIMARY KEY)")
        conn.close()

        # Alternate order to reduce systematic warm-up/order bias.
        baseline = measure(path, True, args.iterations, args.workers)
        optimized = measure(path, False, args.iterations, args.workers)
        speedup = optimized["throughput_per_second"] / max(0.001, baseline["throughput_per_second"])
        print("SQLite connection setup microbenchmark (not end-to-end)")
        print("baseline ensure_wal=True :", baseline)
        print("request ensure_wal=False :", optimized)
        print("throughput_ratio          :", round(speedup, 3), "x")
        print("Interpretation: compare repeated runs on the same host; no fixed pass threshold.")


if __name__ == "__main__":
    main()
