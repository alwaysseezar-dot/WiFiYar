-- 0039: reservation contact details belong to the booking, not the optional customer-account profile.
-- Preserve old behavior by backfilling existing bookings from their account's current phone.
ALTER TABLE reservations ADD COLUMN contact_phone TEXT;

UPDATE reservations
SET contact_phone = (
    SELECT NULLIF(TRIM(accounts.phone), '')
    FROM accounts
    WHERE accounts.id = reservations.account_id
);

CREATE INDEX ix_reservation_contact_phone_created
    ON reservations(contact_phone, created_at);
