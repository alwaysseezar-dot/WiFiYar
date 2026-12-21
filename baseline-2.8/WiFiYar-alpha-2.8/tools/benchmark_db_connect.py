#!/usr/bin/env python3
"""Compare alpha-2.6 and optimized SQLite request connection setup under concurrent load."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
import sqlite3
import statistics
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wifiyar import db


def baseline_connect(path):
    """Reproduce alpha-2.6 request setup, including WAL PRAGMA on every connection."""
    conn = sqlite3.connect(path, factory=db.Conn, timeout=20, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=20000")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=FULL")
    return conn


def measure(connect, path, iterations, workers):
    """Return per-connection latency samples and total wall time in milliseconds."""
    conn = connect(path)
    conn.close()
    counts = [iterations // workers] * workers
    for index in range(iterations % workers):
        counts[index] += 1

    def run(count):
        samples = []
        for _ in range(count):
            started = time.perf_counter()
            conn = connect(path)
            conn.close()
            samples.append((time.perf_counter() - started) * 1000)
        return samples

    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(run, counts))
    elapsed = (time.perf_counter() - started) * 1000
    return [sample for group in results for sample in group], elapsed


def report(name, samples, elapsed):
    """Print median, p95 and concurrent throughput for one connection strategy."""
    ordered = sorted(samples)
    p95 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))]
    throughput = len(samples) / (elapsed / 1000)
    print(
        f"{name}: median={statistics.median(samples):.3f} ms, "
        f"p95={p95:.3f} ms, throughput={throughput:.1f} connections/s"
    )


def optimized_connect(path):
    """Use the startup-initialized database path used by normal Flask requests."""
    return db.connect(path, ensure_wal=False)


def main():
    """Run the same number of warm connection cycles for both strategies."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--iterations", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    if args.iterations < 10 or args.workers < 1:
        parser.error("--iterations must be at least 10 and --workers at least 1")
    with tempfile.TemporaryDirectory() as tmp:
        baseline_path = os.path.join(tmp, "baseline.db")
        optimized_path = os.path.join(tmp, "optimized.db")
        db.connect(optimized_path).close()
        baseline, baseline_elapsed = measure(
            baseline_connect, baseline_path, args.iterations, args.workers
        )
        optimized, optimized_elapsed = measure(
            optimized_connect, optimized_path, args.iterations, args.workers
        )
        report("alpha-2.6", baseline, baseline_elapsed)
        report("optimization", optimized, optimized_elapsed)
        print(f"speedup={baseline_elapsed / optimized_elapsed:.2f}x (total throughput)")


if __name__ == "__main__":
    main()
