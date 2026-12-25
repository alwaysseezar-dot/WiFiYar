# وضعیت WiFiYar — کاندیدای Alpha 4.0.1

آخرین به‌روزرسانی: ۲۰۲۶-۱۲-۲۳

- **شاخه/نسخهٔ کاری بسته:** `alpha-4.0.1`؛ این ZIP، بستهٔ آمادهٔ بازبینی با ساختار ریشهٔ مخزن است. ساخته‌شدن ZIP به معنی ایجاد یا push شدن branch در GitHub نیست.
- **نسخهٔ کد:** `alpha-4.0.1` در `wifiyar/__init__.py`؛ تست نسخه در `tests/test_version.py` همین مقدار را کنترل می‌کند.
- **رزرو میز وسط:** منبع `s7` ظرفیت ۱۳ صندلی شماره‌دار دارد؛ انتخاب صندلی‌ها در پیش‌نمایش و سایت به `seat_numbers` متصل است و سمت سرویس/ API اعتبارسنجی می‌شود.
- **ساعت کاری رزرو:** تنظیم پیش‌فرض `close_time` و دادهٔ پیش‌نمایش روی ۲۲:۳۰ است؛ بازهٔ نمایشی ۱۰:۰۰ تا ۲۲:۳۰ است.
- **سایت Cafe Pi:** منوی «منو و سفارش» به مسیر عملیاتی `/order` اشاره می‌کند؛ صفحهٔ مستقل «درباره ما» از صفحهٔ اصلی قابل دسترسی است. سه فایل پیش‌نمایش مستقل در `site/pi-cafe-reservation/local-preview/` قرار دارند. پیش‌نمایش محلی پرداخت یا سفارش واقعی انجام نمی‌دهد.
- **ساختار بسته:** پوشه‌های تودرتوی تاریخی `WiFiYar-alpha-3.0.2/WiFiYar-alpha-3.0.2/WiFiYar-alpha-2.9.1` حذف شده‌اند؛ ZIP از ریشهٔ مخزن آغاز می‌شود. گردش‌کارهای Alpha 4 در `.github/workflows/` قرار گرفته‌اند.
- **آزمون نسخه:** `python -m unittest tests.test_version -v` — PASS (۱ تست).
- **تحلیل ایستای کد و SQL:** `python tools/check_code.py` — PASS؛ ۷۶ ماژول، صفر یافته؛ ۸۰۱ عبارت SQL، صفر مشکل.
- **کامپایل پایتون:** `python -m compileall -q wifiyar tests tools` — PASS.
- **نحو JavaScript:** `node --check site/pi-cafe-reservation/app.js` — PASS.
- **نحو YAML:** ۸ فایل workflow با PyYAML تجزیه شدند — PASS.
- **قالب‌بندی:** `python tools/reflow.py --check` — هنوز PASS نیست؛ سه فایل (`tests/test_site_public_api.py`، `wifiyar/services/reservations.py`، `wifiyar/web/admin_cafe.py`) نیازمند بازقالب‌بندی‌اند. برای پرهیز از تغییر غیرضروری، این سه فایل خودکار بازنویسی نشده‌اند.
- **محدودیت آزمون کامل:** Flask در محیط اجرای فعلی نصب نیست؛ بنابراین مجموعهٔ کامل تست‌های Python و آزمون مرورگری در این محیط اجرا نشده‌اند. اجرای CI واقعی GitHub نیز انجام نشده است. پذیرش روی سخت‌افزار واقعی از این آزمون‌ها نتیجه‌گیری نمی‌شود.
- **انتشار:** تا زمانی که branch، tag، GitHub Release، merge به `main` و deployment جداگانه انجام نشده باشند، هیچ‌یک از آن‌ها انجام‌شده محسوب نمی‌شوند. این بسته به‌تنهایی انتشار رسمی نیست.

گزارش تغییرهای این بسته: [`CHANGELOG_ALPHA_4_0_1_FA.md`](CHANGELOG_ALPHA_4_0_1_FA.md). نمای کلی تاریخچه: [`docs/RELEASES_INDEX_FA.md`](docs/RELEASES_INDEX_FA.md).
