"""Input validation, request abuse limits and security-review edge cases."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_input_hardening",
    "tests.test_review_hardening",
    "tests.test_rate_limits_batch",
    "tests.test_historical_secret_scan",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
