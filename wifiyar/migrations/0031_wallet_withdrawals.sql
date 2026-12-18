-- R-102: a customer takes money out of their credit; staff approve, transfer it by hand and mark it done.
-- wallet_entries is rebuilt because the CHECK on kind changes; nothing references it.
CREATE TABLE wallet_entries_new(
  id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES accounts(id), amount INTEGER NOT NULL CHECK(amount<>0),
  kind TEXT NOT NULL CHECK(kind IN ('topup_cash','topup_pos','topup_transfer','topup_online','refund_credit','spend_tab','spend_food','spend_plan','spend_reservation','adjust','withdraw','withdraw_return')),
  ref_type TEXT, ref_id INTEGER, note TEXT, staff_id INTEGER REFERENCES staff(id), branch_id INTEGER REFERENCES branches(id), shift_id INTEGER, created_at TEXT NOT NULL);
INSERT INTO wallet_entries_new(id,account_id,amount,kind,ref_type,ref_id,note,staff_id,branch_id,shift_id,created_at) SELECT id,account_id,amount,kind,ref_type,ref_id,note,staff_id,branch_id,shift_id,created_at FROM wallet_entries;
DROP TABLE wallet_entries;
ALTER TABLE wallet_entries_new RENAME TO wallet_entries;
CREATE INDEX ix_wallet_account ON wallet_entries(account_id, id);
CREATE TABLE wallet_withdrawals(
  id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES accounts(id), amount INTEGER NOT NULL CHECK(amount>0),
  status TEXT NOT NULL DEFAULT 'requested' CHECK(status IN ('requested','approved','done','rejected')),
  created_at TEXT NOT NULL, approved_at TEXT, approved_by INTEGER REFERENCES staff(id),
  done_at TEXT, done_by INTEGER REFERENCES staff(id), rejected_at TEXT, rejected_by INTEGER REFERENCES staff(id),
  reason TEXT, shift_id INTEGER);
CREATE UNIQUE INDEX ux_withdrawal_open ON wallet_withdrawals(account_id) WHERE status IN ('requested','approved');
CREATE TABLE app_meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
