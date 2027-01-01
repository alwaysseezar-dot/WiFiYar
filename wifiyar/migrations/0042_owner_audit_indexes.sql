-- 0042: indexed canonical phone lookups for account identity and public reservation throttles.
-- wifiyar_norm_phone is registered as a deterministic SQLite function by wifiyar.db.connect.
CREATE INDEX ix_accounts_phone_norm
    ON accounts(wifiyar_norm_phone(phone))
    WHERE phone IS NOT NULL AND phone<>'';

CREATE INDEX ix_reservations_site_contact_phone_norm
    ON reservations(wifiyar_norm_phone(contact_phone), created_at)
    WHERE source='site' AND contact_phone IS NOT NULL AND contact_phone<>'';

CREATE INDEX ix_reservations_site_legacy_account_created
    ON reservations(account_id, created_at)
    WHERE source='site' AND (contact_phone IS NULL OR contact_phone='');

CREATE INDEX ix_reservations_pending_contact_phone_norm
    ON reservations(wifiyar_norm_phone(contact_phone))
    WHERE status='pending' AND contact_phone IS NOT NULL AND contact_phone<>'';

CREATE INDEX ix_reservations_pending_legacy_account
    ON reservations(account_id)
    WHERE status='pending' AND (contact_phone IS NULL OR contact_phone='');
