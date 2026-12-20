# alpha-2.8 — اصلاح‌های بازبینی alpha-2.7-optimized


## بازآرایی ساختاری — شاخهٔ refactor/alpha-2.8-structure
- سازگاری hook داخلی `payments.service._ask` با ماژول verification حفظ شد تا آزمون‌های race و ابزارهای تشخیصی قدیمی بدون تغییر قرارداد به کار ادامه دهند.
- تست route registry تعداد واقعی ۸۴ rule پنل را نیز کنترل می‌کند (۶۶ تابع view، بعضی با چند decorator HTTP).

- API و پنل مدیریت به فایل‌های دامنه‌ای کوچک‌تر تقسیم شدند؛ blueprint اصلی و نام مسیرها/endpointها حفظ می‌شوند.
- زیرسیستم پرداخت به initiation، verification، reconciliation و review تقسیم شد؛ payments.service به‌عنوان facade سازگار باقی ماند.
- wifiyar/selftest.py عمداً بدون تغییر باقی می‌ماند.
- workflowهای استخراج ZIP و ZIPهای نسخه‌ای از مخزن حذف شدند تا Git تنها منبع حقیقت سورس باشد.
- .gitignore، .editorconfig و قفل وابستگی‌های runtime افزوده شدند؛ CI و نصب‌کننده‌های Linux/Windows از requirements-lock.txt استفاده می‌کنند.
- CI روی شاخهٔ بازآرایی نیز اجرا می‌شود.
- اعتبارسنجی نهایی این شاخه باید پس از push انجام شود؛ نتیجهٔ CI شاخهٔ پایه به‌جای آن محسوب نمی‌شود.


**شاخهٔ کار:** `alpha-2.8` (همهٔ workflowها روی همین نام تنظیم شده‌اند).
**مبنا:** `alpha-2.7-optimized` (همان alpha-2.7 + پچ ۲.۷.۱ + بهینه‌سازی). بازبینی: `docs/REVIEW_2026-12-20_alpha-2.7-optimized_Claude.md`.
**تصمیم‌های مالک:** رفتار ۲.۷.۱ برای پرداخت نامعلوم نگه داشته و اصلاح شود؛ نشست سایت هم باطل‌شدن و هم خروج سروری داشته باشد؛ شمارهٔ نسخه `alpha-2.8`؛ «آلفا ۳» یعنی پایان تست‌ها، نه این مرحله.

## چه اصلاح شد
| شناسه | تغییر | تست |
|---|---|---|
| R-401 | `Zarinpal.unverified()` حالا `code` را هم به‌صورت رشته (`"100"`، مثل نمونهٔ رسمی مستندات) و هم عدد می‌پذیرد؛ هر کد دیگری هنوز خطای «درگاه در دسترس نیست» است و هرگز با «لیست خالی» اشتباه گرفته نمی‌شود. | `TestZarinpalUnverifiedList` (دو تست تازه) |
| R-402 | `security.revoke_customer_sessions()` هم نشست‌های پورتال (`customer`) و هم نشست‌های Bearer سایت (`customer_api`) را باطل می‌کند؛ در تغییر رمز توسط مشتری، بازنشانی توسط کارکنان و تعلیق حساب. endpoint تازهٔ `POST /api/v1/customer/logout` فقط همان نشست را در سرور می‌بندد؛ دکمهٔ «خروج» سایت اول محلی خارج می‌شود و بعد (بدون انتظار و بی‌اثر در قطعی شبکه) سرور را خبر می‌کند. | `tests/test_site_sessions.py` (۵ تست)، یک تست مرورگری (`test_signing_out_ends_the_session_on_the_server_too_and_works_without_network`) |
| R-403 | «استعلام دوباره» روی ردیف «آغاز نامعلوم» دیگر `next_check_at` را پاک نمی‌کند و authority دروغین `pending:` را به درگاه نمی‌فرستد؛ فهرست unverified درگاه را همان لحظه می‌خواند، ردیف زمان‌بندی‌شده می‌ماند و بعد از ۶ ساعت لیست پاک بسته می‌شود؛ یتیم پرداخت‌شده همان‌جا پذیرفته می‌شود. | دو تست تازه در `TestAmbiguousGatewayInitiation` |
| R-404 | همهٔ workflowها روی `alpha-2.8`؛ مرحلهٔ reflow در CI (لینوکس و مک) به `python tools/reflow.py --check` تبدیل شد (کامیت باید از قبل فرمت‌شده باشد)؛ در ویندوز همان نرمال‌سازی قبلی ماند. | YAMLها تجزیه شدند؛ اجرای واقعی CI باقی است |
| R-406 | شمارهٔ نسخه `alpha-2.8`، README، نقشهٔ راه (تصمیم پرداخت و توضیح «آلفا ۳»)، `API_FA.md` (endpoint خروج)، ردیف C-08 در ماتریس پذیرش. | `test_v5_9_20`، `test_documented_commands` |
| R-407 | کامنت‌های شکسته‌شدهٔ `payments/service.py` و `services/prepay.py` بازنویسی شد. درخت AST `prepay.py` با نسخهٔ قبل یکسان است و `service.py` فقط در `review_resolve` (R-403) فرق دارد. | `reflow --check` تمیز |

## بدون تغییر (به‌عمد)
- R-405: فایل پچ `alpha-2_7-payment-unknown-start.patch` دیگر اعمال نمی‌شود؛ همهٔ آن از قبل در درخت هست.
- R-408 و R-409: فقط ثبت شدند (وابستگی claim رهاشده به Worker؛ درگاه بدون لیست unverified).
- R-203 (دسترسی کارکنان به `/admin` از Wi-Fi مهمان) همچنان منتظر انتخاب مالک است.

## اجرا شد (فقط تست‌های بخش‌های تغییرکرده؛ کل مجموعه اجرا نشد)
`test_site_sessions`، `test_site_public_api`، `test_password_recovery`، `test_security_rbac`، `test_waiting_connect`، `test_v5_9_35`، `test_edge_case_regressions`، `test_payment_hardening`، `test_payment_verify_codes`، `test_live_payment_reuse`، `test_reservation_payment`، `test_v5_9_20`، `test_code_style`، `test_documented_commands` و مرورگری `test_site_browser` — همه پاس. `reflow --check`: ۰ تغییر. `check_code`: ۰ یافته. هر تست تازه قبل از اصلاح شکست خورد و بعد از آن پاس شد. شمارش تست‌ها: ۶۸ فایل، ۸۹۰ تست (۸۶۶ غیرمرورگری + ۲۴ مرورگری).

## اجرا نشد
کل مجموعهٔ تست، `test_portal_browser`، CI چندسیستم‌عاملی روی GitHub، تست بار، روتر/درگاه/VPS واقعی. **شرط بعدی:** اجرای کامل CI روی همین کامیت در شاخهٔ `alpha-2.8` و گزارش هر job جدا (done / blocked / not tested).
