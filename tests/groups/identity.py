"""Customer identity, credentials, recovery and session lifecycle tests."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_customer_username_auth",
    "tests.test_login_lock",
    "tests.test_password_recovery",
    "tests.test_scrypt_rehash",
    "tests.test_site_sessions",
    "tests.test_dev_secret",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
