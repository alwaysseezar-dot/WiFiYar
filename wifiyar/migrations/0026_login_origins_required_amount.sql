-- v5.9.20
-- 1) Per-router list of hosts the hotspot login form may be posted to (the router's own login address, if it differs from its management address).
ALTER TABLE routers ADD COLUMN login_origins TEXT NOT NULL DEFAULT '';
-- 2) The prepayment a reservation owed WHEN IT WAS CREATED (a later change of the deposit percentage must not change what an existing booking owes). 0 = legacy row.
ALTER TABLE reservations ADD COLUMN required_amount INTEGER NOT NULL DEFAULT 0;
-- 3) Backfill excess_amount for duplicate/late payments that were refunded before 5.9.19 introduced the column (held() must count money that arrived).
UPDATE reservations SET excess_amount=COALESCE((SELECT SUM(rf.amount) FROM reservation_refunds rf WHERE rf.reservation_id=reservations.id AND rf.reason LIKE 'پرداخت بیش از مبلغ%'),0) WHERE excess_amount=0;
