"""Real-browser smoke tests for Cafe Pi's owner-supplied logo assets."""
import os
import socket
import threading
import unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from werkzeug.serving import make_server

try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as _playwright:
        _playwright.chromium.launch().close()
    HAVE_CHROMIUM = True
except Exception:
    sync_playwright = None
    HAVE_CHROMIUM = False

from tests.support.web import WebEnv

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site" / "pi-cafe-reservation"


def _capture(page, filename):
    directory = os.environ.get("WIFIYAR_BROWSER_ARTIFACTS")
    if directory:
        os.makedirs(directory, exist_ok=True)
        page.screenshot(
            path=os.path.join(directory, filename),
            full_page=True,
        )


@unittest.skipUnless(HAVE_CHROMIUM, "Playwright/Chromium not available")
class TestCafeBrandingInBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        class StaticHandler(SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(SITE), **kwargs)

            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path.startswith("/config.js"):
                    body = (
                        b'window.CAFE_CONFIG = '
                        b'{API_BASE:"http://127.0.0.1:9/api/v1"};'
                    )
                    self.send_response(200)
                    self.send_header("Content-Type", "application/javascript")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                super().do_GET()

        cls.static_server = ThreadingHTTPServer(
            ("127.0.0.1", 0), StaticHandler
        )
        cls.static_port = cls.static_server.server_address[1]
        cls.static_thread = threading.Thread(
            target=cls.static_server.serve_forever,
            daemon=True,
        )
        cls.static_thread.start()

        cls.env = WebEnv(gateway=False)
        cls.portal_server = make_server(
            "127.0.0.1", 0, cls.env.app, threaded=True
        )
        cls.portal_port = cls.portal_server.server_port
        cls.portal_thread = threading.Thread(
            target=cls.portal_server.serve_forever,
            daemon=True,
        )
        cls.portal_thread.start()

        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        cls.portal_server.shutdown()
        cls.portal_server.server_close()
        cls.static_server.shutdown()
        cls.static_server.server_close()
        cls.env.close()

    def test_public_site_shows_full_logo_and_compact_header_mark(self):
        page = self.browser.new_page(
            viewport={"width": 1440, "height": 1000}
        )
        failed_brand_requests = []

        def record_failed(request):
            if "logo.webp" in request.url or "mark.webp" in request.url:
                failed_brand_requests.append(request.url)

        page.on("requestfailed", record_failed)
        response = page.goto(
            f"http://127.0.0.1:{self.static_port}/index.html",
            wait_until="domcontentloaded",
        )
        self.assertEqual(response.status, 200)
        hero = page.locator(".hero-photo")
        hero.wait_for(state="visible")
        full = page.locator(".hero-photo img")
        full.wait_for(state="visible")
        self.assertTrue(full.get_attribute("src").endswith("img/logo.webp"))
        dimensions = full.evaluate(
            "image => [image.complete, image.naturalWidth, image.naturalHeight]"
        )
        self.assertEqual(dimensions, [True, 320, 345])
        display_size = full.evaluate(
            "image => [image.getBoundingClientRect().width, image.getBoundingClientRect().height]"
        )
        self.assertGreater(display_size[0], 140)
        self.assertGreater(display_size[1], 150)
        mark = page.locator("header.top .brand img.mark")
        mark.wait_for(state="visible")
        mark_dimensions = mark.evaluate(
            "img => [img.complete, img.naturalWidth, img.naturalHeight]"
        )
        self.assertEqual(mark_dimensions, [True, 192, 192])
        self.assertTrue(mark.get_attribute("src").endswith("img/mark.webp"))
        icon_href = page.locator('link[rel="icon"]').get_attribute("href")
        self.assertEqual(icon_href, "img/mark.webp")
        self.assertNotEqual(
            page.locator(".hero-photo").evaluate(
                "el => getComputedStyle(el).display"
            ),
            "none",
        )
        _capture(page, "cafe-pi-brand-public-desktop-1440.png")

        for page_name in ("about.html", "terms.html"):
            response = page.goto(
                f"http://127.0.0.1:{self.static_port}/{page_name}"
            )
            self.assertEqual(response.status, 200)
            mark = page.locator("header.top .brand img.mark")
            mark.wait_for(state="visible")
            self.assertEqual(
                mark.evaluate("img => img.naturalWidth"),
                192,
            )

        page.goto(f"http://127.0.0.1:{self.static_port}/index.html")
        page.set_viewport_size({"width": 360, "height": 800})
        mark = page.locator("header.top .brand img.mark")
        mark.wait_for(state="visible")
        self.assertEqual(
            mark.evaluate("img => img.naturalWidth"),
            192,
        )
        _capture(page, "cafe-pi-brand-public-mobile-360.png")
        self.assertEqual(failed_brand_requests, [])
        page.close()

    def test_portal_and_order_load_local_brand_assets_under_csp(self):
        page = self.browser.new_page(
            viewport={"width": 390, "height": 844}
        )
        failed_brand_requests = []

        def record_failed(request):
            if "logo.webp" in request.url or "mark.webp" in request.url:
                failed_brand_requests.append(request.url)

        page.on("requestfailed", record_failed)
        response = page.goto(
            f"http://127.0.0.1:{self.portal_port}/portal/"
        )
        self.assertEqual(response.status, 200)
        csp = response.headers.get("content-security-policy", "")
        self.assertIn("img-src 'self' data:", csp)
        logo = page.locator("header.wrap .brand img")
        logo.wait_for(state="visible")
        logo_dimensions = logo.evaluate(
            "img => [img.complete, img.naturalWidth, img.naturalHeight]"
        )
        self.assertEqual(logo_dimensions, [True, 320, 345])
        self.assertTrue(logo.get_attribute("src").endswith("/static/logo.webp"))
        icon_href = page.locator('link[rel="icon"]').get_attribute("href")
        self.assertEqual(icon_href, "/static/mark.webp")
        _capture(page, "cafe-pi-brand-portal-mobile-390.png")

        response = page.goto(
            f"http://127.0.0.1:{self.portal_port}/order"
        )
        self.assertEqual(response.status, 200)
        mark = page.locator(".cafe-order-brand img")
        mark.wait_for(state="visible")
        mark_dimensions = mark.evaluate(
            "img => [img.complete, img.naturalWidth, img.naturalHeight]"
        )
        self.assertEqual(mark_dimensions, [True, 192, 192])
        self.assertTrue(mark.get_attribute("src").endswith("/static/mark.webp"))
        _capture(page, "cafe-pi-brand-order-desktop-1440.png")
        self.assertEqual(failed_brand_requests, [])
        page.close()


if __name__ == "__main__":
    unittest.main()
