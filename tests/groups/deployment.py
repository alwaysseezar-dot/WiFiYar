"""Installer, Windows service scripts and deployment-boundary behavior."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_installer_https",
    "tests.test_windows_scripts",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
