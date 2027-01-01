"""Public website and portal browser, content and visual-contract regressions."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_portal_browser",
    "tests.test_site_browser",
    "tests.test_site_consistency",
    "tests.test_site_content",
    "tests.test_simple_panel",
    "tests.test_ui_levels",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
