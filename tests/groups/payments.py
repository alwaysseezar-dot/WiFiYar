"""Payment verification, idempotency, refunds and customer-wallet journeys."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_reservation_payment",
    "tests.test_reservation_wallet",
    "tests.test_payment_hardening",
    "tests.test_live_payment_reuse",
    "tests.test_refunds",
    "tests.test_wallet",
    "tests.test_edge_case_regressions",
    "tests.test_review_races",
    "tests.test_v5_9_28",
    "tests.test_v5_9_29",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
