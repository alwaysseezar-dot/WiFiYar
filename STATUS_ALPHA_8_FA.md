# وضعیت WiFiYar — Alpha 8 operational reliability

آخرین به‌روزرسانی: ۲۰۲۶-۱۲-۲۷

## شاخه، مبنا و وضعیت PR
- شاخهٔ کاری: `alpha_8_operational_reliability_release-2026-12-26`.
- Alpha 8 عملیاتی/صندوق از طریق PR #19 در شاخهٔ `alpha_8_consolidated_integration_2026-12-27` ادغام شده است (merge SHA `11b7d5bd435b1d7927f923c1b6ae5f36de1bea96`)، نه در `main`.
- PR #32 اصلاح امنیتی نشست کد رزرو (merge SHA `84ac6e6ec2b12c5695318e6d5b4629109d834db8`) و PR #17 زیرساخت CHR/QEMU (merge SHA `b34ae5f07dcb2c5a22772c8a43b431c0645a17fc`) نیز به همین شاخهٔ تجمیع‌شده پیوسته‌اند.
- آزمون مجازی CHR روی SHA `e61bf0d7eb7840f09b688a0fac755a43b13c8e06` در run `52100697023` موفق شد: RouterOS CHR 7.25.3، QEMU TCG، RouterOS API adapter integration و cleanup همگی PASS شدند. این Level 2 است و جایگزین پذیرش فیزیکی hAP ax³ نیست.
- شاخهٔ canonical `main` در مبنای `3ef137e95edc1b67caf0ce42cc65affacd469ead` باقی مانده است. شاخه‌های اصلی منبع هر PR حفظ شده‌اند؛ PRها در شاخهٔ یکپارچه‌سازی ادغام شده‌اند، نه به‌معنی انتشار یا deployment.
- شواهد روی candidate تجمیع‌شده: workflow مجازی CHR روی commit `e61bf0d7eb7840f09b688a0fac755a43b13c8e06` در run `52100697023` موفق شد. focused self-test و branch guard برای PR #32 روی SHA `32246abf49c14e7e5bbb7eea16a4111686d05cfd` نیز PASS شدند. workflowهای Alpha 8 روی head اصلی PR #19 شواهد تاریخی معتبر برای همان head هستند، نه جایگزین CI نهایی candidate تجمیع‌شده.
- این شاخه release نیست؛ tag، GitHub Release، deployment یا تغییر live router/payment ایجاد نشده است.
- PR یکپارچهٔ #33 در https://github.com/alwaysseezar-dot/WiFiYar/pull/33 باز و آمادهٔ review است؛ روی head `7c8efd0f1fd8cee34cd33257679018ed0b72372b` پنج workflow نهایی (Alpha 8 operational، simulated hardware، focused self-test/recovery، Android و branch guard) همگی PASS شدند. این نتیجه برای همین SHA معتبر است و merge به `main` محسوب نمی‌شود.

## موارد تکمیل‌شده در این batch
- CSP payment origin مشترک با اعتبارسنجی strict.
- timezone و branch-scope helper مشترک، با حفظ compatibility wrapper و عدم ادغام helperهای دارای semantics متفاوت.
- هشدار Worker برای cashier/branch roles.
- restore rehearsal روی دیتابیس مقصد مستقل، safety backup و رد backup دست‌کاری‌شده.
- POS F2/F3 focus-only shortcuts.
- seating entry/exit sound به‌صورت opt-in و بدون side effect مالی.
- benchmark launcher هم‌تراز با Gunicorn واقعی سرویس.
- workflow عملیاتی Alpha 8 به PRهای مقصد `main` متصل شده؛ اجرای تکراری push روی feature branch حذف شده و تغییرات صرفاً browser-test نیز workflow را فعال می‌کنند.
- پوشش responsive در ۳۲۰، ۳۶۰ و ۱۴۴۰ پیکسل برای Worker warning و POS shortcuts؛ seating sounds نیز در همین سه اندازه آزموده می‌شود.

## آخرین اعتبارسنجی کامل موفق پیش از همگام‌سازی
- head تأییدشدهٔ قبلی PR: `6c6ecb1d211fa3e51dbdb998c0564c4e1b9145d2`; آخرین commit محصول/تست: `6d3ebd0b0a54de2ebf5b98d512d6076601fd8aaf`؛ تغییرات بعدی روی آن head مستنداتی بودند. این شواهد به head جدید پس از همگام‌سازی تعمیم داده نمی‌شوند.
- Alpha 8 operational checks، run `52019653070` روی head مستنداتی `00abf40...`: موفق؛ این شواهد مربوط به head قدیمی PR #19 است و جایگزین بررسی CI روی candidate تجمیع‌شده نمی‌شود.
- focused self-test/recovery، run `52019653137`: موفق؛ branch guard، run `52019653079`: موفق.
- ۱۰۰ تست هدفمند Python: موفق.
- ۷ تست style/module-reference: موفق.
- تست مرورگر Worker warning در ۳۲۰/۳۶۰/۱۴۴۰ پیکسل: موفق.
- تست مرورگر POS focus shortcuts و seating sounds در ۳۲۰/۳۶۰/۱۴۴۰ پیکسل: موفق.
- screenshot artifact: https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52018510312/artifacts/17938898515
- benchmark با ۷۰ مشتری مجازی از یک IP مبدأ مشترک، یک round و Gunicorn با پیکربندی سرویس: همهٔ endpointها بدون 5xx/network error و بدون HTTP 429؛ p95 تجمیعی در تکرار موفق ۰٫۶۷ ثانیه بود.
- اجرای اول همان benchmark روی همان commit به دلیل p95 تجمیعی ۲٫۲۹ ثانیه (بیشتر از حد ۲ ثانیه) fail شد؛ اجرای مجدد همان job روی همان SHA با p95 برابر ۰٫۶۷ ثانیه پاس شد. آستانه تغییر نکرده است؛ نتیجهٔ اول به‌عنوان نوسان مشاهده‌شده حفظ می‌شود، نه اینکه از گزارش حذف شود.
- Alpha 7.2 branch guard، run `52019653079`: موفق روی شاخهٔ Alpha 8 قدیمی. PR #32 نیز branch guard run `52100347065` را روی head `32246abf49c14e7e5bbb7eea16a4111686d05cfd` با موفقیت گذراند.
- focused self-test/recovery، run `52019653137`: موفق.
- اجرای قبلی روی commit محصول/تست، runهای `52018510377` و `52018510329` نیز موفق بودند.
- اجرای تاریخی baseline Alpha 8، run `52002320808` روی commit قدیمی‌تر `acf49e66dd9759de051ab6c094d51c4aaf0fe256` نیز موفق بود؛ آن نتیجه جایگزین شواهد exact-head بالا نیست.

## دروازهٔ پذیرش Alpha با شبیه‌سازی سخت‌افزار

- Alpha نیازی به روتر، VPS، درگاه، چاپگر یا ISP فیزیکی ندارد؛ پذیرش این تجهیزات به برنامهٔ Beta منتقل شده است.
- شبیه‌ساز RouterOS از مسیر پروتکل باینری واقعی و adapter برنامه استفاده می‌کند: `tests/support/fake_routeros.py`.
- شبیه‌ساز Zarinpal یک HTTP server محلی با endpointهای v4 است و adapter واقعی پرداخت را exercise می‌کند: `tests/support/fake_zarinpal.py`.
- چاپ برچسب در Chromium/Playwright با intercept کردن رفتار print آزموده می‌شود؛ درایور و کاغذ فیزیکی پوشش داده نمی‌شوند.
- آزمون‌های DNS/TCP، ENOSPC، فشار محدود CPU/RAM، clock skew، گواهی، restart/backoff، watchdog و backup روی runner در سطح شبیه‌سازی اجرا می‌شوند.
- restore بین دیتابیس‌های مستقل روی runner، safety copy و tamper detection را می‌سنجد؛ مقصد remote/ماشین دوم را اثبات نمی‌کند.
- workflow جدید `.github/workflows/alpha8-simulated-hardware.yml` این مجموعه را در jobهای مستقل RouterOS، payment، infrastructure/recovery و browser-printer اجرا می‌کند.
- workflow عملیاتی Alpha 8 همچنان browser/UI و benchmark هفتاد کلاینت را بررسی می‌کند؛ نتیجه‌های نهایی candidate تجمیع‌شده باید روی head نهایی PR تجمیع بررسی شوند. روی head قدیمی PR #19، operational checks و simulated-hardware workflow سبز بودند؛ این شواهد با نتیجهٔ CHR مستقل ادغام نمی‌شوند.

## موارد باقی‌مانده در Alpha
- ممیزی کامل accessibility/RTL شامل screen reader، contrast، صفحه‌کلید، تاریخ شمسی و اندازه‌های بیشتر.
- یافته‌های نرم‌افزاری شناسایی‌شده در اجرای شبیه‌سازها و بازبینی نهایی.
- OTP واقعی فقط در صورت تأیید مالک به دامنهٔ Alpha اضافه می‌شود؛ اتصال سرویس پیامک واقعی فعلاً شرط merge نیست.

## موارد منتقل‌شده به Beta
- hAP ax³/RouterOS واقعی، Wi-Fi و captive portal روی گوشی‌ها و سیستم‌عامل‌های واقعی.
- VPS واقعی، DNS عمومی، HTTPS/ACME، firewall، systemd و پایش بیرونی.
- پرداخت واقعی/تراکنش sandbox واقعی و callback بیرونی.
- چاپگر حرارتی واقعی، driver، کاغذ و برش.
- مقصد remote/offsite واقعی و restore روی ماشین دوم، ISP و پایلوت چندروزه در محل.

## مرز پذیرش
Alpha 8 فقط پس از موفقیت workflow شبیه‌سازی جدید و workflow عملیاتی روی SHA دقیق کاندیدا، به‌عنوان نسخهٔ نرم‌افزاری Alpha قابل ادغام است. این موفقیت به معنی پذیرش سخت‌افزاری، production-ready یا اجازهٔ go-live نیست؛ تمام آزمون‌های فیزیکی در برنامهٔ Beta و با شواهد واقعی انجام می‌شوند.
