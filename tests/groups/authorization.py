"""Authorization boundaries, API input validation and security regressions."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_branch_isolation",
    "tests.test_input_hardening",
    "tests.test_security_rbac",
    "tests.test_security_review",
    "tests.test_review_hardening",
    "tests.test_rate_limits_batch",
    "tests.test_historical_secret_scan",
    "tests.test_alpha_3_0_2_security",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
