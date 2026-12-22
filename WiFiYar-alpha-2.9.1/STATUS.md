# وضعیت WiFiYar — کاندیدای توسعه Alpha 3

آخرین به‌روزرسانی: ۲۰۲۶-۱۲-۲۳

- **شاخهٔ کاری:** `alpha-3` (مبنای کد: `alpha-2.9.2.1`، پروژه در `WiFiYar-alpha-2.9.1/`).
- **نسخهٔ کد کاندیدا:** `alpha-3`. این صرفاً برچسب کاندیدای شاخه است؛ هنوز tag/release منتشر نشده و تا قبولی gateهای نهایی، تحویل Alpha 3 اعلام نمی‌شود.
- **وضعیت تست:** batch نهایی هنوز اجرا نشده است. workflow ریشهٔ `.github/workflows/alpha-3-ci.yml` برای جلوگیری از اجرای کامل پس از هر fix فقط با marker `.github/ALPHA3_TESTS_READY` اجرا می‌شود؛ marker پس از پایان تمام تغییرهای کد/مستندات ایجاد خواهد شد.
- **اصلاح‌های این batch:** Q-301 (زمان‌بندی retry صف روتر)، Q-302 (idempotency رزرو مهمان)، Q-303 (idempotency رزرو مشتری)، E-02 (بازیابی رزرو پس از گم‌شدن پاسخ)، Q-304 (409 برای شروع پرداخت هم‌زمان)، Q-305 (محافظت از پاسخ دیرهنگام پس از تغییر حساب)، Q-306 (محافظت از بلیت/پرداخت/رهگیری پس از تعویض حساب).
- **تست‌های تازه:** `tests/test_alpha_3_queue_backoff.py`، موارد جدید `tests/test_site_public_api.py` و `tests/test_site_browser.py`.
- **CI نهایی:** static/reflow/compile، ماتریس Python 3.11–3.13، Playwright، Windows، macOS با انتظار تخصیص runner و rerun هدفمند پس از اتمام parent، benchmarkها، بار ۵۰/۱۰۰ مشتری، beta fault simulations، Ubuntu 24.04 systemd/Gunicorn/Nginx و backup/restore smoke، ساخت و بررسی ZIP.
- **فایل محافظت‌شده:** `wifiyar/selftest.py` با SHA `01dfe293d67dadb983cfba238a0af2c3d28f2091` دقیقاً با مبنای `alpha-2.9.2.1` یکسان است.
- **تصمیم‌های باز مالک:** R-203 و B324 (fallback MD5 برای RouterOS قدیمی‌تر از 6.43). سیاست قفل IP کارکنان تصمیم D انتخاب‌شدهٔ مالک است و باز نیست.
- **پذیرش بیرونی BLOCKED تا زمان تأمین محیط:** MikroTik فیزیکی، gateway sandbox واقعی، VPS عمومی و دامنه/HTTPS، WireGuard، captive portal روی گوشی واقعی و URL عمومی staging برای TinyFish.
