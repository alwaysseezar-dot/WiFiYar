-- Give older active rows a stable fallback identity before deduplicating them.
UPDATE sessions
SET router_session_id='fallback:' || hs_user || ':' || COALESCE(mac, '')
WHERE ended_at IS NULL AND router_session_id IS NULL;

-- Preserve one open row per RouterOS active-session identity.
-- Older releases could create duplicates when two poll workers read before either acquired the write lock.
UPDATE sessions
SET ended_at=COALESCE(ended_at, started_at),
    end_reason=COALESCE(end_reason, 'duplicate_recovered')
WHERE ended_at IS NULL
  AND router_session_id IS NOT NULL
  AND id NOT IN (
      SELECT MIN(id)
      FROM sessions
      WHERE ended_at IS NULL
        AND router_session_id IS NOT NULL
      GROUP BY router_id, router_session_id, COALESCE(mac, '')
  );

CREATE UNIQUE INDEX ux_sessions_open_router_identity
ON sessions(router_id, router_session_id, COALESCE(mac, ''))
WHERE ended_at IS NULL AND router_session_id IS NOT NULL;
