"""A4: the runner fails closed on blocked environments, empty selections, skipped tests, and zero-test runs."""
import contextlib, importlib.util, io, os, sys, tempfile, unittest
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("run_tests_tool", os.path.join(ROOT, "tools", "run_tests.py"))
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)


def call_main(argv):
    """Run rt.main() with argv; returns (exit code, printed text)."""
    buf = io.StringIO()
    code = 0
    with mock.patch.object(sys, "argv", ["run_tests.py"] + argv), contextlib.redirect_stdout(buf):
        try:
            rt.main()
        except SystemExit as e:
            code = e.code
    return code, buf.getvalue()


class TestEnvironment(unittest.TestCase):
    def test_a_missing_package_is_named_and_the_browser_package_only_when_browser_tests_are_wanted(self):
        real = importlib.util.find_spec
        with mock.patch(
            "importlib.util.find_spec", lambda m, *a: None if m in ("flask", "playwright") else real(m, *a)
        ):
            self.assertEqual(rt.missing_modules(False), ["Flask"])
            self.assertEqual(rt.missing_modules(True), ["Flask", "playwright"])

    def test_the_report_lists_python_and_every_package(self):
        text = "\n".join(rt.env_report())
        for part in ("Python", "Flask", "requests", "cryptography", "playwright"):
            self.assertIn(part, text)


class TestRunOutput(unittest.TestCase):
    def run_with_successful_process(self, output):
        with tempfile.TemporaryDirectory() as log_dir:
            proc = SimpleNamespace(returncode=0, stdout=output, stderr="")
            with mock.patch.object(
                rt.subprocess, "run", return_value=proc
            ), mock.patch.object(rt, "LOGDIR", log_dir):
                result = rt.run("empty_module", 10)
            self.assertTrue(os.path.isfile(os.path.join(log_dir, "empty_module.log")))
        return result

    def test_unittest_summary_count_is_parsed(self):
        self.assertEqual(rt.tests_run_count("Ran 1 test in 0s\n"), 1)
        self.assertEqual(rt.tests_run_count("Ran 12 tests in 1s\n"), 12)
        self.assertIsNone(rt.tests_run_count("OK\n"))

    def test_zero_discovered_tests_are_not_a_success(self):
        _, status, _, output = self.run_with_successful_process("Ran 0 tests in 0s\n\nOK\n")
        self.assertEqual(status, "EMPTY")
        self.assertIn("zero executed tests", output)

    def test_missing_unittest_summary_is_not_a_success(self):
        _, status, _, output = self.run_with_successful_process("process exited successfully\n")
        self.assertEqual(status, "EMPTY")
        self.assertIn("did not report an executed-test count", output)


class TestMain(unittest.TestCase):
    def test_a_blocked_environment_runs_nothing_and_exits_with_2(self):
        with mock.patch.object(rt, "missing_modules", lambda need_browser: ["Flask"]), \
                mock.patch.object(rt, "run", side_effect=AssertionError("a test file was started")):
            code, out = call_main(["seats"])
        self.assertEqual(code, 2)
        self.assertIn("BLOCKED", out)
        self.assertIn("Flask", out)
        self.assertIn("Nothing was run", out)

    def test_check_env_exits_with_2_when_something_is_missing_and_0_when_complete(self):
        with mock.patch.object(rt, "missing_modules", lambda need_browser: ["playwright"]):
            code, out = call_main(["--check-env"])
        self.assertEqual((code, "BLOCKED: missing playwright" in out), (2, True))
        with mock.patch.object(rt, "missing_modules", lambda need_browser: []):
            code, out = call_main(["--check-env"])
        self.assertEqual((code, "environment complete" in out), (0, True))

    def test_skipped_tests_are_reported_and_never_count_as_a_pass(self):
        self.assertEqual(rt.skipped_count("Ran 20 tests in 1s\n\nOK (skipped=20)\n"), 20)
        self.assertEqual(rt.skipped_count("Ran 5 tests in 1s\n\nOK\n"), 0)
        fake = lambda n, t: (n, "OK", 1.0, "Ran 20 tests in 1s\n\nOK (skipped=20)\n")
        with mock.patch.object(
            rt, "missing_modules", lambda need_browser: []
        ), mock.patch.object(rt, "run", fake):
            code, out = call_main(["portal_browser", "--all"])
        self.assertEqual(code, 1)
        self.assertIn("SKIP    test_portal_browser", out)
        self.assertIn("20 test(s) SKIPPED", out)
        self.assertIn("0/1 files passed", out)
        self.assertIn("WITH SKIPS", out)

    def test_a_filter_that_selects_no_files_is_blocked_not_a_green_run(self):
        with mock.patch.object(
            rt.glob, "glob", return_value=[os.path.join(ROOT, "tests", "test_site_browser.py")]
        ):
            code, out = call_main(["browser"])
        self.assertEqual(code, 2)
        self.assertIn("BLOCKED: no test files matched", out)
        self.assertIn("nothing was run", out)

    def test_a_failed_file_still_reports_skips_without_double_counting_it(self):
        fake = lambda n, t: (n, "FAIL", 1.0, "Ran 5 tests in 1s\n\nFAILED (failures=1, skipped=1)\n")
        with mock.patch.object(
            rt, "missing_modules", lambda need_browser: []
        ), mock.patch.object(rt, "run", fake):
            code, out = call_main(["seats"])
        self.assertEqual(code, 1)
        self.assertIn("FAIL    test_seats", out)
        self.assertIn("1 test(s) SKIPPED", out)
        self.assertIn("0/1 files passed", out)

    def test_a_timeout_prints_a_hint_about_slow_machines(self):
        fake = lambda n, t: (n, "TIMEOUT", 40.0, "...\nTIMEOUT")
        with mock.patch.object(
            rt, "missing_modules", lambda need_browser: []
        ), mock.patch.object(rt, "run", fake):
            code, out = call_main(["seats", "-t", "40"])
        self.assertEqual(code, 1)
        self.assertIn("-t 150", out)

    def test_selection_over_100_is_blocked_before_workers_start(self):
        with mock.patch.object(
            rt.glob, "glob", return_value=[os.path.join(ROOT, "tests", "test_example.py")]
        ), mock.patch.object(rt, "missing_modules", lambda need_browser: []), mock.patch.object(
            rt, "load_test_suite", return_value=(unittest.TestSuite(), 101)
        ), mock.patch.object(rt, "run", side_effect=AssertionError("a test worker must not start")):
            code, out = call_main(["example"])
        self.assertEqual(code, 2)
        self.assertIn("101 selected cases", out)
        self.assertIn("Nothing was run", out)

if __name__ == "__main__":
    unittest.main()
