# Alpha 8 — قابلیت اطمینان عملیاتی و گردش کار صندوقدار

**شاخهٔ کاری:** `alpha_8_operational_reliability_release-2026-12-26`
**تاریخ شروع:** ۲۰۲۶-۱۲-۲۶
**وضعیت فعلی (۲۰۲۶-۱۲-۲۷):** PR #19 به شاخهٔ محافظت‌شدهٔ `main` باز است و هنوز ادغام نشده است. آخرین head مستنداتی که سه check مربوط به PR روی آن موفق شدند `00abf40ba4ff15e3b87652e9a37b304f910d9fea` و آخرین commit محصول/تست `6d3ebd0b0a54de2ebf5b98d512d6076601fd8aaf` است؛ head جاری را از metadata خود PR بخوانید. Tag، GitHub Release یا deployment ایجاد نشده است.

## به‌روزرسانی وضعیت و پذیرش — ۲۰۲۶-۱۲-۲۷

- شاخهٔ کاری: `alpha_8_operational_reliability_release-2026-12-26`؛ مقصد PR #19 اکنون `main` محافظت‌شده است. PR هنوز باز و ادغام‌نشده است.
- آخرین head مستنداتی با CI سبز: `00abf40ba4ff15e3b87652e9a37b304f910d9fea`؛ آخرین commit محصول/تست: `6d3ebd0b0a54de2ebf5b98d512d6076601fd8aaf`؛ head جاری PR را از metadata GitHub بخوانید. مبنای main هنگام همگام‌سازی: `c81c82b4871e04d9a4f1f3933b08df3a94a66af7`.
- تست‌های Worker warning و POS shortcuts صریحاً عرض ۳۲۰ پیکسل را نیز بررسی می‌کنند؛ به‌همراه ۳۶۰ و ۱۴۴۰ پیکسل. seating sounds از قبل هر سه اندازه را پوشش می‌داد.
- workflow Alpha 8 برای PR به `main` و push به `main` تنظیم شده؛ push روی feature branch دیگر اجرای تکراری جدا از PR ایجاد نمی‌کند و تغییرات browser-test در path filter پوشش داده شده‌اند.
- CI روی آخرین head مستنداتیِ تأییدشده، run `52019653070`: ۱۰۰ تست هدفمند، ۷ تست style/reference، تست‌های مرورگر و benchmark موفق شدند.
- benchmark ۷۰ دستگاه و یک IP مبدأ: ۰ خطای 5xx/network، ۰ پاسخ 429 و aggregate p95=۰٫۶۷s در اجرای مجدد موفق. اجرای اول روی همان SHA p95=۲٫۲۹s و fail بود؛ آستانهٔ ۲s تغییر نکرد و retry روی همان SHA موفق شد.
- branch guard `52019653079` و focused recovery `52019653137` روی head فعلی PR موفق شدند؛ اجرای قبلی `52018510377` و `52018510329` نیز روی commit محصول/تست موفق بود.
- artifact جدید: https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52018510312/artifacts/17938898515
- این نتایج software/CI acceptance هستند؛ remote/offsite restore، SMS provider، VPS، hardware/router/Wi-Fi، live payment و printer/ISP همچنان خارج از این batch هستند. هیچ merge/release/deployment انجام نشده است.

## CSP و helperهای مشترک
- helper مشترک `gateway_origin(cfg)` در `wifiyar/web/helpers.py` ساخته شد و `portal.py` و `order.py` از آن استفاده می‌کنند.
- scheme فقط HTTP/HTTPS؛ hostname و port بررسی؛ credential داخل URL رد؛ IDNA به ASCII تبدیل؛ مسیر/پرس‌وجو وارد CSP form-action نمی‌شود.
- `util.cafe_timezone(cfg)` جای lookupهای تکراری timezone را برای رزرو، صندلی، سفارش غذا و floor map گرفت.
- `branch_scope(staff)` محدودهٔ شعبه را متمرکز می‌کند؛ `_bs()` به‌عنوان wrapper سازگاری برای `floor.py` حفظ شد.
- `_clean` و `_int` یکی نشدند؛ رفتارهای sanitization، default و error آن‌ها متفاوت است و ادغام می‌توانست اعتبارسنجی را تغییر دهد.

## Worker و داشبورد صندوقدار
- `health.worker_status` وضعیت Worker را با همان آستانهٔ stale مورد استفادهٔ health/watchdog محاسبه می‌کند.
- صفحهٔ داشبورد، برای نقش‌های شعبه‌ای نیز هشدار دسترس‌پذیر outage نشان می‌دهد؛ لینک سلامت فقط در صورت داشتن مجوز نمایش داده می‌شود.
- با برگشت progress معتبر، هشدار در refresh بعدی پاک می‌شود.

## بازیابی backup روی دیتابیس مجزا
- تست جدید backup مبدأ را به مسیر دیتابیس مقصد مستقل restore می‌کند.
- قبل از جایگزینی مقصد، safety backup ساخته و checksum آن بررسی می‌شود.
- دادهٔ اصلی، staff/router و audit chain پس از restore بررسی می‌شوند.
- فایل backup دست‌کاری‌شده باید با checksum mismatch رد شود و marker مقصد قبلی حفظ شود.
- این تمرین از دو دیتابیس مستقل روی runner استفاده می‌کند؛ هنوز یک ماشین واقعی دوم یا مقصد remote/offsite آزمایش نشده است. کلیدهای رمزنگاری بین مبدأ و مقصد باید یکسان باشند.

## POS و اعلان ورود/خروج صندلی
- F2 فوکوس را به دکمهٔ فروش توکن می‌برد؛ F3 فوکوس را به فیلد موبایل می‌برد. این میان‌برها هیچ فرم فروش/پرداختی را submit نمی‌کنند.
- صدای ورود/خروج صندلی پیش‌فرض خاموش است. صندوقدار باید با کلیک آن را فعال کند؛ پس از opt-in ورود و خروج صدای متمایز دارند.
- خطای AudioContext یا نبود پشتیبانی مرورگر نباید عملیات اصلی را مختل کند.
- مرورگر صفحه‌های POS و صندلی را در ۳۶۰ و ۱۴۴۰ پیکسل بررسی می‌کند و overflow افقی را رد می‌کند.

## Benchmark و CI
- benchmark اکنون فرمان واقعی `web_supervisor.gunicorn_command()` را استفاده می‌کند و فقط bind و WSGI target محلی را تغییر می‌دهد.
- سناریو: ۷۰ دستگاه مجازی با یک IP مبدأ مشترک، یک round، از طریق Gunicorn با تنظیم تولیدی.
- نتیجهٔ run `52001333628`: تمام endpointهای benchmark پاسخ ۲۰۰ داشتند؛ 5xx/network error = 0؛ HTTP 429 = 0؛ p95 تجمیعی = 1.01s.
- همان run: ۱۰۰ تست هدفمند Python، ۷ تست style/reference، سه تست مرورگر (Worker، POS، seating sounds) و artifact upload همگی پاس شدند.
- CI: https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52001333628
- artifact: https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52001333628/artifacts/17932803325

## مواردی که عمداً باز مانده‌اند
- انتخاب SMS/OTP provider و credentialها نیازمند تصمیم مالک است.
- انتقال remote/offsite واقعی و restore از مقصد بیرونی نیازمند endpoint و اعتبارنامهٔ مقصد است؛ تست دو دیتابیس محلی معادل آن نیست.
- ممیزی گستردهٔ دسترس‌پذیری/RTL شامل screen reader، تباین، تاریخ شمسی و اندازه‌های بیشتر هنوز کامل نشده است.
- VPS واقعی، MikroTik، Wi-Fi، پرداخت live، چاپگر و ISP در مراحل پذیرش بیرونی/فیزیکی باقی می‌مانند.

## مرز پذیرش
Alpha 8 هنوز release یا production-ready اعلام نمی‌شود. نتیجهٔ CI فقط پذیرش نرم‌افزاری روی commit مشخص است؛ merge، release و deployment به‌صورت جداگانه و با تأیید مالک انجام می‌شود.
