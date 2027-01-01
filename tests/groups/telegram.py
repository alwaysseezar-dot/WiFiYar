"""Telegram staff-bot authentication, role, TOTP and approval flows."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_telegram_staff_bot",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
