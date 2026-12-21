-- v5.6: seated customers. The cashier writes the start time when someone sits down in the café and closes it when they leave; the cost is computed automatically from the
-- space's own hourly rate (per person for the middle seats, per table / per room otherwise, with the same peak-hour rules as reservations) and paid at the counter or put on the tab.
CREATE TABLE seat_sessions(
  id INTEGER PRIMARY KEY, public_id TEXT NOT NULL UNIQUE,
  resource_id INTEGER NOT NULL REFERENCES resources(id), people INTEGER NOT NULL DEFAULT 1 CHECK(people>=1),
  name TEXT NOT NULL DEFAULT '', phone TEXT, account_id INTEGER REFERENCES accounts(id), note TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL CHECK(status IN ('active','ended','paid','cancelled')),     -- ended = stopped and priced, waiting for the money
  started_at TEXT NOT NULL, ended_at TEXT,
  billed_minutes INTEGER, amount INTEGER, breakdown TEXT,
  paid_with TEXT CHECK(paid_with IN ('cash','pos','transfer','tab')), paid_at TEXT, charge_id INTEGER REFERENCES charges(id),
  started_by INTEGER REFERENCES staff(id), ended_by INTEGER REFERENCES staff(id), sold_by INTEGER REFERENCES staff(id),
  shift_id INTEGER,                                                                -- the cash shift that carried the money (set when that shift is closed)
  branch_id INTEGER REFERENCES branches(id), idem_key TEXT, cancel_reason TEXT, created_at TEXT NOT NULL);
CREATE INDEX ix_seat_status ON seat_sessions(status, started_at);
CREATE UNIQUE INDEX ux_seat_idem ON seat_sessions(idem_key) WHERE idem_key IS NOT NULL;
