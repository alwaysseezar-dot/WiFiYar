-- v5.9.25: when a payment ENTERED the manager's review queue (health warns about items that wait too long in the queue, not about old payments that just arrived there).
ALTER TABLE payments ADD COLUMN review_since TEXT;
UPDATE payments SET review_since=updated_at WHERE needs_review=1;
