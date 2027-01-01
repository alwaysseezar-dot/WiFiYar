"""Guest voucher/token lifecycle and network-isolation regressions."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_guest_internet",
    "tests.test_tokens",
    "tests.test_token_codes",
    "tests.test_v5_9_25",
    "tests.test_v5_9_35",
    "tests.test_alpha_2_9_1",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
