-- v5.9.15: retry schedule independent of "last status change". Used by expired-payment re-checks and by payments flagged for review.
ALTER TABLE payments ADD COLUMN next_check_at TEXT;
CREATE INDEX IF NOT EXISTS ix_payments_next_check ON payments(next_check_at) WHERE next_check_at IS NOT NULL;
UPDATE payments SET next_check_at=strftime('%Y-%m-%dT%H:%M:%SZ', updated_at, '+30 minutes') WHERE status='failed' AND last_error='expired unpaid' AND attempts<4;
UPDATE payments SET next_check_at=strftime('%Y-%m-%dT%H:%M:%SZ', updated_at, '+6 hours') WHERE needs_review=1 AND status='verify_pending';
