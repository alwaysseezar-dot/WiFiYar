-- R-004: a refund of an internet order that must go back through the gateway panel now waits as 'due' until staff
-- record that the money was returned (the same two steps reservation and café refunds already have). Existing rows
-- are all 'done': they were recorded as returned when they were made. done_at / done_by stay empty for them; the
-- shift code falls back to created_at / staff_id.
ALTER TABLE refunds ADD COLUMN status TEXT NOT NULL DEFAULT 'done';
ALTER TABLE refunds ADD COLUMN done_at TEXT;
ALTER TABLE refunds ADD COLUMN done_by INTEGER REFERENCES staff(id);
