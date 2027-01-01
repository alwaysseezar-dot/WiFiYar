#!/usr/bin/env python3
"""Runs the test suite file by file, in parallel, each file with its own timeout, and prints ONE line per file plus a summary.
Why: unittest discovery runs everything in one process, so one hanging test hides every other result.

  python tools/run_tests.py                 all tests except the browser ones
  python tools/run_tests.py --all           include browser tests (need Playwright + Chromium)
  python tools/run_tests.py payment review  only files whose name contains one of these words
  python tools/run_tests.py --chunk 1/3     the 1st third of the files
  python tools/run_tests.py -t 60 -j 6      per-file timeout 60 s, 6 files at a time
  python tools/run_tests.py --check-env     only report the environment and stop
Logs: <tempdir>/wifiyar-tests/<file>.log (the tail of a failing file is printed).
Exit code: 0 every selected file ran at least one test and passed with no skips; 1 a file failed, timed out, skipped tests, or executed zero tests; 2 BLOCKED, a dependency is missing or no test files matched the selection.
A file without a unittest test-count summary, or with zero executed tests, is not a pass."""
import argparse
import glob
import importlib.util
import os
import platform
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from importlib import metadata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tools.run_bounded_tests import MAX_TEST_CASES, load_test_suite
BROWSER = ("browser",)
LOGDIR = os.path.join(tempfile.gettempdir(), "wifiyar-tests")
REQUIRED = (("flask", "Flask"), ("requests", "requests"), ("cryptography", "cryptography"))
BROWSER_PACKAGE = ("playwright", "playwright")


def missing_modules(need_browser):
    """The package names that cannot be imported ([] when the environment is complete)."""
    need = list(REQUIRED) + ([BROWSER_PACKAGE] if need_browser else [])
    return [dist for mod, dist in need if importlib.util.find_spec(mod) is None]


def env_report():
    """Describe Python, the platform, CPU count and required package versions."""
    lines = [f"Python {platform.python_version()} on {platform.system()}, {os.cpu_count()} CPU(s)"]
    for mod, dist in list(REQUIRED) + [BROWSER_PACKAGE]:
        try:
            ver = metadata.version(dist)
        except metadata.PackageNotFoundError:
            ver = "MISSING"
        lines.append(f"  {dist:14} {ver}")
    return lines


def skipped_count(out):
    """How many tests unittest reported as skipped in a file's output."""
    match = re.search(r"skipped=(\d+)", out[-400:])
    return int(match.group(1)) if match else 0


def tests_run_count(out):
    """The test count from unittest's final summary, or None when no summary exists."""
    match = re.search(r"^Ran (\d+) tests? in ", out, re.MULTILINE)
    return int(match.group(1)) if match else None


def run(name, timeout):
    started = time.time()
    log = os.path.join(LOGDIR, name + ".log")
    try:
        child_env = os.environ.copy()
        child_env["PYTHONUTF8"] = "1"
        child_env["PYTHONIOENCODING"] = "utf-8"
        proc = subprocess.run(
            [sys.executable, "-W", "ignore", "-m", "unittest", f"tests.{name}"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=child_env,
        )
        output, code = (proc.stdout or "") + (proc.stderr or ""), proc.returncode
    except subprocess.TimeoutExpired as exc:
        output = (
            (exc.stdout or b"").decode(errors="replace")
            if isinstance(exc.stdout, bytes)
            else (exc.stdout or "")
        ) + "\nTIMEOUT"
        code = None
    with open(log, "w", encoding="utf-8") as stream:
        stream.write(output)
    status = "TIMEOUT" if code is None else "OK" if code == 0 else "FAIL"
    count = tests_run_count(output) if code == 0 else None
    if code == 0 and count is None:
        status = "EMPTY"
        output += "\nTEST RUN INVALID: unittest did not report an executed-test count.\n"
    elif code == 0 and count == 0:
        status = "EMPTY"
        output += "\nTEST RUN INVALID: unittest reported zero executed tests.\n"
    return name, status, time.time() - started, output


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("words", nargs="*")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("-t", "--timeout", type=int, default=150)
    parser.add_argument("-j", "--jobs", type=int, default=4)
    parser.add_argument("--chunk")
    parser.add_argument("--check-env", action="store_true")
    args = parser.parse_args()
    if args.check_env:
        print("\n".join(env_report()))
        missing = missing_modules(True)
        print("BLOCKED: missing " + ", ".join(missing) if missing else "environment complete")
        sys.exit(2 if missing else 0)

    os.makedirs(LOGDIR, exist_ok=True)
    names = sorted(
        os.path.basename(path)[:-3]
        for path in glob.glob(os.path.join(ROOT, "tests", "test_*.py"))
    )
    if not args.all:
        names = [name for name in names if not any(browser in name for browser in BROWSER)]
    if args.words:
        names = [name for name in names if any(word in name for word in args.words)]
    if args.chunk:
        index, count = map(int, args.chunk.split("/"))
        if count < 1 or not 1 <= index <= count:
            parser.error("--chunk must be in the form N/M with 1 <= N <= M")
        names = names[(index - 1)::count]

    if not names:
        print(
            "BLOCKED: no test files matched the requested selection; nothing was run. "
            "Check the filter and use --all when selecting browser tests."
        )
        sys.exit(2)

    needs_browser = any(browser in name for name in names for browser in BROWSER)
    missing = missing_modules(needs_browser)
    if missing:
        print(
            "BLOCKED: this environment lacks " + ", ".join(missing) + ". Nothing was run, so nothing passed.\n"
            "Install runtime dependencies from requirements.txt; for browser tests also install Playwright "
            "and Chromium, or run with --check-env."
        )
        sys.exit(2)

    try:
        _, selected_count = load_test_suite([f"tests.{name}" for name in names])
    except (ImportError, AttributeError, ValueError) as exc:
        print(f"BLOCKED: test preflight failed: {exc}. Nothing was run.")
        sys.exit(2)
    if selected_count > MAX_TEST_CASES:
        print(f"BLOCKED: {selected_count} selected cases exceed {MAX_TEST_CASES}. Nothing was run.")
        sys.exit(2)
    print(f"Preflight passed: {selected_count} test cases; hard maximum {MAX_TEST_CASES}.")

    started = time.time()
    failed, skipped = [], []
    with ThreadPoolExecutor(args.jobs) as executor:
        for name, status, seconds, output in executor.map(
            lambda test_name: run(test_name, args.timeout), names
        ):
            skip_count = skipped_count(output)
            note = f"  [{skip_count} test(s) SKIPPED: a skip is not a pass]" if skip_count else ""
            shown_status = "SKIP" if status == "OK" and skip_count else status
            print(f"{shown_status:7} {name} ({seconds:.0f}s){note}", flush=True)
            if skip_count:
                skipped.append(name)
            if status != "OK":
                failed.append(name)
                print("\n".join("        " + line for line in output.strip().splitlines()[-12:]), flush=True)
                if status == "TIMEOUT":
                    print(
                        f"        (per-file timeout: {args.timeout}s; slow machines may need -t 150)",
                        flush=True,
                    )

    passed = len(names) - len(set(failed) | set(skipped))
    print(
        f"\n{passed}/{len(names)} files passed in {time.time() - started:.0f}s"
        + (f"; not OK: {', '.join(failed)}" if failed else "")
        + (f"; WITH SKIPS: {', '.join(skipped)}" if skipped else "")
    )
    sys.exit(1 if failed or skipped else 0)


if __name__ == "__main__":
    main()
