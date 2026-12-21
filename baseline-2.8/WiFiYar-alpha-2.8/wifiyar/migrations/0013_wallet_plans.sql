-- v5.5: a plan can be paid FROM the customer's credit. orders.payment_method has a CHECK that cannot change without rebuilding `orders` and its five child tables, so the order keeps
-- payment_method='gateway' (an online order) and records where the money really came from in the new column; the ledger and the reports read it.
ALTER TABLE orders ADD COLUMN paid_from TEXT;                                   -- 'wallet' | NULL

-- wallet entries gain the kind 'spend_plan' (rebuild: the CHECK changes; nothing references this table)
CREATE TABLE wallet_entries_new(
  id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES accounts(id), amount INTEGER NOT NULL CHECK(amount<>0),
  kind TEXT NOT NULL CHECK(kind IN ('topup_cash','topup_pos','topup_transfer','topup_online','refund_credit','spend_tab','spend_food','spend_plan','adjust')),
  ref_type TEXT, ref_id INTEGER, note TEXT, staff_id INTEGER REFERENCES staff(id), branch_id INTEGER REFERENCES branches(id), shift_id INTEGER, created_at TEXT NOT NULL);
INSERT INTO wallet_entries_new(id,account_id,amount,kind,ref_type,ref_id,note,staff_id,branch_id,shift_id,created_at) SELECT id,account_id,amount,kind,ref_type,ref_id,note,staff_id,branch_id,shift_id,created_at FROM wallet_entries;
DROP TABLE wallet_entries;
ALTER TABLE wallet_entries_new RENAME TO wallet_entries;
CREATE INDEX ix_wallet_account ON wallet_entries(account_id, id);
