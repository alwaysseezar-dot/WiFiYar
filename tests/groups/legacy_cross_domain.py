"""Opt-in historical Alpha regression bundle with cross-domain assertions."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_alpha_2_4",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
