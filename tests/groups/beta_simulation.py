"""Opt-in simulated-infrastructure Beta scenarios; not live acceptance."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.beta_simulation.test_infrastructure_simulations",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
