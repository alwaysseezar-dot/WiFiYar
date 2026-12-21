-- v5.9.16: why a payment is waiting for a human (amount mismatch, duplicate payment, out of attempts, ...).
ALTER TABLE payments ADD COLUMN review_reason TEXT;
UPDATE payments SET review_reason='out of automatic attempts' WHERE needs_review=1 AND review_reason IS NULL;
