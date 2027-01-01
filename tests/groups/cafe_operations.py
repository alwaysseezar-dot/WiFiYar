"""Counter sales, food orders, tabs, pricing and shift/accounting operations."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_cafe_tab",
    "tests.test_food_orders",
    "tests.test_money_rules",
    "tests.test_pricing_rules",
    "tests.test_shifts",
    "tests.test_coverage_gaps",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
