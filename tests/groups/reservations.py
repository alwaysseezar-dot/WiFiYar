"""Reservation lifecycle, floor/seat selection, migrations and journeys."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_reservations",
    "tests.test_floor",
    "tests.test_seats",
    "tests.test_r12_migration_acceptance",
    "tests.test_time_modes",
    "tests.test_e2e_journeys",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
