-- v5.8.2: finished hotspot users are removed from the router after a while (the DB rows stay, so reports are unchanged).
-- disabled_since = when the router user was first seen disabled (no usable credit); state 'purged' = user no longer exists on the router.
ALTER TABLE router_accounts ADD COLUMN disabled_since TEXT;
