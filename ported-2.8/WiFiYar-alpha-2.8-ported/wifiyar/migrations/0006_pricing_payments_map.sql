-- v5.2: flexible pricing, floor-plan pins, full online payment of reservations.
-- ---------- flexible pricing: rules by weekday / time window / date range, absolute price or +/-percent ----------
ALTER TABLE resources ADD COLUMN map_x REAL;      -- pin position on the floor plan, percent of image width/height
ALTER TABLE resources ADD COLUMN map_y REAL;
CREATE TABLE price_rules(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL DEFAULT '',
  resource_id INTEGER REFERENCES resources(id) ON DELETE CASCADE,        -- NULL = applies to every space
  days TEXT NOT NULL DEFAULT '0123456',                                   -- Iranian week: 0=Saturday .. 6=Friday
  from_time TEXT NOT NULL DEFAULT '00:00', to_time TEXT NOT NULL DEFAULT '24:00',   -- local; a window may wrap past midnight (22:00 -> 02:00)
  date_from TEXT, date_to TEXT,                                           -- optional local dates (holidays, seasons)
  mode TEXT NOT NULL CHECK(mode IN ('price','percent')), value INTEGER NOT NULL,   -- price: currency/hour; percent: +30 / -20 relative to the space's base price
  priority INTEGER NOT NULL DEFAULT 100, active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE INDEX ix_rules_res ON price_rules(resource_id, active);
INSERT INTO price_rules(name,resource_id,days,from_time,to_time,mode,value,priority,created_at,updated_at)
  SELECT 'ساعت شلوغ', id, '0123456', peak_from, peak_to, 'price', peak_price_per_hour, 100, strftime('%Y-%m-%dT%H:%M:%SZ','now'), strftime('%Y-%m-%dT%H:%M:%SZ','now')
  FROM resources WHERE peak_price_per_hour IS NOT NULL AND peak_from IS NOT NULL AND peak_to IS NOT NULL;   -- the old single peak window becomes an ordinary rule
CREATE TRIGGER trg_cfg_price_rules_I AFTER INSERT ON price_rules BEGIN UPDATE config_meta SET version=version+1, updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=1; END;
CREATE TRIGGER trg_cfg_price_rules_U AFTER UPDATE ON price_rules BEGIN UPDATE config_meta SET version=version+1, updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=1; END;
CREATE TRIGGER trg_cfg_price_rules_D AFTER DELETE ON price_rules BEGIN UPDATE config_meta SET version=version+1, updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=1; END;
-- ---------- reservations can be paid online ----------
ALTER TABLE reservations ADD COLUMN awaiting_payment INTEGER NOT NULL DEFAULT 0;   -- holds the slot until pay_by; staff are notified only after payment
ALTER TABLE reservations ADD COLUMN pay_by TEXT;
ALTER TABLE reservations ADD COLUMN paid_amount INTEGER NOT NULL DEFAULT 0;        -- verified online money received
ALTER TABLE reservations ADD COLUMN applied_amount INTEGER NOT NULL DEFAULT 0;     -- applied against the visit's charge at check-in
ALTER TABLE reservations ADD COLUMN fee_amount INTEGER NOT NULL DEFAULT 0;         -- kept as revenue (late-cancel / no-show fee)
ALTER TABLE reservations ADD COLUMN refunded_amount INTEGER NOT NULL DEFAULT 0;    -- decided to give back (see reservation_refunds)
CREATE TABLE reservation_refunds(
  id INTEGER PRIMARY KEY, reservation_id INTEGER NOT NULL REFERENCES reservations(id), amount INTEGER NOT NULL CHECK(amount>0), reason TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'due' CHECK(status IN ('due','done')), created_at TEXT NOT NULL, done_at TEXT, done_by INTEGER REFERENCES staff(id));
-- payments may now belong to an order OR a reservation (SQLite cannot relax NOT NULL in place -> rebuild)
CREATE TABLE payments_new(
  id INTEGER PRIMARY KEY, order_id INTEGER REFERENCES orders(id), reservation_id INTEGER REFERENCES reservations(id),
  gateway TEXT NOT NULL, authority TEXT NOT NULL UNIQUE, amount INTEGER NOT NULL, gateway_amount INTEGER NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('initiated','callback_failed','verifying','verify_pending','verified','failed')),
  transaction_id TEXT, card_pan TEXT, attempts INTEGER NOT NULL DEFAULT 0, last_error TEXT, return_url TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL, verified_at TEXT,
  CHECK((order_id IS NOT NULL) + (reservation_id IS NOT NULL) = 1));
INSERT INTO payments_new(id,order_id,gateway,authority,amount,gateway_amount,status,transaction_id,card_pan,attempts,last_error,created_at,updated_at,verified_at)
  SELECT id,order_id,gateway,authority,amount,gateway_amount,status,transaction_id,card_pan,attempts,last_error,created_at,updated_at,verified_at FROM payments;
DROP TABLE payments;
ALTER TABLE payments_new RENAME TO payments;
CREATE UNIQUE INDEX ux_payments_txn ON payments(gateway, transaction_id) WHERE transaction_id IS NOT NULL;
CREATE INDEX ix_payments_order ON payments(order_id);
CREATE INDEX ix_payments_res ON payments(reservation_id);
-- a customer's prepaid deposit can settle a tab charge
CREATE TABLE charge_payments_new(
  id INTEGER PRIMARY KEY, charge_id INTEGER NOT NULL REFERENCES charges(id), amount INTEGER NOT NULL CHECK(amount>0),
  method TEXT NOT NULL CHECK(method IN ('cash','pos','transfer','deposit')), staff_id INTEGER REFERENCES staff(id), receipt_id TEXT, created_at TEXT NOT NULL);
INSERT INTO charge_payments_new SELECT id,charge_id,amount,method,staff_id,receipt_id,created_at FROM charge_payments;
DROP TABLE charge_payments;
ALTER TABLE charge_payments_new RENAME TO charge_payments;
