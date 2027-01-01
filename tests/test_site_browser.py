"""The website in a REAL browser (Chromium) against the live API on a DIFFERENT origin: calendar, slot grid, server-side prices, online payment round-trip,
accounts, cancellation, safety. Skipped automatically when Playwright/Chromium is not installed."""
import os, re, socket, threading, unittest
from datetime import datetime, timedelta, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from zoneinfo import ZoneInfo
from werkzeug.serving import make_server
try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as _p:
        _p.chromium.launch().close()
    HAVE = True
except Exception:
    HAVE = False
from tests.support.browser_helpers import BrowserHelpers
from tests.support.web import WebEnv
from tests.support.fake_telegram import FakeTelegram
from wifiyar import cli, settings, util

SITE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "site", "pi-cafe-reservation"
)
TZ = ZoneInfo("Asia/Tehran")
# Fixed future time: backend and browser must agree so a slot cannot become "past" mid-test.
TEST_NOW = datetime(2035, 6, 15, 8, 0, 0, tzinfo=timezone.utc)
def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p

@unittest.skipUnless(HAVE, "Playwright/Chromium not available")
class TestSiteInBrowser(BrowserHelpers, unittest.TestCase):
    def pick(self, p, code, start, end_last_slot):
        """Scroll selected public-site slots instantly so the sticky grid can be clicked reliably."""
        for hhmm in (start, end_last_slot):
            selector = self.slot(code, hhmm)
            p.eval_on_selector(
                selector,
                "e => e.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'})"
            )
            p.click(selector)

    @classmethod
    def setUpClass(cls):
        cls.tg = FakeTelegram()
        cls.site_port, cls.api_port = free_port(), free_port()
        cls.origin = f"http://127.0.0.1:{cls.site_port}"
        cls.e = WebEnv(
            gateway=True,
            SITE_ORIGINS=cls.origin,
            TELEGRAM_TOKEN="TKN",
            TELEGRAM_CHAT_IDS="-1001",
            TELEGRAM_API_BASE=cls.tg.url
        )
        cls.e.clock.t = TEST_NOW
        cli.seed_pi_cafe(cls.e.conn)
        cls.e.worker.gateway = cls.e.gateway
        cls.api = make_server("127.0.0.1", cls.api_port, cls.e.app, threaded=True)
        threading.Thread(target=cls.api.serve_forever, daemon=True).start()
        cls.api_base = f"http://127.0.0.1:{cls.api_port}"
        class H(SimpleHTTPRequestHandler):
            def __init__(s, *a, **k):
                super().__init__(*a, directory=SITE, **k)
            def log_message(s, *a):
                pass
            def do_GET(s):
                if s.path.startswith("/config.js"):
                    b = f'window.CAFE_CONFIG={{API_BASE:"{cls.api_base}/api/v1",ADMIN_URL:"http://127.0.0.1:1/admin/"}};'.encode()
                    s.send_response(200)
                    s.send_header("Content-Type", "application/javascript")
                    s.send_header("Content-Length", str(len(b)))
                    s.end_headers()
                    s.wfile.write(b)
                    return
                super().do_GET()
        cls.static = ThreadingHTTPServer(("127.0.0.1", cls.site_port), H)
        threading.Thread(target=cls.static.serve_forever, daemon=True).start()
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()
    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.static.shutdown()
        cls.static.server_close()
        cls.api.shutdown()
        cls.api.server_close()
        cls.e.close()
        cls.tg.close()
    def setUp(self):
        self.reset_state()
        self.e.conn.execute("UPDATE resources SET name=REPLACE(name,'<','') WHERE 0")
        self.page = self.browser.new_page(viewport={"width": 1100, "height": 900})
        # Freeze browser Date before any navigation; backend util.now() uses the same TEST_NOW.
        self.page.clock.set_fixed_time(TEST_NOW)
        self.errors = []
        self._failed = []
        self.page.on("request", lambda r: self._failed.append(r.url))
        self.page.on("pageerror", lambda x: self.errors.append(str(x)))
        self.page.on("dialog", lambda d: d.accept())
        self.page.route(
            "https://pay.example/**", lambda r: r.fulfill(body="<h1>gateway</h1>", content_type="text/html")
        )
    def tearDown(self):
        self.page.close()
        self.assertEqual(self.errors, [], "no JavaScript errors")
    _n = [0]
    def phone(self):
        TestSiteInBrowser._n[0] += 1
        return f"0919{TestSiteInBrowser._n[0]:07d}"
    def failed_bank(self):
        return [u for u in getattr(self, "_failed", []) if u.startswith("https://pay.example/")]
    def test_calendar_grid_and_prices_come_from_the_café_system(self):
        d = self.tomorrow()
        p = self.open(d)
        self.assertGreaterEqual(p.locator(".dchip").count(), 8)
        self.assertEqual(p.locator("#grid .rname").count(), 7)
        self.assertEqual(p.locator("#pins .pin").count(), 7, "pins come from the café's map data")
        t18 = p.get_attribute(self.slot("s6", "18:00"), "title")
        t10 = p.get_attribute(self.slot("s6", "10:00"), "title")
        self.assertIn("۳۵۰٬۰۰۰", t18)
        self.assertIn("۲۵۰٬۰۰۰", t10)
        self.assertIn("hi", p.get_attribute(self.slot("s6", "18:00"), "class"))
        self.assertNotIn("hi", p.get_attribute(self.slot("s6", "10:00"), "class"))
        self.assertIn("۲۵۰٬۰۰۰", p.inner_text("#cards"))
        self.assertIn("ساعت", p.inner_text("#rules"))
        self.e.conn.execute("UPDATE resources SET price_per_hour=260000 WHERE code='s6'")
        p = self.open(d)
        self.assertIn(
            "۲۶۰٬۰۰۰",
            p.get_attribute(self.slot("s6", "10:00"), "title"),
            "a price edited in the panel shows up"
        )

    def test_selecting_a_range_shows_the_server_price_and_blocks_taken_slots(self):
        d = self.tomorrow()
        aid = self.e.customer(self.phone())
        from wifiyar.services import reservations as resv
        resv.create(
            self.e.conn,
            self.e.cfg,
            account_id=aid,
            resource_id="s5",
            start=f"{d}T12:00",
            hours=2,
            source="cashier"
        )
        p = self.open(d)
        self.assertIn("taken", p.get_attribute(self.slot("s5", "12:30"), "class"))
        self.assertTrue(p.is_disabled(self.slot("s5", "12:30")))
        self.pick(p, "s6", "18:00", "23:59".replace("23:59", "19:30"))
        p.wait_for_function("!document.getElementById('sumGo').disabled")
        self.assertIn("۷۰۰٬۰۰۰", p.inner_text("#sumPrice"), "the authoritative server quote")
        self.assertIn("۲۰:۰۰", p.inner_text("#sumSub"))
        p.click("#sumClear")
        self.assertTrue(p.is_hidden("#summary"))
        p.click(self.slot("s5", "11:30"))
        self.assertIn(
            "برای این ساعت", p.inner_text("#apiError"), "11:30 needs 12:00 too, which is taken -> refused"
        )
        self.assertTrue(p.is_hidden("#summary"))
        p.click(self.slot("s5", "10:00"))
        p.wait_for_selector("#summary:not([hidden])")
        p.click(self.slot("s5", "14:00"))
        p.wait_for_function("document.getElementById('apiError').textContent.includes('بین این ساعت')")
        self.assertIn(
            "۱۱:۰۰",
            p.inner_text("#sumSub"),
            "selection stays 10:00-11:00; it cannot stretch across the taken block"
        )

    def test_middle_table_has_separate_price_paths_and_live_chair_count(self):
        settings.set_many(self.e.conn, {"chair_booking_enabled": 1})
        d = self.tomorrow()
        p = self.open(d)
        p.click('.pin[data-code="s7"]')
        p.wait_for_selector('#sheet [data-t="16"]')
        p.click('#sheet [data-t="16"]')  # 18:00 on the café clock
        p.wait_for_function(
            "document.getElementById('sheetChairPrice') && "
            "document.getElementById('sheetChairPrice').textContent.includes('۶۰٬۰۰۰') && "
            "document.getElementById('sheetWholePrice').textContent.includes('۲٬۲۰۰٬۰۰۰')"
        )
        self.assertIn("رزرو صندلی", p.inner_text("#sheet"))
        self.assertIn("رزرو کل میز", p.inner_text("#sheet"))

        p.click('#sheet [data-mode="chairs"]')
        self.assertIn("۰ از ۱۳", p.inner_text("#sheetChairCount"))
        p.click('#sheet [data-c="1"]')
        p.click('#sheet [data-c="2"]')
        self.assertIn("۲ از ۱۳", p.inner_text("#sheetChairCount"))
        self.assertIn("ادامه با ۲ صندلی", p.inner_text('#sheet [data-next]'))
        p.click('#sheet [data-next]')
        p.wait_for_selector("#modal", state="visible")
        p.wait_for_function("document.getElementById('total').textContent.includes('۱۲۰٬۰۰۰')")
        self.assertIn("۲ نفر", p.inner_text("#payNote"))

        p.click("#closeBtn")
        p.click("#sumClear")
        p.click('.pin[data-code="s7"]')
        p.wait_for_selector('#sheet [data-t="16"]')
        p.click('#sheet [data-t="16"]')
        p.wait_for_function(
            "document.getElementById('sheetWholePrice') && "
            "document.getElementById('sheetWholePrice').textContent.includes('۲٬۲۰۰٬۰۰۰')"
        )
        p.click('#sheet [data-mode="whole"]')
        p.wait_for_selector("#modal", state="visible")
        p.wait_for_function("document.getElementById('total').textContent.includes('۲٬۲۰۰٬۰۰۰')")

    def test_middle_table_shows_only_whole_table_when_chair_sales_are_disabled(self):
        settings.set_many(self.e.conn, {"chair_booking_enabled": 0})
        d = self.tomorrow()
        p = self.open(d)
        p.click('.pin[data-code="s7"]')
        p.wait_for_selector('#sheet [data-t="16"]')
        p.click('#sheet [data-t="16"]')
        p.wait_for_function(
            "document.querySelector('#sheet [data-mode=whole]') && "
            "document.getElementById('sheetWholePrice').textContent.includes('۲٬۲۰۰٬۰۰۰')"
        )
        self.assertEqual(p.locator('#sheet [data-mode="chairs"]').count(), 0)
        p.click('#sheet [data-mode="whole"]')
        p.wait_for_selector("#modal", state="visible")
        self.assertIn("۱۳ نفر", p.inner_text("#payNote"))

    def test_pin_status_colours_and_pin_click_highlights_the_row(self):
        d = self.tomorrow()
        aid = self.e.customer(self.phone())
        from wifiyar.services import reservations as resv
        for st, h in ((f"{d}T10:00", 6), (f"{d}T16:00", 6.5)):
            resv.create(
                self.e.conn, self.e.cfg, account_id=aid, resource_id="s5", start=st, hours=h, source="cashier"
            )
        resv.create(
            self.e.conn,
            self.e.cfg,
            account_id=aid,
            resource_id="s1",
            start=f"{d}T10:00",
            hours=2,
            source="cashier"
        )
        p = self.open(d)
        p.wait_for_selector('.pin[data-code="s5"].full')
        self.assertIn("partial", p.get_attribute('.pin[data-code="s1"]', "class"))
        self.assertNotIn("full", p.get_attribute('.pin[data-code="s6"]', "class"))
        p.click('.pin[data-code="s6"]')      # a tap on the map opens the stepped picker for that space
        p.wait_for_selector("#sheet [data-t]")

    def test_full_online_payment_round_trip_back_to_the_site(self):
        d = self.tomorrow()
        p = self.open(d)
        self.pick(p, "s6", "18:00", "19:30")
        p.wait_for_function("document.getElementById('sumPrice').textContent.includes('۷۰۰٬۰۰۰')")
        p.click("#sumGo")
        p.wait_for_selector("#modal", state="visible")
        self.assertIn("پرداخت", p.inner_text("#payNote"))
        self.assertEqual(p.inner_text("#submitBtn"), "پرداخت و رزرو")
        p.wait_for_function("document.getElementById('total').textContent.includes('۷۰۰٬۰۰۰')")
        self.fill_guest(p, "سارا احمدی", "09121234567", "جلسه")
        self.submit_and_reach_the_bank(p)
        r = self.row()
        self.assertEqual((r["status"], r["awaiting_payment"], r["amount"]), ("pending", 1, 700000))
        authority = urlparse(p.url).path.rsplit("/", 1)[-1]
        self.e.worker.fast_tick()
        self.assertEqual(self.tg.sent(), [], "staff not notified until paid")
        self.complete_zarinpal_ok(p, authority)
        p.wait_for_selector("#payBanner:not([hidden])")
        self.assertIn("پرداخت انجام شد", p.inner_text("#payBanner"))
        p.wait_for_selector("#trackResult .badge.s-confirmed")
        self.assertIn("پرداخت‌شده", p.inner_text("#trackResult"))
        r = self.row()
        self.assertEqual((r["status"], r["paid_amount"], r["note"]), ("confirmed", 700000, "جلسه"))
        self.e.worker.fast_tick()
        self.assertTrue(any("پرداخت‌شده آنلاین" in m["text"] for m in self.tg.sent()))
        p.reload()
        p.wait_for_selector("#mine .badge.s-confirmed")
        p.click(f'.dchip[data-date="{d}"]')
        p.wait_for_selector(f'#grid[data-date="{d}"] .slot')
        self.assertIn(
            "taken",
            p.get_attribute(self.slot("s6", "18:30"), "class"),
            "the paid booking blocks the slot for everyone"
        )

    def test_abandoned_payment_can_be_retried_from_my_reservations(self):
        d = self.tomorrow()
        phone_b = self.phone()
        self.e.customer(phone_b)
        p = self.page
        p.add_init_script("""
            (() => {
                if (window !== window.top) return;
                const nativeFetch = window.fetch.bind(window);
                window.fetch = async function(input, init) {
                    const url = typeof input === "string" ? input : input.url;
                    const method = String((init && init.method) || "GET").toUpperCase();
                    const response = await nativeFetch(input, init);
                    if (method === "POST" && url.includes("/api/v1/public/reservations/") &&
                        url.endsWith("/pay") && !sessionStorage.getItem("wifiyar-late-pay-held")) {
                        sessionStorage.setItem("wifiyar-late-pay-held", "1");
                        window.__wifiyarLatePayHeld = true;
                        await new Promise(resolve => { window.__wifiyarLatePayRelease = resolve; });
                    }
                    return response;
                };
            })();
        """)
        p = self.open(d)
        self.pick(p, "s6", "10:00", "10:30")
        p.click("#sumGo")
        p.wait_for_function("document.getElementById('total').textContent.includes('٬')")
        p.fill("#customer", "علی")
        p.fill("#phone", "09127776655")
        self.submit_and_reach_the_bank(p)
        authority = urlparse(p.url).path.rsplit("/", 1)[-1]
        self.abandon_at_the_bank(p, authority)
        p.wait_for_selector("#payBanner:not([hidden])")
        self.assertIn("انجام نشد", p.inner_text("#payBanner"))
        p.wait_for_selector("#trackResult [data-pay]")
        p.click("#trackResult [data-pay]")
        p.wait_for_function("window.__wifiyarLatePayHeld === true", timeout=15000)

        # The gateway request has started, but the visitor signs into another account
        # before its response can redirect the browser.
        p.click("#accountBtn")
        p.fill("#aUsername", phone_b)
        p.fill("#aPass", "customer-pass-1")
        p.click("#acctSubmit")
        p.wait_for_function("document.getElementById('whoName').textContent === 'Ali'")
        p.wait_for_function("document.getElementById('mine').textContent.includes('هنوز رزروی ندارید')")
        p.evaluate("window.__wifiyarLatePayRelease()")
        p.wait_for_timeout(800)
        self.assertTrue(p.url.startswith(self.origin))
        self.assertEqual(p.inner_text("#whoName"), "Ali")
        self.assertIn("هنوز رزروی ندارید", p.inner_text("#mine"))
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) n FROM reservations").fetchone()["n"], 1)

    def test_rules_notice_is_confined_to_legal_section_and_ticket_is_created(self):
        legal_page = self.browser.new_page()
        legal_page.goto(self.origin + "/terms.html")
        legal_page.wait_for_selector(".terms-card")
        legal_text = legal_page.locator(".terms-card").inner_text()
        self.assertIn("۷ روز کاری", legal_text)
        self.assertIn("رزرو تا ۷ روز بدون جریمه قابل لغو است", legal_text)
        self.assertIn("شماره تلفن کافه پای", legal_text)
        self.assertNotIn("از تاریخ ثبت رزرو", legal_text)
        self.assertIn("لغو و بازپرداخت", legal_text)
        self.assertIn("روش بازپرداخت", legal_text)
        legal_page.close()

        d = self.tomorrow()
        p = self.open(d)
        self.pick(p, "s6", "18:00", "19:30")
        p.click("#sumGo")
        p.wait_for_selector("#modal", state="visible")
        note = p.inner_text("#payNote")
        self.assertNotIn("لغو رایگان", note)
        self.assertNotIn("۷ روز بدون جریمه", note)
        self.assertNotIn("شماره تلفن کافه پای", note)
        self.assertNotIn("حضوری", note, "refund instructions are confined to the legal notice")
        self.assertNotIn("برگردانده می‌شود", note)
        p.wait_for_function("document.getElementById('total').textContent.includes('٬')")
        p.fill("#customer", "سارا")
        p.fill("#phone", "09121234567")
        self.submit_and_reach_the_bank(p)
        authority = urlparse(p.url).path.rsplit("/", 1)[-1]
        self.complete_zarinpal_ok(p, authority)
        p.wait_for_selector("#trackResult .ticketcard")
        code = self.row()["public_id"]
        t = p.inner_text("#trackResult .ticketcard")
        self.assertIn(code, t)
        self.assertNotIn("اینترنت همراه رزرو", t, "seating and rooms sell no internet by default")
        self.assertNotIn("لغو رایگان", t)
        self.assertNotIn("۷ روز بدون جریمه", t)
        self.assertNotIn("شماره تلفن کافه پای", t)
        self.assertNotIn("حضوری", t, "tickets must not repeat legal cancellation/refund terms")
        self.assertNotIn("برمی‌گردد", t)
        self.assertIn("پرداخت‌شده", t)
        with p.expect_download() as dl:
            p.click("#trackResult [data-ics]")
        ics = open(dl.value.path(), encoding="utf-8").read()
        self.assertIn("BEGIN:VEVENT", ics)
        self.assertIn(code, ics)
        self.assertRegex(ics, r"DTSTART:\d{8}T\d{6}Z")
        self.assertTrue(dl.value.suggested_filename.endswith(".ics"))
        p.reload()
        p.wait_for_selector("#mine [data-ticket]")
        p.click("#mine [data-ticket]")
        p.wait_for_selector("#trackResult .ticketcard")
        self.assertIn(
            code,
            p.inner_text("#trackResult .ticketcard"),
            "the ticket can be reopened from 'my reservations'"
        )

    def test_optional_prepayment_button_uses_server_payable_state(self):
        """An optional deposit is payable without an active payment hold; cancellation removes that action."""
        from wifiyar import settings
        from wifiyar.services import reservations as resv

        previous = settings.get_all(self.e.conn)
        try:
            settings.set_many(self.e.conn, {"prepay_mode": 1, "deposit_percent": 50})
            phone = self.phone()
            account_id = self.e.customer(phone)
            day = self.tomorrow()
            booking, created = resv.create(
                self.e.conn,
                self.e.cfg,
                account_id=account_id,
                resource_id="s6",
                start=f"{day}T10:00",
                hours=1,
                source="site"
            )
            self.assertTrue(created)
            self.assertFalse(booking["awaiting_payment"])

            p = self.open(day)
            self.ui_login(p, phone)
            row = f'#mine [data-reservation-id="{booking["public_id"]}"]'
            p.wait_for_selector(row + " [data-pay]")
            self.assertEqual(
                p.locator(row + " .cd").count(),
                0,
                "an optional payment has no mandatory-payment countdown"
            )

            p.click(row + " [data-cancel]")
            p.wait_for_selector(row + " .badge.s-cancelled")
            self.assertEqual(
                p.locator(row + " [data-pay]").count(),
                0,
                "the server no longer marks a cancelled reservation as payable"
            )
        finally:
            settings.set_many(
                self.e.conn,
                {
                    "prepay_mode": previous["prepay_mode"],
                    "deposit_percent": previous["deposit_percent"]
                }
            )

    def test_unpaid_booking_shows_a_live_countdown(self):
        d = self.tomorrow()
        p = self.open(d)
        self.pick(p, "s6", "10:00", "10:30")
        p.click("#sumGo")
        p.wait_for_function("document.getElementById('total').textContent.includes('٬')")
        p.fill("#customer", "علی")
        p.fill("#phone", "09127776655")
        self.submit_and_reach_the_bank(p)
        authority = urlparse(p.url).path.rsplit("/", 1)[-1]
        self.abandon_at_the_bank(p, authority)
        p.wait_for_selector("#trackResult .cd")
        p.wait_for_function(
            "document.querySelector('#trackResult .cd').textContent.startsWith('مهلت پرداخت:')"
        )
        first = p.inner_text("#trackResult .cd")
        # The page clock is fixed for deterministic slot selection. Advance it explicitly here
        # so this test still verifies that the payment countdown updates as time moves.
        self.page.clock.set_fixed_time(TEST_NOW + timedelta(seconds=2))
        p.wait_for_function(
            "previous => document.querySelector('#trackResult .cd').textContent !== previous",
            arg=first
        )
        self.assertNotEqual(first, p.inner_text("#trackResult .cd"), "the countdown ticks every second")

    def test_register_login_my_reservations_and_cancel(self):
        d = self.tomorrow()
        booking_phone = "09125550124"
        self.e.conn.execute("DELETE FROM accounts WHERE phone='09125550123'")
        self.e.conn.execute(
            "INSERT OR REPLACE INTO settings(key,value,updated_at) VALUES('prepay_mode','0','t')"
        )
        p = self.open(d)
        p.click("#accountBtn")
        p.click("#tabReg")
        p.fill("#aUsername", "maryam-register")
        p.fill("#aName", "مریم")
        p.fill("#aPhone", "09125550123")
        p.fill("#aPass", "customer-pass-1")
        p.click("#acctSubmit")
        p.wait_for_function("document.getElementById('whoName').textContent==='مریم'")
        self.pick(p, "s4", "14:00", "14:30")
        p.click("#sumGo")
        self.assertEqual(p.input_value("#customer"), "مریم")
        self.assertEqual(p.input_value("#phone"), "09125550123")
        # A booking can use a separate contact number without mutating the account profile.
        p.fill("#phone", booking_phone)
        self.assertEqual(p.inner_text("#submitBtn"), "ثبت رزرو")
        p.wait_for_function("document.getElementById('total').textContent.includes('٬')")
        p.click("#submitBtn")
        p.wait_for_function("document.getElementById('toast').textContent.includes('rsv_')")
        r = self.row()
        self.assertEqual((r["status"], r["source"], r["awaiting_payment"]), ("pending", "site", 0))
        self.assertEqual(r["contact_phone"], booking_phone)
        profile = self.e.conn.execute(
            "SELECT phone FROM accounts WHERE id=?", (r["account_id"],)
        ).fetchone()
        self.assertEqual(profile["phone"], "09125550123")
        p.reload()
        p.wait_for_selector("#mine .badge")
        self.assertIn("حساب شما", p.inner_text("#mine"))
        self.assertEqual(
            p.locator("#mine button[data-cancel]").get_attribute("data-phone"),
            booking_phone,
            "customer booking history actions must use the reservation's saved contact phone"
        )
        p.click("#mine [data-cancel]")
        p.wait_for_selector("#mine .badge.s-cancelled")
        self.assertEqual(self.row()["status"], "cancelled")
        p.click("#accountBtn")
        p.wait_for_function("document.getElementById('whoName').textContent===''")
        self.assertIsNone(p.evaluate("localStorage.getItem('piCafeToken')"))
        self.e.conn.execute("DELETE FROM settings WHERE key='prepay_mode'")

    def ui_login(self, p, phone):
        """Sign in through the account window, like a visitor."""
        p.click("#accountBtn")
        p.fill("#aUsername", phone)
        p.fill("#aPass", "customer-pass-1")
        p.click("#acctSubmit")
        p.wait_for_function("document.getElementById('whoName').textContent==='Ali'")

    def test_late_booking_response_after_account_switch_never_redirects_new_account(self):
        phone_a, phone_b = self.phone(), self.phone()
        account_a = self.e.customer(phone_a)
        self.e.customer(phone_b)
        p = self.page
        p.add_init_script("""
            (() => {
                if (window !== window.top) return;
                const nativeFetch = window.fetch.bind(window);
                window.fetch = async function(input, init) {
                    const url = typeof input === "string" ? input : input.url;
                    const method = String((init && init.method) || "GET").toUpperCase();
                    const response = await nativeFetch(input, init);
                    if (method === "POST" && url.includes("/api/v1/customer/reservations") &&
                        !sessionStorage.getItem("wifiyar-account-switch-held")) {
                        sessionStorage.setItem("wifiyar-account-switch-held", "1");
                        window.__wifiyarAccountSwitchHeld = true;
                        await new Promise(resolve => { window.__wifiyarAccountSwitchRelease = resolve; });
                    }
                    return response;
                };
            })();
        """)
        p = self.open(self.tomorrow())
        self.ui_login(p, phone_a)
        self.pick(p, "s6", "18:00", "19:30")
        p.click("#sumGo")
        p.wait_for_function("document.getElementById('total').textContent.includes('٬')")
        p.click("#submitBtn")
        p.wait_for_function("window.__wifiyarAccountSwitchHeld === true", timeout=15000)
        self.until(
            lambda: self.row() is not None and self.row()["account_id"] == account_a,
            "account A's reservation is committed before its response is released"
        )

        # Switch to account B while account A's successful response is still withheld.
        p.evaluate("document.getElementById('accountBtn').click()")
        p.wait_for_function("document.getElementById('whoName').textContent === ''")
        p.evaluate("document.getElementById('accountBtn').click()")
        p.fill("#aUsername", phone_b)
        p.fill("#aPass", "customer-pass-1")
        p.click("#acctSubmit")
        p.wait_for_function("document.getElementById('whoName').textContent === 'Ali'")
        p.wait_for_function("document.getElementById('mine').textContent.includes('هنوز رزروی ندارید')")

        p.evaluate("window.__wifiyarAccountSwitchRelease()")
        p.wait_for_timeout(1000)
        self.assertTrue(
            p.url.startswith(self.origin), "account B must not be redirected to account A's gateway flow"
        )
        self.assertEqual(p.evaluate("document.getElementById('whoName').textContent"), "Ali")
        self.assertIn("هنوز رزروی ندارید", p.inner_text("#mine"))
        self.assertEqual(self.row()["account_id"], account_a)
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0], 1)

    def test_a_full_day_says_so_and_offers_the_next_one(self):
        self.page.goto(self.origin + "/index.html")
        self.page.wait_for_selector("#pie button")
        self.page.evaluate("document.querySelectorAll('#grid .slot').forEach(s => s.disabled = true);"
                           "document.getElementById('grid').appendChild(document.createComment('redraw'))")
        first = self.page.get_attribute("#dates .dchip.on", "data-date")
        self.page.click("#pieNext")
        self.page.wait_for_selector('#dates .dchip.on:not([data-date="%s"])' % first)

    def test_the_table_chip_above_the_pie_opens_the_table_picker(self):
        self.page.goto(self.origin + "/index.html")
        self.page.click('#pieRooms button:has-text("میز وسط")')
        self.page.wait_for_selector("#sheet [data-next]")

    def test_the_pie_picks_the_same_slot_as_the_grid(self):
        self.page.goto(self.origin + "/index.html")
        self.page.click("#dates .dchip:nth-child(2)")  # tomorrow: nothing is in the past yet
        self.page.wait_for_selector(
            '#grid[data-date]:not([data-date="%s"])' % self.page.get_attribute("#dates .today", "data-date")
        )
        self.page.click('.pin[data-code="s2"]')
        self.page.focus('#pie [data-p="4"]')
        self.page.keyboard.press("Enter")
        self.page.wait_for_selector('#grid .slot.sel[data-code="s2"][data-i="4"]')
        self.assertTrue(self.page.locator("#pie button.sel").count())

    def test_late_wallet_payment_response_after_account_switch_is_not_shown(self):
        from wifiyar.services import wallet

        phone_a, phone_b = self.phone(), self.phone()
        account_a = self.e.customer(phone_a)
        self.e.customer(phone_b)
        if not self.e.conn.execute("SELECT 1 FROM staff WHERE username='wcash'").fetchone():
            self.e.add_staff("wcash", "cashier")
        staff = self.e.conn.execute("SELECT * FROM staff WHERE username='wcash'").fetchone()
        wallet.topup_counter(
            self.e.conn, self.e.cfg, account_id=account_a, amount=1000000,
            method="cash", staff=staff
        )
        p = self.open(self.tomorrow())
        self.ui_login(p, phone_a)
        p.add_init_script("""
            (() => {
                if (window !== window.top) return;
                const nativeFetch = window.fetch.bind(window);
                window.fetch = async function(input, init) {
                    const url = typeof input === "string" ? input : input.url;
                    const method = String((init && init.method) || "GET").toUpperCase();
                    const response = await nativeFetch(input, init);
                    if (method === "POST" && url.includes("/pay-wallet") &&
                        !sessionStorage.getItem("wifiyar-wallet-switch-held")) {
                        sessionStorage.setItem("wifiyar-wallet-switch-held", "1");
                        window.__wifiyarWalletSwitchHeld = true;
                        await new Promise(resolve => { window.__wifiyarWalletSwitchRelease = resolve; });
                    }
                    return response;
                };
            })();
        """)
        p.reload(wait_until="domcontentloaded")
        p.wait_for_function("document.getElementById('whoName').textContent === 'Ali'")

        # A reload initializes the calendar to today; explicitly restore the intended
        # booking day and wait for its asynchronous slot grid before selecting a slot.
        booking_day = self.tomorrow()
        p.wait_for_selector(f'.dchip[data-date="{booking_day}"]')
        p.click(f'.dchip[data-date="{booking_day}"]')
        p.wait_for_selector(
            f'#grid[data-date="{booking_day}"] {self.slot("s4", "14:00")}'
        )
        self.pick(p, "s4", "14:00", "14:30")
        p.click("#sumGo")
        p.wait_for_function("document.getElementById('total').textContent.includes('٬')")
        p.wait_for_selector("#payHowBox:not([hidden])")
        p.click("#payWallet")
        p.click("#submitBtn")
        p.wait_for_function("window.__wifiyarWalletSwitchHeld === true", timeout=15000)
        row = self.row()
        self.assertEqual((row["account_id"], row["paid_from"]), (account_a, "wallet"))
        self.assertEqual(wallet.balance(self.e.conn, account_a), 1000000 - row["amount"])

        # The wallet debit has committed, but its response is still held while B signs in.
        p.click("#closeBtn")
        p.click("#accountBtn")
        p.wait_for_function("document.getElementById('whoName').textContent === ''")
        p.click("#accountBtn")
        p.fill("#aUsername", phone_b)
        p.fill("#aPass", "customer-pass-1")
        p.click("#acctSubmit")
        p.wait_for_function("document.getElementById('whoName').textContent === 'Ali'")
        p.wait_for_function("document.getElementById('mine').textContent.includes('هنوز رزروی ندارید')")
        p.evaluate("window.__wifiyarWalletSwitchRelease()")
        p.wait_for_timeout(800)
        self.assertEqual(p.inner_text("#whoName"), "Ali")
        self.assertIn("هنوز رزروی ندارید", p.inner_text("#mine"))
        self.assertEqual(p.inner_html("#trackResult"), "")
        self.assertEqual(self.row()["account_id"], account_a)
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0], 1)
        self.assertEqual(
            wallet.balance(self.e.conn, account_a),
            1000000 - row["amount"],
            "releasing the late response must not debit the wallet twice"
        )

    def test_late_answer_for_the_previous_account_is_never_shown(self):      # sorts after the Telegram-counting payment test
        """E-10: account A's slow 'my reservations' answer arrives after the visitor switched to account B."""
        d = self.tomorrow()
        a_phone, b_phone = self.phone(), self.phone()
        a = self.e.customer(a_phone)
        self.e.customer(b_phone)
        from wifiyar.services import reservations as resv
        resv.create(
            self.e.conn, self.e.cfg, account_id=a, resource_id="s5", start=f"{d}T12:00", hours=1, source="cashier"
        )
        p = self.open(d)
        self.ui_login(p, a_phone)
        p.wait_for_selector("#mine .badge")
        held = []
        p.route("**/customer/reservations", lambda route: held.append(route))       # hold A's next answer
        p.reload()
        for _ in range(40):
            if held:
                break
            p.wait_for_timeout(100)
        self.assertGreaterEqual(
            len(held), 1, "the page asked for account A's list and all responses are held"
        )
        p.wait_for_function("document.getElementById('whoName').textContent==='Ali'")
        p.click("#accountBtn")                                                        # sign out
        p.unroute("**/customer/reservations")
        self.ui_login(p, b_phone)                                                     # now account B
        p.wait_for_function("document.getElementById('mine').textContent.includes('هنوز رزروی ندارید')")
        for pending_route in held:
            pending_route.continue_()                                                   # A's stale answers arrive now
        p.wait_for_timeout(800)
        self.assertIn("هنوز رزروی ندارید", p.inner_text("#mine"))
        self.assertNotIn(
            "رزروهای حساب شما", p.inner_text("#mine"), "account A's reservations must not appear for B"
        )
        self.tg.calls.clear()                                  # the cashier booking above notified the (fake) staff chat

    def test_every_post_carries_the_same_stable_device_id(self):
        """R-206: the API's cookie never reaches a site on another origin, so the site sends its own stable device id."""
        seen = []
        phone = self.phone()
        self.e.customer(phone)
        p = self.open()
        p.on(
            "request",
            lambda r: seen.append(
                (r.method, r.headers.get("x-wifiyar-device"))
            ) if "/public/" in r.url else None
        )
        self.ui_login(p, phone)
        p.wait_for_function("document.getElementById('whoName').textContent.length>0")
        p.click("#accountBtn")                                                          # sign out
        self.ui_login(p, phone)
        posts = [d for m, d in seen if m == "POST"]
        self.assertGreaterEqual(len(posts), 2, seen)
        self.assertEqual(len(set(posts)), 1, "one device, one id")
        self.assertRegex(posts[0] or "", r"^[A-Za-z0-9_-]{16,64}$")
        self.assertEqual(p.evaluate("localStorage.getItem('piCafeDevice')"), posts[0])

    def test_guest_booking_is_recovered_after_commit_when_the_response_is_lost(self):
        """E-02: the server commits the guest request, but the browser reloads before the POST response arrives."""
        p = self.page
        p.add_init_script("""
            (() => {
                if (window !== window.top) return;
                if (sessionStorage.getItem("wifiyar-e02-held")) return;
                const nativeFetch = window.fetch.bind(window);
                window.fetch = async function(input, init) {
                    const url = typeof input === "string" ? input : input.url;
                    const method = String((init && init.method) || "GET").toUpperCase();
                    const response = await nativeFetch(input, init);
                    if (method === "POST" && url.includes("/api/v1/public/reservations") &&
                        !sessionStorage.getItem("wifiyar-e02-held")) {
                        sessionStorage.setItem("wifiyar-e02-held", "1");
                        window.__wifiyarE02ResponseHeld = true;
                        await new Promise(resolve => { window.__wifiyarE02Release = resolve; });
                    }
                    return response;
                };
            })();
        """)
        day = self.tomorrow()
        self.open(day)
        self.open_booking_form(p, "s6", "10:00", "10:30")
        phone = self.phone()
        self.fill_guest(p, "مهمان بازیابی", phone, "ملاحظهٔ خصوصی")
        p.click("#submitBtn")
        p.wait_for_function(
            "window.__wifiyarE02ResponseHeld === true",
            timeout=10000
        )
        self.until(
            lambda: self.row() is not None,
            "the server commits the reservation before the browser receives the response"
        )
        public_id = self.row()["public_id"]
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0],
            1
        )
        pending = p.evaluate("JSON.parse(localStorage.getItem('piCafePendingBooking'))")
        self.assertEqual(pending["device"], p.evaluate("localStorage.getItem('piCafeDevice')"))
        self.assertNotIn("return_url", pending["body"])
        self.assertNotIn("note", pending["body"])
        gateway_requests = sum(1 for path, _ in self.e.gw.log if path.endswith("request.json"))
        self.assertGreater(
            gateway_requests, 0, "the first request created its payment before its response was lost"
        )

        # The first page is now discarded. A robust client must replay the same
        # pending idempotency key and recover the booking into the guest's list.
        with p.expect_response(
            lambda response: response.url.endswith("/api/v1/public/reservations") and
            response.request.method == "POST" and response.status == 200
        ) as replay_response:
            p.reload(wait_until="domcontentloaded")
        self.assertEqual(replay_response.value.status, 200)
        p.wait_for_function(
            "code => Array.from(document.querySelectorAll('#mine [data-reservation-id]')).some(el => el.dataset.reservationId === code)",
            arg=public_id,
            timeout=15000
        )
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0],
            1,
            "recovery must not create a second booking"
        )
        self.assertEqual(
            sum(1 for path, _ in self.e.gw.log if path.endswith("request.json")),
            gateway_requests,
            "replaying the committed booking must not open a second gateway transaction"
        )
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) FROM payments").fetchone()[0],
            1,
            "recovery must reuse the original payment claim"
        )
        self.assertIsNone(p.evaluate("localStorage.getItem('piCafePendingBooking')"))
        self.assertEqual(
            sum(1 for path, _ in self.e.gw.log if path.endswith("request.json")),
            gateway_requests,
            "the replay must not start a second gateway transaction"
        )

    def test_payment_starting_keeps_the_pending_booking_key_for_replay(self):
        from unittest.mock import patch
        from wifiyar.services import prepay

        p = self.open(self.tomorrow())
        self.open_booking_form(p, "s6", "10:00", "10:30")
        self.fill_guest(p, "مهمان پرداخت", self.phone())
        responses = []
        p.on(
            "response",
            lambda response: responses.append(response.status)
            if "/api/v1/public/reservations" in response.url else None
        )

        gateway_requests_before = sum(
            1 for route, _ in self.e.gw.log if route.endswith("request.json")
        )

        def another_request_owns_the_live_claim(
            conn, cfg, gw, reservation, amount, return_url=None, mobile=None
        ):
            """Mirror the durable pending claim held by the concurrent gateway starter."""
            now = util.iso()
            conn.execute(
                "INSERT INTO payments(reservation_id,gateway,authority,amount,gateway_amount,status,"
                "return_url,created_at,updated_at) VALUES(?,?,?,?,?,'initiated',?,?,?)",
                (
                    reservation["id"],
                    gw.name,
                    "pending:browser-test-claim",
                    amount,
                    gw.to_gateway_amount(amount),
                    return_url,
                    now,
                    now
                )
            )
            raise prepay.PrepayBusy("پرداخت در حال آغاز است؛ چند لحظه بعد دوباره امتحان کنید.")

        with patch(
            "wifiyar.web.api_common.prepay.start_ex",
            side_effect=another_request_owns_the_live_claim
        ):
            with p.expect_response(
                lambda response: response.url.endswith("/api/v1/public/reservations") and response.status == 409
            ) as first_response:
                p.click("#submitBtn")
        self.assertEqual(first_response.value.status, 409)
        self.assertEqual(first_response.value.json()["error"]["code"], "payment_starting")
        self.assertIn(409, responses, "a live gateway claim is a retryable conflict, not a rejected booking")
        pending = p.evaluate("JSON.parse(localStorage.getItem('piCafePendingBooking'))")
        self.assertIsNotNone(pending, "the idempotency key must be retained while payment initiation is busy")
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0], 1)
        live_claims = self.e.conn.execute(
            "SELECT authority,status FROM payments WHERE reservation_id=?",
            (self.row()["id"],)
        ).fetchall()
        self.assertEqual(
            [(item["authority"], item["status"]) for item in live_claims],
            [("pending:browser-test-claim", "initiated")],
            "the 409 response represents an existing in-flight claim"
        )

        public_id = self.row()["public_id"]
        # A 409 means the reservation is already committed but gateway startup is still owned
        # by another request. Recover with the retained key on a fresh page; do not re-submit
        # the now-held slot through the stale selection in the original modal.
        with p.expect_response(
            lambda response: response.url.endswith("/api/v1/public/reservations") and
            response.request.method == "POST" and response.status == 200
        ) as replay_response:
            p.reload(wait_until="domcontentloaded")
        self.assertEqual(replay_response.value.status, 200)
        p.wait_for_function(
            "code => Array.from(document.querySelectorAll('#mine [data-reservation-id]')).some(el => el.dataset.reservationId === code)",
            arg=public_id,
            timeout=10000
        )
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0], 1)
        self.assertIsNone(p.evaluate("localStorage.getItem('piCafePendingBooking')"))
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) FROM payments WHERE reservation_id=?",
                (self.row()["id"],)
            ).fetchone()[0],
            1,
            "the replay must not create another payment claim"
        )
        self.assertEqual(
            sum(1 for route, _ in self.e.gw.log if route.endswith("request.json")),
            gateway_requests_before,
            "an idempotent replay must not start another gateway transaction"
        )

    def test_wallet_booking_recovery_never_debits_without_a_fresh_click(self):
        from wifiyar.services import wallet

        phone = "09125550127"
        phone_b = "09125550128"
        self.e.customer(phone_b)
        d = self.tomorrow()
        self.e.conn.execute("DELETE FROM accounts WHERE phone=?", (phone,))
        if not self.e.conn.execute("SELECT 1 FROM staff WHERE username='wcash'").fetchone():
            self.e.add_staff("wcash", "cashier")

        p = self.page
        p.add_init_script("""
            (() => {
                // Each navigation creates a new window; re-install the interceptor after reload.
                // sessionStorage still prevents the original booking request from being held twice.
                const nativeFetch = window.fetch.bind(window);
                window.fetch = async function(input, init) {
                    const url = typeof input === "string" ? input : input.url;
                    const method = String((init && init.method) || "GET").toUpperCase();
                    const response = await nativeFetch(input, init);
                    if (method === "POST" && url.includes("/api/v1/customer/reservations") &&
                        !sessionStorage.getItem("wifiyar-wallet-e02-held")) {
                        sessionStorage.setItem("wifiyar-wallet-e02-held", "1");
                        window.__wifiyarWalletE02Held = true;
                        await new Promise(resolve => { window.__wifiyarWalletE02Release = resolve; });
                    }
                    if (method === "POST" && url.includes("/pay-wallet") &&
                        !sessionStorage.getItem("wifiyar-wallet-e02-pay-held")) {
                        sessionStorage.setItem("wifiyar-wallet-e02-pay-held", "1");
                        window.__wifiyarWalletE02PayHeld = true;
                        await new Promise(resolve => { window.__wifiyarWalletE02PayRelease = resolve; });
                    }
                    return response;
                };
            })();
        """)
        p = self.open(d)
        p.click("#accountBtn")
        p.click("#tabReg")
        p.fill("#aUsername", "maryam-wallet-e02")
        p.fill("#aName", "مریم")
        p.fill("#aPhone", phone)
        p.fill("#aPass", "customer-pass-1")
        p.click("#acctSubmit")
        p.wait_for_function("document.getElementById('whoName').textContent==='مریم'")
        aid = self.e.conn.execute("SELECT id FROM accounts WHERE phone=?", (phone,)).fetchone()["id"]
        wallet.topup_counter(
            self.e.conn,
            self.e.cfg,
            account_id=aid,
            amount=1000000,
            method="cash",
            staff=self.e.conn.execute("SELECT * FROM staff WHERE username='wcash'").fetchone()
        )

        p = self.open(d)
        p.wait_for_function("document.getElementById('whoName').textContent==='مریم'")
        self.pick(p, "s4", "14:00", "14:30")
        p.click("#sumGo")
        p.wait_for_function("document.getElementById('total').textContent.includes('٬')")
        p.wait_for_selector("#payHowBox:not([hidden])")
        p.click("#payWallet")
        p.click("#submitBtn")
        p.wait_for_function("window.__wifiyarWalletE02Held === true", timeout=10000)

        row = self.row()
        self.assertEqual((row["status"], row["paid_amount"]), ("pending", 0))
        self.assertEqual(wallet.balance(self.e.conn, aid), 1000000)

        with p.expect_response(
            lambda response: response.url.endswith("/api/v1/customer/reservations") and
            response.request.method == "POST" and response.status == 200
        ) as replay_response:
            p.reload(wait_until="domcontentloaded")
        self.assertEqual(replay_response.value.status, 200)
        p.wait_for_function(
            "code => Array.from(document.querySelectorAll('#mine [data-reservation-id]')).some(el => el.dataset.reservationId === code)",
            arg=row["public_id"],
            timeout=15000
        )
        self.assertEqual(
            wallet.balance(self.e.conn, aid),
            1000000,
            "recovery must not silently debit the wallet"
        )
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0], 1)
        p.wait_for_selector('#mine [data-pay-wallet]')
        p.click("#mine [data-pay-wallet]")
        p.wait_for_function("window.__wifiyarWalletE02PayHeld === true", timeout=15000)
        paid = self.row()
        self.assertEqual(
            (paid["status"], paid["paid_from"], paid["paid_amount"]),
            ("confirmed", "wallet", paid["amount"])
        )
        self.assertEqual(wallet.balance(self.e.conn, aid), 1000000 - paid["amount"])

        # The explicit wallet payment has committed; switch accounts before its response returns.
        p.click("#accountBtn")
        p.wait_for_function("document.getElementById('whoName').textContent === ''")
        p.click("#accountBtn")
        p.fill("#aUsername", phone_b)
        p.fill("#aPass", "customer-pass-1")
        p.click("#acctSubmit")
        p.wait_for_function("document.getElementById('whoName').textContent === 'Ali'")
        p.wait_for_function("document.getElementById('mine').textContent.includes('هنوز رزروی ندارید')")
        p.evaluate("window.__wifiyarWalletE02PayRelease()")
        p.wait_for_timeout(800)
        self.assertEqual(p.inner_text("#whoName"), "Ali")
        self.assertIn("هنوز رزروی ندارید", p.inner_text("#mine"))
        self.assertEqual(p.inner_html("#trackResult"), "")
        self.assertEqual(wallet.balance(self.e.conn, aid), 1000000 - paid["amount"])
        self.assertEqual(self.row()["account_id"], aid)
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0], 1)

    def test_late_public_tracking_response_is_cleared_after_account_switch(self):
        from wifiyar.services import reservations as resv

        phone_a, phone_b = self.phone(), self.phone()
        account_a = self.e.customer(phone_a)
        self.e.customer(phone_b)
        d = self.tomorrow()
        row, _ = resv.create(
            self.e.conn, self.e.cfg, account_id=account_a, resource_id="s6",
            start=f"{d}T10:00", hours=1, source="cashier"
        )
        p = self.open(d)
        p.add_init_script("""
            (() => {
                if (window !== window.top) return;
                const nativeFetch = window.fetch.bind(window);
                window.fetch = async function(input, init) {
                    const url = typeof input === "string" ? input : input.url;
                    const method = String((init && init.method) || "GET").toUpperCase();
                    const response = await nativeFetch(input, init);
                    if (method === "GET" && url.includes("/api/v1/public/reservations/") &&
                        url.includes("?phone=") && !sessionStorage.getItem("wifiyar-track-switch-held")) {
                        sessionStorage.setItem("wifiyar-track-switch-held", "1");
                        window.__wifiyarTrackSwitchHeld = true;
                        await new Promise(resolve => { window.__wifiyarTrackSwitchRelease = resolve; });
                    }
                    return response;
                };
            })();
        """)
        p.reload(wait_until="domcontentloaded")
        p.fill("#trackCode", row["public_id"])
        p.fill("#trackPhone", phone_a)
        p.locator("#trackForm").evaluate("form => form.requestSubmit()")
        p.wait_for_function("window.__wifiyarTrackSwitchHeld === true", timeout=10000)

        p.click("#accountBtn")
        p.fill("#aUsername", phone_b)
        p.fill("#aPass", "customer-pass-1")
        p.click("#acctSubmit")
        p.wait_for_function("document.getElementById('whoName').textContent === 'Ali'")
        p.wait_for_function("document.getElementById('mine').textContent.includes('هنوز رزروی ندارید')")
        self.assertEqual(p.inner_html("#trackResult"), "")
        p.evaluate("window.__wifiyarTrackSwitchRelease()")
        p.wait_for_timeout(800)
        self.assertEqual(p.inner_html("#trackResult"), "")
        self.assertNotIn(row["public_id"], p.inner_text("#mine"))
        self.assertEqual(p.inner_text("#whoName"), "Ali")

    def test_an_answer_for_a_closed_dialog_never_moves_the_new_one(self):
        """E-08: close the dialog while the booking is in flight, open another: the late answer must not send the visitor to the bank or clear the new choice."""
        d = self.tomorrow()
        p = self.open(d)
        self.open_booking_form(p, "s6", "18:00", "19:30")
        self.fill_guest(p, "سارا احمدی", "09121234567")
        held = []
        p.route("**/public/reservations", lambda route: held.append(route))
        p.click("#submitBtn")
        for _ in range(40):
            if held:
                break
            p.wait_for_timeout(100)
        self.assertEqual(len(held), 1, "the booking request is held in flight")
        p.click("#closeBtn")
        self.open_booking_form(p, "s5", "12:00", "12:30")                               # the visitor already looks at another space
        title = p.inner_text("#modalTitle")
        p.unroute("**/public/reservations")
        held[0].continue_()                                                             # the first booking is created and answered now
        self.until(lambda: self.row() is not None, "the first booking exists on the server")
        p.wait_for_timeout(1200)
        self.assertEqual(self.failed_bank(), [], "no redirect to the bank for the old booking")
        self.assertTrue(p.url.startswith(self.origin), p.url)
        self.assertEqual(p.evaluate("document.getElementById('modal').style.display"), "block")
        self.assertEqual(p.inner_text("#modalTitle"), title, "the new dialog is untouched")
        self.assertIn(
            self.row()["public_id"],
            p.evaluate("localStorage.getItem('piCafeMine')"),
            "the booking is still listed under 'my reservations'"
        )

    def test_an_open_dialog_shows_the_new_amount_when_the_price_changes(self):
        """E-09: the price changes while the dialog is open; the periodic refresh re-quotes it and says so."""
        self.page.clock.install(time=TEST_NOW)
        d = self.tomorrow()
        p = self.open(d)
        self.open_booking_form(p, "s6", "18:00", "19:30")
        p.wait_for_function("document.getElementById('total').textContent.includes('۷۰۰٬۰۰۰')")
        rid = self.e.conn.execute("SELECT id FROM resources WHERE code='s6'").fetchone()["id"]
        before = self.e.conn.execute(
            "SELECT value FROM price_rules WHERE resource_id=?", (rid,)
        ).fetchone()["value"]
        self.addCleanup(
            lambda: self.e.conn.execute("UPDATE price_rules SET value=? WHERE resource_id=?", (before, rid))
        )
        self.e.conn.execute("UPDATE price_rules SET value=300000 WHERE resource_id=?", (rid,))      # the peak price edited in the panel
        p.clock.run_for(31000)
        p.wait_for_function("document.getElementById('quoteMsg').textContent.includes('مبلغ به‌روز شد')")
        self.assertNotIn("۷۰۰٬۰۰۰", p.inner_text("#total"))

    def test_pressing_login_twice_sends_one_request(self):
        """E-01: a second press while the login is in flight must not send a second request."""
        phone = self.phone()
        self.e.customer(phone)
        p = self.open(self.tomorrow())
        seen = []
        p.route("**/public/login", lambda route: seen.append(route))
        p.click("#accountBtn")
        p.fill("#aUsername", phone)
        p.fill("#aPass", "customer-pass-1")
        p.evaluate("()=>{var f=document.getElementById('acctForm');f.requestSubmit();f.requestSubmit();}")
        p.wait_for_timeout(600)
        self.assertEqual(len(seen), 1, "the second press must send nothing")
        seen[0].continue_()
        p.wait_for_function("document.getElementById('whoName').textContent==='Ali'")

    def test_signing_out_ends_the_session_on_the_server_too_and_works_without_network(self):
        """R-402: the sign-out button revokes the Bearer session; a failing request never keeps the visitor signed in."""
        phone = self.phone()
        self.e.customer(phone)
        p = self.open(self.tomorrow())
        self.ui_login(p, phone)
        p.wait_for_function("document.getElementById('whoName').textContent==='Ali'")
        token = p.evaluate("()=>localStorage.getItem('piCafeToken')")
        self.assertTrue(token)
        seen = []
        p.route(
            "**/customer/logout",
            lambda route: (seen.append(route.request.headers.get("authorization")), route.continue_())
        )
        p.click("#accountBtn")
        p.wait_for_function("document.getElementById('whoName').textContent===''")
        for _ in range(30):
            if seen:
                break
            p.wait_for_timeout(100)
        self.assertEqual(seen, ["Bearer " + token], "the server is told which session to end")
        self.assertEqual(p.evaluate("()=>localStorage.getItem('piCafeToken')"), None)
        # the server really ended it
        from wifiyar.security import load_session
        for _ in range(30):                      # the request was seen; give the server a moment to answer it
            if load_session(self.e.conn, token, "customer_api") is None:
                break
            p.wait_for_timeout(100)
        self.assertIsNone(load_session(self.e.conn, token, "customer_api"))
        # second visit with the network down for the sign-out call: the visitor is still signed out locally
        self.ui_login(p, phone)
        p.wait_for_function("document.getElementById('whoName').textContent==='Ali'")
        p.unroute("**/customer/logout")
        p.route("**/customer/logout", lambda route: route.abort())
        p.click("#accountBtn")
        p.wait_for_function("document.getElementById('whoName').textContent===''")
        self.assertEqual(p.evaluate("()=>localStorage.getItem('piCafeToken')"), None)

    def test_pay_a_booking_from_the_credit_then_cancel_and_get_it_back(self):
        from wifiyar.services import wallet
        phone = "09125550123"
        d = self.tomorrow()
        self.e.conn.execute("DELETE FROM accounts WHERE phone=?", (phone,))
        if not self.e.conn.execute("SELECT 1 FROM staff WHERE username='wcash'").fetchone():
            self.e.add_staff("wcash", "cashier")
        p = self.open(d)
        p.click("#accountBtn")
        p.click("#tabReg")
        p.fill("#aUsername", "maryam-cashier-wallet")
        p.fill("#aName", "مریم")
        p.fill("#aPhone", phone)
        p.fill("#aPass", "customer-pass-1")
        p.click("#acctSubmit")
        p.wait_for_function("document.getElementById('whoName').textContent==='مریم'")
        aid = self.e.conn.execute("SELECT id FROM accounts WHERE phone=?", (phone,)).fetchone()["id"]
        wallet.topup_counter(
            self.e.conn,
            self.e.cfg,
            account_id=aid,
            amount=1000000,
            method="cash",
            staff=self.e.conn.execute("SELECT * FROM staff WHERE username='wcash'").fetchone()
        )
        # reopen ON the chosen (future) day: a plain reload would fall back to today, where 14:00 may already
        # be past
        p = self.open(d)
        p.wait_for_function("document.getElementById('whoName').textContent==='مریم'")
        self.pick(p, "s4", "14:00", "14:30")
        p.click("#sumGo")
        p.wait_for_function("document.getElementById('total').textContent.includes('٬')")
        p.wait_for_selector("#payHowBox:not([hidden])")
        self.assertIn("۱٬۰۰۰٬۰۰۰", p.inner_text("#walBal"))
        self.assertFalse(p.is_disabled("#payWallet"))
        self.assertTrue(p.is_checked("#payOnline"), "the bank stays the default")
        p.click("#payWallet")
        p.click("#submitBtn")
        p.wait_for_selector("#trackResult .ticketcard", timeout=15000)
        t = p.inner_text("#trackResult .ticketcard")
        self.assertIn("از اعتبار", t)
        self.assertEqual(len(self.failed_bank()), 0, "no trip to the bank")
        r = self.row()
        self.assertEqual(
            (r["status"], r["awaiting_payment"], r["paid_from"], r["paid_amount"]),
            ("confirmed", 0, "wallet", r["amount"])
        )
        self.assertEqual(wallet.balance(self.e.conn, aid), 1000000 - r["amount"])
        p.click("#trackResult [data-cancel]")
        self.until(lambda: self.row()["status"] == "cancelled", "the booking is cancelled")
        self.assertEqual(wallet.balance(self.e.conn, aid), 1000000, "the money is back in the credit at once")
        rf = self.e.conn.execute("SELECT * FROM reservation_refunds").fetchone()
        self.assertEqual((rf["status"], rf["method"], rf["done_by"]), ("done", "wallet", None))
    def test_without_enough_credit_the_credit_choice_is_disabled(self):
        from wifiyar.services import wallet
        phone = "09125550124"
        d = self.tomorrow()
        self.e.conn.execute("DELETE FROM accounts WHERE phone=?", (phone,))
        p = self.open(d)
        p.click("#accountBtn")
        p.click("#tabReg")
        p.fill("#aUsername", "ali-register")
        p.fill("#aName", "علی")
        p.fill("#aPhone", phone)
        p.fill("#aPass", "customer-pass-1")
        p.click("#acctSubmit")
        p.wait_for_function("document.getElementById('whoName').textContent==='علی'")
        self.pick(p, "s4", "15:00", "15:30")
        p.click("#sumGo")
        p.wait_for_function("document.getElementById('total').textContent.includes('٬')")
        p.wait_for_selector("#payHowBox:not([hidden])")
        self.assertTrue(p.is_disabled("#payWallet"))
        self.assertIn("اعتبار کافی نیست", p.inner_text("#walHint"))
    def test_a_guest_never_sees_the_credit_choice(self):
        d = self.tomorrow()
        p = self.open(d)
        self.pick(p, "s4", "16:00", "16:30")
        p.click("#sumGo")
        p.wait_for_function("document.getElementById('total').textContent.includes('٬')")
        self.assertTrue(p.is_hidden("#payHowBox"))

    def test_other_date_input_and_staff_text_is_never_executed(self):
        self.e.conn.execute(
            "UPDATE resources SET name=?, description=? WHERE code='s4'",
            ('<img src=x onerror="window.__xss=1">اتاق ۳', '<script>window.__xss=2</script>')
        )
        try:
            d = (util.now().astimezone(TZ).date() + timedelta(days=3)).isoformat()
            p = self.open()
            p.fill("#otherDate", d)
            p.dispatch_event("#otherDate", "change")
            p.wait_for_function(
                f"document.querySelector('.dchip.on')&&document.querySelector('.dchip.on').dataset.date==='{d}'"
            )
            self.assertIsNone(p.evaluate("window.__xss"))
            self.assertEqual(p.locator("#grid img, #cards img, #pins img").count(), 0)
            self.assertIn("<img src=x", p.inner_text("#grid"))
        finally:
            self.e.conn.execute(
                "UPDATE resources SET name='اتاق ۳ · بالا راست', description='' WHERE code='s4'"
            )

    def test_contact_defaults_survive_blank_and_configured_settings(self):
        p = self.open(self.tomorrow())
        fallback = p.inner_text("#contact")
        self.assertIn("فودکورت برج بلور", fallback)
        self.assertIn("۱۰:۰۰ تا ۲۳:۰۰", fallback)
        self.assertEqual(p.locator("[data-contact-phone]").count(), 0)
        self.assertEqual(p.locator("[data-contact-instagram]").count(), 0)
        self.assertEqual(p.locator("[data-contact-map]").count(), 0)

        from wifiyar import settings as settings_module
        settings_module.set_many(
            self.e.conn,
            {
                "site_address": "نشانی آزمایشی کافه",
                "support_phone": "09125550123",
                "site_instagram": "@cafe.pi",
                "site_map_url": "https://maps.example/cafe"
            },
            who="browser-test"
        )
        p.reload()
        p.wait_for_function(
            "document.querySelector('[data-contact-address]').textContent.includes('نشانی آزمایشی کافه')"
        )
        configured = p.inner_text("#contact")
        self.assertIn("نشانی آزمایشی کافه", configured)
        self.assertNotIn("فودکورت برج بلور", configured)
        self.assertIn("۱۰:۰۰ تا ۲۳:۰۰", configured)
        self.assertEqual(
            p.get_attribute("[data-contact-phone]", "href"), "tel:09125550123"
        )
        self.assertEqual(
            p.get_attribute("[data-contact-instagram]", "href"), "https://instagram.com/cafe.pi"
        )
        self.assertEqual(
            p.get_attribute("[data-contact-map]", "href"), "https://maps.example/cafe"
        )

        settings_module.set_many(
            self.e.conn,
            {"site_address": "", "support_phone": "", "site_instagram": "", "site_map_url": ""},
            who="browser-test"
        )
        p.reload()
        p.wait_for_function(
            "document.querySelector('[data-contact-address]').textContent.includes('فودکورت برج بلور')"
        )
        restored = p.inner_text("#contact")
        self.assertIn("فودکورت برج بلور", restored)
        self.assertIn("۱۰:۰۰ تا ۲۳:۰۰", restored)
        self.assertEqual(p.locator("[data-contact-phone]").count(), 0)
        self.assertEqual(p.locator("[data-contact-instagram]").count(), 0)
        self.assertEqual(p.locator("[data-contact-map]").count(), 0)

    def test_unreachable_café_server_shows_a_clear_message_and_no_inline_handlers(self):
        page = self.browser.new_page()
        page.route(
            "**/config.js",
            lambda r: r.fulfill(
                body='window.CAFE_CONFIG={API_BASE:"http://127.0.0.1:1/api/v1"};',
                content_type="application/javascript"
            )
        )
        page.goto(self.origin + "/index.html")
        page.wait_for_selector("#apiError:not([hidden])")
        self.assertIn("ارتباط با سرور", page.inner_text("#apiError"))
        page.close()
        with open(os.path.join(SITE, "index.html"), encoding="utf-8") as index_file:
            index_html = index_file.read()
        with open(os.path.join(SITE, "app.js"), encoding="utf-8") as app_file:
            app_js = app_file.read()
        html = index_html + app_js
        # The display-name label is legitimate; allow exactly that field and scan all other
        # source text for accidental demo remnants.
        display_name_label = '<label for="aName">نام نمایشی</label>'
        self.assertEqual(html.count(display_name_label), 1, "the sign-up display-name label remains")
        without_expected_label = html.replace(display_name_label, "", 1)
        for bad in ("piCafePrices", "نمایشی", "toggleAdmin", "onclick="):
            self.assertNotIn(bad, without_expected_label)

    def test_visual_acceptance_screenshots_for_mobile_and_desktop(self):
        """Capture the customer reservation site at 360px and desktop width; reject document-level horizontal overflow."""
        for label, width in (("mobile-360", 360), ("desktop-1440", 1440)):
            self.page.set_viewport_size({"width": width, "height": 900})
            p = self.page
            day = self.tomorrow()
            p.goto(self.origin + "/index.html")
            p.wait_for_function(
                "() => document.querySelectorAll('#grid .slot').length > 0"
            )
            p.locator(f'.dchip[data-date="{day}"]').click()
            p.wait_for_function(
                "(day) => document.getElementById('grid').dataset.date === day && "
                "document.querySelectorAll('#grid .slot').length > 0",
                arg=day
            )
            p.evaluate("window.scrollTo(0, 0)")
            p.wait_for_function("document.fonts.status === 'loaded'")
            metrics = self.capture_visual(p, f"site-reservations-{label}.png")
            self.assertLessEqual(
                metrics["scroll_width"],
                metrics["client_width"] + 1,
                f"{label} document must not overflow horizontally: {metrics}"
            )
            self.assertGreater(p.locator("#grid .slot").count(), 0)

    def test_mobile_first_screen_keeps_booking_and_date_controls_visible(self):
        p = self.page
        for width in (320, 360):
            p.set_viewport_size({"width": width, "height": 800})
            day = self.tomorrow()
            p.goto(self.origin + "/index.html")
            p.wait_for_selector(f'.dchip[data-date="{day}"]')
            p.locator(f'.dchip[data-date="{day}"]').click()
            p.wait_for_function(
                "(day) => document.getElementById('grid').dataset.date === day",
                arg=day
            )
            p.evaluate("window.scrollTo(0, 0)")

            self.assertTrue(p.locator("#welcome").is_visible())
            self.assertTrue(p.locator(".hero .hero-actions").is_visible())
            self.assertTrue(p.locator("#heroMenuLink").is_visible())
            self.assertTrue(p.locator("#book > .section-head h2").is_visible())
            self.assertTrue(p.locator("#otherDate").is_visible())
            self.assertTrue(p.locator("header.top nav").is_visible())

            other_date = p.locator(".dother").bounding_box()
            map_area = p.locator("#book .mapcol").bounding_box()
            self.assertLess(
                other_date["y"] + other_date["height"],
                map_area["y"] + 1,
                "the alternate-date control must remain before the map and time picker"
            )
            self.assertTrue(
                p.evaluate(
                    "[...document.querySelectorAll('header.top nav a')].every(a => {"
                    "const r = a.getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth})"
                ),
                "every menu link is fully on screen"
            )
            metrics = p.evaluate(
                "() => ({client: document.documentElement.clientWidth, "
                "scroll: document.documentElement.scrollWidth})"
            )
            self.assertLessEqual(metrics["scroll"], metrics["client"] + 1)


    def test_submit_button_is_never_covered_on_a_short_screen(self):
        """Regression: the sticky price bar once covered the booking dialog's submit button on short screens (the click was swallowed)."""
        self.page.set_viewport_size({"width": 800, "height": 520})
        d = self.tomorrow()
        p = self.open(d)
        self.pick(p, "s6", "10:00", "10:30")
        p.click("#sumGo")
        p.wait_for_function("document.getElementById('total').textContent.includes('٬')")
        p.fill("#customer", "علی")
        p.fill("#phone", "09127776611")
        p.evaluate("document.getElementById('submitBtn').scrollIntoView({block:'center'})")
        top = p.evaluate(
            "(()=>{const b=document.getElementById('submitBtn').getBoundingClientRect();const e=document.elementFromPoint(b.x+b.width/2,b.y+b.height/2);return e&&e.closest('#submitBtn')?'button':(e?(e.id||e.className||e.tagName):'none')})()"
        )
        self.assertEqual(top, "button", "nothing may sit on top of the submit button")

    def test_skip_link_jalali_group_and_booking_dialog_keyboard_focus(self):
        p = self.page
        p.goto(self.origin + "/index.html")
        p.wait_for_selector("#grid .slot")
        self.assertEqual(p.locator(".skip-link").get_attribute("href"), "#main-content")
        p.keyboard.press("Tab")
        self.assertEqual(p.evaluate("document.activeElement.className"), "skip-link")
        p.keyboard.press("Enter")
        self.assertEqual(p.evaluate("document.activeElement.id"), "main-content")

        p = self.open(self.tomorrow())
        picker = p.locator("#otherDate + span.jd")
        self.assertEqual(picker.get_attribute("role"), "group")
        self.assertEqual(picker.get_attribute("aria-label"), "انتخاب تاریخ شمسی")
        self.assertEqual(
            [picker.locator("select").nth(i).get_attribute("aria-label") for i in range(3)],
            ["روز", "ماه", "سال"]
        )

        self.pick(p, "s6", "10:00", "10:30")
        p.click("#sumGo")
        p.wait_for_function("document.getElementById('total').textContent.includes('٬')")
        self.assertEqual(p.locator("#modal").get_attribute("role"), "dialog")
        self.assertEqual(p.locator("#modal").get_attribute("aria-labelledby"), "modalTitle")
        self.assertEqual(p.evaluate("document.activeElement.id"), "customer")
        p.keyboard.press("Shift+Tab")
        self.assertEqual(p.evaluate("document.activeElement.id"), "closeBtn")
        p.keyboard.press("Shift+Tab")
        self.assertEqual(p.evaluate("document.activeElement.id"), "submitBtn")
        p.keyboard.press("Tab")
        self.assertEqual(p.evaluate("document.activeElement.id"), "closeBtn")
        p.click("#closeBtn")
        self.assertEqual(p.evaluate("document.activeElement.id"), "sumGo")

    def test_public_terms_page_is_reachable_and_responsive(self):
        p = self.page
        p.goto(self.origin + "/index.html")
        p.locator('header.top nav a[href="terms.html"]').click()
        p.wait_for_url(self.origin + "/terms.html")
        self.assertIn("قوانین خرید، لغو و بازپرداخت کافه پای", p.locator("h1").inner_text())
        self.assertIn("۷ روز کاری حق انصراف", p.locator("main").inner_text())
        self.assertIn("[نام و نام خانوادگی]", p.locator("main").inner_text())
        self.assertEqual(p.locator(".skip-link").get_attribute("href"), "#main-content")
        for label, width in (("mobile-360", 360), ("desktop-1440", 1440)):
            p.set_viewport_size({"width": width, "height": 900})
            metrics = self.capture_visual(p, f"site-terms-{label}.png")
            self.assertLessEqual(
                metrics["scroll_width"],
                metrics["client_width"] + 1,
                f"terms page must not overflow horizontally at {width}px: {metrics}"
            )
        p.goto(self.api_base + "/order")
        terms_link = p.locator('a[href="' + self.origin + '/terms.html"]')
        terms_link.click()
        p.wait_for_url(self.origin + "/terms.html")
        self.assertIn("قوانین خرید، لغو و بازپرداخت کافه پای", p.locator("h1").inner_text())

    def test_public_layout_stays_within_phone_tablet_and_desktop_widths(self):
        p = self.open(self.tomorrow())
        for width in (320, 375, 768, 1024, 1440):
            p.set_viewport_size({"width": width, "height": 900})
            metrics = p.evaluate(
                "() => ({scroll: document.documentElement.scrollWidth, client: document.documentElement.clientWidth})"
            )
            self.assertLessEqual(
                metrics["scroll"], metrics["client"] + 1,
                f"public site overflows at {width}px: {metrics}"
            )


    def test_pi_sun_follows_the_phone_and_table_seven_and_hides_whole_room_capacity(self):
        self.e.conn.execute("UPDATE resources SET whole_only=1 WHERE code='s6'")
        table_name = self.e.conn.execute(
            "SELECT name FROM resources WHERE code='s7'"
        ).fetchone()["name"]
        p = self.open(self.tomorrow())
        night = "document.documentElement.hasAttribute('data-night')"
        self.assertFalse(p.evaluate(night), "a light phone shows the day design")
        p.emulate_media(color_scheme="dark")
        p.wait_for_function(night)
        self.assertEqual(
            p.locator('#pieRooms button[aria-pressed="true"]').inner_text(),
            table_name,
            "Table 7 is the initial room selected in the booking view"
        )
        card = p.locator('#cards article[data-resource-code="s6"]')
        self.assertNotIn(
            "نفر",
            card.inner_text(),
            "a whole-only room card and title must not show a seat count"
        )
        self.assertNotIn(
            "نفر",
            p.locator('.rname[data-rowcode="s6"]').inner_text(),
            "a whole-only availability row must not show a seat count"
        )
        self.assertNotIn(
            "نفر",
            p.locator('#waiterResource option[value="s6"]').inner_text(),
            "the waiter selector must use the same cleaned whole-only room label"
        )
        self.assertFalse(p.locator("#gallery").is_visible(), "no empty gallery until there are photos")
        self.assertIn("cafe-pi-additions.css", p.locator('link[rel="stylesheet"]').evaluate_all(
            "(links) => links.map(link => link.getAttribute('href')).join(' ')"
        ))
        self.assertTrue(
            p.locator("#visit iframe").get_attribute("src").startswith("https://maps.google.com/maps?")
        )


    def test_mobile_pi_sun_pool_is_tappable_under_copy_and_wave_animation_runs(self):
        """Mobile copy stays put while the pool beneath it keeps animating and responds to taps."""
        p = self.page
        p.emulate_media(reduced_motion="no-preference")
        artifacts = os.environ.get("WIFIYAR_BROWSER_ARTIFACTS")
        for width in (320, 360):
            p.set_viewport_size({"width": width, "height": 800})
            p.goto(self.origin + "/index.html")
            p.wait_for_function(
                "() => { const c=document.querySelector('.pool-water'); "
                "return c && c.width>0 && c.height>0 && "
                "document.getElementById('welcome'); }"
            )
            p.wait_for_function("document.fonts.status === 'loaded'")
            probe = p.evaluate("""() => {
                const canvas = document.querySelector(".pool-water");
                const intro = document.getElementById("welcome");
                const link = document.getElementById("heroMenuLink");
                const cr = canvas.getBoundingClientRect();
                const ir = intro.getBoundingClientRect();
                const lr = link.getBoundingClientRect();
                const top = Math.max(cr.top, ir.top);
                const bottom = Math.min(cr.bottom, ir.bottom);
                const x = ir.left + ir.width / 2;
                const y = top + (bottom - top) / 2;
                const hit = document.elementFromPoint(x, y);
                const actionHit = document.elementFromPoint(
                    lr.left + lr.width / 2, lr.top + lr.height / 2
                );
                return {
                    overlap: bottom - top,
                    tapX: x,
                    tapY: y,
                    tapTarget: hit && hit.classList.contains("pool-water"),
                    actionTarget: actionHit === link,
                    copyPointerEvents: getComputedStyle(intro).pointerEvents,
                    actionPointerEvents: getComputedStyle(link).pointerEvents,
                    canvasWidth: canvas.width,
                    canvasHeight: canvas.height
                };
            }""")
            self.assertGreater(
                probe["overlap"], 0,
                f"the pool canvas must extend behind the mobile intro at {width}px: {probe}"
            )
            self.assertTrue(
                probe["tapTarget"],
                f"taps on the copy area must hit the pool canvas at {width}px: {probe}"
            )
            self.assertEqual(probe["copyPointerEvents"], "none")
            self.assertTrue(
                probe["actionTarget"],
                f"the menu CTA must remain the pointer target at {width}px: {probe}"
            )
            self.assertEqual(probe["actionPointerEvents"], "auto")

            p.evaluate("""() => {
                const canvas = document.querySelector(".pool-water");
                const context = canvas.getContext("2d");
                const originalEllipse = context.ellipse;
                window.__poolTapCount = 0;
                window.__poolRingDraws = 0;
                context.ellipse = function () {
                    window.__poolRingDraws += 1;
                    return originalEllipse.apply(this, arguments);
                };
                canvas.addEventListener("pointerdown", () => {
                    window.__poolTapCount += 1;
                });
            }""")
            before = p.evaluate("document.querySelector('.pool-water').toDataURL()")
            p.wait_for_timeout(140)
            after = p.evaluate("document.querySelector('.pool-water').toDataURL()")
            self.assertNotEqual(
                before, after,
                f"the pool water frame must keep animating at {width}px"
            )
            p.mouse.click(probe["tapX"], probe["tapY"])
            p.wait_for_function("window.__poolTapCount === 1 && window.__poolRingDraws > 0")
            self.assertEqual(p.evaluate("window.__poolTapCount"), 1)
            if artifacts:
                os.makedirs(artifacts, exist_ok=True)
                p.locator(".hero").screenshot(
                    path=os.path.join(artifacts, f"site-pisun-pool-mobile-{width}.png")
                )


    def test_pi_sun_clouds_render_only_in_safe_sky_and_are_captured(self):
        """Animated clouds remain visible but never cover the Pi dial or hero text."""
        p = self.page
        p.emulate_media(color_scheme="light", reduced_motion="no-preference")
        artifacts = os.environ.get("WIFIYAR_BROWSER_ARTIFACTS")
        for label, width in (("mobile-360", 360), ("desktop-1440", 1440)):
            p.set_viewport_size({"width": width, "height": 900})
            p.goto(self.origin + "/index.html")
            p.wait_for_function("document.fonts.status === 'loaded'")
            p.wait_for_function(
                "() => { const c=document.querySelector('.hero>.pi-clouds'); "
                "return c && c.width>0 && c.height>0; }"
            )
            p.wait_for_function("""() => {
                const c = document.querySelector(".hero>.pi-clouds");
                if (!c) return false;
                const d = c.getContext("2d").getImageData(0,0,c.width,c.height).data;
                for (let i=3; i<d.length; i+=4) if (d[i] > 0) return true;
                return false;
            }""")
            probe = p.evaluate("""() => {
                const hero = document.querySelector(".hero");
                const cloud = document.querySelector(".hero>.pi-clouds");
                const canvasRect = cloud.getBoundingClientRect();
                const sun = document.querySelector(".hero-photo").getBoundingClientRect();
                const data = cloud.getContext("2d").getImageData(0,0,cloud.width,cloud.height).data;
                const sx = cloud.width / canvasRect.width;
                const sy = cloud.height / canvasRect.height;
                const cx = sun.left + sun.width / 2;
                const cy = sun.top + sun.height / 2;
                const radius = Math.min(sun.width, sun.height) * .51 + 5;
                const protectedText = [];
                if (innerWidth > 720) {
                    hero.querySelectorAll(".tag,h1,p,.hero-actions").forEach(el => {
                        protectedText.push(el.getBoundingClientRect());
                    });
                }
                let alphaPixels = 0, sunOverlapPixels = 0, textOverlapPixels = 0;
                for (let y = 0; y < cloud.height; y++) {
                    for (let x = 0; x < cloud.width; x++) {
                        if (data[(y * cloud.width + x) * 4 + 3] === 0) continue;
                        alphaPixels++;
                        const px = canvasRect.left + (x + .5) / sx;
                        const py = canvasRect.top + (y + .5) / sy;
                        if ((px - cx) ** 2 + (py - cy) ** 2 <= radius ** 2) sunOverlapPixels++;
                        if (protectedText.some(b =>
                            px >= b.left - 2 && px <= b.right + 2 &&
                            py >= b.top - 2 && py <= b.bottom + 2
                        )) textOverlapPixels++;
                    }
                }
                return {
                    alphaPixels, sunOverlapPixels, textOverlapPixels,
                    cloudZ: getComputedStyle(cloud).zIndex,
                    heroIsolation: getComputedStyle(hero).isolation,
                    sunPosition: getComputedStyle(document.querySelector(".hero-photo")).position,
                    viewport: innerWidth,
                    canvasHeight: canvasRect.height,
                    sunRect: {x:sun.left,y:sun.top,width:sun.width,height:sun.height}
                };
            }""")
            self.assertGreater(probe["alphaPixels"], 0, f"cloud canvas must actually draw: {probe}")
            self.assertEqual(
                probe["sunOverlapPixels"], 0,
                f"no cloud pixels may cover the Pi dial's protected circle: {probe}"
            )
            self.assertEqual(
                probe["textOverlapPixels"], 0,
                f"no cloud pixels may cross hero text or booking controls: {probe}"
            )
            self.assertEqual(probe["cloudZ"], "-1", f"clouds remain behind hero content: {probe}")
            self.assertEqual(
                probe["heroIsolation"], "isolate",
                f"hero contains its stacking context: {probe}",
            )
            self.assertEqual(probe["sunPosition"], "relative", f"sun remains above the cloud layer: {probe}")
            before = p.evaluate("document.querySelector('.hero>.pi-clouds').toDataURL()")
            p.wait_for_timeout(550)
            after = p.evaluate("document.querySelector('.hero>.pi-clouds').toDataURL()")
            self.assertNotEqual(before, after, f"cloud artwork must continue to animate: {probe}")
            if artifacts:
                os.makedirs(artifacts, exist_ok=True)
                p.locator(".hero").screenshot(
                    path=os.path.join(artifacts, f"site-pisun-clouds-behind-sun-{label}.png")
                )

    def test_clouds_are_gone_at_night(self):
        page = self.page
        page.emulate_media(color_scheme="dark", reduced_motion="reduce")
        page.goto(self.origin + "/index.html")
        page.wait_for_function(
            "() => document.querySelector('.hero>.pi-clouds').width > 0"
        )
        self.assertEqual(
            page.evaluate("""() => {
                const canvas = document.querySelector('.hero>.pi-clouds');
                const pixels = canvas.getContext('2d').getImageData(
                    0, 0, canvas.width, canvas.height
                ).data;
                let count = 0;
                for (let i = 3; i < pixels.length; i += 4) {
                    if (pixels[i]) count++;
                }
                return count;
            }"""),
            0,
        )

    def test_slot_legend_uses_the_same_colours_as_the_grid(self):
        page = self.open(self.tomorrow())
        for nth, css_class in (
            (1, "free:not(.hi):not(.lo)"),
            (2, "free.hi"),
            (3, "free.lo"),
        ):
            slot = page.locator(f"#grid .slot.{css_class}")
            if not slot.count():
                continue
            self.assertEqual(
                page.locator(f".gleg span:nth-child({nth}) i").evaluate(
                    "e => getComputedStyle(e).backgroundColor"
                ),
                slot.first.evaluate("e => getComputedStyle(e).backgroundColor"),
                f"legend entry {nth} matches .slot.{css_class}",
            )

    def test_waiter_request_retry_after_lost_response_does_not_duplicate(self):
        p = self.open(self.tomorrow())
        p.evaluate("""() => {
            const realFetch = window.fetch.bind(window);
            window.__waiterIdemKeys = [];
            let loseFirstResponse = true;
            window.fetch = (url, options) => {
                if (String(url).includes("/public/service-calls")) {
                    window.__waiterIdemKeys.push(options.headers["Idempotency-Key"]);
                    const response = realFetch(url, options);
                    if (loseFirstResponse) {
                        loseFirstResponse = false;
                        return response.then(() => Promise.reject(new TypeError("simulated lost response")));
                    }
                    return response;
                }
                return realFetch(url, options);
            };
        }""")
        p.click("#waiterCallBtn")
        p.wait_for_function(
            "document.getElementById('waiterModal').style.display === 'block' && "
            "Array.from(document.querySelectorAll('#waiterResource option')).some(option => option.value === 's7')"
        )
        p.select_option("#waiterResource", "s7")
        p.fill("#waiterNote", "آب لطفاً")
        p.click("#waiterSubmit")
        p.wait_for_function(
            "document.getElementById('waiterToast').textContent.includes('ارتباط با سرور کافه برقرار نشد')"
        )
        first = self.e.conn.execute(
            "SELECT * FROM cafe_service_calls WHERE status='open' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        self.assertIsNotNone(first, "the first request reached the server despite its lost response")
        self.assertEqual(first["note"], "آب لطفاً")
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) FROM cafe_service_calls").fetchone()[0], 1)
        p.click("#waiterSubmit")
        p.wait_for_function(
            "document.getElementById('waiterToast').textContent.includes('ثبت شد')"
        )
        keys = p.evaluate("window.__waiterIdemKeys")
        self.assertEqual(len(keys), 2)
        self.assertEqual(keys[0], keys[1], "the retry must reuse the original idempotency key")
        self.assertEqual(self.e.conn.execute("SELECT COUNT(*) FROM cafe_service_calls").fetchone()[0], 1)
        self.assertEqual(
            self.e.conn.execute(
                "SELECT COUNT(*) FROM notify_outbox WHERE ref=?", (first["public_id"],)
            ).fetchone()[0],
            1,
            "a retry must not enqueue another staff notification"
        )

if __name__ == "__main__":
    unittest.main()

