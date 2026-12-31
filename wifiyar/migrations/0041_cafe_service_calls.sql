-- 0041: public Cafe Pi service-call requests for the on-site waiter workflow.
-- Requests are linked to a public booking resource and completed by queue-authorized staff.
CREATE TABLE cafe_service_calls (
    id INTEGER PRIMARY KEY,
    public_id TEXT NOT NULL UNIQUE,
    resource_id INTEGER NOT NULL REFERENCES resources(id) ON DELETE RESTRICT,
    note TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','completed')),
    device_id TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    request_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    completed_at TEXT,
    completed_by INTEGER REFERENCES staff(id)
);
CREATE UNIQUE INDEX ux_cafe_service_calls_device_idem
    ON cafe_service_calls(device_id, idempotency_key);
CREATE INDEX ix_cafe_service_calls_status_created
    ON cafe_service_calls(status, created_at DESC);
