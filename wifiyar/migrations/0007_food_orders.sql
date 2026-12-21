-- v5.3: online café orders for a food court: customers order and pay up-front from a public page (no account, no Wi-Fi needed),
-- the café sees a live queue, prints a label (number + name) and hands the order over at the counter.
ALTER TABLE menu_items ADD COLUMN sold_out INTEGER NOT NULL DEFAULT 0;    -- "تمام شد": not orderable, still on the menu

CREATE TABLE food_orders(
  id INTEGER PRIMARY KEY, public_id TEXT NOT NULL UNIQUE,
  day TEXT, number INTEGER,                                               -- local date + counter that restarts at 1 every day; assigned when the money arrives
  name TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', items TEXT NOT NULL, -- items = JSON snapshot (name, price, qty) of the menu at order time
  amount INTEGER NOT NULL CHECK(amount>0),
  status TEXT NOT NULL CHECK(status IN ('awaiting_payment','paid','preparing','ready','delivered','cancelled','expired','failed')),
  account_id INTEGER REFERENCES accounts(id), branch_id INTEGER REFERENCES branches(id), staff_id INTEGER REFERENCES staff(id),
  idem_key TEXT,
  created_at TEXT NOT NULL, paid_at TEXT, preparing_at TEXT, ready_at TEXT, delivered_at TEXT, cancelled_at TEXT, cancel_reason TEXT);
CREATE UNIQUE INDEX ux_food_number ON food_orders(day, number) WHERE number IS NOT NULL;
CREATE UNIQUE INDEX ux_food_idem ON food_orders(idem_key) WHERE idem_key IS NOT NULL;
CREATE INDEX ix_food_status ON food_orders(status, created_at);

-- cancelled paid orders: the money goes back IN PERSON (cash / card reader / bank transfer) by a manager; we only record it
CREATE TABLE food_refunds(
  id INTEGER PRIMARY KEY, food_order_id INTEGER NOT NULL REFERENCES food_orders(id), amount INTEGER NOT NULL CHECK(amount>0), reason TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'due' CHECK(status IN ('due','done')), method TEXT CHECK(method IN ('cash','pos','transfer')),
  created_at TEXT NOT NULL, done_at TEXT, done_by INTEGER REFERENCES staff(id),
  shift_id INTEGER);                                                      -- the cash shift that carried a cash refund (set when that shift is closed)
CREATE UNIQUE INDEX ux_food_refund_order ON food_refunds(food_order_id);

-- payments may now also belong to a café order (SQLite cannot change a CHECK in place -> rebuild, as in 0006)
CREATE TABLE payments_new(
  id INTEGER PRIMARY KEY, order_id INTEGER REFERENCES orders(id), reservation_id INTEGER REFERENCES reservations(id), food_order_id INTEGER REFERENCES food_orders(id),
  gateway TEXT NOT NULL, authority TEXT NOT NULL UNIQUE, amount INTEGER NOT NULL, gateway_amount INTEGER NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('initiated','callback_failed','verifying','verify_pending','verified','failed')),
  transaction_id TEXT, card_pan TEXT, attempts INTEGER NOT NULL DEFAULT 0, last_error TEXT, return_url TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL, verified_at TEXT,
  CHECK((order_id IS NOT NULL) + (reservation_id IS NOT NULL) + (food_order_id IS NOT NULL) = 1));
INSERT INTO payments_new(id,order_id,reservation_id,gateway,authority,amount,gateway_amount,status,transaction_id,card_pan,attempts,last_error,return_url,created_at,updated_at,verified_at)
  SELECT id,order_id,reservation_id,gateway,authority,amount,gateway_amount,status,transaction_id,card_pan,attempts,last_error,return_url,created_at,updated_at,verified_at FROM payments;
DROP TABLE payments;
ALTER TABLE payments_new RENAME TO payments;
CREATE UNIQUE INDEX ux_payments_txn ON payments(gateway, transaction_id) WHERE transaction_id IS NOT NULL;
CREATE INDEX ix_payments_order ON payments(order_id);
CREATE INDEX ix_payments_res ON payments(reservation_id);
CREATE INDEX ix_payments_food ON payments(food_order_id);
