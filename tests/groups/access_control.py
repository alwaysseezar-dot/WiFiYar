"""Branch isolation, role checks, administrative and protected-route access."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_branch_isolation",
    "tests.test_security_rbac",
    "tests.test_security_review",
    "tests.test_alpha_3_0_2_security",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
