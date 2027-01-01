-- 0043: short-lived cross-process serialization for reservation connect attempts.
CREATE TABLE reservation_connect_locks(
    reservation_id INTEGER PRIMARY KEY REFERENCES reservations(id) ON DELETE CASCADE,
    token TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX ix_reservation_connect_locks_expiry
    ON reservation_connect_locks(expires_at);
