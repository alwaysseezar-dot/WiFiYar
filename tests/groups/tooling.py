"""Test runners, changed-path selection, CLI, style, docs and release tooling."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_bounded_test_runner",
    "tests.test_ci_test_selection",
    "tests.test_cli_developer",
    "tests.test_code_style",
    "tests.test_documented_commands",
    "tests.test_load_test_tool",
    "tests.test_make_release",
    "tests.test_run_tests_tool",
    "tests.test_group_registry",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
