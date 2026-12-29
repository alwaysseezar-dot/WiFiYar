-- WIFIYAR:REQUIRES_FOREIGN_KEYS_OFF
-- 0040: add the separately named, full-access Developer staff role.
-- Rebuild the parent table because SQLite cannot alter an existing CHECK constraint.
-- db.migrate disables FK enforcement for this migration only and runs foreign_key_check before commit.
CREATE TABLE staff_new(
  id INTEGER PRIMARY KEY,
  username TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('owner','developer','manager','cashier','support')),
  password_hash TEXT NOT NULL,
  active INTEGER NOT NULL DEFAULT 1,
  must_change_password INTEGER NOT NULL DEFAULT 0,
  failed_attempts INTEGER NOT NULL DEFAULT 0,
  locked_until TEXT,
  branch_id INTEGER REFERENCES branches(id),
  created_at TEXT NOT NULL,
  last_login_at TEXT,
  totp_secret TEXT,
  totp_enabled INTEGER NOT NULL DEFAULT 0,
  totp_last_step INTEGER NOT NULL DEFAULT 0
);

INSERT INTO staff_new(
  id,username,name,role,password_hash,active,must_change_password,failed_attempts,
  locked_until,branch_id,created_at,last_login_at,totp_secret,totp_enabled,totp_last_step
)
SELECT
  id,username,name,role,password_hash,active,must_change_password,failed_attempts,
  locked_until,branch_id,created_at,last_login_at,totp_secret,totp_enabled,totp_last_step
FROM staff;

DROP TABLE staff;
ALTER TABLE staff_new RENAME TO staff;
