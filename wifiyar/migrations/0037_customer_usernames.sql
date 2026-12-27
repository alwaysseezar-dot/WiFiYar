-- Customer-selected usernames; legacy accounts remain nullable for an in-place, opt-in transition.
ALTER TABLE accounts ADD COLUMN username TEXT;
CREATE UNIQUE INDEX uq_accounts_username
    ON accounts(username COLLATE NOCASE)
    WHERE username IS NOT NULL AND username <> '';
