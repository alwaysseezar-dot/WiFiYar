"""Focused browser checks for the Cafe Pi public and portal brand assets."""
from tests.groups._suite import load_group

TEST_MODULES = ("tests.test_cafe_branding_browser",)


def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
