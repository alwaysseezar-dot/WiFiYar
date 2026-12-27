# وضعیت WiFiYar — Alpha 8 operational reliability

آخرین به‌روزرسانی: ۲۰۲۶-۱۲-۲۷

## شاخه، مبنا و وضعیت PR
- شاخهٔ کاری: `alpha_8_operational_reliability_release-2026-12-26`.
- شاخه با یک merge commit واقعی با `main` همگام شده است؛ SHA شاخهٔ main که در زمان همگام‌سازی به‌عنوان parent دوم ثبت شد: `329ed074908b1dd9d0e0bff111f0861d962e9749`. درخت ادغام، مستندات جدید main را حفظ می‌کند و تغییرات Alpha 8 را روی آن اعمال می‌کند.
- PR #19: https://github.com/alwaysseezar-dot/WiFiYar/pull/19 — باز و ادغام‌نشده؛ مقصد `main` است.
- head شاخه پیش از همگام‌سازی: `6c6ecb1d211fa3e51dbdb998c0564c4e1b9145d2`. آخرین commit محصول/تست Alpha 8: `6d3ebd0b0a54de2ebf5b98d512d6076601fd8aaf`.
- آخرین CI سبز پیش از همگام‌سازی روی head قبلی ثبت شده است؛ اجرای مجدد checkها روی head جدید باید قبل از ادغام تأیید شود.
- این شاخه release نیست؛ tag، GitHub Release، deployment یا تغییر live router/payment ایجاد نشده است.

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
- Alpha 8 operational checks، run `52019653070` روی head مستنداتی `00abf40...`: موفق.
- focused self-test/recovery، run `52019653137`: موفق؛ branch guard، run `52019653079`: موفق.
- ۱۰۰ تست هدفمند Python: موفق.
- ۷ تست style/module-reference: موفق.
- تست مرورگر Worker warning در ۳۲۰/۳۶۰/۱۴۴۰ پیکسل: موفق.
- تست مرورگر POS focus shortcuts و seating sounds در ۳۲۰/۳۶۰/۱۴۴۰ پیکسل: موفق.
- screenshot artifact: https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52018510312/artifacts/17938898515
- benchmark با ۷۰ مشتری مجازی از یک IP مبدأ مشترک، یک round و Gunicorn با پیکربندی سرویس: همهٔ endpointها بدون 5xx/network error و بدون HTTP 429؛ p95 تجمیعی در تکرار موفق ۰٫۶۷ ثانیه بود.
- اجرای اول همان benchmark روی همان commit به دلیل p95 تجمیعی ۲٫۲۹ ثانیه (بیشتر از حد ۲ ثانیه) fail شد؛ اجرای مجدد همان job روی همان SHA با p95 برابر ۰٫۶۷ ثانیه پاس شد. آستانه تغییر نکرده است؛ نتیجهٔ اول به‌عنوان نوسان مشاهده‌شده حفظ می‌شود، نه اینکه از گزارش حذف شود.
- Alpha 7.2 branch guard، run `52019653079`: موفق.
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
- workflow عملیاتی Alpha 8 همچنان browser/UI و benchmark هفتاد کلاینت را بررسی می‌کند؛ هر دو workflow باید روی همان commit کاندیدا سبز باشند.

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
