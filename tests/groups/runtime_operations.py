"""Runtime environment, watchdog, worker, web supervisor and deployment checks."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_env_file",
    "tests.test_offsite_reminder",
    "tests.test_token_brake_health",
    "tests.test_watchdog",
    "tests.test_web_helpers",
    "tests.test_web_supervisor",
    "tests.test_worker_systemd_progress",
    "tests.test_alpha_3_queue_backoff",
    "tests.test_v5_9_30",
    "tests.test_v5_9_32",
    "tests.test_installer_https",
    "tests.test_windows_scripts",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
