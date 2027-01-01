"""Shared loader used by the named unittest group entrypoints."""
from __future__ import annotations

import unittest
from collections.abc import Iterable

def load_group(loader: unittest.TestLoader, modules: Iterable[str]) -> unittest.TestSuite:
    """Load the concrete modules owned by a group without running discovery."""
    suite = unittest.TestSuite()
    for module_name in modules:
        suite.addTests(loader.loadTestsFromName(module_name))
    return suite
