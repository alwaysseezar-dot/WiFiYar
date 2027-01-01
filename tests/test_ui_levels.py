"""Three separate levels that must stay separate: the cashier/manager panel (templates/admin), the hotspot customer pages (templates/portal) and the reservation website (site/).
The panel's top bar is short for a cashier; the customer pages carry the café's colours and no management at all; no inline style or script; fonts only from our own folders."""
import os, re, unittest
from tests.support.web import WebEnv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def read(*p):
    return open(os.path.join(ROOT, *p), encoding="utf-8").read()
def tree(*p):
    base = os.path.join(ROOT, *p)
    for d, _, fs in os.walk(base):
        for f in sorted(fs):
            yield os.path.join(d, f)

def nav_of(html):
    """(primary links outside the more-menu, [links inside the more-menu])"""
    nav = html[html.index('<div class="nav">'):html.index("</details>") + 10]
    outside = re.findall(r'<a href="([^"]+)"[^>]*>([^<]+)</a>', nav.split('<details class="menu">')[0])
    inside = re.findall(r'<a href="([^"]+)"[^>]*>([^<]+)</a>', nav.split('<details class="menu">')[1])
    return outside, inside

class TestPanelMenu(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        for u, r in (("cash", "cashier"), ("mgr", "manager"), ("own", "owner"), ("sup", "support")):
            self.e.add_staff(u, r)
    def tearDown(self):
        self.e.close()
    def home(self, who):
        c = self.e.client()
        c.staff_login(who)
        return c, c.get("/admin/").get_data(as_text=True)

    LINKS = {"/admin/": "dashboard.view", "/admin/tab": "tab.manage",
        "/admin/service-calls": "queue.manage", "/admin/reservations": "reservations.view", "/admin/customers": "customers.view",
        "/admin/sessions": "sessions.view", "/admin/tokens": "tokens.view",
             "/admin/orders": "sales.view", "/admin/withdrawals": "wallet.payout", "/admin/shifts": "shifts.view_all",
             "/admin/reports": "reports.view", "/admin/settings": "settings.manage",
             "/admin/plans": "plans.view", "/admin/staff": "staff.manage",
             "/admin/routers": "routers.view", "/admin/health": "health.view",
             "/admin/payments/review": "payments.review", "/admin/audit": "audit.view",
             "/admin/backups": "backup.manage"}
    FOUR = [      # the daily links, the floor map first
        ("/admin/floor", "نقشهٔ سالن", "seats.manage"),
        ("/admin/seats", "حاضرین", "seats.manage"),
        ("/admin/queue", "صف سفارش", "queue.manage"),
        ("/admin/pos", "صندوق", "sales.create"),
        ("/admin/shift", "شیفت", "shifts.close")
    ]
    def test_each_role_sees_exactly_the_links_its_permissions_allow_and_no_other(self):
        from wifiyar import rbac
        for who, role in (("cash", "cashier"), ("mgr", "manager"), ("own", "owner"), ("sup", "support")):
            perms = rbac.ROLES[role]
            c, h = self.home(who)
            out, inside = nav_of(h)
            self.assertEqual(out, [(href, label) for href, label, perm in self.FOUR if perm in perms], role)
            want = {
                href for href,
                perm in self.LINKS.items() if perm in perms
                and not (href == "/admin/plans" and "settings.manage" in perms)
            } | {"/admin/password", "/admin/2fa"}
            self.assertEqual(
                {x[0] for x in inside}, want, f"{role}: the more-menu shows only what the role may open"
            )
    def test_the_cashier_sees_four_links_and_a_more_menu(self):
        c, h = self.home("cash")
        out, inside = nav_of(h)
        self.assertEqual(
            out,
            [
                ("/admin/floor", "نقشهٔ سالن"),
                ("/admin/seats", "حاضرین"),
                ("/admin/queue", "صف سفارش"),
                ("/admin/pos", "صندوق"),
                ("/admin/shift", "شیفت")
            ],
            "the daily links, in the order of the day"
        )
        hrefs = [x[0] for x in inside]
        for no in (
            "/admin/settings",
            "/admin/reports",
            "/admin/routers",
            "/admin/health",
            "/admin/audit",
            "/admin/backups",
            "/admin/staff",
            "/admin/shifts"
        ):
            self.assertNotIn(no, hrefs, f"a cashier must not even see {no}")
        self.assertIn("بیشتر", h)
        self.assertIn(
            'href="/admin/seats" class="on"',
            c.get("/admin/seats").get_data(as_text=True),
            "the current page is marked"
        )
    def test_the_manager_and_owner_reach_everything_but_in_a_grouped_menu_not_twenty_links(self):
        _, h = self.home("mgr")
        out, inside = nav_of(h)
        hrefs = [x[0] for x in inside]
        self.assertEqual(len(out), 5)
        for ok in (
            "/admin/settings",
            "/admin/reports",
            "/admin/routers",
            "/admin/audit",
            "/admin/health",
            "/admin/shifts",
            "/admin/orders"
        ):
            self.assertIn(ok, hrefs, ok)
        # owner-only; plans live inside settings for a manager
        for no in ("/admin/backups", "/admin/staff", "/admin/plans"):
            self.assertNotIn(no, hrefs, no)
        for title in ("کار روزانه", "فروش و گزارش", "مدیریت", "سیستم", "حساب من"):
            self.assertIn(f"<h3>{title}</h3>", h)
        _, ho = self.home("own")
        self.assertIn("/admin/backups", [x[0] for x in nav_of(ho)[1]])
        self.assertIn("/admin/staff", [x[0] for x in nav_of(ho)[1]])
    def test_support_has_no_primary_links_and_only_what_the_role_allows(self):
        _, h = self.home("sup")
        out, inside = nav_of(h)
        self.assertEqual(out, [])
        hrefs = [x[0] for x in inside]
        self.assertIn("/admin/routers", hrefs)
        self.assertNotIn("/admin/pos", hrefs)
        self.assertNotIn("/admin/seats", hrefs)
    def test_every_link_a_role_is_shown_opens_for_that_role(self):
        for who in ("cash", "mgr", "own", "sup"):
            c, h = self.home(who)
            out, inside = nav_of(h)
            for href, label in out + inside:
                r = c.get(href)
                self.assertEqual(r.status_code, 200, f"{who}: {label} {href} -> {r.status_code}")
    def test_a_customer_session_never_reaches_the_panel(self):
        w = self.e.client()
        w.portal_entry()
        w.post(
            "/portal/register",
            {
                "username": "levels-customer", "name": "س",
                "phone": "09121112233", "password": "customer-pass-1"
            }
        )
        self.assertEqual(w.get("/portal/account").status_code, 200)
        for path in ("/admin/", "/admin/seats", "/admin/queue", "/admin/pos", "/admin/settings"):
            self.assertIn(w.get(path).status_code, (302, 401, 403), path)

class TestSeparationRules(unittest.TestCase):
    def test_force_option_only_overrides_future_reservation_warnings(self):
        for filename in ("seats.html", "floor.html"):
            page = read("wifiyar", "web", "templates", "admin", filename)
            self.assertIn("با وجود هشدار رزرو آینده ثبت کن", page, filename)
            self.assertIn("اشغال فعلی اتاق/میز", page, filename)
            self.assertIn("تکمیل ظرفیت", page, filename)
    def test_no_inline_style_or_script_in_the_panel_and_portal_templates(self):
        for f in tree("wifiyar", "web", "templates"):
            t = open(f, encoding="utf-8").read()
            self.assertNotRegex(
                t, r'\sstyle\s*=', f"{os.path.relpath(f, ROOT)}: inline style is blocked by the CSP"
            )
            self.assertNotRegex(t, r"<style[\s>]", f)
            for m in re.finditer(r"<script\b([^>]*)>", t):
                self.assertIn(
                    "src=", m.group(1), f"{os.path.relpath(f, ROOT)}: inline script is blocked by the CSP"
                )
    def test_the_csp_is_still_strict(self):
        e = WebEnv(gateway=False)
        try:
            c = e.client()
            csp = c.get("/portal/").headers["Content-Security-Policy"]
            self.assertNotIn("unsafe-inline", csp)
            self.assertIn("default-src 'self'", csp)
            self.assertIn("style-src 'self'", csp)
            self.assertIn("script-src 'self'", csp)
            e.add_staff("cash", "cashier")
            c.staff_login("cash")
            self.assertNotIn("unsafe-inline", c.get("/admin/").headers["Content-Security-Policy"])
        finally:
            e.close()
    def test_fonts_come_from_our_own_folders_never_from_google(self):
        css = read("wifiyar", "web", "static", "app.css")
        self.assertIn("@font-face{font-family:Vazirmatn", css)
        self.assertIn('url("/static/fonts/Vazirmatn-Regular.woff2")', css)
        self.assertIn('url("/static/fonts/Vazirmatn-Bold.woff2")', css)
        site = read("site", "pi-cafe-reservation", "index.html")
        self.assertIn("@font-face{font-family:Vazirmatn", site)
        self.assertIn('url("fonts/Vazirmatn-Regular.woff2")', site)
        self.assertIn('url("fonts/Vazirmatn-Bold.woff2")', site)
        for f in list(tree("wifiyar", "web")) + list(tree("site")):
            if f.endswith((".css", ".html", ".js", ".txt", ".md")):
                t = open(f, encoding="utf-8").read()
                self.assertNotRegex(t, r"fonts\.(googleapis|gstatic)\.com", os.path.relpath(f, ROOT))
        self.assertTrue(os.path.exists(os.path.join(ROOT, "wifiyar", "web", "static", "fonts", "README.txt")))
        self.assertTrue(
            os.path.exists(os.path.join(ROOT, "site", "pi-cafe-reservation", "fonts", "README.txt"))
        )
    def test_the_customer_pages_wear_the_cafe_colours_and_the_panel_keeps_its_own(self):
        css = read("wifiyar", "web", "static", "app.css")
        m = re.search(r"body\.portal\{([^}]*)\}", css)
        self.assertTrue(m, "a portal theme exists")
        theme = m.group(1)
        self.assertIn("--bg:#f6f4ee", theme)
        self.assertIn("--acc:#315c48", theme)
        self.assertIn("--gold:#b77b42", theme)
        self.assertIn("color-scheme:light", theme, "the café look in dark mode too")
        root = css[css.index(":root{"):css.index("}", css.index(":root{"))]
        self.assertIn("--acc:#0e7c86", root, "the panel keeps its own teal")
        self.assertNotIn("#315c48", root)
        self.assertNotIn(".portal .nav", css)
        self.assertNotIn(".portal .top", css, "the customer page gets no tool bar")
    def test_customer_pages_have_the_portal_body_no_menu_and_no_link_to_management(self):
        e = WebEnv(gateway=True)
        try:
            e.add_staff("own", "owner")
            pid = e.plan(sell_online=1, price=20000, name="یک ساعته", devices=1)
            e.router.add_host("aa:bb:cc:00:00:51", "10.5.0.51")
            w = e.client()
            w.portal_entry(mac="aa:bb:cc:00:00:51", ip="10.5.0.51")
            pages = [w.get(p).get_data(as_text=True) for p in ("/portal/", "/portal/internet", "/order")]
            w.post(
                "/portal/register",
                {
                    "username": "levels-customer", "name": "س",
                    "phone": "09121112233", "password": "customer-pass-1"
                }
            )
            pages.append(w.get("/portal/account").get_data(as_text=True))
            for h in pages:
                self.assertRegex(h, r'<body class="portal pi( cafe-order)?">')
                self.assertNotRegex(h, r'href="/admin')
                self.assertNotIn('class="top"', h)
                self.assertNotIn('class="nav"', h)
                self.assertNotIn("مدیریت", h)
        finally:
            e.close()
    def test_the_reservation_website_has_no_management_and_a_photo_slot_instead_of_the_symbol(self):
        site = read("site", "pi-cafe-reservation", "index.html")
        app = read("site", "pi-cafe-reservation", "app.js")
        cfg = read("site", "pi-cafe-reservation", "config.js")
        rd = read("site", "pi-cafe-reservation", "README_FA.md")
        for name, t in (("index.html", site), ("app.js", app), ("config.js", cfg), ("README", rd)):
            self.assertNotIn("adminLink", t, name)
            self.assertNotIn("ADMIN_URL", t, name)
            self.assertNotRegex(t, r'href="[^"]*/admin', name)
        self.assertNotIn("admin-grid", site)
        hero = re.search(r'<div class="hero-photo"[^>]*></div>', site)
        self.assertTrue(hero, "a photo slot")
        self.assertNotRegex(hero.group(0), r"[π☕]")
        self.assertNotIn("hero-art", site)
        self.assertIn('url("img/logo.webp")', site)
        image_notes = read("site", "pi-cafe-reservation", "img", "README.txt")
        self.assertIn("img/logo.webp", image_notes)
        self.assertIn("cafe.jpg", image_notes)
        self.assertIn("fallback", image_notes.lower())
        self.assertTrue(os.path.exists(os.path.join(ROOT, "site", "pi-cafe-reservation", "img", "logo.webp")))
        self.assertNotRegex(
            site[site.index(".hero-photo{"):site.index("}", site.index(".hero-photo{"))],
            r"https?://",
            "a local path, never a foreign picture"
        )
        self.assertTrue(
            os.path.exists(os.path.join(ROOT, "site", "pi-cafe-reservation", "img", "README.txt"))
        )
        # the map, the day bar and the hour table stay
        for keep in ('id="pins"', 'id="dates"', 'id="grid"', 'id="mine"', 'id="track"'):
            self.assertIn(keep, site, f"the website keeps {keep}")
    def test_printed_pages_are_white_and_black_on_the_58mm_roll(self):
        css = read("wifiyar", "web", "static", "app.css")
        pr = css[css.rindex("@media print{"):]
        self.assertIn("background:#fff!important;color:#000!important", pr)
        self.assertIn("body *{color:#000!important;background:transparent!important", pr)
        self.assertIn("@page{margin:2mm}", pr)
        self.assertIn(".label{width:56mm", css)
        self.assertNotIn("portal", pr, "the café's colours never reach the printer")
        self.assertNotIn("--acc", pr)
        for f in ("food_label.html", "seat_receipt.html"):
            self.assertNotRegex(read("wifiyar", "web", "templates", "admin", f), r"portal")

if __name__ == "__main__":
    unittest.main()
