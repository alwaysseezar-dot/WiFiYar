# Alpha 8 — قابلیت اطمینان عملیاتی و گردش کار صندوقدار

**شاخهٔ کاری:** `alpha_8_operational_reliability_release-2026-12-26`
**تاریخ شروع:** ۲۰۲۶-۱۲-۲۶
**وضعیت فعلی (۲۰۲۶-۱۲-۲۷):** قابلیت‌های Alpha 8 از طریق PR #19 با merge SHA `11b7d5bd435b1d7927f923c1b6ae5f36de1bea96` در شاخهٔ `alpha_8_consolidated_integration_2026-12-27` ادغام شده‌اند، نه در `main`. اصلاح امنیتی PR #32 و زیرساخت مجازی CHR در PR #17 نیز در همین شاخه ادغام شده‌اند. `main` روی SHA `3ef137e95edc1b67caf0ce42cc65affacd469ead` دست‌نخورده باقی مانده است. Tag، GitHub Release یا deployment ایجاد نشده است.

## به‌روزرسانی وضعیت و پذیرش — پس از همگام‌سازی main

- PR #19 در شاخهٔ یکپارچه‌سازی تجمیع شده است؛ این ادغام به `main` انجام نشده و انتشار محسوب نمی‌شود.
- SHA شاخهٔ `main` در زمان همگام‌سازی: `329ed074908b1dd9d0e0bff111f0861d962e9749`؛ این commit به‌عنوان parent دوم merge commit ثبت شده است.
- head قبلی Alpha 8 پیش از همگام‌سازی: `6c6ecb1d211fa3e51dbdb998c0564c4e1b9145d2`. آخرین commit محصول/تست: `6d3ebd0b0a54de2ebf5b98d512d6076601fd8aaf`.
- runهای Alpha 8 operational checks `52021518386`، branch guard `52021518365` و focused recovery `52021518318` روی head پیشین PR #19 سبز بودند. برای candidate تجمیع‌شده، workflow مجازی CHR روی SHA `e61bf0d7eb7840f09b688a0fac755a43b13c8e06` با run `52100697023` موفق شد؛ workflowهای نهایی PR تجمیع باید روی SHA نهایی همان PR بررسی شوند.
- در همگام‌سازی، فایل‌های Alpha 8 روی درخت به‌روز main اعمال شدند و بخش Alpha 8 در roadmap با SHA مبنای جدید و تفکیک شواهد قبلی از checkهای تازه به‌روزرسانی شد.
- شواهد benchmark پیشین بدون حذف ثبت می‌مانند: اجرای اول p95=۲٫۲۹s و fail؛ retry روی همان SHA با p95=۰٫۶۷s و pass، بدون تغییر آستانهٔ ۲s.
- این همگام‌سازی نه release است، نه deployment و نه پذیرش live router/payment. موارد OTP، offsite backup، accessibility/RTL و پذیرش VPS/سخت‌افزار/پرداخت همچنان باز هستند.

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

## تصمیم دامنه و برنامهٔ پذیرش Alpha/Beta — 2026-12-27

- پذیرش آلفا از این پس بر نرم‌افزار و **شبیه‌سازی گستردهٔ سخت‌افزار/زیرساخت** متکی است؛ نیاز به روتر، VPS، درگاه، چاپگر یا ISP فیزیکی از gate آلفا حذف شد.
- شبیه‌ساز RouterOS موجود، پروتکل باینری API را روی TCP محلی پیاده می‌کند و تست‌های adapter، TLS/fingerprint، hotspot، زمان/حجم، session/device limit، reboot، outage و recovery از آن استفاده می‌کنند.
- شبیه‌ساز Zarinpal v4 یک HTTP server محلی با request/verify/unVerified و fault injection است؛ تست‌های پرداخت از HTTP adapter واقعی برنامه عبور می‌کنند.
- آزمون چاپ برچسب در Chromium/Playwright، صفحه، iframe و فراخوانی `window.print` را می‌سنجد؛ سخت‌افزار چاپ و کیفیت کاغذ/برش را نه.
- سناریوهای زیرساختی کنترل‌شده شامل DNS/TCP outage، مقصد backup در دسترس/غیردسترس، ENOSPC، فشار محدود RAM/CPU، clock skew، certificate policy و restart backoff هستند.
- تمرین restore روی دو دیتابیس مستقل در همان runner باقی می‌ماند؛ نه مقصد remote، نه ماشین فیزیکی دوم.
- workflow اختصاصی `.github/workflows/alpha8-simulated-hardware.yml` این تست‌ها را به gateهای مستقل و قابل‌ردیابی تبدیل می‌کند. workflow عملیاتی Alpha 8 نیز browser/POS و benchmark هفتاد کلاینت را پوشش می‌دهد.
- این شبیه‌سازها برای اثبات رفتار نرم‌افزار هستند و ادعای سازگاری با firmware واقعی، RF/Wi-Fi، درگاه بیرونی، driver چاپگر یا VPS واقعی ندارند.

## موارد باقی‌مانده در Alpha
- ممیزی گستردهٔ accessibility/RTL شامل screen reader، تباین، تاریخ شمسی و اندازه‌های بیشتر.
- رفع هر نقص نرم‌افزاری بحرانی/بالا که در شبیه‌سازی یا بازبینی آشکار شود.
- تصمیم OTP فقط در صورت تأیید مالک؛ سرویس پیامک واقعی شرط merge این PR نیست.

## موارد منتقل‌شده به Beta
- hAP ax³ و RouterOS 7 Stable واقعی، API-SSL/fingerprint، Wi-Fi و captive portal روی گوشی‌های واقعی.
- VPS واقعی، DNS عمومی، HTTPS/ACME، firewall، systemd recovery و پایش بیرونی.
- Zarinpal sandbox واقعی و سپس پرداخت کنترل‌شده و callback بیرونی.
- چاپگر حرارتی، driver، RTL، کاغذ، برش و reconnect واقعی.
- مقصد remote/offsite و restore روی ماشین دوم، ISP و پایلوت چندروزه در محل.

## مرز پذیرش
Alpha 8 پس از سبزشدن تمام gateهای شبیه‌سازی روی SHA کاندیدا می‌تواند به‌عنوان نسخهٔ نرم‌افزاری Alpha ادغام شود. این نتیجه پذیرش فیزیکی، Beta، production-ready یا مجوز go-live نیست. Merge و هر انتشار بعدی جداگانه و با تأیید مالک انجام می‌شود.
