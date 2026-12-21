-- v5.9.11: "is this device online?" asks sessions by device_id, which had no index (the device list scanned the whole table once per device).
CREATE INDEX IF NOT EXISTS ix_sessions_device ON sessions(device_id, ended_at);
