-- Store the contact number actually supplied for this booking, independently of
-- the customer's optional account phone. Legacy bookings intentionally remain NULL.
ALTER TABLE reservations ADD COLUMN contact_phone TEXT;
CREATE INDEX idx_reservations_contact_phone ON reservations(contact_phone);
