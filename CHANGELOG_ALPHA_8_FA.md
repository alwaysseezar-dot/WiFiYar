# Alpha 8 — قابلیت اطمینان عملیاتی و گردش کار صندوقدار

**شاخهٔ کاری اصلی:** `alpha_8_operational_reliability_release-2026-12-26`
**تاریخ شروع:** ۲۰۲۶-۱۲-۲۶
**وضعیت فعلی (۲۰۲۶-۱۲-۲۷):** قابلیت‌های این batch از طریق PR [#33](https://github.com/alwaysseezar-dot/WiFiYar/pull/33) با روش squash به `main` ادغام شده‌اند؛ SHA فعلی `main` برابر `5f6d07f37aea41363d29b06b33c51a6771513da8` است. این PR شامل Alpha 8، اصلاح نشست رزرو از PR #32، CHR/QEMU از PR #17، راهنمای مخزن و Android Alpha 0.3 به‌صورت selective import بود. ادغام نرم‌افزاری به معنی release، deployment، go-live یا پذیرش فیزیکی نیست.

## به‌روزرسانی وضعیت و پذیرش — پس از merge به main

- head دقیق PR #33 پیش از merge برابر `2ab488f084bf27230952a88f360d0bc568161141` بود؛ هر ۹ check run مربوط به همین SHA موفق شدند.
- پنج workflow اصلی PR-head: Alpha 8 operational (`52102271877`)، simulated-hardware acceptance (`52102271837`)، focused self-test/recovery (`52102271805`)، Android Alpha (`52102271823`) و Alpha 7.2 branch guard (`52102271821`).
- پس‌آزمون‌های روی SHA دقیق `main` یعنی `5f6d07f...`: Alpha 8 focused regressions (`52105914420`)، focused self-test/recovery (`52105914424`)، branch guard (`52105914438`)، jobهای infrastructure/backup recovery، Chromium label print و Zarinpal simulator در run `52105914461` موفق شدند. در زمان نگارش، فقط job مربوط به RouterOS API/hotspot simulator در همان run هنوز `in_progress` بود؛ نتیجهٔ نهایی آن نباید پیشاپیش PASS فرض شود.
- run CHR/QEMU `52100697023` روی کد یکپارچه‌سازی پیش از PR #33 موفق بود: CHR 7.25.3 روی QEMU TCG بوت شد، تست adapter اجرا شد و VM پاک‌سازی شد. این Level 2 است و Wi-Fi/radio یا hAP ax³ فیزیکی را تأیید نمی‌کند.
- benchmark تاریخی ۷۰ مشتری مجازی حفظ می‌شود: اجرای اول p95=۲٫۲۹s و fail؛ retry روی همان SHA با p95=۰٫۶۷s و pass، بدون تغییر آستانهٔ ۲s.
- شاخهٔ یکپارچه‌سازی و شاخه‌های منبع حفظ شده‌اند. Tag، GitHub Release یا deployment ایجاد نشده و شناسهٔ برنامه همچنان `alpha-7.2.0` است.
- آزمون واقعی hAP ax³/Wi-Fi، captive portal روی گوشی، VPS، پرداخت بیرونی، مکانیک چاپگر و restore از مقصد remote در برنامهٔ Beta باقی می‌مانند. accessibility/RTL، تصمیم احتمالی OTP و هر نقص نرم‌افزاری باقیمانده follow-up هستند.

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
بخش اصلی تغییرات نرم‌افزاری Alpha 8 از طریق PR #33 به `main` ادغام شده است. این ادغام به‌تنهایی پذیرش فیزیکی، Beta، production-ready یا مجوز go-live نیست. آزمون‌های واقعی سخت‌افزار و محیط عملیاتی مطابق برنامهٔ Beta انجام می‌شوند.
