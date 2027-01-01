"""Router purge, application self-test and operational router monitoring flows."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_router_purge",
    "tests.test_selftest",
    "tests.test_ops_v45",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
