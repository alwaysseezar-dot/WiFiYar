"""Test ownership and size guards for the named feature-suite groups."""
from __future__ import annotations

import unittest
from pathlib import Path

from tests.groups import GROUP_MODULES, MODULE_TO_GROUP
from tools.run_bounded_tests import MAX_TEST_CASES

ROOT = Path(__file__).resolve().parents[1]
TESTS_ROOT = ROOT / "tests"


def discover_test_modules() -> set[str]:
    return {
        ".".join(path.relative_to(ROOT).with_suffix("").parts)
        for path in TESTS_ROOT.rglob("test_*.py")
    }


def walk_cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from walk_cases(item)
        else:
            yield item


class TestGroupRegistry(unittest.TestCase):
    def test_every_discoverable_test_module_has_exactly_one_group(self):
        discovered = discover_test_modules()
        assigned = set(MODULE_TO_GROUP)

        self.assertEqual(discovered, assigned)
        self.assertEqual(len(MODULE_TO_GROUP), sum(
            len(__import__(spec, fromlist=["TEST_MODULES"]).TEST_MODULES)
            for spec in GROUP_MODULES.values()
        ))

    def test_every_group_is_loadable_and_below_the_hard_case_limit(self):
        loader = unittest.defaultTestLoader
        for name, spec in sorted(GROUP_MODULES.items()):
            with self.subTest(group=name):
                suite = loader.loadTestsFromName(spec)
                cases = list(walk_cases(suite))
                failed_imports = [case.id() for case in cases if "_FailedTest" in case.id()]
                self.assertEqual([], failed_imports, f"{spec} contains broken test imports")
                count = len(cases)
                module_counts = {
                    module_name: loader.loadTestsFromName(module_name).countTestCases()
                    for module_name in __import__(
                        spec, fromlist=["TEST_MODULES"]
                    ).TEST_MODULES
                }
                self.assertGreater(count, 0, f"{spec} resolved to no test cases")
                self.assertLessEqual(
                    count,
                    MAX_TEST_CASES,
                    f"{spec} contains {count} cases; module_counts={module_counts}",
                )

    def test_browser_group_is_explicitly_declared(self):
        from tests.groups import BROWSER_GROUPS

        self.assertEqual(BROWSER_GROUPS, frozenset({"site_browser"}))
