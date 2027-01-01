"""Public Cafe Pi hours, reservation cutoff, location wording and legal notice are consistent."""
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site", "pi-cafe-reservation")


def read_site_file(*parts):
    with open(os.path.join(SITE, *parts), encoding="utf-8") as handle:
        return handle.read()


class TestCafePiPublicContent(unittest.TestCase):
    def test_public_about_page_shows_cafe_hours_and_last_booking_cutoff(self):
        page = read_site_file("about.html")
        self.assertIn("فودکورت برج بلور", page)
        self.assertIn("۱۰:۰۰ تا ۲۳:۰۰", page)
        self.assertIn("آخرین زمان پایان رزرو آنلاین ۲۲:۳۰ است", page)
        self.assertIn('id="visit"', page)
        self.assertIn("index.html#book", page)

    def test_public_purchase_terms_are_accessible_and_preserve_owner_text(self):
        terms = read_site_file("terms.html")
        original = read_site_file("cafe-pi-terms-final-FA.md")
        for heading in (
            "۱. فروشنده و راه تماس",
            "۲. خدمات، قیمت و پرداخت",
            "۳. تحویل",
            "۴. حق انصراف",
            "۵. لغو و بازپرداخت",
            "۶. روش بازپرداخت",
            "۷. شکایت",
            "۸. حریم خصوصی",
        ):
            with self.subTest(heading=heading):
                self.assertIn(heading, terms)
                self.assertIn(heading, original)
        self.assertIn("رزرو تا ۷ روز بدون جریمه قابل لغو است", terms)
        self.assertIn("رزرو تا ۷ روز بدون جریمه قابل لغو است", original)
        self.assertIn("شماره تلفن کافه پای", terms)
        self.assertIn("شماره تلفن کافه پای", original)
        self.assertNotIn("از تاریخ ثبت رزرو", terms)
        self.assertNotIn("از روز خرید", terms)
        self.assertNotIn("از روز تحویل آغاز می‌شود", terms)
        self.assertNotIn("رزرو تا ۷ روز بدون جریمه قابل لغو است", read_site_file("index.html"))
        self.assertNotIn("رزرو تا ۷ روز بدون جریمه قابل لغو است", read_site_file("app.js"))
        for phrase in (
            "۷ روز کاری حق انصراف",
            "اعتبار هدیه قابل برداشت نیست",
            "اطلاعات فروخته نمی‌شود",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, terms)
                self.assertIn(phrase, original)
        for placeholder in (
            "[تاریخ]",
            "[نام و نام خانوادگی]",
            "[نشانی کامل]",
            "[شماره‌ی ثابت]",
            "[شماره]",
            "[ایمیل]",
        ):
            with self.subTest(placeholder=placeholder):
                self.assertIn(placeholder, terms)
                self.assertIn(placeholder, original)
        self.assertIn('<html lang="fa" dir="rtl">', terms)
        self.assertIn('id="main-content"', terms)
        self.assertIn('href="#main-content"', terms)
        for path, link in (
            (("index.html",), 'href="terms.html"'),
            (("about.html",), 'href="terms.html"'),
            (("local-preview", "index.html"), 'href="../terms.html"'),
            (("local-preview", "about.html"), 'href="../terms.html"'),
            (("local-preview", "menu-preview.html"), 'href="../terms.html"'),
        ):
            with self.subTest(path=path):
                self.assertIn(link, read_site_file(*path))
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for template in ("order.html", "order_status.html"):
            with self.subTest(template=template):
                portal_template = os.path.join(
                    root, "wifiyar", "web", "templates", "portal", template
                )
                with open(portal_template, encoding="utf-8") as handle:
                    self.assertIn("terms.html", handle.read())

    def test_customer_site_api_uses_cafe_pi_portal(self):
        config = read_site_file("config.js")
        self.assertIn('API_BASE: "https://portal.cafe-pi.ir/api/v1"', config)
        self.assertNotIn("portal.example.com", config)

    def test_local_preview_keeps_private_cancellation_fee_out_of_public_config(self):
        preview = read_site_file("preview-data.js")
        self.assertNotIn("cancel_late_fee_percent", preview)

    def test_home_hero_has_one_intro_paragraph(self):
        page = read_site_file("index.html")
        hero = page[page.index('<section class="hero">'):page.index('<section id="book">')]
        self.assertEqual(hero.count("<p"), 1)
        self.assertIn('<p id="welcome">', hero)

    def test_home_pages_distinguish_opening_hours_from_last_booking_time(self):
        for path in (("index.html",), ("local-preview", "index.html")):
            with self.subTest(path=path):
                page = read_site_file(*path)
                self.assertIn("فودکورت برج بلور", page)
                self.assertIn("۱۰:۰۰ تا ۲۲:۳۰", page)
                self.assertIn("about.html#visit", page)
                self.assertNotIn("tel:+98", page)

        public_page = read_site_file("index.html")
        self.assertIn("ساعات فعالیت کافه:</b> ۱۰:۰۰ تا ۲۳:۰۰", public_page)
        self.assertIn("هر روز از ۱۰:۰۰ تا ۲۲:۳۰", public_page)
        self.assertIn("maps.google.com/maps?q=Food%20Court%20Borj-e%20Bolour", public_page)
        self.assertIn("نقطهٔ دقیق یا ورودیِ تأییدشده نیست", public_page)
        self.assertNotIn("38.0655418", public_page)
        self.assertNotIn("46.3272889", public_page)


if __name__ == "__main__":
    unittest.main()
