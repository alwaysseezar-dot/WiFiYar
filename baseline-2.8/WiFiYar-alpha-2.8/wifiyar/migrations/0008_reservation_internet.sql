-- v5.3: internet that comes WITH a reservation: a credit grant that is only usable inside the reserved hours (valid_from .. expires_at).
ALTER TABLE credit_grants ADD COLUMN valid_from TEXT;                                           -- NULL = usable immediately (every older grant)
ALTER TABLE credit_grants ADD COLUMN reservation_id INTEGER REFERENCES reservations(id);        -- which booking this window belongs to
CREATE UNIQUE INDEX ux_grant_reservation ON credit_grants(reservation_id) WHERE reservation_id IS NOT NULL;   -- one window per booking, ever
