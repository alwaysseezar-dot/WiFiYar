# وضعیت WiFiYar — کاندیدای Alpha 3.0.2

آخرین به‌روزرسانی: ۲۰۲۶-۱۲-۲۳

- **شاخهٔ کاری فعلی:** `alpha-3.0.2`؛ بر پایهٔ شاخهٔ `alpha-3.0.1` ساخته شده است. پوشهٔ پروژه برای سازگاری با CI همچنان `WiFiYar-alpha-2.9.1/` نام دارد.
- **نسخهٔ کد:** `alpha-3.0.2` در `wifiyar/__init__.py`. این نسخه فعلاً کاندیدای توسعه روی شاخهٔ مستقل است؛ tag، GitHub Release یا deployment منتشر نشده است.
- **سخت‌سازی RouterOS:** در محیط production، ساخت adapter و ثبت/به‌روزرسانی روتر، TLS را اجباری می‌کند. گواهی باید با CA معتبر بررسی شود یا fingerprint معتبر SHA-256 داشته باشد. ردیف‌های قدیمی دیتابیس نیز هنگام ساخت adapter دوباره بررسی می‌شوند؛ تنظیم ناامن قبلی بی‌صدا مجاز نخواهد شد.
- **سازگاری توسعه و تست:** اتصال plain TCP برای fake router و محیط‌های development/test حفظ شده است. fallback قدیمی MD5 در پروتکل RouterOS قبل از نسخهٔ 6.43 حذف نشده است.
- **سخت‌سازی پنل:** دو مسیر POST مدیریت رزرو و قطع اتصال مشتری پس از انجام عملیات فقط به مقصد داخلی ثابت redirect می‌شوند؛ مقدار `Referer` مقصد redirect را تعیین نمی‌کند.
- **سخت‌سازی لاگ:** handler خطای `OverflowError` فقط request ID و نوع exception را ثبت می‌کند و path یا متن exception را از درخواست وارد لاگ نمی‌کند.
- **ابزار بازبینی:** دیتابیس موقت probe با `TemporaryDirectory` امن ایجاد و پس از بستن اتصال پاک می‌شود؛ استفاده از `tempfile.mktemp()` حذف شده است.
- **تست‌های رگرسیون افزوده:** `tests/test_alpha_3_0_2_security.py` مسیرهای redirect، لاگ OverflowError و فایل موقت را بررسی می‌کند؛ `tests/test_router_update.py` سیاست TLS در production و مجاز ماندن اتصال fake router در تست را می‌سنجد؛ `tests/test_version.py` نسخهٔ جدید را کنترل می‌کند.
- **Focused CI:** run [51276771072](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/51276771072) با **۴۰ تست PASS و صفر شکست** تکمیل شد؛ شامل تست‌های امنیتی جدید، TLS روتر، branch isolation، API-key و نسخه.
- **CodeQL:** run [51276942523](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/51276942523) با موفقیت تمام شد؛ jobهای Python، JavaScript و GitHub Actions همگی موفق بودند و هر سه SARIF با وضعیت upload complete ثبت شدند. تعداد alertهای باز از طریق connector قابل بازیابی نبود؛ بنابراین موفقیت scan به‌معنی صفر alert اعلام نمی‌شود.
- **Full CI:** run [51277017824](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/51277017824) هنوز کامل نشده است. static/format/compile، Windows smoke، browser regression، VPS resilience، benchmarkهای SQLite/rate-limit/occupancy و portal-load در دو سطح ۵۰ و ۱۰۰ client موفق‌اند. regression کامل Python 3.11، 3.12 و 3.13 هنوز in progress و job مک هنوز queued است. release-archive validation منتظر gateهای وابسته است.
- **پیش‌نیاز ارتقا:** پیش از اجرای production، تنظیم هر روتر موجود را بازبینی کنید. روترهای دارای `use_tls=0` باید به TLS منتقل شوند؛ روترهای با `tls_verify=0` نیز باید fingerprint معتبر SHA-256 داشته باشند. در غیر این صورت اتصال عمداً fail-closed خواهد شد. محیط توسعه و fake-router تحت تأثیر این الزام نیست.
- **آزمون سخت‌افزار/محیط واقعی:** تا زمان اجرای تست روی MikroTik واقعی، captive portal گوشی، دامنه و HTTPS واقعی، VPS و درگاه رسمی، این موارد ادعای پذیرش عملیاتی ندارند.
- **انتشار:** هیچ merge به `main`، tag، GitHub Release یا deployment انجام نشده است. تاریخچهٔ کاندیدای قبلی در `CHANGELOG_ALPHA_3_0_1_FA.md` باقی مانده است.

گزارش تغییرهای این شاخه: [`CHANGELOG_ALPHA_3_0_2_FA.md`](CHANGELOG_ALPHA_3_0_2_FA.md). روند طراحی و اجرا: [`docs/superpowers/specs/2026-12-23-alpha-3-0-2-security-hardening-design.md`](docs/superpowers/specs/2026-12-23-alpha-3-0-2-security-hardening-design.md) و [`docs/superpowers/plans/2026-12-23-alpha-3-0-2-security-hardening.md`](docs/superpowers/plans/2026-12-23-alpha-3-0-2-security-hardening.md).
