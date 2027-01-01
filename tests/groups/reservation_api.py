"""Reservation API, customer booking endpoints, and reservation lifecycle transitions."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_site_public_api",
    "tests.test_reservations",
    "tests.test_r12_migration_acceptance",
    "tests.test_time_modes",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
