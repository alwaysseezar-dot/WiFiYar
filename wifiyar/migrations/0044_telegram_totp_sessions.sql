-- 0044: replay-protected, short-lived TOTP proof for Telegram staff sessions.
CREATE TABLE telegram_auth_sessions(
    staff_id INTEGER NOT NULL REFERENCES staff(id) ON DELETE CASCADE,
    telegram_user_id TEXT NOT NULL,
    verified_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    totp_last_step INTEGER NOT NULL,
    totp_secret_fingerprint TEXT NOT NULL,
    password_fingerprint TEXT NOT NULL,
    PRIMARY KEY(staff_id,telegram_user_id)
);
CREATE INDEX ix_telegram_auth_sessions_expiry
    ON telegram_auth_sessions(expires_at);
