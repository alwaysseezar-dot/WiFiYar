"""Domain events -> webhook outbox (written in the same transaction as the business change)."""
import json, secrets
from .. import util

def emit(conn, event_type, payload):
    """Queue an event in the webhook outbox for every active endpoint subscribed to `event_type` ('*' means
    all), under one shared event id."""
    eid = "evt_" + secrets.token_hex(8)
    now = util.iso()
    for ep in conn.execute("SELECT * FROM webhook_endpoints WHERE active=1").fetchall():
        evs = ep["events"]
        if evs != "*" and event_type not in evs.split(","):
            continue
        conn.execute("INSERT INTO webhook_outbox(endpoint_id,event_id,event_type,payload,next_attempt_at,created_at) VALUES(?,?,?,?,?,?)",
                     (ep["id"], eid, event_type,
                      json.dumps({"id": eid, "type": event_type, "created_at": now, "data": payload}, ensure_ascii=False),
                      now, now))
    return eid
