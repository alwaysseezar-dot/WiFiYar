-- v5.4.1: orders taken AT THE COUNTER enter the same queue (and the same daily numbering) as online ones; paid on the spot with cash / card reader / transfer.
ALTER TABLE food_orders ADD COLUMN channel TEXT NOT NULL DEFAULT 'online' CHECK(channel IN ('online','counter'));
ALTER TABLE food_orders ADD COLUMN sold_by INTEGER REFERENCES staff(id);        -- who took the money at the counter (staff_id keeps changing with every status button)
ALTER TABLE food_orders ADD COLUMN shift_id INTEGER;                            -- the cash shift that carried a counter sale (set when that shift is closed)

-- a paid-from-credit order can be refunded back to the credit (rebuild: the CHECK changes)
CREATE TABLE food_refunds_new(
  id INTEGER PRIMARY KEY, food_order_id INTEGER NOT NULL REFERENCES food_orders(id), amount INTEGER NOT NULL CHECK(amount>0), reason TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'due' CHECK(status IN ('due','done')), method TEXT CHECK(method IN ('cash','pos','transfer','wallet')),
  created_at TEXT NOT NULL, done_at TEXT, done_by INTEGER REFERENCES staff(id), shift_id INTEGER);
INSERT INTO food_refunds_new(id,food_order_id,amount,reason,status,method,created_at,done_at,done_by,shift_id) SELECT id,food_order_id,amount,reason,status,method,created_at,done_at,done_by,shift_id FROM food_refunds;
DROP TABLE food_refunds;
ALTER TABLE food_refunds_new RENAME TO food_refunds;
CREATE UNIQUE INDEX ux_food_refund_order ON food_refunds(food_order_id);
