"""Reservation and purchase payment verification, idempotency and gateway edges."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_reservation_payment",
    "tests.test_reservation_wallet",
    "tests.test_payment_hardening",
    "tests.test_live_payment_reuse",
    "tests.test_edge_case_regressions",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
