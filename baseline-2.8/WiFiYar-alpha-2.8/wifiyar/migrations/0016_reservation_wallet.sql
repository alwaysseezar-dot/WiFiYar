-- v5.7: a reservation can be paid FROM the customer's credit (signed in on the website with their password). The booking remembers where its money came from, so that a
-- cancellation gives the refund straight back to the credit; wallet entries gain the kind 'spend_reservation' (rebuild: the CHECK changes; nothing references this table).
ALTER TABLE reservations ADD COLUMN paid_from TEXT;                              -- 'wallet' | NULL

CREATE TABLE wallet_entries_new(
  id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES accounts(id), amount INTEGER NOT NULL CHECK(amount<>0),
  kind TEXT NOT NULL CHECK(kind IN ('topup_cash','topup_pos','topup_transfer','topup_online','refund_credit','spend_tab','spend_food','spend_plan','spend_reservation','adjust')),
  ref_type TEXT, ref_id INTEGER, note TEXT, staff_id INTEGER REFERENCES staff(id), branch_id INTEGER REFERENCES branches(id), shift_id INTEGER, created_at TEXT NOT NULL);
INSERT INTO wallet_entries_new(id,account_id,amount,kind,ref_type,ref_id,note,staff_id,branch_id,shift_id,created_at) SELECT id,account_id,amount,kind,ref_type,ref_id,note,staff_id,branch_id,shift_id,created_at FROM wallet_entries;
DROP TABLE wallet_entries;
ALTER TABLE wallet_entries_new RENAME TO wallet_entries;
CREATE INDEX ix_wallet_account ON wallet_entries(account_id, id);
