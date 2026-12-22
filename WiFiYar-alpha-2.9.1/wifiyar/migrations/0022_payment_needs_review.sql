-- v5.9.14: a payment the gateway could not settle after the automatic attempts is flagged for a human instead of silently leaving the queue.
ALTER TABLE payments ADD COLUMN needs_review INTEGER NOT NULL DEFAULT 0;
CREATE INDEX IF NOT EXISTS ix_payments_review ON payments(needs_review) WHERE needs_review=1;
