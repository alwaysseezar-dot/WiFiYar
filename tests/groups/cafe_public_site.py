"""Cafe Pi public booking site UI, content and accessibility behavior."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_site_browser",
    "tests.test_site_content",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
