"""RouterOS protocol, adapter lifecycle, self-test and purge behavior."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_units",
    "tests.test_router_update",
    "tests.test_routeros_limits",
    "tests.test_router_purge",
    "tests.test_selftest",
    "tests.test_ops_v45",
    "tests.test_v5_9_20",
    "tests.test_review_v5_9_19",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
