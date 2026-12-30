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
        self.assertRegex(terms, r'<html\b[^>]*\blang="fa"[^>]*\bdir="rtl"')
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

    def test_public_pages_offer_only_the_three_independent_designs(self):
        for path in ("index.html", "about.html", "terms.html"):
            with self.subTest(path=path):
                page = read_site_file(path)
                self.assertIn('data-site-design="design-1"', page)
                self.assertIn('id="siteDesignSwitch"', page)
                for design in ("design-1", "design-2", "design-3"):
                    self.assertIn(f'data-design-choice="{design}"', page)
                    self.assertIn(f'data-design-slot="{design}"', page)
                self.assertIn('data-design-slot="design-2" disabled', page)
                self.assertIn('data-design-slot="design-3" disabled', page)
                self.assertIn('src="design-switch.js"', page)
                self.assertNotIn('data-site-design="legacy"', page)
        for design in ("design-2", "design-3"):
            css = read_site_file(f"design-slots/{design}.css")
            self.assertIn(f'html[data-site-design="{design}"] main>section:not(.hero)', css)
            self.assertIn("opacity:1!important", css)
        for path in (
            "design-slots/design-1.css", "design-slots/design-2.css",
            "design-slots/design-3.css", "design-slots/design-switch.css",
            "design-slots/design-1.js", "design-slots/design-2.js",
            "design-slots/design-3.js", "design-switch.js"
        ):
            with self.subTest(asset=path):
                self.assertTrue(read_site_file(path))


    def test_original_blue_glaze_and_pi_sun_hero_systems_are_preserved(self):
        blue_js = read_site_file("design-slots", "design-2.js")
        blue_css = read_site_file("design-slots", "design-2.css")
        pi_js = read_site_file("design-slots", "design-3.js")
        pi_css = read_site_file("design-slots", "design-3.css")
        switch_css = read_site_file("design-slots", "design-switch.css")

        for feature in (
            'getContext("2d")',
            "skyhours",
            "Intl.DateTimeFormat",
            "Asia/Tehran",
            "function mosaic()",
            "data-design-art"
        ):
            with self.subTest(design="Blue Glaze", feature=feature):
                self.assertIn(feature, blue_js)
        for feature in (".glaze{", "@keyframes glint", ".skyhours button", ".sun-note"):
            with self.subTest(design="Blue Glaze CSS", feature=feature):
                self.assertIn(feature, blue_css)
        self.assertNotIn(
            "main .hero p:not(.sun-note),.sun-note{display:none!important}",
            blue_css,
            "mobile Blue Glaze must retain its original welcome copy and explanatory note"
        )

        for feature in (
            'getContext("2d")',
            "pool-water",
            "stars",
            "createLinearGradient",
            "requestAnimationFrame",
            "--sky1",
            "data-design-art"
        ):
            with self.subTest(design="Pi Sun", feature=feature):
                self.assertIn(feature, pi_js)
        for feature in (".pool-water{", ".stars{", "@keyframes pispin"):
            with self.subTest(design="Pi Sun CSS", feature=feature):
                self.assertIn(feature, pi_css)
        self.assertIn(
            'main .hero>*:not(.stars):not(.pool-water)',
            pi_css,
            "Pi Sun decorative layers must retain absolute positioning"
        )

        self.assertIn('html:not([data-site-design="design-2"]) [data-design-art="design-2"]', switch_css)
        self.assertIn('html:not([data-site-design="design-3"]) [data-design-art="design-3"]', switch_css)


if __name__ == "__main__":
    unittest.main()
