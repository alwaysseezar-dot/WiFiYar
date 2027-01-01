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
                count = suite.countTestCases()
                self.assertGreater(count, 0, f"{spec} resolved to no test cases")
                self.assertLessEqual(
                    count,
                    MAX_TEST_CASES,
                    f"{spec} contains {count} cases; groups must fit the 100-case ceiling",
                )

    def test_browser_group_is_explicitly_declared(self):
        from tests.groups import BROWSER_GROUPS

        self.assertEqual(BROWSER_GROUPS, frozenset({"site_browser"}))
