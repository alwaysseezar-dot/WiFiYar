"""Public Cafe Pi location and closing hours are consistent across both site variants."""
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site", "pi-cafe-reservation")


def read_site_file(*parts):
    with open(os.path.join(SITE, *parts), encoding="utf-8") as handle:
        return handle.read()


class TestCafePiPublicContent(unittest.TestCase):
    def test_about_pages_show_address_and_closing_time(self):
        for path in (("about.html",), ("local-preview", "about.html")):
            with self.subTest(path=path):
                page = read_site_file(*path)
                self.assertIn("فودکورت برج بلور", page)
                self.assertIn("۱۰:۰۰ تا ۲۲:۳۰", page)
                self.assertIn('id="visit"', page)
                self.assertIn("index.html#book", page)
                self.assertNotIn("۲۳:۰۰", page)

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

    def test_middle_table_card_explains_whole_table_and_per_chair_hourly_units(self):
        app = read_site_file("app.js")
        self.assertIn("نرخ پایهٔ کل میز", app)
        self.assertIn("به‌ازای هر صندلی / ساعت", app)
        self.assertIn("مبلغ نهایی پس از انتخاب روز و ساعت نمایش داده می‌شود", app)
        self.assertIn('money(s.price_per_hour) + " / ساعت"', app)

    def test_customer_site_uses_clear_safebox_booking_copy(self):
        home = read_site_file("index.html")
        self.assertIn("فضای SafeBox در حال حاضر برای رزرو آنلاین در دسترس نیست", home)
        self.assertNotIn("SafeBox قابل رزرو نیست", home)

    def test_about_page_does_not_show_technical_image_fallback_note(self):
        about = read_site_file("about.html")
        self.assertNotIn("در صورت نبود اینترنت", about)
        self.assertNotIn("تصویر بازسازی‌شده نمایش داده می‌شود", about)

    def test_customer_site_api_uses_cafe_pi_portal(self):
        config = read_site_file("config.js")
        self.assertIn('API_BASE: "https://portal.cafe-pi.ir/api/v1"', config)
        self.assertNotIn("portal.example.com", config)

    def test_local_preview_keeps_private_cancellation_fee_out_of_public_config(self):
        preview = read_site_file("preview-data.js")
        self.assertNotIn("cancel_late_fee_percent", preview)

    def test_home_pages_include_visit_details_and_closing_time(self):
        for path in (("index.html",), ("local-preview", "index.html")):
            with self.subTest(path=path):
                page = read_site_file(*path)
                self.assertIn("فودکورت برج بلور", page)
                self.assertIn("۱۰:۰۰ تا ۲۲:۳۰", page)
                self.assertIn("about.html#visit", page)
                self.assertNotIn("۲۳:۰۰", page)
                self.assertNotIn("tel:+98", page)


if __name__ == "__main__":
    unittest.main()
