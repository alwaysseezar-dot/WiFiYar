# وضعیت WiFiYar — شاخهٔ آماده‌سازی Alpha 6

آخرین به‌روزرسانی: ۲۰۲۶-۱۲-۲۵

## وضعیت شاخه و نسخه

- شاخهٔ جاری کار: alpha_6_routeros_upgrade_governance، بر پایهٔ alpha_5_portal_plus_alpha4_seating.
- main دست‌نخورده است؛ این تغییرها فقط روی شاخهٔ کاری جداگانه قرار می‌گیرند.
- رشتهٔ نسخهٔ برنامه در wifiyar/__init__.py عمداً alpha-4.0.1 باقی مانده است. این وضعیت، انتشار رسمی Alpha 6 نیست و هیچ tag، GitHub Release یا deployment را اعلام نمی‌کند.
- وضعیت فنی و تغییرات این مرحله در CHANGELOG_ALPHA_4_0_2_FA.md و docs/ALPHA5_ALPHA4_INTEGRATION_REVIEW_FA.md ثبت می‌شود.

## اصلاح‌های Alpha 6 preparation

- **اشغال فیزیکی:** سرویس seats.start() داخل تراکنش نوشتن، وجود نشست فعال برای فضای whole_only را بررسی می‌کند. force=True نمی‌تواند اتاق/میز کاملِ اشغال‌شده را دوباره تخصیص دهد.
- **ظرفیت اشتراکی:** مجموع نفرات فعال با ظرفیت مقایسه می‌شود؛ پر کردن بیش از ظرفیت حتی با force=True رد می‌شود. فقط هشدار رزرو آینده قابل override است.
- **مسیرهای پنل:** آزمون تازه endpoint نقشهٔ سالن را نیز از نظر دور نزدن invariant بررسی می‌کند؛ مسیر صندوق به همان سرویس مرکزی متکی است.
- **RouterOS API:** ورود استاندارد RouterOS 6.43+ پشتیبانی می‌شود. fallback تولیدی MD5 challenge-response حذف شده و روترهای قدیمی با خطای مشخص رد می‌شوند. API plaintext باید فقط داخل API-SSL یا تونل امن منتقل شود.
- **سیاست hAP ax³:** راهنمای Stable-only، خاموش بودن ارتقای خودکار، بررسی Scheduler/CMR، backup/export و بازیابی در docs/ROUTEROS_UPDATE_POLICY_FA.md است.
- **Self-test:** بررسی‌های افزوده‌شده فقط‌خواندنی‌اند و هیچ Download، Install، reboot یا تغییر تنظیمی انجام نمی‌دهند.
- **Cafe Pi hero:** صفحه از img/logo.webp به‌عنوان fallback محلی استفاده می‌کند؛ عکس واقعی cafe.jpg هنوز از مالک تحویل نشده است.

## اعتبارسنجی

- آزمون‌های جدید روی شاخه گنجانده شده‌اند: occupancy service, floor route, race under force, current RouterOS login, legacy-challenge rejection و UI asset documentation.
- **CI commit نهایی هنوز باید اجرا و با نتیجهٔ موفق بررسی شود.** نتیجهٔ workflow قبلی روی HEAD قبلی را نباید به commit جدید نسبت داد.
- آزمون hAP ax³ واقعی، API-SSL و fingerprint، Wi-Fi مهمان/کارکنان، کپتیوپورتال و سناریوهای واقعی موبایل/درگاه/چاپگر عمداً خارج از دامنهٔ این شاخه است و به آلفای سخت‌افزاری بعدی موکول شده است. این موارد مانع تکمیل Alpha 6 نیستند؛ چک‌لیست آن‌ها در docs/HARDWARE_ACCEPTANCE_FA.md نگه داشته می‌شود.

## دروازهٔ تکمیل

برای اعلام آماده‌بودن شاخه: GitHub Actions روی commit نهایی باید آزمون کامل Python 3.11/3.12/3.13، browser regression، Windows smoke، reflow، compileall، JavaScript، check_code و pip-audit را پاس کند؛ گزارش تازهٔ Bandit نیز باید بازبینی و نتیجه ثبت شود. پذیرش سخت‌افزاری، درگاه واقعی، چاپگر و شبکهٔ واقعی جزء gate این شاخه نیستند و به آلفای سخت‌افزاری بعدی موکول شده‌اند.
