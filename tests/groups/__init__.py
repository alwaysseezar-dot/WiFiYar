"""Named, bounded test-suite entrypoints grouped by product domain.

Individual test modules remain in tests/ to preserve legacy imports used by
shared fixtures, probes and historical workflows. CI and developers should
prefer these domain entrypoints for ordinary focused runs.
"""
from __future__ import annotations

from importlib import import_module

GROUP_NAMES = (
    "identity",
    "customer_api",
    "customer_public_api",
    "access_control",
    "request_hardening",
    "reservation_lifecycle",
    "reservation_journeys",
    "floor_seating",
    "reservation_connectivity",
    "guest_access",
    "reservation_payments",
    "refunds_wallet",
    "ledger_commerce",
    "cafe_operations",
    "portal_routes",
    "cafe_public_site",
    "cafe_branding",
    "site_content",
    "router_protocol",
    "router_operations",
    "service_runtime",
    "backup_configuration",
    "deployment",
    "cli",
    "tooling",
    "telegram",
    "legacy_cross_domain",
    "beta_simulation",
    "chr_integration",
)

GROUP_MODULES = {
    name: f"tests.groups.{name}"
    for name in GROUP_NAMES
}

BROWSER_GROUPS = frozenset({"portal_routes", "cafe_public_site", "cafe_branding"})

def modules_for_group(name: str) -> tuple[str, ...]:
    """Return the concrete unittest modules owned by one named group."""
    if name not in GROUP_MODULES:
        raise KeyError(f"Unknown test group: {name}")
    module = import_module(GROUP_MODULES[name])
    modules = getattr(module, "TEST_MODULES", None)
    if not isinstance(modules, tuple) or not modules:
        raise RuntimeError(f"Test group {name!r} has no non-empty TEST_MODULES tuple")
    return modules

def test_module_owners() -> dict[str, str]:
    """Map each concrete unittest module to exactly one owning group."""
    owners: dict[str, str] = {}
    for group_name in GROUP_NAMES:
        for module_name in modules_for_group(group_name):
            previous = owners.get(module_name)
            if previous is not None:
                raise RuntimeError(
                    f"Test module {module_name!r} belongs to both {previous!r} and {group_name!r}"
                )
            owners[module_name] = group_name
    return owners

MODULE_TO_GROUP = test_module_owners()
