from __future__ import annotations

import argparse
import shutil
from pathlib import Path


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one insertion/replacement anchor, found {count}")
    return text.replace(old, new, 1)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--alpha4", required=True, type=Path)
    parser.add_argument("--alpha5", required=True, type=Path)
    parser.add_argument("--repo-root", required=True, type=Path)
    args = parser.parse_args()
    a4, a5, root = args.alpha4.resolve(), args.alpha5.resolve(), args.repo_root.resolve()
    for path in (a4 / "wifiyar/services/seats.py", a4 / "tests/test_floor.py", a5 / "wifiyar/services/seats.py", a5 / "wifiyar/web/floor.py"):
        if not path.is_file():
            raise SystemExit(f"Missing expected source file: {path}")

    shutil.copy2(a4 / "wifiyar/services/seats.py", root / "wifiyar/services/seats.py")

    # Preserve Alpha 5's floor module and replace only the cashier walk-in route.
    floor = root / "wifiyar/web/floor.py"
    text = floor.read_text(encoding="utf-8")
    start_anchor = '@bp.post("/floor/start")'
    end_anchor = '@bp.post("/floor/<int:sid>/stop")'
    if text.count(start_anchor) != 1 or text.count(end_anchor) != 1:
        raise SystemExit("floor.py route boundaries changed; refusing an unsafe patch")
    start = text.index(start_anchor)
    end = text.index(end_anchor, start)
    route = '''@bp.post("/floor/start")
@staff_page("seats.manage")
def floor_start():
    """Seat a walk-in and atomically claim any selected middle-table chairs."""
    f = request.form
    try:
        chairs = sorted({int(n) for n in f.getlist("chair")})
        picked = g.conn.execute("SELECT code FROM resources WHERE id=?", (f.get("resource"),)).fetchone()
        code = picked["code"] if picked else ""
        people = f.get("people")
        if code == "mid-seat":
            if not chairs or not settings.get(g.conn, "chair_booking_enabled"):
                raise seats.SeatError("شمارهٔ صندلی‌ها را انتخاب کنید.")
            people = len(chairs)
        elif code == "mid-table":
            chairs = list(range(1, 14))
        else:
            chairs = []
        minutes = min(max(int(f.get("planned") or 60), 1), 720)
        seats.start(
            g.conn,
            wy().cfg,
            resource_id=f.get("resource"),
            people=people,
            name=f.get("name"),
            phone="",
            note=f"مدت اعلامی: {f.get('planned', '')} دقیقه",
            staff=g.staff,
            idem_key=f.get("idem"),
            force=f.get("force") == "1",
            chairs=chairs,
            minutes=minutes,
        )
        flash("تایمر شروع شد.", "success")
    except (seats.SeatError, ValueError) as e:
        flash(str(e), "error")
    return redirect(url_for("seats.floor"))


'''
    floor.write_text(text[:start] + route + text[end:], encoding="utf-8")

    # Restore Alpha 4's removed chair-safety tests within Alpha 5's test module.
    test_floor = root / "tests/test_floor.py"
    t = test_floor.read_text(encoding="utf-8")
    a4_tests = (a4 / "tests/test_floor.py").read_text(encoding="utf-8")
    class_start = a4_tests.index("class TestChairSafety(TestFloor):")
    class_end = a4_tests.index("\n\nif __name__", class_start)
    safety_class = a4_tests[class_start:class_end]
    if "TestChairSafety(TestFloor)" not in t:
        t = replace_once(
            t,
            "from wifiyar.services import accounts, price_grid, reservations, shifts\n",
            "from wifiyar.services import accounts, price_grid, reservations, seats, shifts\n",
            "tests/test_floor.py imports",
        )
        t = replace_once(t, "\n\nif __name__ == \"__main__\":", "\n\n" + safety_class + "\n\nif __name__ == \"__main__\":", "tests/test_floor.py insertion")

    needle = '    def test_another_branch_cannot_replay_a_key(self):\n'
    concurrent = '''    def test_two_cash_desks_cannot_claim_the_same_chair_concurrently(self):
        import threading
        from wifiyar import db

        settings.set_many(self.e.conn, {"seat_block_minutes": 0})
        rid = self.e.conn.execute("SELECT id FROM resources WHERE code='mid-seat'").fetchone()[0]
        gate = threading.Barrier(2)
        outcomes, errors = [], []

        def desk(n):
            conn = db.connect(self.e.cfg.DB_PATH, ensure_wal=False)
            try:
                staff = conn.execute("SELECT * FROM staff WHERE username='cash'").fetchone()
                gate.wait(timeout=10)
                try:
                    seats.start(
                        conn,
                        self.e.cfg,
                        resource_id=rid,
                        people=1,
                        name=f"desk-{n}",
                        phone="",
                        note="",
                        staff=staff,
                        idem_key=f"race-{n}",
                        chairs=[3],
                        minutes=60,
                    )
                    outcomes.append("claimed")
                except seats.SeatError:
                    outcomes.append("occupied")
            except BaseException as exc:
                errors.append(exc)
            finally:
                conn.close()

        workers = [threading.Thread(target=desk, args=(n,)) for n in (1, 2)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(30)
        self.assertFalse(any(worker.is_alive() for worker in workers), "chair allocation race hung")
        self.assertEqual(errors, [])
        self.assertEqual(sorted(outcomes), ["claimed", "occupied"])
        rows = self.e.conn.execute(
            "SELECT chairs FROM seat_sessions WHERE status='active' AND chairs IS NOT NULL"
        ).fetchall()
        self.assertEqual([row["chairs"] for row in rows], ["3"])

'''
    if concurrent not in t:
        t = replace_once(t, needle, concurrent + needle, "tests/test_floor.py")
    test_floor.write_text(t, encoding="utf-8")

    # Restore the full-day handoff to the following date, preserving Alpha 5 styling.
    pie = root / "site/pi-cafe-reservation/pie.js"
    p = pie.read_text(encoding="utf-8")
    pie_anchor = "    box.appendChild(hub);\n"
    pie_block = '''    box.appendChild(hub);
    var next = document.getElementById("pieNext"), on = document.querySelector(".dchip.on"), after = on && on.nextElementSibling;
    if (next) next.remove();
    if (list.length && ![].some.call(list, function (s) { return !s.disabled; })) {
      var today = on && on.classList.contains("today");
      hub.lastChild.textContent = today ? "امروز تمام شد" : "این روز پر است";
      if (after) {
        next = document.createElement("button"); next.type = "button"; next.id = "pieNext"; next.className = "pienext";
        next.textContent = today ? "دیدن ساعت‌های فردا" : "دیدن روز بعد"; next.onclick = function () { after.click(); };
        box.parentNode.insertBefore(next, box.nextSibling);
      }
    }
'''
    if 'id = "pieNext"' not in p:
        p = replace_once(p, pie_anchor, pie_block, "pie.js")
    pie.write_text(p, encoding="utf-8")

    luxe = root / "site/pi-cafe-reservation/luxe.css"
    lx = luxe.read_text(encoding="utf-8")
    if ".pienext{" not in lx:
        lx = lx.rstrip() + '\n.pienext{display:block;margin:12px auto 0;min-height:48px;padding:0 22px;border:1px solid var(--lx-gold);border-radius:99px;background:#19140c;color:var(--lx-light);cursor:pointer;font:inherit}\n.pienext:hover{filter:brightness(1.12)}\n'
    luxe.write_text(lx, encoding="utf-8")

    # The archive references img/cafe.jpg, but does not contain that image.
    site_root = root / "site/pi-cafe-reservation"
    for suffix in (".html", ".css", ".js"):
        for path in site_root.rglob("*" + suffix):
            s = path.read_text(encoding="utf-8")
            s2 = s.replace('url("img/cafe.jpg") center/cover,url("img/logo.webp") center/contain no-repeat', 'url("img/logo.webp") center/contain no-repeat')
            s2 = s2.replace('url("img/cafe.jpg") center/cover,url("img/pie.svg") center/contain no-repeat', 'url("img/pie.svg") center/contain no-repeat')
            s2 = s2.replace("url('img/cafe.jpg') center/cover,url('img/logo.webp') center/contain no-repeat", "url('img/logo.webp') center/contain no-repeat")
            s2 = s2.replace("url('img/cafe.jpg') center/cover,url('img/pie.svg') center/contain no-repeat", "url('img/pie.svg') center/contain no-repeat")
            s2 = s2.replace('url("img/cafe.jpg") center/cover no-repeat', 'url("img/logo.webp") center/contain no-repeat')
            s2 = s2.replace('url("img/cafe.jpg") center/cover', 'url("img/logo.webp") center/contain')
            s2 = s2.replace("url('img/cafe.jpg') center/cover no-repeat", "url('img/logo.webp') center/contain no-repeat")
            s2 = s2.replace("url('img/cafe.jpg') center/cover", "url('img/logo.webp') center/contain")
            if s2 != s:
                path.write_text(s2, encoding="utf-8")

    ui = root / "tests/test_ui_levels.py"
    u = ui.read_text(encoding="utf-8")
    u = u.replace(
        'self.assertIn(\'url("img/cafe.jpg")\', site)',
        'self.assertIn(\'url("img/logo.webp")\', site)\n        self.assertTrue(os.path.exists(os.path.join(ROOT, "site", "pi-cafe-reservation", "img", "logo.webp")))',
    )
    if "img/cafe.jpg" in u:
        raise SystemExit("UI test still refers to the missing cafe.jpg asset")
    ui.write_text(u, encoding="utf-8")

    browser = root / "tests/test_site_browser.py"
    b = browser.read_text(encoding="utf-8")
    browser_method = '''    def test_a_full_day_says_so_and_offers_the_next_one(self):
        self.page.goto(self.origin + "/index.html")
        self.page.wait_for_selector("#pie button")
        self.page.evaluate("document.querySelectorAll('#grid .slot').forEach(s => s.disabled = true);"
                           "document.getElementById('grid').appendChild(document.createComment('redraw'))")
        first = self.page.get_attribute("#dates .dchip.on", "data-date")
        self.page.click("#pieNext")
        self.page.wait_for_selector('#dates .dchip.on:not([data-date="%s"])' % first)

'''
    if browser_method not in b:
        browser_anchor = '    def test_the_table_chip_above_the_pie_opens_the_table_picker(self):\n'
        b = replace_once(b, browser_anchor, browser_method + browser_anchor, "tests/test_site_browser.py")
    browser.write_text(b, encoding="utf-8")

    shutil.copy2(a4 / ".gitattributes", root / ".gitattributes")
    gitignore = root / ".gitignore"
    gi = gitignore.read_text(encoding="utf-8")
    if "data/.dev_secret_key" not in gi:
        gi = gi.rstrip() + "\n\n# Local development encryption key; generated per installation, never committed.\ndata/.dev_secret_key\n"
    gitignore.write_text(gi, encoding="utf-8")
    secret = root / "data/.dev_secret_key"
    if secret.exists():
        secret.unlink()
    if secret.parent.exists() and not any(secret.parent.iterdir()):
        secret.parent.rmdir()

    changelog = root / "CHANGELOG_ALPHA_4_0_2_FA.md"
    cl = changelog.read_text(encoding="utf-8")
    addition = '''

## مرحلهٔ ۵ — یکپارچه‌سازی پورتال آلفا ۵ با اصلاح‌های ایمنی آلفا ۴
- پورتال و پوستهٔ تیره/طلایی آلفا ۵ حفظ شد؛ اصلاح‌های تخصیص صندلی آلفا ۴ به‌صورت انتخابی منتقل شد.
- بررسی اشغال و ثبت صندلی در همان تراکنش نوشتن انجام می‌شود؛ دو صندوق‌دار نمی‌توانند هم‌زمان یک صندلی را بگیرند.
- بازپخش کلید idempotency هیچ صندلی یا نشست قبلی را تغییر نمی‌دهد و کلید متعلق به شعبهٔ دیگر رد می‌شود.
- اشغال فیزیکی صندلی مستقل از seat_block_minutes است؛ شماره‌های خارج از ۱ تا ۱۳ رد می‌شوند و بازگشایی نشست صندلیِ واگذارشده را تصاحب نمی‌کند.
- پیام و دکمهٔ رفتن به روز بعد در صورت پر بودن همهٔ ساعت‌های روز بازگردانده شد و تست مرورگر آن اضافه شد.
- کلید توسعهٔ محلی از مخزن یکپارچه حذف و در .gitignore قرار گرفت؛ .gitattributes برای خط‌پایان اسکریپت‌ها بازگردانده شد.
- تصویر img/cafe.jpg در آرشیو وجود نداشت؛ تصویر لوگوی محلی موجود به‌عنوان جایگزین استفاده می‌شود.
- شناسهٔ کد عمداً alpha-4.0.1 باقی مانده است؛ این یک شاخهٔ یکپارچه‌سازی است، نه انتشار نسخهٔ جدید.
'''
    if "مرحلهٔ ۵ — یکپارچه‌سازی پورتال آلفا ۵" not in cl:
        changelog.write_text(cl.rstrip() + addition, encoding="utf-8")

    report = root / "docs/ALPHA5_ALPHA4_INTEGRATION_REVIEW_FA.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text('''# گزارش یکپارچه‌سازی آلفا ۵ و اصلاح‌های آلفا ۴

## مبنا
- مبنای رابط کاربری و پورتال: WiFiYar-alpha-5-portal.zip از شاخهٔ main.
- مبنای اصلاح‌های ایمنی: WiFiYar-alpha-4-seating-fixes.zip از شاخهٔ main.
- هر دو آرشیو پیش از استخراج با SHA شناسهٔ GitHub بررسی شدند.
- شاخهٔ main در این کار تغییر نمی‌کند.

## موارد منتقل‌شده
- تخصیص اتمی صندلی داخل BEGIN IMMEDIATE و تراکنش نشست.
- چک شاخه برای بازپخش idempotency و بازگرداندن بدون تغییر نشست موجود.
- کنترل صندلی‌های فیزیکی مستقل از seat_block_minutes، بازهٔ ۱ تا ۱۳، و کنترل اشغال هنگام reopen.
- بازگرداندن تجربهٔ رفتن به روز بعد در صورت پر بودن روز و تست مرورگر متناظر.
- بازگرداندن .gitattributes و حذف کلید توسعه از مخزن همراه با ignore محلی.

## موارد عمداً حفظ‌شده از آلفا ۵
- لوگو و پوستهٔ espresso/gold پورتال مهمان.
- صفحه و دارایی‌های وب‌سایت Cafe Pi، به‌جز اصلاح fallback تصویر غایب.
- اصلاح‌های مربوط به صفحهٔ نقشه/رزرو و سایر فایل‌های نامرتبط.

## تست‌های افزوده‌شده/حفظ‌شده
- چهار آزمون ایمنی صندلی که در آلفا ۵ حذف شده بودند.
- آزمون دو اتصال مستقل SQLite برای رقابت هم‌زمان بر سر یک صندلی.
- آزمون مرورگر برای نمایش و عملکرد دکمهٔ رفتن به روز بعد.
- آزمون UI برای اطمینان از استفاده از تصویر محلی موجود.

## محدودیت انتشار
- رشتهٔ نسخه در wifiyar/__init__.py عمداً تغییر نکرده و همچنان alpha-4.0.1 است.
- نتیجهٔ workflow و آزمون‌های آن باید پیش از ادعای آماده‌بودن برای انتشار بررسی شود.
- کلید data/.dev_secret_key در مخزن ادغام‌شده وجود ندارد؛ برنامه می‌تواند کلید توسعهٔ محلی را هنگام اجرا بسازد.
''', encoding="utf-8")

    svc = (root / "wifiyar/services/seats.py").read_text(encoding="utf-8")
    floor_text = (root / "wifiyar/web/floor.py").read_text(encoding="utf-8")
    static_css = (root / "wifiyar/web/static/app.css").read_text(encoding="utf-8")
    portal_base = (root / "wifiyar/web/templates/portal/base.html").read_text(encoding="utf-8")
    assert "def _claim_chairs" in svc and "_check_branch(conn, ex, staff)" in svc
    assert "_claim_chairs(conn, [int(n) for n in s[\"chairs\"].split(\",\")], 1)" in svc
    assert "chairs=chairs" in floor_text and "UPDATE seat_sessions SET chairs" not in floor_text
    assert "from datetime import timedelta" in floor_text
    assert "body.portal" in static_css and 'src="/static/logo.webp"' in portal_base
    assert 'id = "pieNext"' in (root / "site/pi-cafe-reservation/pie.js").read_text(encoding="utf-8")
    assert "TestChairSafety(TestFloor)" in test_floor.read_text(encoding="utf-8")
    assert "two_cash_desks_cannot_claim_the_same_chair_concurrently" in test_floor.read_text(encoding="utf-8")
    assert not secret.exists()
    missing_images = []
    for suffix in (".html", ".css", ".js"):
        for path in site_root.rglob("*" + suffix):
            if "cafe.jpg" in path.read_text(encoding="utf-8"):
                missing_images.append(str(path.relative_to(root)))
    if missing_images:
        raise SystemExit(f"Unresolved missing cafe.jpg references: {missing_images}")

    print("Alpha 4 reliability fixes integrated into the Alpha 5 source tree.")
    print("Alpha 5 portal branding retained; missing cafe-photo reference repaired with bundled logo.")
    print("Added chair-allocation concurrency test and restored full-day reservation navigation test.")


if __name__ == "__main__":
    main()
