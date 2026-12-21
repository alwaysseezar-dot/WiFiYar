-- v5.9.36: indexes for the high-traffic public reservation calendar.
-- Keep the existing general-purpose indexes; these partial indexes are tailored to the live-overlap reads.
CREATE INDEX IF NOT EXISTS ix_res_active_calendar
  ON reservations(resource_id, starts_at, ends_at)
  WHERE status IN ('pending','confirmed','checked_in');
CREATE INDEX IF NOT EXISTS ix_seat_active_calendar
  ON seat_sessions(resource_id, started_at)
  WHERE status='active';
