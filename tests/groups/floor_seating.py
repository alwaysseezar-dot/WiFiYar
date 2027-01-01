"""Floor layout, table/chair selection, seat claims and availability."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_floor",
    "tests.test_seats",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
