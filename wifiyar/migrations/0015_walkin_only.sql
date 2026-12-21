-- v5.6: some places are only for walking in (the middle seats, the middle table): the cashier seats people there and the clock prices them, but the reservation website must not offer them.
ALTER TABLE resources ADD COLUMN walkin_only INTEGER NOT NULL DEFAULT 0;
