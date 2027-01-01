#!/usr/bin/env python3
"""Run explicit unittest selections only after enforcing the hard 100-case ceiling."""
from __future__ import annotations
import argparse
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

MAX_TEST_CASES = 100

class TestLimitExceeded(ValueError):
    """Raised before execution when the selected case count is too large."""

def _walk(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _walk(item)
        else:
            yield item

def load_test_suite(specs):
    names = [str(spec).strip() for spec in specs if str(spec).strip()]
    if not names:
        raise ValueError("BLOCKED: no explicit tests selected. Nothing was run.")
    suite = unittest.TestSuite()
    for name in names:
        suite.addTests(unittest.defaultTestLoader.loadTestsFromName(name))
    cases = list(_walk(suite))
    if not cases:
        raise ValueError("BLOCKED: selection resolved to zero tests. Nothing was run.")
    failed_imports = [case.id() for case in cases if "_FailedTest" in case.id()]
    if failed_imports:
        raise ValueError("BLOCKED: invalid test selection: " + "; ".join(failed_imports))
    count = len(cases)
    if count > MAX_TEST_CASES:
        raise TestLimitExceeded(
            f"BLOCKED: {count} test cases exceed hard maximum {MAX_TEST_CASES}. Nothing was run."
        )
    return suite, count

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--plan", action="store_true", help="Count only; run no tests.")
    mode.add_argument("--run", action="store_true", help="Execute the bounded selection.")
    parser.add_argument("--github-output", help="Append the validated count to a GitHub output file.")
    parser.add_argument("tests", nargs="*", help="Explicit unittest modules or dotted test names.")
    args = parser.parse_args()
    try:
        suite, count = load_test_suite(args.tests)
    except (ImportError, AttributeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(f"Preflight passed: {count} test cases; hard maximum {MAX_TEST_CASES}.")
    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as output:
            output.write(f"test_count={count}\n")
            output.write(f"test_limit={MAX_TEST_CASES}\n")
    if args.plan:
        print("PLAN ONLY: no tests were executed.")
        return 0
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1

if __name__ == "__main__":
    raise SystemExit(main())
