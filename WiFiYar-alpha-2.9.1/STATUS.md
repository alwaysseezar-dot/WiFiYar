# وضعیت WiFiYar — کاندیدای اصلاحی Alpha 3.0.1

آخرین به‌روزرسانی: ۲۰۲۶-۱۲-۲۳

- **شاخهٔ کاری فعلی:** `alpha-3.0.1`؛ شاخه از commit `8ca5bab6b79a29aa4edbd286b4bd8258adeae90b` روی `alpha-3` ساخته شده است. پوشهٔ پروژه برای سازگاری با working-directory در CI همچنان `WiFiYar-alpha-2.9.1/` است.
- **نسخهٔ کد:** `alpha-3.0.1` در `wifiyar/__init__.py`. این یک کاندیدای توسعه/اصلاحی است، نه tag یا release منتشرشده.
- **اصلاح اصلی BA-301:** `branch_access()` ابتدا وجود رکورد را با lookup ثابت `_BRANCH_LOOKUPS` بررسی می‌کند و فقط سپس scope شعبه را اعمال می‌کند. owner و API-key همچنان به همهٔ رکوردهای موجود دسترسی سراسری دارند؛ شناسه‌های ناموجود دیگر از guard عبور نمی‌کنند.
- **اصلاح BA-302:** خطای `AccountError` در مسیر فعال/غیرفعال‌سازی کارمند، از جمله race حذف هم‌زمان، با پاسخ 404 مدیریت می‌شود.
- **تست‌های تازه:** `tests/test_api_branch_access.py` شامل شش regression برای شناسهٔ ناموجود، عدم side effect صف، API-key، owner شعبه، race و دسترسی معتبر؛ `tests/test_version.py` شناسهٔ نسخهٔ `alpha-3.0.1` را قفل می‌کند.
- **شاهد TDD:** تست قرمز پیش از اصلاح، چهار شکست از پنج تست اولیه را ثبت کرد. پس از اصلاح، ۵/۵ تست اولیه PASS شدند. اجرای نهایی هدفمند روی شاخهٔ `alpha-3.0.1` در run [51206568780](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/51206568780)، commit `a67bb5e63f91e2b71421c69ef28123e81024aa91`، با **۳۱ تست PASS و صفر شکست** تمام شد: ۶ regression جدید API، یک تست version، ۲۳ تست branch isolation و یک تست چرخهٔ API-key. شش commit بعدی تا head فعلی `d0ea19f7af11858cdc7f4a44dc1169f300824655` فقط مستندات و triggerهای workflow کامل را تغییر داده‌اند؛ کد برنامه و تست‌ها پس از اجرای موفق تغییر نکرده‌اند.
- **workflow هدفمند:** `.github/workflows/alpha-3-branch-access.yml` اکنون برای شاخهٔ `alpha-3.0.1` هم فعال است و تست‌های branch access، branch isolation، API-key و version را اجرا می‌کند.
- **CI کامل Alpha 3:** run [51194785040](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/51194785040) بیشتر jobهای Linux، Windows، Browser، static، benchmark، load، زیرساخت و archive را با موفقیت گذراند؛ نتیجهٔ کل workflow سبز نبود.
- **macOS:** job ID `158140879162` در run کامل قبلی با نتیجهٔ `cancelled` پایان یافت. این نتیجه PASS نیست؛ gate مک همچنان تأییدنشده است و برای اعلام نسخهٔ کاملاً پذیرفته‌شده باید job واقعاً اجرا و موفق شود.
- **پذیرش بیرونی BLOCKED/NOT RUN تا تأمین محیط واقعی:** MikroTik فیزیکی، درگاه واقعی یا sandbox رسمی، VPS عمومی Ubuntu 24.04، دامنه/HTTPS، WireGuard، captive portal روی گوشی واقعی و QA زندهٔ TinyFish.
- **فایل محافظت‌شده:** `wifiyar/selftest.py` در batch قبلی Alpha 3 دست‌نخورده ماند؛ در تغییرهای این نسخه نیز ویرایش نشده است.
- **تصمیم‌های باز مالک:** R-203 و B324 (fallback MD5 برای RouterOS قدیمی‌تر از 6.43). سیاست قفل IP کارکنان همچنان تصمیم D انتخاب‌شدهٔ مالک است و باز نیست.
- **محدودیت انتشار:** هیچ merge به `main`، tag، GitHub Release یا deployment برای `alpha-3.0.1` انجام نشده است.

گزارش جزئیات: [`CHANGELOG_ALPHA_3_0_1_FA.md`](CHANGELOG_ALPHA_3_0_1_FA.md). برنامهٔ اصلی Alpha 3 و سابقهٔ gateها: [`docs/ALPHA_3_PLAN_FA.md`](docs/ALPHA_3_PLAN_FA.md).
