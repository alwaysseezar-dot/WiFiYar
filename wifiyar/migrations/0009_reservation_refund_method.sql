-- v5.3.1: reservation refunds are usually paid back IN PERSON by a manager, so record HOW (cash / card reader / transfer / gateway panel) and which cash shift carried it.
ALTER TABLE reservation_refunds ADD COLUMN method TEXT CHECK(method IN ('cash','pos','transfer','gateway'));   -- NULL = done before this version (always meant "gateway panel")
ALTER TABLE reservation_refunds ADD COLUMN shift_id INTEGER;                                                    -- set when the paying person's cash shift is closed
