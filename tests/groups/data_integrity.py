"""SQLite connection, backup, audit anchor and recovery integrity tests."""
from tests.groups._suite import load_group

TEST_MODULES = (
    "tests.test_audit_backup_anchor",
    "tests.test_audit_remediation",
    "tests.test_backup_restore",
    "tests.test_db_connection",
)

def load_tests(loader, standard_tests, pattern):
    return load_group(loader, TEST_MODULES)
