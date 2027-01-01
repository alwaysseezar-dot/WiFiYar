"""Public Cafe Pi hours, reservation cutoff, location wording and legal notice are consistent."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site", "pi-cafe-reservation")


def read_site_file(*parts):
    with open(os.path.join(SITE, *parts), encoding="utf-8") as handle:
        return handle.read()


class TestCafePiPublicContent(unittest.TestCase):
    def test_public_pages_show_location_hours_and_booking_cutoff(self):
        for path in (
            ("about.html",),
            ("index.html",),
            ("local-preview", "about.html"),
            ("local-preview", "index.html"),
        ):
            with self.subTest(path=path):
                page = read_site_file(*path)
                self.assertIn("فودکورت برج بلور", page)
                if path[0] == "local-preview":
                    self.assertIn("۱۰:۰۰ تا ۲۲:۳۰", page)
                    self.assertNotIn("۲۳:۰۰", page)
                    self.assertNotIn("tel:+98", page)

        about = read_site_file("about.html")
        self.assertIn('href="local-preview/menu-preview.html"', about)
        self.assertIn("۱۰:۰۰ تا ۲۳:۰۰", about)
        self.assertIn("آخرین زمان پایان رزرو آنلاین ۲۲:۳۰ است", about)
        self.assertIn('id="visit"', about)
        self.assertIn("index.html#book", about)

        home = read_site_file("index.html")
        self.assertIn("ساعات فعالیت کافه:</b> ۱۰:۰۰ تا ۲۳:۰۰", home)
        self.assertIn("هر روز از ۱۰:۰۰ تا ۲۲:۳۰", home)
        self.assertIn("about.html#visit", home)
        self.assertIn("maps.google.com/maps?q=Food%20Court%20Borj-e%20Bolour", home)
        self.assertIn("نقطهٔ دقیق یا ورودیِ تأییدشده نیست", home)
        self.assertNotIn("38.0655418", home)
        self.assertNotIn("46.3272889", home)
        self.assertNotIn("tel:+98", home)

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



def read_accessibility_source(path):
    with open(os.path.join(ROOT, *path.split("/")), encoding="utf-8") as source:
        return source.read()


def luminance(value):
    rgb = [int(value[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    def linear(channel):
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
    red, green, blue = [linear(channel) for channel in rgb]
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(foreground, background):
    first, second = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (first + 0.05) / (second + 0.05)


def site_tokens(source):
    root = re.search(r":root\{([^}]+)\}", source)
    if not root:
        raise AssertionError("public site root color tokens are missing")
    return dict(re.findall(r"--([a-z-]+):(#[0-9a-fA-F]{6})", root.group(1)))



class AccessibilityAudit(unittest.TestCase):
    def test_public_site_has_rtl_language_skip_link_and_landmarks(self):
        source = read_accessibility_source("site/pi-cafe-reservation/index.html")
        self.assertIn('<html lang="fa" dir="rtl">', source)
        self.assertIn('<a class="skip-link" href="#main-content">', source)
        self.assertIn('<main class="wrap" id="main-content" tabindex="-1">', source)
        self.assertIn('<nav aria-label="ناوبری اصلی">', source)
        self.assertIn('id="dates" role="group" aria-label="انتخاب روز"', source)

    def test_dynamic_site_dialogs_and_announcements_are_named(self):
        source = read_accessibility_source("site/pi-cafe-reservation/index.html")
        self.assertIn('role="dialog" aria-modal="true" aria-labelledby="modalTitle"', source)
        self.assertIn('role="dialog" aria-modal="true" aria-labelledby="acctTitle"', source)
        self.assertIn('id="apiError" role="status" aria-live="polite"', source)
        self.assertIn('id="payBanner" role="status" aria-live="polite"', source)
        self.assertIn('id="toast" role="status" aria-live="polite"', source)
        script = read_accessibility_source("site/pi-cafe-reservation/app.js")
        self.assertIn("trapAccessibleDialogKeyboard", script)
        self.assertIn("dialogFocusReturn", script)
        self.assertIn('setAttribute("aria-labelledby", "sheetTitle")', script)

    def test_jalali_picker_exposes_a_named_group_and_named_controls(self):
        source = read_accessibility_source("site/pi-cafe-reservation/jdate.js")
        self.assertIn('setAttribute("role","group")', source)
        self.assertIn('setAttribute("aria-label","انتخاب تاریخ شمسی")', source)
        for label in ('"روز"', '"ماه"', '"سال"'):
            self.assertIn(label, source)

    def test_portal_and_staff_shells_have_skip_links_landmarks_and_live_flashes(self):
        for path in ("wifiyar/web/templates/portal/base.html", "wifiyar/web/templates/admin/base.html"):
            source = read_accessibility_source(path)
            self.assertIn('class="skip-link" href="#main-content"', source)
            self.assertIn('<main id="main-content"', source)
            if path.endswith("portal/base.html"):
                self.assertLess(source.index("</header>"), source.index('<main id="main-content"'))
            self.assertIn('aria-live="{% if c == \'error\' %}assertive{% else %}polite{% endif %}"', source)

    def test_customer_and_staff_login_inputs_have_programmatic_labels(self):
        for path in ("wifiyar/web/templates/portal/home.html", "wifiyar/web/templates/admin/login.html"):
            source = read_accessibility_source(path)
            ids = set(re.findall(r'<input\b[^>]*\bid="([^"]+)"', source))
            labels = set(re.findall(r'<label\b[^>]*\bfor="([^"]+)"', source))
            self.assertTrue(ids, path)
            self.assertTrue(ids.issubset(labels), f"unlabelled input IDs in {path}: {sorted(ids - labels)}")

    def test_public_text_color_tokens_meet_wcag_aa_for_normal_text(self):
        source = read_accessibility_source("site/pi-cafe-reservation/index.html")
        tokens = site_tokens(source)
        background = tokens["cream"]
        for name in ("ink", "muted", "gold", "red"):
            ratio = contrast(tokens[name], background)
            self.assertGreaterEqual(ratio, 4.5, f"--{name} contrast is only {ratio:.2f}:1")


if __name__ == "__main__":
    unittest.main()
