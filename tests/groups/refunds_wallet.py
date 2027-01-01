"""Refund, wallet, ledger-race and stored-payment recovery regressions."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_refunds",
    "tests.test_wallet",
    "tests.test_review_races",
    "tests.test_v5_9_28",
    "tests.test_v5_9_29",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
