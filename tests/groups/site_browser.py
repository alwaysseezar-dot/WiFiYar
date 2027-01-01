"""Only Chromium/browser journeys for the portal and public site."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_portal_browser",
    "tests.test_site_browser",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
