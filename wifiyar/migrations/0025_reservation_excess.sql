-- Money that arrived beyond a reservation's price (duplicate / late payments). It is refunded through refunded_amount, so held() must count it as received.
ALTER TABLE reservations ADD COLUMN excess_amount INTEGER NOT NULL DEFAULT 0;
