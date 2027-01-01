"""Cafe online/counter orders, wallet spending, refund and ledger flows."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_food_orders",
    "tests.test_wallet",
    "tests.test_refunds",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
