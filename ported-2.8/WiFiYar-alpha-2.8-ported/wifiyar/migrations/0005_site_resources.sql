-- v5.1: what the website's floor plan needs.
ALTER TABLE resources ADD COLUMN code TEXT;                         -- stable key for map pins (r1..r6, event); unique when set
CREATE UNIQUE INDEX ux_resources_code ON resources(code) WHERE code IS NOT NULL;
ALTER TABLE resources ADD COLUMN peak_price_per_hour INTEGER;       -- NULL = no peak pricing for this space
ALTER TABLE resources ADD COLUMN peak_from TEXT;                    -- 'HH:MM' local; may wrap past midnight (22:00 -> 02:00)
ALTER TABLE resources ADD COLUMN peak_to TEXT;
ALTER TABLE resources ADD COLUMN whole_only INTEGER NOT NULL DEFAULT 0;      -- the space is booked as ONE unit (event table): occupies full capacity, flat price
ALTER TABLE resources ADD COLUMN needs_approval INTEGER NOT NULL DEFAULT 0;  -- never auto-confirmed, even when auto_confirm is on
