-- v5.9.35: when STAFF set a customer's password (forgotten password), the customer must choose their own before credit can be SPENT.
-- Internet use, reservations and everything else keep working; only spending the wallet waits for the change.
ALTER TABLE accounts ADD COLUMN pw_reset_pending INTEGER NOT NULL DEFAULT 0;
