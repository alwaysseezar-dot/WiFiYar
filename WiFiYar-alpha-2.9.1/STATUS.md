# وضعیت WiFiYar — کاندیدای توسعه Alpha 3

آخرین به‌روزرسانی: ۲۰۲۶-۱۲-۲۳

- **شاخهٔ کاری:** `alpha-3` (مبنای کد: `alpha-2.9.2.1`، پروژه در `WiFiYar-alpha-2.9.1/`).
- **نسخهٔ کد کاندیدا:** `alpha-3`. این صرفاً برچسب کاندیدای شاخه است؛ هنوز tag/release منتشر نشده و تا قبولی gateهای نهایی، تحویل Alpha 3 اعلام نمی‌شود.
- **وضعیت تست:** اجرای CI شمارهٔ [51194785040](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/51194785040) روی commit `0f0bb9ced4158d28c9e40f6f144c7d8e02acb2dc` برای jobهای Linux، Windows، مرورگر، زیرساخت و بسته‌بندی تکمیل شده است؛ macOS هنوز اجرا و تأیید نشده و gate آن باز است.
- **Regression:** هر سه ماتریس Linux روی Python 3.11، 3.12 و 3.13 با نتیجهٔ 71/71 فایل PASS شدند؛ تست‌های fail-closed runner نیز اجرا شدند. Playwright با 2/2 فایل و Windows smoke نیز PASS شدند.
- **سایر gateهای CI:** static/compile/reflow، Ubuntu 24.04 VPS deployment-resilience smoke، deterministic failure simulations، benchmarkهای occupancy/SQLite/rate-limit، بار ۵۰/۱۰۰ مشتری و release archive safety همگی PASS شدند.
- **macOS:** NOT RUN / تأییدنشده. تلاش نخست به‌دلیل ندادن runner (`runner_id=0` و صفر step) لغو شد. تلاش هدفمند بعدی با job ID `158132609678` بنا به درخواست مالک لغو شد و GitHub وضعیت `completed / cancelled` با صفر step را ثبت کرد. پس از commit تغییرات مستندات، فقط همان job دوباره اجرا شد؛ job جدید `158140879162` اکنون queued است و هنوز runner/step ندارد. queued/cancelled به معنی PASS نیستند.
- **روش اجرا:** workflow ریشهٔ `.github/workflows/alpha-3-ci.yml` با marker `.github/ALPHA3_TESTS_READY` اجرا می‌شود تا ماتریس کامل پس از هر fix تکرار نشود.
- **اصلاح‌های این batch:** Q-301 (زمان‌بندی retry صف روتر)، Q-302 (idempotency رزرو مهمان)، Q-303 (idempotency رزرو مشتری)، E-02 (بازیابی رزرو پس از گم‌شدن پاسخ)، Q-304 (409 برای شروع پرداخت هم‌زمان)، Q-305 (محافظت از پاسخ دیرهنگام پس از تغییر حساب)، Q-306 (محافظت از بلیت/پرداخت/رهگیری پس از تعویض حساب).
- **تست‌های تازه:** `tests/test_alpha_3_queue_backoff.py`، موارد جدید `tests/test_site_public_api.py` و `tests/test_site_browser.py`.
- **CI نهایی:** static/reflow/compile، ماتریس Python 3.11–3.13، Playwright، Windows، benchmarkها، بار ۵۰/۱۰۰ مشتری، beta fault simulations، Ubuntu 24.04 systemd/Gunicorn/Nginx و backup/restore smoke، ساخت و بررسی ZIP موفق‌اند. macOS تنها gate داخلی باقی‌مانده است؛ job تازه `158140879162` در صف است و پس از تخصیص runner باید اجرا و ارزیابی شود.
- **فایل محافظت‌شده:** `wifiyar/selftest.py` با SHA `01dfe293d67dadb983cfba238a0af2c3d28f2091` دقیقاً با مبنای `alpha-2.9.2.1` یکسان است.
- **تصمیم‌های باز مالک:** R-203 و B324 (fallback MD5 برای RouterOS قدیمی‌تر از 6.43). سیاست قفل IP کارکنان تصمیم D انتخاب‌شدهٔ مالک است و باز نیست.
- **پذیرش بیرونی BLOCKED تا زمان تأمین محیط:** MikroTik فیزیکی، gateway sandbox واقعی، VPS عمومی و دامنه/HTTPS، WireGuard، captive portal روی گوشی واقعی و URL عمومی staging برای TinyFish.
