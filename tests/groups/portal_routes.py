"""Portal, staff-shell and browser-backed authenticated route behavior."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_portal_browser",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
