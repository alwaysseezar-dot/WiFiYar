# تغییرات WiFiYar Alpha 3.0.2

وضعیت: **کاندیدای توسعه روی شاخهٔ مستقل**؛ هنوز tag، GitHub Release یا deployment منتشر نشده است.

- **شاخه:** `alpha-3.0.2`
- **مبنای شاخه:** `alpha-3.0.1`
- **نسخهٔ کد:** `alpha-3.0.2` در `wifiyar/__init__.py`
- **وضعیت آزمون‌ها:** در `STATUS.md` ثبت می‌شود؛ هیچ gate تا قبل از دیدن نتیجهٔ واقعی GitHub Actions، PASS فرض نمی‌شود.

## امنیت

### TLS اجباری برای RouterOS در production
- هنگام ثبت یا به‌روزرسانی روتر، در محیط production اتصال plain TCP رد می‌شود.
- گواهی TLS باید با CA معتبر تأیید شود یا fingerprint معتبر SHA-256 داشته باشد. حالت fingerprint pinning برای گواهی self-signed روترهای MikroTik نیز حفظ شده است.
- این کنترل فقط به ورودی‌های جدید محدود نیست: `build_adapter()` تنظیمات ذخیره‌شدهٔ قبلی را نیز قبل از ساخت adapter بررسی می‌کند. ردیف‌های ناامن قدیمی به‌جای اتصال بدون رمزنگاری، fail-closed می‌شوند.
- محیط development و تست با fake RouterOS همچنان می‌تواند از plain TCP استفاده کند.
- fallback مربوط به MD5 در challenge-response نسخه‌های RouterOS قدیمی‌تر از 6.43 حفظ شده است؛ این بخش سازگاری پروتکل است و به‌عنوان روش ذخیرهٔ رمز عبور استفاده نمی‌شود.

### حذف redirect مبتنی بر Referer
- پس از عملیات تأیید/رد/لغو رزرو، مقصد redirect به صفحهٔ داخلی رزروها ثابت است.
- پس از قطع اتصال مشتری، مقصد redirect به صفحهٔ داخلی نشست‌ها ثابت است.
- هدر `Referer` دیگر مقصد redirect را کنترل نمی‌کند.

### ایمن‌سازی لاگ خطای عددی
- handler مربوط به `OverflowError` دیگر request path یا متن exception را در لاگ قرار نمی‌دهد.
- فقط request ID و نوع exception ثبت می‌شود؛ پاسخ کاربر همان پیام عمومی قبلی را حفظ می‌کند.

## ابزارهای توسعه
- دیتابیس موقت probe با `tempfile.TemporaryDirectory` امن ایجاد می‌شود؛ فایل SQLite پیش از پاک‌سازی پوشه بسته می‌شود.
- استفاده از `tempfile.mktemp()` از probe حذف شده است.

## تست‌های رگرسیون
- `tests/test_alpha_3_0_2_security.py`: redirectهای ثابت، لاگ OverflowError و ایجاد امن فایل موقت را بررسی می‌کند.
- `tests/test_router_update.py`: TLS اجباری در production، عدم پذیرش گواهی بدون تأیید یا pin، و حفظ رفتار fake router در development/test را بررسی می‌کند.
- `tests/test_version.py`: شناسهٔ `alpha-3.0.2` را قفل می‌کند.
- تست‌های موجود branch isolation و API-key نیز در workflow هدفمند باقی مانده‌اند.

## نکتهٔ مهم برای ارتقا
پیش از اجرای production، تنظیم هر روتر موجود را بازبینی کنید. روترهای دارای `use_tls=0` باید به TLS منتقل شوند. اگر `tls_verify=0` است، باید fingerprint معتبر SHA-256 ثبت شود. در غیر این صورت اتصال عمداً رد می‌شود. هیچ تغییر خودکاری در تنظیمات دیتابیس اعمال نمی‌شود.

## موارد خارج از دامنه
- الگوریتم hash زنجیرهٔ ممیزی تغییر نکرده است.
- ذخیره‌سازی رمز عبور کاربران تغییر نکرده است.
- fallback قدیمی RouterOS حذف نشده است.
- هیچ تغییری به `main` merge یا روی سرور واقعی deploy نشده است.
