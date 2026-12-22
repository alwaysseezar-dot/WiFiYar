-- v4.2: time semantics.
--  time_mode  'connected'  : time is consumed only while a device is online (router uptime counter)  [default, as in 4.0]
--             'continuous' : wall-clock countdown that starts at ACTIVATION (first connect/usage) and keeps running while offline
--  start_mode 'purchase'   : validity (expires_at) starts at purchase                                  [default, as in 4.0]
--             'first_use'  : validity starts at activation
-- Both clocks are PAUSED while the account is suspended (accounts.suspended_at) and shifted on resume.
ALTER TABLE plans ADD COLUMN time_mode TEXT NOT NULL DEFAULT 'connected' CHECK(time_mode IN ('connected','continuous'));
ALTER TABLE plans ADD COLUMN start_mode TEXT NOT NULL DEFAULT 'purchase' CHECK(start_mode IN ('purchase','first_use'));
ALTER TABLE credit_grants ADD COLUMN time_mode TEXT NOT NULL DEFAULT 'connected';
ALTER TABLE credit_grants ADD COLUMN start_mode TEXT NOT NULL DEFAULT 'purchase';
ALTER TABLE credit_grants ADD COLUMN validity_s INTEGER NOT NULL DEFAULT 0;
ALTER TABLE credit_grants ADD COLUMN activated_at TEXT;
ALTER TABLE credit_grants ADD COLUMN time_deadline TEXT;
ALTER TABLE accounts ADD COLUMN suspended_at TEXT;
UPDATE credit_grants SET validity_s=COALESCE((strftime('%s',expires_at)-strftime('%s',created_at)),0) WHERE expires_at IS NOT NULL;
