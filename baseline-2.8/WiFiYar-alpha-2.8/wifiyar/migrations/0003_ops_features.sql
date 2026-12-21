-- v4.5: two-factor login, cashier shift closing, alert bookkeeping.
ALTER TABLE staff ADD COLUMN totp_secret TEXT;                 -- Fernet-encrypted base32 secret (never plaintext)
ALTER TABLE staff ADD COLUMN totp_enabled INTEGER NOT NULL DEFAULT 0;
ALTER TABLE staff ADD COLUMN totp_last_step INTEGER NOT NULL DEFAULT 0;   -- replay protection
ALTER TABLE health_events ADD COLUMN notified INTEGER NOT NULL DEFAULT 0; -- 0 pending, 1 alert sent, 2 skipped (transient/duplicate)
CREATE TABLE cash_shifts(
  id INTEGER PRIMARY KEY, staff_id INTEGER NOT NULL REFERENCES staff(id), branch_id INTEGER,
  opened_at TEXT NOT NULL, closed_at TEXT NOT NULL,
  expected_cash INTEGER NOT NULL, expected_pos INTEGER NOT NULL, expected_transfer INTEGER NOT NULL, refunds_total INTEGER NOT NULL DEFAULT 0,
  orders_count INTEGER NOT NULL, counted_cash INTEGER, difference INTEGER, note TEXT,
  last_order_id INTEGER NOT NULL DEFAULT 0, last_refund_id INTEGER NOT NULL DEFAULT 0);   -- exact boundary: next shift starts after these ids
CREATE INDEX ix_shifts_staff ON cash_shifts(staff_id, closed_at);
