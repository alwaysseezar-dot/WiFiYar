"""Reservation access windows, connect leases and reconnect behavior."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_reservation_internet",
    "tests.test_waiting_connect",
    "tests.test_v5_9_31",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
