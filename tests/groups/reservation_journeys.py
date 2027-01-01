"""Cross-screen reservation journeys and end-to-end booking behavior."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_e2e_journeys",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
