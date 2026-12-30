"""Static accessibility and WCAG AA guardrails for the Persian RTL public and staff shells."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(path):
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
        source = read("site/pi-cafe-reservation/index.html")
        self.assertRegex(source, r'<html\b[^>]*\blang="fa"[^>]*\bdir="rtl"')
        self.assertIn('<a class="skip-link" href="#main-content">', source)
        self.assertIn('<main class="wrap" id="main-content" tabindex="-1">', source)
        self.assertIn('<nav aria-label="ناوبری اصلی">', source)
        self.assertIn('id="dates" role="group" aria-label="انتخاب روز"', source)

    def test_dynamic_site_dialogs_and_announcements_are_named(self):
        source = read("site/pi-cafe-reservation/index.html")
        self.assertIn('role="dialog" aria-modal="true" aria-labelledby="modalTitle"', source)
        self.assertIn('role="dialog" aria-modal="true" aria-labelledby="acctTitle"', source)
        self.assertIn('id="apiError" role="status" aria-live="polite"', source)
        self.assertIn('id="payBanner" role="status" aria-live="polite"', source)
        self.assertIn('id="toast" role="status" aria-live="polite"', source)
        script = read("site/pi-cafe-reservation/app.js")
        self.assertIn("trapAccessibleDialogKeyboard", script)
        self.assertIn("dialogFocusReturn", script)
        self.assertIn('setAttribute("aria-labelledby", "sheetTitle")', script)

    def test_jalali_picker_exposes_a_named_group_and_named_controls(self):
        source = read("site/pi-cafe-reservation/jdate.js")
        self.assertIn('setAttribute("role","group")', source)
        self.assertIn('setAttribute("aria-label","انتخاب تاریخ شمسی")', source)
        for label in ('"روز"', '"ماه"', '"سال"'):
            self.assertIn(label, source)

    def test_portal_and_staff_shells_have_skip_links_landmarks_and_live_flashes(self):
        for path in ("wifiyar/web/templates/portal/base.html", "wifiyar/web/templates/admin/base.html"):
            source = read(path)
            self.assertIn('class="skip-link" href="#main-content"', source)
            self.assertIn('<main id="main-content"', source)
            if path.endswith("portal/base.html"):
                self.assertLess(source.index("</header>"), source.index('<main id="main-content"'))
            self.assertIn('aria-live="{% if c == \'error\' %}assertive{% else %}polite{% endif %}"', source)

    def test_customer_and_staff_login_inputs_have_programmatic_labels(self):
        for path in ("wifiyar/web/templates/portal/home.html", "wifiyar/web/templates/admin/login.html"):
            source = read(path)
            ids = set(re.findall(r'<input\b[^>]*\bid="([^"]+)"', source))
            labels = set(re.findall(r'<label\b[^>]*\bfor="([^"]+)"', source))
            self.assertTrue(ids, path)
            self.assertTrue(ids.issubset(labels), f"unlabelled input IDs in {path}: {sorted(ids - labels)}")

    def test_public_text_color_tokens_meet_wcag_aa_for_normal_text(self):
        source = read("site/pi-cafe-reservation/index.html")
        tokens = site_tokens(source)
        background = tokens["cream"]
        for name in ("ink", "muted", "gold", "red"):
            ratio = contrast(tokens[name], background)
            self.assertGreaterEqual(ratio, 4.5, f"--{name} contrast is only {ratio:.2f}:1")


if __name__ == "__main__":
    unittest.main()
