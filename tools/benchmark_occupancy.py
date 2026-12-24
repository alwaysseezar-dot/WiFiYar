#!/usr/bin/env python3
"""Benchmark reservation occupancy scans against the sweep-line implementation.

This is a deterministic CPU-only microbenchmark, not an end-to-end performance claim.
"""
import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
import random
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from wifiyar.services.reservations import _usage_by_slots


def build_case(intervals, slots):
    """Build deterministic overlapping intervals and sorted slot instants."""
    rng = random.Random(20261220)
    base = datetime(2026, 12, 20, tzinfo=timezone.utc)
    rows = []
    for _ in range(intervals):
        start = base + timedelta(minutes=rng.randint(-60, slots * 15))
        end = start + timedelta(minutes=rng.randint(1, 240))
        rows.append((start, end, rng.randint(1, 8)))
    instants = [base + timedelta(minutes=15 * index) for index in range(slots)]
    return rows, instants


def reference_scan(rows, instants):
    """The previous per-slot scan, retained as the correctness and timing baseline."""
    return [
        sum(people for start, end, people in rows if start <= instant < end)
        for instant in instants
    ]


def elapsed_median(function, repeats):
    """Return median wall-clock seconds over repeated function calls."""
    samples = []
    for _ in range(repeats):
        started = time.perf_counter()
        function()
        samples.append(time.perf_counter() - started)
    return statistics.median(samples)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--intervals", type=int, default=2500)
    parser.add_argument("--slots", type=int, default=64)
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args(argv)
    if args.intervals < 1 or args.slots < 1 or args.repeats < 1:
        parser.error("--intervals, --slots and --repeats must be positive")

    rows, instants = build_case(args.intervals, args.slots)
    expected = reference_scan(rows, instants)
    actual = _usage_by_slots(rows, instants)
    if actual != expected:
        raise AssertionError("sweep-line occupancy differs from the reference scan")

    baseline = elapsed_median(lambda: reference_scan(rows, instants), args.repeats)
    optimized = elapsed_median(lambda: _usage_by_slots(rows, instants), args.repeats)
    ratio = baseline / optimized if optimized else float("inf")
    print("Reservation occupancy microbenchmark (synthetic; not end-to-end)")
    print(f"intervals={args.intervals} slots={args.slots} repeats={args.repeats}")
    print(f"reference median: {baseline * 1000:.3f} ms")
    print(f"sweep median:     {optimized * 1000:.3f} ms")
    print(f"speedup:          {ratio:.2f}x")
    print("parity:           PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
