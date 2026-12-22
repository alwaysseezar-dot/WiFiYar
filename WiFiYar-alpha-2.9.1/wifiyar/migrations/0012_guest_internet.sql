-- v5.4.2: internet bought online WITHOUT an account. The purchase is an online order of kind 'token'; this row ties it to the device that paid (so the
-- device can claim it even if the browser never came back from the bank) and keeps the token code encrypted for a while for signing in again later.
CREATE TABLE guest_orders(
  order_id INTEGER PRIMARY KEY REFERENCES orders(id), mac TEXT, ip TEXT, router_id INTEGER, phone TEXT,
  code_enc TEXT,                                   -- the token code, encrypted with MASTER_KEY; filled when the payment is verified, emptied after 30 days
  claimed_at TEXT, created_at TEXT NOT NULL);
CREATE INDEX ix_guest_mac ON guest_orders(mac, created_at);
