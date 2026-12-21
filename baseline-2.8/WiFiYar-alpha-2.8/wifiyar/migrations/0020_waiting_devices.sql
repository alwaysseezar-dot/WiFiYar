-- v5.9.9: a customer who signed in on the guest Wi-Fi but could not be connected yet (no credit, or the device limit was full) leaves a "waiting"
-- device behind. When credit arrives (cashier, token, reservation, online payment ...) the app connects it by itself - no button to press.
CREATE TABLE waiting_devices(
  id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES accounts(id), router_id INTEGER NOT NULL REFERENCES routers(id),
  mac TEXT NOT NULL, ip TEXT NOT NULL, reason TEXT NOT NULL DEFAULT 'no_credit', created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  UNIQUE(account_id, router_id, mac));
CREATE INDEX ix_waiting_account ON waiting_devices(account_id, updated_at);
