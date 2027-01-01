"""Opt-in MikroTik CHR integration; requires the dedicated disposable CHR target."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.chr_integration.test_chr_adapter",
    "tests.chr_integration.test_chr_r12_reservation",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
