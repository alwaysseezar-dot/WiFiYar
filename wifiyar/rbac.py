"""Role -> permission matrix. Enforced server-side by decorators; templates only *hide* links."""
PERMS = {
 "dashboard.view", "plans.view", "plans.manage", "discounts.manage",
 "sales.create", "sales.view", "sales.view_all", "sales.refund", "sales.correct", "wallet.payout",
 "tokens.view", "tokens.revoke", "customers.view", "customers.manage", "customers.reset_password", "credit.adjust",
 "sessions.view", "sessions.kick", "devices.manage",
 "reports.view", "reports.export", "accounting.view", "accounting.export",
 "audit.view", "staff.manage", "routers.view", "routers.manage", "api_keys.manage", "webhooks.manage",
 "health.view", "backup.manage", "shifts.close", "shifts.view_all", "shifts.manage",
 "tab.manage", "tab.void", "menu.manage", "reservations.view", "reservations.manage", "resources.manage",
 "settings.manage", "accounting.manage",
 "queue.manage", "food.cancel", "wallet.adjust", "seats.manage", "seats.cancel", "payments.review",
}
ROLES = {
 "owner": set(PERMS),
 "developer": set(PERMS),
 "manager": {"dashboard.view", "plans.view", "plans.manage", "discounts.manage", "sales.create", "sales.view", "sales.view_all",
             "sales.refund", "sales.correct", "wallet.payout", "tokens.view", "tokens.revoke", "customers.view",
             "customers.manage",
             "customers.reset_password", "credit.adjust",
             "sessions.view", "sessions.kick", "devices.manage", "reports.view", "reports.export",
             "accounting.view", "accounting.export", "audit.view", "routers.view", "health.view",
             "shifts.close", "shifts.view_all", "shifts.manage",
             "tab.manage", "tab.void", "menu.manage", "reservations.view", "reservations.manage",
             "resources.manage", "settings.manage", "accounting.manage", "queue.manage", "food.cancel",
             "wallet.adjust", "seats.manage", "seats.cancel", "payments.review"},
 "cashier": {"sales.correct", "wallet.payout", "dashboard.view", "plans.view", "sales.create", "sales.view",
            "tokens.view", "customers.view",
            "shifts.close", "tab.manage", "reservations.view", "reservations.manage", "queue.manage",
            "seats.manage"},
 "support": {"dashboard.view", "customers.view", "customers.reset_password", "sessions.view", "sessions.kick", "devices.manage",
             "tokens.view", "routers.view", "health.view", "reservations.view"},
}
ROLE_LABELS = {
    "owner": "مالک/مدیرکل",
    "developer": "توسعه‌دهنده",
    "manager": "مدیر",
    "cashier": "صندوقدار",
    "support": "پشتیبان",
}
assert all(p <= PERMS for p in ROLES.values())
def can(role, perm):
    """True when `role` has permission `perm`."""
    return perm in ROLES.get(role, ())

# API-key scopes are explicit and independent of staff roles.
SCOPES = {"plans:read", "orders:read", "orders:write", "customers:read", "customers:write", "reports:read",
          "accounting:read", "accounting:write", "sessions:read", "health:read", "tokens:read",
          "plans:write", "settings:read", "settings:write", "menu:write", "resources:write",
          "reservations:read", "reservations:write", "tab:read", "tab:write"}
