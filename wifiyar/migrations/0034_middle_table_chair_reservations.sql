-- Alpha 4: reserve the 13 numbered chairs on table 7 independently.
CREATE TABLE IF NOT EXISTS reservation_seats (
    reservation_id INTEGER NOT NULL REFERENCES reservations(id) ON DELETE CASCADE,
    seat_no INTEGER NOT NULL CHECK (seat_no BETWEEN 1 AND 13),
    created_at TEXT NOT NULL,
    PRIMARY KEY (reservation_id, seat_no)
);
CREATE INDEX IF NOT EXISTS ix_reservation_seats_no ON reservation_seats(seat_no, reservation_id);

-- Table 7 is now booked by named chairs rather than as one indivisible unit.
UPDATE resources SET capacity=13, whole_only=0 WHERE code='s7';
-- Keep the existing in-person accounting resources in sync with the real 13-chair table.
UPDATE resources SET capacity=13 WHERE code IN ('mid-seat','mid-table') AND capacity=10;
-- Set the café reservation hours to the current operating window.
UPDATE settings SET value='10:00' WHERE key='open_time';
UPDATE settings SET value='22:30' WHERE key='close_time';
