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
- **مسیرهای پنل:** مسیر صندوق و نقشهٔ سالن به همان سرویس مرکزی متکی‌اند؛ آزمون‌ها تخصیص مجدد اتاق، مدیر/صندوقدار، رقابت دو صندوق‌دار و ظرفیت اشتراکی را پوشش می‌دهند.
- **پیام‌های صندوقدار:** گزینهٔ override فقط «هشدار رزرو آینده» را نام می‌برد و توضیح می‌دهد اشغال فعلی و ظرفیت هیچ‌گاه قابل دورزدن نیست.
- **RouterOS API:** ورود استاندارد RouterOS 6.43+ پشتیبانی می‌شود. fallback تولیدی MD5 challenge-response حذف شده و روترهای قدیمی با خطای مشخص رد می‌شوند. API plaintext باید فقط داخل API-SSL یا تونل امن منتقل شود.
- **سیاست hAP ax³:** راهنمای Stable-only، خاموش بودن ارتقای خودکار، بررسی Scheduler/CMR، backup/export و بازیابی در docs/ROUTEROS_UPDATE_POLICY_FA.md است.
- **Self-test:** بررسی‌های افزوده‌شده فقط‌خواندنی‌اند و هیچ Download، Install، reboot یا تغییر تنظیمی انجام نمی‌دهند.
- **Cafe Pi hero:** صفحه از img/logo.webp به‌عنوان fallback محلی استفاده می‌کند؛ عکس واقعی cafe.jpg هنوز از مالک تحویل نشده است.

## اعتبارسنجی CI

- **موفق — run 51740802846 روی commit 8a2bf3b5d667976b39010d21d1695fd257913b15:** هر ۸ job با موفقیت گذشتند: Full regression Python 3.11/3.12/3.13، Browser/Chromium، Windows smoke، static checks، dependency/Bandit audit، و source package/ZIP verification.
- این run قبل از آخرین تغییرهای توضیحی رابط و افزودن گزارش triage جدید اجرا شده است؛ commit جدید باید دوباره از همان GitHub Actions workflow عبور کند. تا آن زمان، موفقیت run قبلی را نتیجهٔ CI برای HEAD جدید فرض نکنید.
- گزارش Bandit run 51740802846: 18,504 LOC؛ صفر High، 73 Medium و 17 Low؛ 64 یافته از آستانهٔ -ll -ii (62×B608، یک B104، یک B704). B324 گزارش نشد. جزئیات و محدودیت triage در docs/BANDIT_TRIAGE_2026-12-25_FA.md است. pip-audit برای وابستگی‌های قفل‌شده موفق شد و vulnerability شناخته‌شده‌ای گزارش نکرد.

## پذیرش سخت‌افزاری

- آزمون hAP ax³ واقعی، API-SSL و fingerprint، Wi-Fi مهمان/کارکنان، کپتیوپورتال، قطع/وصل شبکه و سناریوهای واقعی موبایل/درگاه/چاپگر عمداً خارج از دامنهٔ این شاخه است و به آلفای سخت‌افزاری بعدی موکول شده است. موارد و مراحل ثبت نتیجه در docs/HARDWARE_ACCEPTANCE_FA.md نگه داشته شده‌اند.

## انتشار

این شاخه preparation است، نه انتشار رسمی. تغییر رشتهٔ نسخه، tag، GitHub Release، merge به main یا deployment انجام نشده است.
