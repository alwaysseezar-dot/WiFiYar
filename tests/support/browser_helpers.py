"""Shared pieces of the Playwright tests: a clean database for every test, the calendar helpers, and the booking and
payment steps that many tests repeat (so a test reads as a story, not as thirty lines of clicks)."""
import os, time
from datetime import timedelta
from urllib.parse import urlparse
from zoneinfo import ZoneInfo
from wifiyar import settings, util

TZ = ZoneInfo("Asia/Tehran")
# Tables a test may fill. payments has no AUTOINCREMENT, so after a DELETE its next id is one an earlier test
# already used.
RESET_TABLES = (
    "wallet_entries",
    "wallet_topups",
    "charge_payments",
    "charges",
    "reservation_refunds",
    "payments",
    "reservations",
)

class BrowserHelpers:
    """Mixin for a TestCase that has `self.e` (WebEnv), `self.page`, `self.origin`, `self.api_base` and `self.tg`."""

    def capture_visual(self, page, filename):
        """Save browser evidence when CI provides an artifact folder and return document-width measurements."""
        artifacts = os.environ.get("WIFIYAR_BROWSER_ARTIFACTS")
        if artifacts:
            os.makedirs(artifacts, exist_ok=True)
            page.screenshot(path=os.path.join(artifacts, filename), full_page=True)
        return page.evaluate(
            "() => ({client_width: document.documentElement.clientWidth, "
            "scroll_width: document.documentElement.scrollWidth})"
        )

    # ---- state
    # -------------------------------------------------------------------------------------------------
    def reset_state(self):
        """Reset booking data and editable settings so browser tests cannot leak state into one another.
        The append-only ledger triggers are lifted only for this reset and put back exactly as they were: a stale ledger
        deposit would otherwise make fulfil() believe a re-used payment id was already booked and never confirm the booking."""
        c = self.e.conn
        settings.set_many(
            c,
            {
                key: spec[0] for key, spec in settings.SPEC.items()
                if key not in ("food_open_time", "food_close_time")
            },
            who="browser-test-reset"
        )
        for table in RESET_TABLES:
            c.execute(f"DELETE FROM {table}")
        triggers = c.execute(
            "SELECT name,sql FROM sqlite_master WHERE type='trigger' AND tbl_name IN ('ledger_transactions','ledger_lines')"
        ).fetchall()
        for t in triggers:
            c.execute(f"DROP TRIGGER {t['name']}")
        c.execute("DELETE FROM ledger_lines")
        c.execute("DELETE FROM ledger_transactions")
        for t in triggers:
            c.execute(t["sql"])

    # ---- waiting and data
    # --------------------------------------------------------------------------------------
    def until(self, fn, what, timeout=15.0):
        end = time.time() + timeout
        while time.time() < end:
            try:
                if fn():
                    return
            except Exception:
                pass
            time.sleep(0.25)
        self.fail(f"timed out waiting for: {what}")

    def tomorrow(self):
        return (util.now().astimezone(TZ).date() + timedelta(days=1)).isoformat()

    def row(self):
        """The newest reservation row."""
        return self.e.conn.execute("SELECT * FROM reservations ORDER BY id DESC").fetchone()

    # ---- the calendar
    # ------------------------------------------------------------------------------------------
    def open(self, day=None):
        p = self.page
        p.goto(self.origin + "/index.html")
        p.wait_for_selector("#grid .slot")
        if day:
            p.click(f'.dchip[data-date="{day}"]')
            p.wait_for_selector(f'#grid[data-date="{day}"] .slot')
        return p

    def slot(self, code, hhmm):
        """Locate a slot by the displayed local time, independent of configurable opening hours."""
        return f'.slot[data-code="{code}"][title^="{hhmm} ·"]'

    def pick(self, p, code, start, end_last_slot):
        for hhmm in (start, end_last_slot):    # centre it first: the sticky header and name column can lie over a cell
            p.eval_on_selector(
                self.slot(code, hhmm),
                "e => e.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'})"   # not mid-scroll
            )
            p.click(self.slot(code, hhmm))

    def open_booking_form(self, p, code="s6", start="18:00", end_last_slot="19:30"):
        """Pick the range and open the booking form (the modal)."""
        self.pick(p, code, start, end_last_slot)
        p.wait_for_function("!document.getElementById('sumGo').disabled")
        p.click("#sumGo")
        p.wait_for_selector("#modal", state="visible")

    # ---- the booking and the bank
    # --------------------------------------------------------------------------------
    def fill_guest(self, p, name="سارا احمدی", phone="09121234567", note=None):
        p.fill("#customer", name)
        p.fill("#phone", phone)
        if note is not None:
            p.fill("#note", note)

    def submit_and_reach_the_bank(self, p):
        """Press the submit button of the booking form and wait for the redirect to the (stubbed) payment page.
        Returns the gateway Authority taken from that URL."""
        p.click("#submitBtn")
        p.wait_for_url("https://pay.example/**")
        return urlparse(p.url).path.rsplit("/", 1)[-1]

    def fill_guest_and_pay(self, p, name="سارا احمدی", phone="09121234567", note=None):
        self.fill_guest(p, name, phone, note)
        return self.submit_and_reach_the_bank(p)

    def bank_callback(self, p, authority, status):
        p.goto(f"{self.api_base}/payment/callback/zarinpal?Authority={authority}&Status={status}")

    def complete_zarinpal_ok(self, p, authority):
        """The customer pays at the bank: the fake gateway records the payment, then the bank sends the browser back."""
        self.e.gw.pay(authority)
        self.bank_callback(p, authority, "OK")

    def abandon_at_the_bank(self, p, authority):
        """The customer presses 'cancel' at the bank (nothing is paid)."""
        self.bank_callback(p, authority, "NOK")
