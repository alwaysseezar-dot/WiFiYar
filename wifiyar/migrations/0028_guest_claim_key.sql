-- v5.9.31: a paid guest purchase without a phone number could be claimed by anyone who typed the buyer's MAC into the portal URL.
-- The buying browser now also holds a random key (cookie); a purchase with no phone is offered / claimed only to the browser that holds it.
ALTER TABLE guest_orders ADD COLUMN claim_key TEXT;
