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
