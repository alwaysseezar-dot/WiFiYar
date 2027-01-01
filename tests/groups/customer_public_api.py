"""Customer-facing public API request contracts, including guest reservation endpoints."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_site_public_api",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
