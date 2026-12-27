-- 0038: reservation grants, router identities, sessions and usage are strictly booking-scoped.
-- Existing account-wallet grants/sessions/usage remain NULL-scoped and are not retroactively re-attributed.
ALTER TABLE sessions ADD COLUMN reservation_id INTEGER REFERENCES reservations(id);
ALTER TABLE usage_records ADD COLUMN reservation_id INTEGER REFERENCES reservations(id);

CREATE INDEX ix_sessions_reservation_open
    ON sessions(reservation_id, ended_at);
CREATE INDEX ix_usage_reservation_time
    ON usage_records(reservation_id, recorded_at);

-- A booking is pinned to one physical RouterOS endpoint to avoid duplicating its shared quota across routers.
-- Its random hs_user is independent of the customer account ID and reservation public/ticket code.
CREATE TABLE reservation_router_accounts(
    reservation_id INTEGER PRIMARY KEY REFERENCES reservations(id),
    account_id INTEGER NOT NULL REFERENCES accounts(id),
    router_id INTEGER NOT NULL REFERENCES routers(id),
    hs_user TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'absent',
    profile TEXT,
    pushed_limit_uptime_s INTEGER,
    pushed_limit_bytes INTEGER,
    last_uptime_s INTEGER NOT NULL DEFAULT 0,
    last_bytes_in INTEGER NOT NULL DEFAULT 0,
    last_bytes_out INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL,
    disabled_since TEXT,
    UNIQUE(router_id, hs_user)
);
CREATE INDEX ix_reservation_router_accounts_account
    ON reservation_router_accounts(account_id, router_id);
