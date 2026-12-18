#!/usr/bin/env python3
"""Runs the test suite file by file, in parallel, each file with its own timeout, and prints ONE line per file plus a summary.
Why: `unittest discover` runs everything in one process, so one hanging test (for example a browser test waiting for a page) hides every other result.

  python tools/run_tests.py                 all tests except the browser ones
  python tools/run_tests.py --all           include browser tests (need Playwright + Chromium; no internet)
  python tools/run_tests.py payment review  only files whose name contains one of these words
  python tools/run_tests.py --chunk 1/3     the 1st third of the files (for tools that cut a command at ~300 s)
  python tools/run_tests.py -t 60 -j 6      per-file timeout 60 s, 6 files at a time
  python tools/run_tests.py --check-env     only report the environment (Python, packages, Playwright) and stop
Logs: /tmp/wifiyar-tests/<file>.log (the tail of a failing file is printed).
Exit code: 0 every file passed; 1 a file failed or timed out; 2 BLOCKED, the environment lacks a package the tests need
(nothing was run). A file that ends with skipped tests is marked, because a skip is not a pass.
Timeout: a few files need about 70 s on a one-core machine (time modes, payment hardening); keep -t at 100 or more."""
import argparse, glob, importlib.util, os, platform, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from importlib import metadata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BROWSER = ("browser",)      # test_portal_browser, test_site_browser: need a real browser
LOGDIR = "/tmp/wifiyar-tests"
REQUIRED = (("flask", "Flask"), ("requests", "requests"), ("cryptography", "cryptography"))
BROWSER_PACKAGE = ("playwright", "playwright")

def missing_modules(need_browser):
    """The names of the packages the tests need that cannot be imported ([] when the environment is complete)."""
    need = list(REQUIRED) + ([BROWSER_PACKAGE] if need_browser else [])
    return [dist for mod, dist in need if importlib.util.find_spec(mod) is None]

def env_report():
    """Lines describing Python, the CPU count and the version of every package the tests need."""
    lines = [f"Python {platform.python_version()} on {platform.system()}, {os.cpu_count()} CPU(s)"]
    for mod, dist in list(REQUIRED) + [BROWSER_PACKAGE]:
        try:
            ver = metadata.version(dist)
        except metadata.PackageNotFoundError:
            ver = "MISSING"
        lines.append(f"  {dist:14} {ver}")
    return lines

def skipped_count(out):
    """How many tests unittest reported as skipped in a file's output (0 when none)."""
    m = re.search(r"skipped=(\d+)", out[-400:])
    return int(m.group(1)) if m else 0

def run(name, timeout):
    t0 = time.time()
    log = os.path.join(LOGDIR, name + ".log")
    try:
        p = subprocess.run(
            [sys.executable, "-W", "ignore", "-m", "unittest", f"tests.{name}"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=timeout
        )
        out, code = p.stdout + p.stderr, p.returncode
    except subprocess.TimeoutExpired as e:
        out = (
            (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        ) + "\nTIMEOUT"
        code = None
    open(log, "w", encoding="utf-8").write(out)
    status = "TIMEOUT" if code is None else "OK" if code == 0 else "FAIL"
    return name, status, time.time() - t0, out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("words", nargs="*")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("-t", "--timeout", type=int, default=150)
    ap.add_argument("-j", "--jobs", type=int, default=4)
    ap.add_argument("--chunk")
    ap.add_argument("--check-env", action="store_true")
    a = ap.parse_args()
    if a.check_env:
        print("\n".join(env_report()))
        gone = missing_modules(True)
        print("BLOCKED: missing " + ", ".join(gone) if gone else "environment complete")
        sys.exit(2 if gone else 0)
    os.makedirs(LOGDIR, exist_ok=True)
    names = sorted(os.path.basename(f)[:-3] for f in glob.glob(os.path.join(ROOT, "tests", "test_*.py")))
    if not a.all:
        names = [n for n in names if not any(b in n for b in BROWSER)]
    if a.words:
        names = [n for n in names if any(w in n for w in a.words)]
    if a.chunk:
        i, n = map(int, a.chunk.split("/"))
        names = names[(i - 1)::n]
    gone = missing_modules(any(b in n for n in names for b in BROWSER))
    if gone:
        print(
            "BLOCKED: this environment lacks " + ", ".join(gone) + ". Nothing was run, so nothing passed.\n"
            "Install them (pip install -r requirements.txt; for browser tests also: pip install playwright && "
            "playwright install chromium) or run with --check-env to see the full report."
        )
        sys.exit(2)
    t0 = time.time()
    bad, skipped = [], []
    with ThreadPoolExecutor(a.jobs) as ex:
        for name, status, secs, out in ex.map(lambda n: run(n, a.timeout), names):
            sk = skipped_count(out) if status == "OK" else 0
            note = f"  [{sk} test(s) SKIPPED: a skip is not a pass]" if sk else ""
            print(f"{status:7} {name} ({secs:.0f}s){note}", flush=True)
            if sk:
                skipped.append(name)
            if status != "OK":
                bad.append(name)
                print("\n".join("        " + l for l in out.strip().splitlines()[-12:]), flush=True)
                if status == "TIMEOUT":
                    print(
                        f"        (timeout {a.timeout} s; some files need about 70 s on one core: try -t 150)"
                    )
    print(
        f"\n{len(names) - len(bad)}/{len(names)} files passed in {time.time() - t0:.0f}s" + (
            f"; not OK: {', '.join(bad)}" if bad else ""
        ) + (f"; WITH SKIPS: {', '.join(skipped)}" if skipped else "")
    )
    sys.exit(1 if bad else 0)

if __name__ == "__main__":
    main()
