"""Registered-customer identity, tab views and customer-facing access controls."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_customer_username_auth",
    "tests.test_cafe_tab",
    "tests.test_security_rbac",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
