"""v5.9.31: a guest purchase is offered / claimed only to the browser that bought it (a typed MAC address is not a proof; the claim key is required whenever one was issued and the phone number is only a second factor); old unread notifications are purged."""
import unittest
from datetime import timedelta
from tests.test_guest_internet import Base, MAC, IP, MAC2, IP2
from wifiyar import util
from wifiyar.services import guest as guest_svc


class TestClaimKey(Base):
    def setUp(self):
        super().setUp()
        o = self.e.client()
        o.staff_login("own")
        o.jpost("/api/v1/settings", {"guest_phone_required": False}, method="put")      # a purchase with NO phone on record

    def paid(self):
        self.assertEqual(self.buy(phone="").status_code, 303)
        a = self.e.gw.last_authority()
        self.e.gw.pay(a)
        self.e.clock.advance(240)
        self.e.worker.tick(force=True)

    def test_the_buying_browser_gets_a_key_and_the_order_records_it(self):
        r = self.buy(phone="")
        self.assertIn("wy_gk=", ";".join(r.headers.getlist("Set-Cookie")))
        row = self.one("SELECT * FROM guest_orders")
        raw_key = guest_svc.claim_key_for_cookie(self.e.cfg, row)
        self.assertRegex(raw_key, r"^[0-9a-f]{24}$")
        self.assertTrue(row["claim_key"].startswith("v2."), "new claim keys are fingerprinted and encrypted at rest")
        self.assertNotIn(raw_key, row["claim_key"], "the raw bearer capability is not stored in SQLite")
        self.assertEqual(
            guest_svc.pending_for_device(self.e.conn, util.norm_mac(MAC), [raw_key])["order_id"],
            row["order_id"]
        )
        self.assertIsNone(
            guest_svc.pending_for_device(self.e.conn, util.norm_mac(MAC), [row["claim_key"]]),
            "the database representation itself is not a browser capability"
        )

    def test_the_buying_browser_still_claims_without_a_phone(self):
        self.paid()
        self.assertIn("/portal/internet/claim", self.w.get("/portal/").get_data(as_text=True))
        self.w.post("/portal/internet/claim", {}, page="/portal/")
        self.assertIsNotNone(self.voucher())

    def test_another_browser_with_the_same_mac_gets_nothing(self):
        self.paid()
        thief = self.e.client()
        thief.portal_entry(mac=MAC, ip=IP)      # the victim's MAC typed into the entry URL
        self.assertNotIn("/portal/internet/claim", thief.get("/portal/").get_data(as_text=True))
        thief.post("/portal/internet/claim", {}, page="/portal/")
        self.assertIsNone(self.voucher())

    def test_a_wrong_or_forged_key_gives_nothing(self):
        self.paid()
        row = self.one("SELECT * FROM guest_orders")
        self.assertIsNone(guest_svc.pending_for_device(self.e.conn, util.norm_mac(MAC), ["0" * 24]))
        self.assertIsNone(guest_svc.pending_for_device(self.e.conn, util.norm_mac(MAC), ["' OR 1=1 --"]))
        self.assertIsNone(guest_svc.pending_for_device(self.e.conn, util.norm_mac(MAC), []))
        raw_key = guest_svc.claim_key_for_cookie(self.e.cfg, row)
        self.assertEqual(
            guest_svc.pending_for_device(self.e.conn, util.norm_mac(MAC), [raw_key])["order_id"],
            row["order_id"]
        )

    def test_the_same_key_on_another_mac_is_not_enough(self):
        self.paid()
        row = self.one("SELECT * FROM guest_orders")
        key = guest_svc.claim_key_for_cookie(self.e.cfg, row)
        self.assertIsNone(guest_svc.pending_for_device(self.e.conn, util.norm_mac(MAC2), [key]))

    def test_legacy_plaintext_claim_keys_remain_usable(self):
        self.buy(phone="")
        row = self.one("SELECT * FROM guest_orders")
        raw = guest_svc.claim_key_for_cookie(self.e.cfg, row)
        self.e.conn.execute("UPDATE guest_orders SET claim_key=? WHERE order_id=?", (raw, row["order_id"]))
        legacy = self.one("SELECT * FROM guest_orders")
        self.assertEqual(guest_svc.claim_key_for_cookie(self.e.cfg, legacy), raw)
        self.assertEqual(
            guest_svc.pending_for_device(self.e.conn, util.norm_mac(MAC), [raw])["order_id"],
            legacy["order_id"]
        )

    def test_cookie_parsing_drops_junk_and_keeps_the_last_three(self):
        ks = [guest_svc.new_key() for _ in range(5)]
        self.assertEqual(guest_svc.keys_from_cookie(",".join(ks)), ks[-3:])
        self.assertEqual(guest_svc.keys_from_cookie("abc,,<script>," + ks[0]), [ks[0]])
        self.assertEqual(guest_svc.keys_from_cookie(None), [])


class TestPhoneStillWorks(Base):
    def test_with_a_phone_on_record_another_browser_still_needs_the_claim_key(self):
        # DELIBERATE behavior change (security fix): this used to assert that typing the phone
        # number from ANY browser presenting the same MAC claimed the purchase — but the MAC
        # is visible on open Wi-Fi (and plantable via the entry URL) and phone numbers are
        # often known, so MAC+phone amounted to theft. With a claim key issued, only the
        # buying browser (cookie) can claim; the phone stays a second factor at claim time.
        self.buy()
        a = self.e.gw.last_authority()
        self.e.gw.pay(a)
        self.e.clock.advance(240)
        self.e.worker.tick(force=True)
        other = self.e.client()
        other.portal_entry(mac=MAC, ip=IP)
        self.assertNotIn("خرید شما انجام شده است", other.get("/portal/").get_data(as_text=True))
        other.post("/portal/internet/claim", {"phone": "09121234567"}, page="/portal/")
        self.assertIsNone(self.voucher(), "MAC + phone alone must not claim the purchase")
        self.w.post("/portal/internet/claim", {"phone": "09121234567"}, page="/portal/")
        self.assertIsNotNone(self.voucher(), "the buying browser claims with key + phone")


class TestNotificationRetention(Base):
    def test_old_unread_notifications_are_purged_but_recent_ones_stay(self):
        c = self.e.conn
        aid = c.execute(
            "INSERT INTO accounts(kind,name,status,created_at) VALUES('voucher','x','active',?)",
            (util.iso(),)
        ).lastrowid
        old, new = util.iso(util.now() - timedelta(days=100)), util.iso(util.now() - timedelta(days=10))
        for dk, ts in (("o", old), ("n", new)):
            c.execute(
                "INSERT INTO notifications(account_id,kind,message,dedupe_key,created_at) VALUES(?,?,?,?,?)",
                (aid, "k", "m", dk, ts)
            )
        self.e.clock.advance(2 * 3600)      # the clean-up runs hourly
        self.e.worker.tick(force=True)
        self.assertEqual([r["dedupe_key"] for r in c.execute("SELECT dedupe_key FROM notifications")], ["n"])


if __name__ == "__main__":
    unittest.main()
