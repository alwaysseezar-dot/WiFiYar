-- v5.4: customer credit ("wallet"). Money the café holds for a customer: topped up at the counter or online, refunded AS credit, spent on a tab or a café order.
-- The balance is the SUM of the entries (append-only); the ledger carries the same amount on liability account 2120.
CREATE TABLE wallet_entries(
  id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES accounts(id), amount INTEGER NOT NULL CHECK(amount<>0),           -- + credit, - spend
  kind TEXT NOT NULL CHECK(kind IN ('topup_cash','topup_pos','topup_transfer','topup_online','refund_credit','spend_tab','spend_food','adjust')),
  ref_type TEXT, ref_id INTEGER, note TEXT, staff_id INTEGER REFERENCES staff(id), branch_id INTEGER REFERENCES branches(id),
  shift_id INTEGER,                                                                                                             -- cash taken at the counter is carried by the cash shift of the person who took it
  created_at TEXT NOT NULL);
CREATE INDEX ix_wallet_account ON wallet_entries(account_id, id);

CREATE TABLE wallet_topups(                                                                                                       -- an online top-up waiting for / done with the gateway
  id INTEGER PRIMARY KEY, public_id TEXT NOT NULL UNIQUE, account_id INTEGER NOT NULL REFERENCES accounts(id), amount INTEGER NOT NULL CHECK(amount>0),
  status TEXT NOT NULL CHECK(status IN ('awaiting_payment','paid','failed','expired')), created_at TEXT NOT NULL, paid_at TEXT);

ALTER TABLE food_orders ADD COLUMN paid_with TEXT;                                                                                -- 'gateway' | 'wallet'

-- payments may also belong to a wallet top-up (rebuild: the CHECK changes)
CREATE TABLE payments_new(
  id INTEGER PRIMARY KEY, order_id INTEGER REFERENCES orders(id), reservation_id INTEGER REFERENCES reservations(id), food_order_id INTEGER REFERENCES food_orders(id), wallet_topup_id INTEGER REFERENCES wallet_topups(id),
  gateway TEXT NOT NULL, authority TEXT NOT NULL UNIQUE, amount INTEGER NOT NULL, gateway_amount INTEGER NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('initiated','callback_failed','verifying','verify_pending','verified','failed')),
  transaction_id TEXT, card_pan TEXT, attempts INTEGER NOT NULL DEFAULT 0, last_error TEXT, return_url TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL, verified_at TEXT,
  CHECK((order_id IS NOT NULL) + (reservation_id IS NOT NULL) + (food_order_id IS NOT NULL) + (wallet_topup_id IS NOT NULL) = 1));
INSERT INTO payments_new(id,order_id,reservation_id,food_order_id,gateway,authority,amount,gateway_amount,status,transaction_id,card_pan,attempts,last_error,return_url,created_at,updated_at,verified_at)
  SELECT id,order_id,reservation_id,food_order_id,gateway,authority,amount,gateway_amount,status,transaction_id,card_pan,attempts,last_error,return_url,created_at,updated_at,verified_at FROM payments;
DROP TABLE payments;
ALTER TABLE payments_new RENAME TO payments;
CREATE UNIQUE INDEX ux_payments_txn ON payments(gateway, transaction_id) WHERE transaction_id IS NOT NULL;
CREATE INDEX ix_payments_order ON payments(order_id);
CREATE INDEX ix_payments_res ON payments(reservation_id);
CREATE INDEX ix_payments_food ON payments(food_order_id);
CREATE INDEX ix_payments_topup ON payments(wallet_topup_id);

-- a tab can be settled from the credit
CREATE TABLE charge_payments_new(
  id INTEGER PRIMARY KEY, charge_id INTEGER NOT NULL REFERENCES charges(id), amount INTEGER NOT NULL CHECK(amount>0),
  method TEXT NOT NULL CHECK(method IN ('cash','pos','transfer','deposit','wallet')), staff_id INTEGER REFERENCES staff(id), receipt_id TEXT, created_at TEXT NOT NULL);
INSERT INTO charge_payments_new SELECT id,charge_id,amount,method,staff_id,receipt_id,created_at FROM charge_payments;
DROP TABLE charge_payments;
ALTER TABLE charge_payments_new RENAME TO charge_payments;

-- a reservation refund can be given back as credit
CREATE TABLE reservation_refunds_new(
  id INTEGER PRIMARY KEY, reservation_id INTEGER NOT NULL REFERENCES reservations(id), amount INTEGER NOT NULL CHECK(amount>0), reason TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'due' CHECK(status IN ('due','done')), created_at TEXT NOT NULL, done_at TEXT, done_by INTEGER REFERENCES staff(id),
  method TEXT CHECK(method IN ('cash','pos','transfer','gateway','wallet')), shift_id INTEGER);
INSERT INTO reservation_refunds_new(id,reservation_id,amount,reason,status,created_at,done_at,done_by,method,shift_id) SELECT id,reservation_id,amount,reason,status,created_at,done_at,done_by,method,shift_id FROM reservation_refunds;
DROP TABLE reservation_refunds;
ALTER TABLE reservation_refunds_new RENAME TO reservation_refunds;
