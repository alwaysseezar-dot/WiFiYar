"""Public content, accessibility, layout and site consistency contracts."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_site_consistency",
    "tests.test_site_content",
    "tests.test_simple_panel",
    "tests.test_ui_levels",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
