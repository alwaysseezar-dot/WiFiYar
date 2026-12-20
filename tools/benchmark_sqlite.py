#!/usr/bin/env python3
"""Measure the cost of repeating SQLite WAL setup on every request connection.

The baseline uses the exact Alpha 2.7.1 db.connect() implementation. The
candidate initializes WAL once, then opens request connections without
reissuing journal_mode=WAL or the redundant busy_timeout PRAGMA. Both paths
retain foreign_keys=ON and synchronous=FULL. This is a microbenchmark, not an
HTTP/API or whole-system performance claim.
"""
import argparse
import concurrent.futures
import os
import platform
import sqlite3
import statistics
import sys
import tempfile
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wifiyar import db


def baseline_connect(path):
    """Use the unmodified Alpha 2.7.1 connection setup."""
    return db.connect(path)


def candidate_connect(path):
    """Reuse the persistent WAL mode and retain all per-connection safeguards."""
    conn = sqlite3.connect(path, factory=db.Conn, timeout=20, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA synchronous=FULL")
    return conn


def validate_connection(connect, path):
    """Verify both connection strategies preserve the required SQLite settings."""
    conn = connect(path)
    try:
        journal = conn.execute("PRAGMA journal_mode").fetchone()[0]
        foreign_keys = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        synchronous = conn.execute("PRAGMA synchronous").fetchone()[0]
        if str(journal).lower() != "wal" or foreign_keys != 1 or synchronous != 2:
            raise RuntimeError(
                f"Unsafe SQLite settings: journal={journal}, foreign_keys={foreign_keys}, "
                f"synchronous={synchronous}"
            )
    finally:
        conn.close()


def measure(connect, path, iterations, workers):
    """Return latency samples and wall-clock duration for concurrent connections."""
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
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        groups = list(pool.map(run, counts))
    elapsed = time.perf_counter() - started
    return [sample for group in groups for sample in group], elapsed


def percentile(values, fraction):
    """Return a nearest-rank percentile from a non-empty collection."""
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int((len(ordered) - 1) * fraction)))
    return ordered[index]


def report(name, samples, elapsed):
    """Print latency percentiles and aggregate connection throughput."""
    return {
        "name": name,
        "requests": len(samples),
        "elapsed_seconds": round(elapsed, 4),
        "throughput_per_second": round(len(samples) / elapsed, 2),
        "p50_ms": round(statistics.median(samples), 3),
        "p95_ms": round(percentile(samples, 0.95), 3),
        "p99_ms": round(percentile(samples, 0.99), 3),
    }


def main():
    """Run an isolated, reproducible comparison using temporary databases."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    if args.iterations < 10 or args.workers < 1:
        parser.error("--iterations must be at least 10 and --workers at least 1")

    with tempfile.TemporaryDirectory(prefix="wifiyar-sqlite-bench-") as tmp:
        baseline_path = os.path.join(tmp, "baseline.sqlite3")
        candidate_path = os.path.join(tmp, "candidate.sqlite3")
        db.connect(baseline_path).close()
        db.connect(candidate_path).close()
        validate_connection(baseline_connect, baseline_path)
        validate_connection(candidate_connect, candidate_path)

        baseline, baseline_elapsed = measure(
            baseline_connect, baseline_path, args.iterations, args.workers
        )
        candidate, candidate_elapsed = measure(
            candidate_connect, candidate_path, args.iterations, args.workers
        )

    baseline_report = report("alpha-2.7.1 baseline", baseline, baseline_elapsed)
    candidate_report = report("WAL initialized once", candidate, candidate_elapsed)
    ratio = (
        candidate_report["throughput_per_second"]
        / max(0.001, baseline_report["throughput_per_second"])
    )
    print("SQLite connection-setup microbenchmark")
    print(f"environment: Python {platform.python_version()}, SQLite {sqlite3.sqlite_version}, "
          f"{platform.system()}, {os.cpu_count()} CPU(s)")
    print("baseline :", baseline_report)
    print("candidate:", candidate_report)
    print(f"throughput_ratio: {ratio:.3f}x")
    print("Scope: connection setup only; repeat on the same host before drawing conclusions.")


if __name__ == "__main__":
    main()
