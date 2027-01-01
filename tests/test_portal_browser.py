"""The café-order, queue, label and guest-internet pages in a REAL browser (Chromium) against the live server: the JavaScript works, nothing the pages need is blocked by the
Content-Security-Policy (including the redirect to the bank after a form post), and the live status / queue updates arrive by themselves. Skipped without Playwright/Chromium."""
import re, socket, sqlite3, threading, unittest
from datetime import datetime, timezone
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
from wifiyar import health, util
from wifiyar.services import food, accounts, wallet, withdrawals, seats as seat_service

MAC, IP = "aa:bb:cc:00:00:41", "10.5.0.41"
def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p

# The panel shows Persian digits; compare amounts and clocks in Latin digits.
LATIN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")

FAKE_AUDIO = """
window.__tones = [];
window.AudioContext = function () {
  var context = this;
  this.state = "suspended";
  this.destination = {};
  this.resume = function () {
    if (!window.__blocked) context.state = "running";
    return Promise.resolve();
  };
  this.createGain = function () { return {gain: {value: 0}, connect: function () {}}; };
  this.createOscillator = function () {
    return {frequency: {value: 0}, connect: function () {}, stop: function () {},
            start: function () { window.__tones.push(this.frequency.value); }};
  };
};
"""

@unittest.skipUnless(HAVE, "Playwright/Chromium not available")
class TestPortalPagesInBrowser(BrowserHelpers, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.e = WebEnv(gateway=True)
        cls.e.clock.t = datetime.now(timezone.utc).replace(microsecond=0)
        cls.e.worker.gateway = cls.e.gateway
        for u, r in (("cash", "cashier"), ("mgr", "manager")):
            cls.e.add_staff(u, r)
        # the browser uses the real clock: open all day
        from wifiyar import settings as S
        S.set_many(cls.e.conn, {"open_time": "00:00", "close_time": "24:00"}, "test")
        cls.e.router.add_host(MAC, IP)
        cls.pid = cls.e.plan(sell_online=1, price=20000, name="یک ساعته", devices=1)
        now = util.iso()
        cls.latte = cls.e.conn.execute(
            "INSERT INTO menu_items(name,category,price,created_at,updated_at) VALUES('لاته','نوشیدنی',90000,?,?)",
            (now, now)
        ).lastrowid
        cls.cake = cls.e.conn.execute(
            "INSERT INTO menu_items(name,category,price,created_at,updated_at) VALUES('کیک','دسر',60000,?,?)",
            (now, now)
        ).lastrowid
        cls.seat = cls.e.conn.execute(
            "INSERT INTO resources(code,name,capacity,price_per_hour,per_person,whole_only,walkin_only,created_at,updated_at) VALUES('seat-b','صندلی میز وسط',10,40000,1,0,1,?,?)",
            (now, now)
        ).lastrowid
        cls.port = free_port()
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.srv = make_server("127.0.0.1", cls.port, cls.e.app, threaded=True)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()
    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.e.close()
    def setUp(self):
        for t in (
            "seat_sessions",
            "payments",
            "food_refunds",
            "food_orders",
            "wallet_topups",
            "charge_payments",
            "guest_orders",
            "credit_grants",
            "tokens",
            "orders"
        ):
            self.e.conn.execute(f"DELETE FROM {t}")
        self.ctx = self.browser.new_context(viewport={"width": 420, "height": 860})
        self.errors = []
        self.csp = []
        self.failed = []
        self.page = self.newpage()
    def tearDown(self):
        self.ctx.close()
        self.assertEqual(self.errors, [], "no JavaScript errors")
        self.assertEqual(self.csp, [], "nothing blocked by the Content-Security-Policy")
    def staff(self, who="cash"):
        tok = self.page.request.get(f"{self.base}/api/v1/csrf").json()["data"]["csrf_token"]
        r = self.page.request.post(
            f"{self.base}/api/v1/auth/login",
            data={"username": who, "password": "a-very-long-passphrase"},
            headers={"X-CSRF-Token": tok}
        )
        self.assertEqual(r.status, 200, r.text())
    def until(self, fn, what, timeout=15.0):
        import time
        end = time.time() + timeout
        last = None
        while time.time() < end:
            try:
                if fn():
                    return
            except Exception as e:
                last = e
            time.sleep(0.25)
        self.fail(f"timed out waiting for: {what} {last or ''}")
    def bank(self):
        """The browser followed the form POST's redirect to the bank. Chromium's form-action check also covers that redirect, so reaching the bank proves the CSP allows it
        (the test gateway host does not exist, so the request itself fails with ERR_NAME_NOT_RESOLVED - that is the success signal). Returns the gateway authority."""
        self.until(
            lambda: any(u.startswith("https://pay.example/") for u in self.failed),
            "the browser to reach the bank"
        )
        return [u for u in self.failed if u.startswith("https://pay.example/")][-1].rsplit("/", 1)[-1]
    def newpage(self):
        p = self.ctx.new_page()
        p.on("pageerror", lambda x: self.errors.append(str(x)))
        p.on("requestfailed", lambda r: self.failed.append(r.url))
        p.on(
            "console",
            lambda m: self.csp.append(m.text) if "Content Security Policy" in m.text
            or "Refused to" in m.text else None
        )
        return p
    def back_from_bank(self):
        """The test bank does not exist, so the tab is stuck on the browser's error page: carry on in a fresh tab of the same browser session (same cookies)."""
        old = self.page
        self.page = self.newpage()
        old.close()
    def text(self, sel):
        return self.page.inner_text(sel)
    def row(self):
        return self.e.conn.execute("SELECT * FROM food_orders ORDER BY id DESC").fetchone()
    def srow(self, u):
        return self.e.conn.execute("SELECT * FROM staff WHERE username=?", (u,)).fetchone()

    def test_visual_acceptance_screenshots_for_portal_and_staff_login(self):
        """Capture the customer portal and staff sign-in on small and desktop viewports without page overflow."""
        for label, width in (("mobile-320", 320), ("mobile-360", 360), ("desktop-1440", 1440)):
            self.page.set_viewport_size({"width": width, "height": 900})
            for page_name, route in (("customer-portal", "/portal/"), ("staff-login", "/admin/login")):
                self.page.goto(f"{self.base}{route}")
                self.page.wait_for_selector("body")
                if page_name == "customer-portal":
                    self.assertIn("pi", self.page.locator("body").get_attribute("class").split())
                    self.assertEqual(self.page.locator("header .pi-sun").count(), 1)
                    self.assertEqual(self.page.locator("body>.pi-clouds").count(), 1)
                    self.assertEqual(self.page.locator("header .pi-water").count(), 1)
                    self.page.wait_for_function("""() => {
                        const c = document.querySelector("body.pi>.pi-clouds");
                        if (!c || !c.width || !c.height) return false;
                        const d = c.getContext("2d").getImageData(0,0,c.width,c.height).data;
                        for (let i=3; i<d.length; i+=4) if (d[i] > 0) return true;
                        return false;
                    }""")
                    self.assertEqual(
                        self.page.locator("body.pi>.pi-clouds").evaluate(
                            "(c) => getComputedStyle(c).zIndex"
                        ),
                        "-1",
                        "portal clouds paint behind customer content"
                    )
                    self.assertEqual(
                        self.page.locator("body.pi").evaluate("(b) => getComputedStyle(b).isolation"),
                        "isolate",
                        "portal sky has an isolated background stacking context"
                    )
                metrics = self.capture_visual(
                    self.page,
                    f"{page_name}-{label}.png"
                )
                self.assertLessEqual(
                    metrics["scroll_width"],
                    metrics["client_width"] + 1,
                    f"{page_name} {label} document must not overflow horizontally: {metrics}"
                )

    def test_portal_clouds_are_hidden_in_dark_mode(self):
        page = self.page
        page.emulate_media(color_scheme="dark", reduced_motion="reduce")
        page.add_init_script(
            """(() => {
                const originalFill = CanvasRenderingContext2D.prototype.fill;
                window.__piCloudFillAlphas = [];
                function publish() {
                    const root = document.body || document.documentElement;
                    if (!root) return;
                    let probe = document.getElementById("pi-cloud-probe");
                    if (!probe) {
                        probe = document.createElement("output");
                        probe.id = "pi-cloud-probe";
                        probe.hidden = true;
                        root.appendChild(probe);
                    }
                    probe.setAttribute("data-count", String(window.__piCloudFillAlphas.length));
                    probe.setAttribute("data-alphas", window.__piCloudFillAlphas.join(","));
                }
                const observer = new MutationObserver(publish);
                if (document.documentElement) {
                    observer.observe(document.documentElement, {childList: true, subtree: true});
                }
                document.addEventListener("DOMContentLoaded", publish);
                CanvasRenderingContext2D.prototype.fill = function () {
                    if (this.canvas && this.canvas.classList.contains("pi-clouds")) {
                        window.__piCloudFillAlphas.push(this.globalAlpha);
                        publish();
                    }
                    return originalFill.apply(this, arguments);
                };
                publish();
            })();"""
        )
        page.goto(f"{self.base}/portal/")
        probe = page.locator("#pi-cloud-probe")
        probe.wait_for(state="attached")
        self.until(
            lambda: int(probe.get_attribute("data-count") or "0") >= 3,
            "portal cloud draw calls",
        )
        cloud_alphas = [
            float(value) for value in (probe.get_attribute("data-alphas") or "").split(",")
            if value
        ]
        self.assertGreaterEqual(len(cloud_alphas), 3)
        self.assertTrue(
            all(alpha == 0 for alpha in cloud_alphas),
            "portal cloud drawing must use zero opacity in dark mode",
        )

    def test_worker_failure_banner_is_visible_and_responsive(self):
        """Show branch-scoped cashiers the Worker outage and capture mobile/desktop evidence."""
        self.e.add_staff("branch-cashier", "cashier", branch_id=1)
        self.e.worker._progress("last-good-step")
        self.e.clock.advance(health.worker_stale_after(self.e.cfg))
        self.staff("branch-cashier")
        p = self.page

        for label, width in (("mobile-320", 320), ("mobile-360", 360), ("desktop-1440", 1440)):
            p.set_viewport_size({"width": width, "height": 900})
            p.goto(f"{self.base}/admin/")
            banner = p.locator('[role="alert"]')
            banner.wait_for(state="visible")
            self.assertIn("کارهای پس‌زمینه در دسترس نیستند", banner.inner_text())
            metrics = self.capture_visual(p, f"worker-down-{label}.png")
            self.assertLessEqual(
                metrics["scroll_width"],
                metrics["client_width"] + 1,
                f"worker alert must not cause horizontal overflow at {width}px: {metrics}"
            )

        self.e.worker._progress("recovered-step")
        p.reload()
        self.assertEqual(p.locator('[role="alert"]').count(), 0)



    def test_portal_and_staff_shells_have_accessible_landmarks_and_labels(self):
        p = self.page
        p.goto(f"{self.base}/portal/")
        self.assertEqual(p.locator("#main-content").count(), 1)
        self.assertEqual(p.locator(".skip-link").get_attribute("href"), "#main-content")
        self.assertEqual(p.locator('label[for="tokenCode"]').count(), 1)
        p.keyboard.press("Tab")
        self.assertEqual(p.evaluate("document.activeElement.className"), "skip-link")
        p.keyboard.press("Enter")
        self.assertEqual(p.evaluate("document.activeElement.id"), "main-content")

        for width in (320, 375, 768, 1024, 1440):
            p.set_viewport_size({"width": width, "height": 900})
            metrics = p.evaluate(
                "() => ({scroll: document.documentElement.scrollWidth, client: document.documentElement.clientWidth})"
            )
            self.assertLessEqual(
                metrics["scroll"], metrics["client"] + 1,
                f"portal overflows at {width}px: {metrics}"
            )

        context = self.browser.new_context()
        try:
            guest = context.new_page()
            guest.goto(f"{self.base}/admin/login")
            self.assertEqual(guest.locator("#main-content").count(), 1)
            for field in ("staffUsername", "staffPassword", "staffTotp"):
                self.assertEqual(guest.locator(f'label[for="{field}"]').count(), 1, field)
            self.assertEqual(guest.locator(".skip-link").get_attribute("href"), "#main-content")
        finally:
            context.close()

    def test_codes_the_clerk_reads_keep_latin_digits_and_redeem(self):
        """The Persian-digit pass must not touch codes: sale, correction message, two-step key."""
        from wifiyar.services import shifts
        before = sqlite3.connect(":memory:", check_same_thread=False)
        self.e.conn.backup(before)
        self.addCleanup(before.backup, self.e.conn)  # the sale must not leak into the next test
        shifts.open_shift(self.e.conn, self.e.cfg, self.srow("mgr"), 0)
        self.staff("mgr")
        p = self.page
        latin = re.compile(r"[A-Z0-9 -]+")
        p.goto(f"{self.base}/admin/pos")
        p.locator("button[value=token]").click()
        shown = p.inner_text("span.code")
        self.assertRegex(shown, latin)
        self.assertTrue(latin.fullmatch(shown), shown)
        p.goto(f"{self.base}/admin/orders")
        p.locator('input[name="reason"]').first.fill("test")
        p.locator('form[action$="/correct"] button').first.click()
        codes = p.locator(".flash code").all_inner_texts()
        self.assertTrue(codes and all(latin.fullmatch(c) for c in codes), p.inner_text("body")[:600])
        p.goto(f"{self.base}/admin/2fa")
        p.locator("form button.ghost, form button:not(.small)").last.click()
        key = p.inner_text("span.code")
        self.assertTrue(latin.fullmatch(key), key)
        guest = self.browser.new_context()
        try:
            g = guest.new_page()
            g.goto(f"{self.base}/portal/")
            g.fill('input[name="code"]', codes[0])
            g.click('form[action="/portal/token-login"] button')
            g.wait_for_load_state()
            self.assertNotIn("توکن نامعتبر است", g.inner_text("body"))
        finally:
            guest.close()

    def test_shamsi_picker_never_sends_a_date_it_does_not_show(self):
        self.staff("mgr")
        p = self.page
        p.goto(f"{self.base}/admin/reservations")
        p.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")
        field = p.locator('input[name="date"]').first
        day, month, year = [field.locator("xpath=following-sibling::span[1]/select").nth(i) for i in range(3)]
        year.select_option("1405")
        month.select_option("6")
        day.select_option("31")
        self.assertEqual(field.input_value(), "2026-09-22")
        month.select_option("7")
        self.assertEqual(day.input_value(), "30")
        self.assertEqual(field.input_value(), "2026-10-22")
        day.select_option("")
        self.assertEqual(field.input_value(), "")

    def test_persian_digits_leave_paths_alone_and_reach_dropdowns(self):
        self.staff("mgr")
        p = self.page
        p.goto(f"{self.base}/admin/pos")
        p.evaluate("""() => {
            document.body.insertAdjacentHTML('beforeend',
              '<p id="t1">هر 24 ساعت در «/var/lib/wy9/bk/» و BACKUP_COPY_DIR=/mnt/disk2</p>' +
              '<select id="t2"><option value="a">40,000 تومان</option><option>12</option></select>');
        }""")
        self.assertEqual(p.inner_text("#t1"), "هر ۲۴ ساعت در «/var/lib/wy9/bk/» و BACKUP_COPY_DIR=/mnt/disk2")
        self.assertEqual(p.locator("#t2 option").all_text_contents(), ["۴۰,۰۰۰ تومان", "12"])  # no value: the text is sent

    def test_order_page_cart_bank_redirect_and_live_status(self):
        p = self.page
        p.set_viewport_size({"width": 360, "height": 800})
        p.goto(f"{self.base}/order")
        p.wait_for_selector("#order-form")
        self.assertTrue(p.is_disabled("#pay-btn"), "nothing chosen yet")
        plus = p.locator(f'input[name="qty_{self.latte}"]').locator("xpath=following-sibling::button")
        plus.click()
        plus.click()
        p.locator(f'input[name="qty_{self.cake}"]').locator("xpath=following-sibling::button").click()
        self.assertIn("۲۴۰", p.inner_text("#total"))
        self.assertFalse(p.is_disabled("#pay-btn"))
        minus = p.locator(f'input[name="qty_{self.cake}"]').locator("xpath=preceding-sibling::button")
        minus.click()
        self.assertIn("۱۸۰", p.inner_text("#total"))
        p.locator(f'input[name="qty_{self.cake}"]').locator("xpath=following-sibling::button").click()
        p.fill('input[name="name"]', "علی")
        p.fill('input[name="note"]', "بدون شکر")
        # the form POST was redirected to the bank: the CSP form-action allowed it;
        # self.assertEqual((fo["status"], fo["amount"], fo["name"], fo["note"]), ("awaiting_payment", 240000,
        # "علی", "بدون شکر"))
        p.click("#pay-btn")
        a = self.bank()
        fo = self.row()
        self.e.gw.pay(a)
        self.back_from_bank()
        p = self.page
        p.goto(f"{self.base}/payment/callback/zarinpal?Authority={a}&Status=OK")
        p.wait_for_selector("#ticket")
        self.assertEqual(p.inner_text("#tnum"), "۱")
        self.assertIn("علی", p.inner_text("#tname"))
        self.assertIn("ثبت شد", p.inner_text("#tstatus"))
        self.until(
            lambda: p.locator(".pi-progress line.on").count() == 10,
            "the paid Pi sun to fill 10 of 32 rays"
        )
        self.capture_visual(p, "order-pisun-progress-paid.png")
        food.advance(self.e.conn, fo["id"], "preparing", self.srow("cash"))
        self.until(lambda: "در حال آماده" in self.text("#tstatus"), "status: preparing")
        self.until(
            lambda: p.locator(".pi-progress line.on").count() == 21,
            "the preparing Pi sun to fill 21 of 32 rays"
        )
        self.capture_visual(p, "order-pisun-progress-preparing.png")
        food.advance(self.e.conn, fo["id"], "ready", self.srow("cash"))
        self.until(lambda: "آماده است" in self.text("#tstatus"), "status: ready")
        self.assertIn("st-ready", p.get_attribute("#tstatus", "class"))
        self.until(
            lambda: p.locator(".pi-progress line.on").count() == 32
            and p.locator(".pi-progress.ready").count() == 1,
            "the ready Pi sun to fill all rays and glow"
        )
        self.capture_visual(p, "order-pisun-progress-ready.png")
        food.advance(self.e.conn, fo["id"], "delivered", self.srow("cash"))
        self.until(lambda: "تحویل داده شد" in self.text("#tstatus"), "status: delivered")
        self.until(
            lambda: p.locator(".pi-progress line.on").count() == 32
            and p.locator(".pi-progress.ready").count() == 0,
            "the delivered Pi sun to remain full without the ready glow"
        )
        self.capture_visual(p, "order-pisun-progress-delivered.png")
    def test_sold_out_item_cannot_be_chosen(self):
        self.e.conn.execute("UPDATE menu_items SET sold_out=1 WHERE id=?", (self.cake,))
        try:
            p = self.page
            p.goto(f"{self.base}/order")
            p.wait_for_selector("#order-form")
            self.assertEqual(p.locator(f'input[name="qty_{self.cake}"]').count(), 0)
            self.assertIn("تمام شد", p.inner_text("#order-form"))
        finally:
            self.e.conn.execute("UPDATE menu_items SET sold_out=0")
    def test_queue_page_updates_by_itself_auto_prints_and_takes_counter_orders(self):
        self.staff("cash")
        p = self.page
        p.add_init_script("try{localStorage.setItem('wy_autoprint','1')}catch(e){}")
        p.goto(f"{self.base}/admin/queue")
        p.wait_for_selector("#cards")
        self.assertTrue(p.is_checked("#autoprint"))
        p.click("#snd")
        self.assertIn("صدا فعال", p.inner_text("#snd"))
        self.assertEqual(p.locator(".qcard").count(), 0)
        # arrives while the page is open
        food.create_counter(
            self.e.conn,
            self.e.cfg,
            name="مریم",
            items=[{"menu_id": self.latte, "qty": 1}],
            method="cash",
            staff=self.srow("mgr")
        )
        p.wait_for_selector(".qcard", timeout=15000)
        self.assertIn("مریم", p.inner_text("#cards"))
        p.wait_for_selector("iframe.hidden-frame", state="attached", timeout=8000)
        self.assertIn(
            "/label?print=1",
            p.get_attribute("iframe.hidden-frame", "src"),
            "the label of the NEW order is sent to the printer"
        )
        p.locator("summary", has_text="سفارش جدید در پیشخان").click()
        p.fill(f'input[name="qty_{self.cake}"]', "2")
        p.fill('form[action="/admin/queue/counter"] input[name="name"]', "سارا")
        p.click("text=ثبت سفارش و دریافت پول")
        p.wait_for_selector(".qcard:has-text('سارا')")
        self.assertIn("پیشخان", p.inner_text(".qcard:has-text('سارا')"))
        self.assertEqual(
            self.e.conn.execute("SELECT COUNT(*) c FROM food_orders WHERE status='paid'").fetchone()["c"], 2
        )
        card = p.locator(".qcard:has-text('سارا')")
        card.locator("button", has_text="شروع آماده‌سازی").click()
        p.wait_for_selector(".qcard.q-preparing:has-text('سارا')")
        p.locator(".qcard:has-text('سارا') button", has_text="آماده شد").click()
        p.wait_for_selector(".qcard.q-ready:has-text('سارا')")
        p.locator(".qcard:has-text('سارا') button", has_text="تحویل شد").click()
        self.until(lambda: "سارا" not in self.text("#cards"), "delivered order leaves the queue")
        self.assertEqual(
            self.e.conn.execute("SELECT status FROM food_orders WHERE name='سارا'").fetchone()["status"],
            "delivered"
        )
    def test_label_page_prints_itself_only_when_asked(self):
        o, _ = food.create_counter(
            self.e.conn,
            self.e.cfg,
            name="رضا",
            items=[{"menu_id": self.latte, "qty": 1}],
            method="cash",
            staff=self.srow("mgr")
        )
        self.staff("cash")
        p = self.page
        p.add_init_script("window.__printed=0; window.print=function(){window.__printed++}")
        p.goto(f"{self.base}/admin/queue/{o['id']}/label")
        p.wait_for_selector(".label")
        self.assertIn("رضا", p.inner_text(".label"))
        self.assertEqual(p.evaluate("window.__printed"), 0, "no print without ?print=1")
        p.click("#printbtn")
        self.assertEqual(p.evaluate("window.__printed"), 1)
        p.goto(f"{self.base}/admin/queue/{o['id']}/label?print=1")
        self.until(lambda: p.evaluate("window.__printed") == 1, "the label prints itself", 4)
    def test_pos_shortcuts_only_move_focus_and_never_submit(self):
        self.staff("cash")
        p = self.page
        for label, width in (("mobile-320", 320), ("mobile-360", 360), ("desktop-1440", 1440)):
            p.set_viewport_size({"width": width, "height": 900})
            p.goto(f"{self.base}/admin/pos")
            metrics = self.capture_visual(p, f"pos-shortcuts-{label}.png")
            self.assertLessEqual(
                metrics["scroll_width"],
                metrics["client_width"] + 1,
                f"POS must not overflow at {width}px: {metrics}",
            )
            token_button = p.locator("#pos-token-sale")
            phone_input = p.locator("#pos-customer-phone")

            p.keyboard.press("F2")
            self.assertTrue(token_button.evaluate("(element) => document.activeElement === element"))
            self.assertEqual(self.e.conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0], 0)

            p.keyboard.press("F3")
            self.assertTrue(phone_input.evaluate("(element) => document.activeElement === element"))
            self.assertEqual(self.e.conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0], 0)

    def test_seat_entry_and_exit_sounds_are_opt_in(self):
        self.staff("cash")
        p = self.page
        import time

        def wait_for_tone(frequency):
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                if frequency in p.evaluate("window.__wiyarTones"):
                    return
                time.sleep(0.05)
            self.fail(f"expected {frequency}Hz seating tone; observed {p.evaluate('window.__wiyarTones')}")

        p.add_init_script("""
            window.__wiyarTones = [];
            window.AudioContext = function () {
                this.state = "running";
                this.destination = {};
                this.resume = function () { return Promise.resolve(); };
                this.createGain = function () {
                    return {gain: {value: 0}, connect: function () {}};
                };
                this.createOscillator = function () {
                    var oscillator = {
                        frequency: {value: 0},
                        connect: function () {},
                        start: function () { window.__wiyarTones.push(this.frequency.value); },
                        stop: function () {}
                    };
                    return oscillator;
                };
            };
        """)
        p.set_viewport_size({"width": 320, "height": 900})
        p.goto(f"{self.base}/admin/seats")
        small = self.capture_visual(p, "seat-sound-mobile-320.png")
        self.assertLessEqual(
            small["scroll_width"],
            small["client_width"] + 1,
            f"seating page must not overflow at 320px: {small}",
        )

        p.set_viewport_size({"width": 360, "height": 900})
        mobile = self.capture_visual(p, "seat-sound-mobile-360.png")
        self.assertLessEqual(mobile["scroll_width"], mobile["client_width"] + 1)
        button = p.locator("#seat-sound-toggle")
        self.assertEqual(button.get_attribute("aria-pressed"), "false")
        self.assertEqual(p.evaluate("window.__wiyarTones.length"), 0)

        button.click()
        self.assertEqual(button.get_attribute("aria-pressed"), "true")
        self.assertEqual(p.evaluate("window.__wiyarTones[0]"), 660)

        staff = self.srow("cash")
        session, created = seat_service.start(
            self.e.conn,
            self.e.cfg,
            resource_id=self.seat,
            people=1,
            name="آزمایش صدا",
            phone=None,
            note=None,
            staff=staff,
            idem_key="seat-sound-entry-exit",
        )
        self.assertTrue(created)
        p.evaluate("window.dispatchEvent(new Event('focus'))")
        wait_for_tone(880)
        self.assertEqual(
            p.locator('.seatcard[data-session-id="' + str(session["id"]) + '"]').count(),
            1,
        )

        p.set_viewport_size({"width": 1440, "height": 900})
        p.evaluate("window.dispatchEvent(new Event('focus'))")
        desktop = self.capture_visual(p, "seat-sound-desktop-1440.png")
        self.assertLessEqual(desktop["scroll_width"], desktop["client_width"] + 1)

        seat_service.stop(self.e.conn, self.e.cfg, session["id"], staff)
        p.evaluate("window.dispatchEvent(new Event('focus'))")
        wait_for_tone(440)
        self.assertIn(880, p.evaluate("window.__wiyarTones"))
        self.assertIn(440, p.evaluate("window.__wiyarTones"))

    def wait_until(self, page, expression):
        """Poll from the test: the page's CSP forbids wait_for_function."""
        for _ in range(60):
            if page.evaluate(expression):
                return
            page.wait_for_timeout(50)
        self.fail(f"never true: {expression}")

    def test_seat_sounds_stay_on_after_the_page_forms_reload_it(self):
        """Entry and exit are ordinary form posts: the choice and the known cards must survive the reload."""
        from wifiyar.services import shifts
        before = sqlite3.connect(":memory:", check_same_thread=False)
        self.e.conn.backup(before)
        self.addCleanup(before.backup, self.e.conn)
        self.staff("cash")
        p = self.page
        p.add_init_script(FAKE_AUDIO)
        p.goto(f"{self.base}/admin/seats")
        p.click("#seat-sound-toggle")
        p.locator('form[action="/admin/seats/start"] button').first.click()
        p.wait_for_load_state()
        self.assertEqual(p.get_attribute("#seat-sound-toggle", "aria-pressed"), "true")
        self.wait_until(p, "window.__tones.includes(880)")
        p.locator(".stopform button").first.click()
        p.wait_for_load_state()
        self.wait_until(p, "window.__tones.includes(440)")

    def test_a_blocked_sound_says_so_and_plays_on_the_next_touch(self):
        self.staff("cash")
        p = self.page
        p.add_init_script(FAKE_AUDIO + "window.__blocked = true;")
        p.goto(f"{self.base}/admin/seats")
        p.evaluate("sessionStorage.setItem('wy-seat-sound', JSON.stringify({on: true, states: {}}))")
        p.reload()
        self.assertIn("لمس", p.inner_text("#seat-sound-toggle"))
        p.evaluate("window.__blocked = false")
        p.click("h1")
        self.wait_until(p, "document.getElementById('seat-sound-toggle').textContent.includes('فعال است')")

    def test_seats_page_clock_ticks_and_the_whole_flow_works_in_the_browser(self):
        self.staff("cash")
        p = self.page
        p.goto(f"{self.base}/admin/seats")
        p.wait_for_selector("#seats-wrap")
        self.assertIn("الان کسی ثبت نشده", p.inner_text("#seat-cards").translate(LATIN_DIGITS))
        p.select_option('select[name="resource"]', str(self.seat))
        p.fill('input[name="people"]', "2")
        p.fill('form[action="/admin/seats/start"] input[name="name"]', "مریم")
        p.click("text=ثبت ورود")
        p.wait_for_selector(".seatcard:has-text('مریم')")
        first = p.inner_text(".seatcard .elapsed").translate(LATIN_DIGITS)
        p.wait_for_timeout(2300)
        self.assertNotEqual(
            first, p.inner_text(".seatcard .elapsed").translate(LATIN_DIGITS), "the clock ticks every second"
        )
        self.assertIn("هنوز رایگان", p.inner_text(".seatcard").translate(LATIN_DIGITS))
        self.assertIn("2 نفر", p.inner_text(".seatcard").translate(LATIN_DIGITS).replace("۲", "2"))
        from datetime import timedelta
        self.e.conn.execute(
            "UPDATE seat_sessions SET started_at=?", (util.iso(util.now() - timedelta(minutes=50)),)
        )
        p.reload()
        p.wait_for_selector(".seatcard:has-text('مریم')")
        p.click("text=خروج و محاسبهٔ هزینه")
        p.wait_for_selector(".seatcard.due")
        due = p.inner_text(".seatcard.due").translate(LATIN_DIGITS)
        self.assertIn("80,000", due)
        self.assertIn("60 دقیقه", due.replace("۶۰", "60"))
        s = self.e.conn.execute("SELECT * FROM seat_sessions").fetchone()
        self.assertEqual((s["status"], s["amount"], s["billed_minutes"]), ("ended", 80000, 60))
        with p.context.expect_page() as pg:
            p.click(".seatcard.due >> text=رسید")
        rec = pg.value
        rec.wait_for_load_state()
        self.assertIn("80,000", rec.inner_text("body").translate(LATIN_DIGITS))
        rec.close()
        p.click(".seatcard.due >> text=ثبت پرداخت")
        self.until(
            lambda: self.e.conn.execute("SELECT status FROM seat_sessions").fetchone()["status"] == "paid",
            "the payment is recorded"
        )
        p.wait_for_selector(".seatcard.due", state="detached")
        self.assertEqual(
            self.e.conn.execute("SELECT paid_with FROM seat_sessions").fetchone()["paid_with"], "cash"
        )
    def test_guest_buys_internet_in_the_browser_and_is_connected(self):
        p = self.page
        p.goto(
            f"{self.base}/portal/r/r1?mac={MAC}&ip={IP}&link-login-only=http://10.5.0.1/login&link-orig=http://example.com/"
        )
        p.goto(f"{self.base}/portal/")
        self.assertIn("اینترنت می‌خوای؟", p.inner_text("body"))
        p.click('a[href="/portal/internet"]')
        p.wait_for_selector("#gform")
        p.fill('input[name="phone"]', "09121234567")
        # POST -> 303 -> bank is allowed by form-action
        p.locator("button", has_text="۲۰").first.click()
        a = self.bank()
        self.assertEqual(self.e.conn.execute("SELECT kind,status FROM orders").fetchone()["kind"], "token")
        self.e.gw.pay(a)
        self.back_from_bank()
        p = self.page
        p.goto(f"{self.base}/payment/callback/zarinpal?Authority={a}&Status=OK")
        p.wait_for_load_state()
        acc = self.e.conn.execute("SELECT * FROM accounts WHERE kind='voucher'").fetchone()
        self.assertIsNotNone(acc)
        self.assertEqual(
            len(self.e.router.active_for(f"wy{acc['id']}")), 1, "the device is online with no account made"
        )
        p.goto(f"{self.base}/portal/account")
        self.assertRegex(p.inner_text("body"), r"[A-Z0-9]{4}-[A-Z0-9]{4}(?:-[A-Z0-9]{4})?")

    def test_a_customer_asks_for_money_and_the_clerk_pays_it_in_the_browser(self):
        """R-102 in a real browser: the portal button holds the money, the panel walks approve -> paid."""
        self.e.conn.execute("DELETE FROM wallet_withdrawals")
        aid = accounts.register_customer(self.e.conn, self.e.cfg, "علی", "09125550101", "Browser2026-pass")
        wallet.topup_counter(self.e.conn, self.e.cfg, account_id=aid, amount=80000, method="cash",
                             staff=self.srow("cash"))
        p = self.page
        p.goto(f"{self.base}/portal/r/r1?mac={MAC}&ip={IP}&link-login-only=http://10.5.0.1/login")
        p.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")
        form = p.locator('form[action="/portal/login"]')
        form.locator("input[name=username]").fill("09125550101")
        form.locator("input[name=password]").fill("Browser2026-pass")
        form.locator("button").click()
        p.goto(f"{self.base}/portal/account")
        self.assertIn("اعتبار هدیه قابل برداشت نیست", p.content())
        p.fill("form[action='/portal/wallet/withdraw'] input[name=amount]", "30000")
        p.click("form[action='/portal/wallet/withdraw'] button")
        self.until(lambda: "در حال رسیدگی" in p.content(), "the request is shown as being handled")
        self.assertEqual(wallet.balance(self.e.conn, aid), 50000, "the money is held at once")
        self.staff("mgr")
        p.goto(f"{self.base}/admin/withdrawals")
        self.assertIn("علی", p.inner_text("body"))
        p.click("button:has-text('دیدم')")
        p.wait_for_selector("button:has-text('واریز شد')")
        p.click("button:has-text('واریز شد')")
        self.until(lambda: withdrawals.get(self.e.conn, 1)["status"] == "done", "the request is marked paid")
        p.goto(f"{self.base}/admin/withdrawals")
        self.assertIn("درخواستی نیست", p.inner_text("body"))

if __name__ == "__main__":
    unittest.main()
