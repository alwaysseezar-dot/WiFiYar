"""Application command-line entrypoint and documented command contracts."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_cli_developer",
    "tests.test_documented_commands",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
