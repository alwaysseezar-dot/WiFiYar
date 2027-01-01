"""Regression tests for the absolute 100-test-case runner ceiling."""
import unittest
from tools.run_bounded_tests import MAX_TEST_CASES, TestLimitExceeded, load_test_suite

class TestBoundedRunner(unittest.TestCase):
    def test_absolute_maximum_is_100(self):
        self.assertEqual(MAX_TEST_CASES, 100)

    def test_single_dotted_case_preflights_as_one(self):
        suite, count = load_test_suite([
            "tests.test_bounded_test_runner.TestBoundedRunner.test_absolute_maximum_is_100"
        ])
        self.assertEqual(count, 1)
        self.assertEqual(suite.countTestCases(), 1)

    def test_more_than_100_cases_is_blocked_before_execution(self):
        with self.assertRaisesRegex(TestLimitExceeded, "Nothing was run"):
            load_test_suite(["tests.test_bounded_test_runner"] * 101)

    def test_empty_selection_is_blocked(self):
        with self.assertRaisesRegex(ValueError, "Nothing was run"):
            load_test_suite([])

    def test_unknown_case_is_blocked_during_preflight(self):
        with self.assertRaisesRegex(ValueError, "invalid test selection"):
            load_test_suite(["tests.test_bounded_test_runner.no_such_case"])

if __name__ == "__main__":
    unittest.main()
