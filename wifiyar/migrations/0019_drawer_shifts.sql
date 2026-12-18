-- v5.9.6: a shift belongs to the cash DRAWER, not to a person. It has an explicit start (opening cash) and end (blind count),
-- cash paid in / out with a reason, and every sale / refund of the drawer is stamped with the shift when it closes.
-- cash_shifts is rebuilt because closed_at must be nullable while a shift is open (staff_id = who OPENED it; closed_by = who closed it).
CREATE TABLE cash_shifts_new(
  id INTEGER PRIMARY KEY, staff_id INTEGER NOT NULL REFERENCES staff(id), branch_id INTEGER,
  status TEXT NOT NULL DEFAULT 'closed' CHECK (status IN ('open','closed')),
  opened_at TEXT NOT NULL, closed_at TEXT, closed_by INTEGER REFERENCES staff(id),
  opening_cash INTEGER NOT NULL DEFAULT 0, opening_expected INTEGER,          -- opening_expected = what the previous shift counted (NULL for the first shift)
  expected_cash INTEGER NOT NULL DEFAULT 0, expected_pos INTEGER NOT NULL DEFAULT 0, expected_transfer INTEGER NOT NULL DEFAULT 0, refunds_total INTEGER NOT NULL DEFAULT 0,
  cash_in INTEGER NOT NULL DEFAULT 0, cash_out INTEGER NOT NULL DEFAULT 0,
  orders_count INTEGER NOT NULL DEFAULT 0, counted_cash INTEGER, counted_pos INTEGER, counted_transfer INTEGER, difference INTEGER, note TEXT,
  forced INTEGER NOT NULL DEFAULT 0, needs_review INTEGER NOT NULL DEFAULT 0, review_note TEXT, reviewed_by INTEGER REFERENCES staff(id), reviewed_at TEXT,
  last_order_id INTEGER NOT NULL DEFAULT 0, last_refund_id INTEGER NOT NULL DEFAULT 0, last_collection_id INTEGER NOT NULL DEFAULT 0);
INSERT INTO cash_shifts_new(id,staff_id,branch_id,status,opened_at,closed_at,closed_by,expected_cash,expected_pos,expected_transfer,refunds_total,orders_count,counted_cash,difference,note,last_order_id,last_refund_id,last_collection_id)
  SELECT id,staff_id,branch_id,'closed',opened_at,closed_at,staff_id,expected_cash,expected_pos,expected_transfer,refunds_total,orders_count,counted_cash,difference,note,last_order_id,last_refund_id,last_collection_id FROM cash_shifts;
DROP TABLE cash_shifts;
ALTER TABLE cash_shifts_new RENAME TO cash_shifts;
CREATE INDEX ix_shifts_staff ON cash_shifts(staff_id, closed_at);
CREATE INDEX ix_shifts_closed ON cash_shifts(status, closed_at);
CREATE UNIQUE INDEX ux_shift_one_open ON cash_shifts(COALESCE(branch_id, 0)) WHERE status = 'open';      -- at most ONE open shift per drawer
CREATE TABLE cash_movements(
  id INTEGER PRIMARY KEY, shift_id INTEGER NOT NULL REFERENCES cash_shifts(id), kind TEXT NOT NULL CHECK (kind IN ('in','out')),
  amount INTEGER NOT NULL CHECK (amount > 0), reason TEXT NOT NULL, staff_id INTEGER NOT NULL REFERENCES staff(id), created_at TEXT NOT NULL);
CREATE INDEX ix_cash_mov_shift ON cash_movements(shift_id);
ALTER TABLE orders ADD COLUMN shift_id INTEGER;
ALTER TABLE refunds ADD COLUMN shift_id INTEGER;
ALTER TABLE charge_payments ADD COLUMN shift_id INTEGER;
