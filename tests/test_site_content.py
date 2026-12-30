"""Public Cafe Pi location and closing hours are consistent across both site variants."""
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site", "pi-cafe-reservation")


def read_site_file(*parts):
    with open(os.path.join(SITE, *parts), encoding="utf-8") as handle:
        return handle.read()


class TestCafePiPublicContent(unittest.TestCase):
    def test_luxe_design_one_is_populated_and_other_slots_remain_empty(self):
        design_one = read_site_file("design-slots", "design-1.css")
        self.assertIn("Luxe Shamseh", design_one)
        self.assertIn("@font-face", design_one)
        self.assertIn("luxe-pi-sun-orbit", design_one)
        self.assertIn("luxe-pi-sun-counter", design_one)
        self.assertIn("prefers-reduced-motion", design_one)
        self.assertIn("luxe-pi-sun-fire-wave", design_one)
        self.assertIn("20s ease-in-out", design_one)
        self.assertIn("../fonts/Vazirmatn-Regular.woff2", design_one)
        self.assertNotIn("fonts.googleapis.com", design_one)
        self.assertNotIn("#1b2b5e", design_one.lower())

        for slot in (2, 3):
            stylesheet = read_site_file("design-slots", f"design-{slot}.css")
            self.assertIn("intentionally empty", stylesheet.lower())
            self.assertNotIn("{", stylesheet)

        sun_script = read_site_file("design-slots", "design-1.js")
        self.assertIn('var digits = "3141592653589793238462643383279502884197";', sun_script)
        for marker in (
            "luxe-pi-sun__digit",
            "luxe-pi-sun__digit-frame",
            "luxe-pi-sun__ray-pulse",
            "luxe-pi-sun__ray-path",
            "data-pi-ray-count",
            '"href": "img/logo.webp"',
            "MutationObserver",
            "selected !== DESIGN",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, sun_script)

        switch_script = read_site_file("design-switch.js")
        self.assertIn(
            'document.documentElement.setAttribute("data-site-design", design);',
            switch_script
        )
        for page in ("index.html", "about.html", "terms.html"):
            html = read_site_file(page)
            with self.subTest(page=page):
                self.assertIn('href="design-switch.css"', html)
                self.assertIn('src="design-switch.js"', html)
                self.assertEqual(html.count('data-design-slot="design-'), 3)
                self.assertEqual(html.count('data-design-choice="design-'), 3)
                if page == "index.html":
                    self.assertIn('src="design-slots/design-1.js"', html)
                else:
                    self.assertNotIn('src="design-slots/design-1.js"', html)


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
