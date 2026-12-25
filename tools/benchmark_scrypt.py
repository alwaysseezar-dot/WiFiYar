#!/usr/bin/env python3
"""Benchmark candidate WiFiYar scrypt profiles on the target deployment host.

This script does not read the database, environment secrets or user passwords. Run it on the
actual VPS with representative concurrent login load before changing wifiyar.security._N/_R/_P.
"""
import argparse
import concurrent.futures
import hashlib
import math
import json
import os
import platform
import statistics
import ssl
import time

PROFILES = {
    "current": {"n": 2 ** 14, "r": 8, "p": 1, "maxmem": 64 * 1024 * 1024},
    "candidate": {"n": 2 ** 15, "r": 8, "p": 3, "maxmem": 64 * 1024 * 1024},
    "stronger": {"n": 2 ** 17, "r": 8, "p": 1, "maxmem": 256 * 1024 * 1024},
}


def one_hash(profile):
    password = b"benchmark-only-not-a-real-user-password"
    salt = b"wifiyar-scrypt-benchmark-salt"
    started = time.perf_counter()
    hashlib.scrypt(password, salt=salt, n=profile["n"], r=profile["r"], p=profile["p"],
                   dklen=32, maxmem=profile["maxmem"])
    return time.perf_counter() - started


def measure(profile, workers, iterations):
    samples = []
    errors = []
    def task(_):
        try:
            return one_hash(profile)
        except Exception as exc:  # record OpenSSL maxmem failures instead of hiding them
            errors.append(f"{type(exc).__name__}: {exc}")
            return None
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for value in pool.map(task, range(iterations)):
            if value is not None:
                samples.append(value)
    return {
        "workers": workers,
        "iterations": iterations,
        "successful": len(samples),
        "errors": errors[:3],
        "median_seconds": round(statistics.median(samples), 4) if samples else None,
        "p95_seconds": round(sorted(samples)[max(0, math.ceil(len(samples) * 0.95) - 1)], 4) if samples else None,
        "total_seconds": round(sum(samples), 4),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--profiles", nargs="+", choices=PROFILES, default=["current", "candidate", "stronger"]
    )
    parser.add_argument("--workers", nargs="+", type=int, default=[1, 4, 8])
    parser.add_argument("--iterations", type=int, default=8, help="hash operations per concurrency level")
    args = parser.parse_args()
    result = {
        "host": platform.node(), "platform": platform.platform(),
        "cpu_count": os.cpu_count(), "openssl": ssl.OPENSSL_VERSION,
        "profiles": {}
    }
    for name in args.profiles:
        profile = PROFILES[name]
        result["profiles"][name] = {
            "parameters": profile,
            "estimated_working_set_mib_per_operation": round(128 * profile["n"] * profile["r"] / (1024 * 1024), 2),
            "runs": [measure(profile, workers, args.iterations) for workers in args.workers]
        }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
