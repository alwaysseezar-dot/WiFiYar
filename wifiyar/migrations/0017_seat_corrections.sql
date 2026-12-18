-- v5.7.1: seat sessions can be corrected. closed_at = WHEN the cashier pressed "leave" (ended_at is the real leaving time, which may be written by hand): the person who
-- closed a session may fix a slip in the first minutes; later only a manager may.
ALTER TABLE seat_sessions ADD COLUMN closed_at TEXT;
