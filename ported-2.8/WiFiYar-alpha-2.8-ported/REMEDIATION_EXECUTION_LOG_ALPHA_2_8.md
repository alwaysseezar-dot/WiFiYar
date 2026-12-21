# پروندهٔ بازیابی اجرای اصلاحات WiFiYar Alpha 2.8

آخرین به‌روزرسانی: 2026-12-21

## محدوده و مبنا

- Repository: `alwaysseezar-dot/WiFiYar`
- Working branch: `fix/alpha-2.8-audit-r01-r07`
- Base / parent commit: `feaa020bbd0b8c7a8b4c2ae60b2bca754965c77a`
- آخرین HEAD تأییدشده: `c0f67bb342abb07ef160cffea7f6db195471e7cd`
- مقایسهٔ GitHub: 19 commit جلوتر، 0 commit عقب‌تر از مبنا؛ دقیقاً 7 فایل تغییر کرده است.
- Base branch برای PR: `review/alpha-2.8-ported-chatgpt`؛ در زمان آخرین بررسی دقیقاً روی commit مبنا بود.
- Source subtree: `ported-2.8/WiFiYar-alpha-2.8-ported/`
- این کار ادامهٔ ممیزی R-01 تا R-07 است. یافته‌ها و جست‌وجوهای قبلی تکرار نمی‌شوند.
- `main`، شاخهٔ پایه، شاخه‌های دیگر و محیط عملیاتی نباید تغییر کنند.
- این روند فقط از GitHub و GitHub Actions استفاده می‌کند. هیچ کاری با Railway یا Remote Desktop انجام نمی‌شود.

## قاعدهٔ ادامه پس از وقفه

1. ابتدا HEAD شاخه را با آخرین SHA این پرونده مقایسه کن.
2. آخرین گروه commit‌شده را از روی SHA و فهرست فایل‌ها بازیابی کن؛ blobهای بدون commit جزو خروجی نیستند.
3. از اولین مورد با وضعیت «شروع نشده» یا «ناقص» ادامه بده؛ موارد قبلاً تکمیل‌شده را از ابتدا اجرا نکن.
4. هر گروه کوچک باید مسیر فایل، SHA قبل/بعد، commit، تست لازم، run ID و نتیجه را ثبت کند.
5. اگر تطبیق متن یا تست شکست خورد، نوشتن را متوقف کن، diff واقعی را بررسی کن و فقط پس از فهم علت ادامه بده.
6. هیچ موردی پیش از تأیید تست مربوطه و شواهد CI «پاس‌شده» گزارش نشود.
7. PR برای اجرای CI باز می‌شود، اما تا پایان بررسی، merge انجام نمی‌شود.

## وضعیت یافته‌ها

| شناسه | یافته | وضعیت |
|---|---|---|
| R-01 | رقابت در ثبت delta مصرف روتر | اصلاح commit شده؛ تست رگرسیون اضافه شده؛ اجرای تست/CI در انتظار |
| R-02 | کنترل محدودهٔ شعبه در مسیرهای مستقیم API/service | شروع نشده؛ مرحلهٔ بعدی نیازمند ماتریس endpoint/role/branch است |
| R-03 | retry کورکورانهٔ دستور RouterOS پس از قطع اتصال مبهم | شروع نشده؛ نیازمند تفکیک read/write و شبیه‌سازی اثر اجراشده/پاسخ ازدست‌رفته است |
| R-04 | استفاده از `server=all` به‌جای سرور HotSpot پیکربندی‌شده | تصمیم محصول باز است؛ تا تعیین سیاست تغییر رفتاری انجام نشود |
| R-05 | بازیابی lease منقضی‌شده بدون افزایش attempts | اصلاح commit شده؛ آزمون مرز max_attempts و backoff اضافه شده؛ اجرای تست/CI در انتظار |
| R-06 | race در درج نشست‌های فعال تکراری | اصلاح تراکنش، fallback identity و migration شمارهٔ 0033 commit شده؛ اجرای CI نهایی در انتظار |
| R-07 | شکاف پوشش آزمون | پوشش R-01/R-05/R-06 اضافه شده؛ پوشش R-02/R-03 هنوز انجام نشده و ماتریس کل خطرها کامل نیست |

## بستهٔ 01 — هم‌زمانی SQLite و بازیابی صف

### تغییرات commit‌شده

| فایل | تغییر | commit |
|---|---|---|
| `wifiyar/sync/reconcile.py` | baseline مصرف پس از `BEGIN IMMEDIATE` دوباره خوانده می‌شود؛ خواندن و upsert نشست‌ها در همان تراکنش انجام می‌شود | `3730782ecd30029a48e8bba46f2a012158978f64` |
| `wifiyar/sync/queue.py` | lease منقضی‌شده یک attempt مصرف می‌کند، خطای نتیجهٔ مبهم ثبت می‌شود، backoff و dead-letter رعایت می‌شود | `e3869162576b9ba6c4b21e8768be5c61d799c011` |
| `wifiyar/migrations/0033_unique_open_router_session.sql` | هویت fallback برای نشست‌های فاقد RouterOS ID، بستن ردیف‌های باز تکراری و unique partial index؛ شماره پس از inventory کامل 0001–0032 انتخاب شد | ایجاد `35492bdd39ec6d92c44c6010d663671bf72aed44`؛ حذف نسخهٔ برخوردی 0027 در `c0f67bb342abb07ef160cffea7f6db195471e7cd` |
| `tests/test_audit_remediation.py` | تست رقابت دو اتصال SQLite مستقل برای R-01/R-06، مرز تلاش/بک‌آف R-05، تست migration دادهٔ قدیمی و تشخیص شماره‌های تکراری؛ پیام تست برای reflow شکسته شد | ایجاد اولیه `11edfd589c31fd691eb71f02270b63759b1ad60f`؛ ارجاع به 0033 و رفع style در `e69f5ba87946ad8d0a40e43d07cc4a0ff14407b0` |
| `AI_WORKFLOW_PROTOCOL.md` | بخش ثبت وضعیت و مرزبندی ابزارها برای جلوگیری از گم‌شدن کار | `c7404f56be8043d50cf7fa905187e193da735b06` |
| `CHANGELOG_ALPHA_2_8_PORT_FA.md` | ثبت اصلاحات R-01/R-05/R-06 و وضعیت تستِ هنوز اجرا‌نشده | `8b002dd8b3eacaddce0ecf6f54331f35f7184194` |
| `REMEDIATION_EXECUTION_LOG_ALPHA_2_8.md` | پروندهٔ بازیابی و ادامهٔ مرحله‌ای | `adbc3c6d83ec5e1fbcf7e8782455a8fb3f442253` |

### وضعیت آزمون

این موارد هنوز برای commit نهایی اجرا نشده‌اند:

- `python -m unittest tests.test_audit_remediation`
- `python tools/reflow.py --check`
- `python -m compileall -q wifiyar tests tools`
- `python tools/check_code.py`
- Workflow کامل Alpha 2.8 از PR روی شاخهٔ هدف.

**وضعیت فعلی: committed / CI runs #19–#23 failed because migrations 0002 and then 0027 collided, and run #23 also detected one reflow issue in the new diagnostic test. The migration is now 0033 and the test line is reformatted; final validation is pending.** هیچ‌یک از تست‌های بسته هنوز برای HEAD فعلی پاس‌شده اعلام نمی‌شود.

### وضعیت CI روی اصلاحات جدید

- Run #19: `50800361975`، merge SHA آزمایش‌شده `e58665f91e2584e093b344e294874206150b87d6` که PR head قبلی را با base ترکیب می‌کرد.
- `python tools/reflow.py --check` موفق شد: `0 file(s) would change; 0 problem(s)`.
- `python -m compileall -q wifiyar tests tools` موفق شد.
- Static job در `tools/check_code.py` شکست خورد: `sqlite3.IntegrityError: UNIQUE constraint failed: schema_migrations.version`؛ علت آن اضافه‌شدن migration جدید با نسخهٔ 0002 در کنار migration موجود `0002_time_modes.sql` بود.
- Ubuntu/Python 3.12 full regression نیز به‌دلیل همین collision در startup دیتابیس fail شد (9/68 فایل پاس، بقیه قبل از شروع تست به migration conflict برخورد کردند). Portal load 100 نیز همان خطا را در ساخت Env گرفت.
- این خطا از migration numbering بود، نه نتیجهٔ functional تست بار. migration جدید به `0027_unique_open_router_session.sql` منتقل شد، تست به‌روز شد و فایل اشتباه 0002 حذف شد.
- Run #20: `50800767115` نشان داد 0027 هم collide می‌کند؛ `0027_payment_review_since.sql` موجود بود اما در جست‌وجوی ناقص اولیه کشف نشده بود.
- Run #22: `50801057500` همان collision را دوباره نشان داد؛ پس تست محافظتی `test_repository_migration_versions_are_unique` اضافه شد.
- Run #23: `50801449992` inventory کامل migrationها را نشان داد: نسخه‌ها تا `0032_calendar_query_indexes.sql` ادامه دارند و 0027 از قبل وجود دارد. همچنین تست سبک پروژه یک خط طولانی در پیام تشخیصی را علامت زد.
- اصلاح فعلی: migration به `0033_unique_open_router_session.sql` منتقل شد؛ تست به 0033 اشاره می‌کند و پیام تشخیصی به چند خط شکسته شد. CI برای HEAD فعلی باید دوباره اجرا شود.

## وضعیت CI تاریخی مبنا (فقط مقایسه، نه تأیید اصلاحات جدید)

- Workflow run: `50756141615`, commit مبنا `feaa020bbd0b8c7a8b4c2ae60b2bca754965c77a`.
- آزمون‌های Linux/Python 3.11, 3.12, 3.13، Windows smoke، browser regression، static checks و benchmarkها موفق بودند.
- Job کامل macOS پیش از اجرای stepها به‌علت تخصیص runner لغو شده بود؛ بنابراین نتیجهٔ کلی آن اجرا failure بود.
- این نتایج تاریخی‌اند و هیچ‌کدام شواهد پاس‌شدن اصلاحات فعلی نیستند.

## کنترل‌های حفاظتی

- `wifiyar/selftest.py` در مبنا و HEAD هر دو blob SHA برابر `01dfe293d67dadb983cfba238a0af2c3d28f2091` دارد؛ **بدون تغییر**.
- مقایسهٔ branch نشان می‌دهد فقط 7 فایل ذکرشده تغییر کرده‌اند.
- Draft PR شمارهٔ 4 به `review/alpha-2.8-ported-chatgpt` ایجاد شده است: https://github.com/alwaysseezar-dot/WiFiYar/pull/4 . آخرین head تا ثبت این پرونده `c0f67bb342abb07ef160cffea7f6db195471e7cd` است. CI نهایی پس از تغییرات `0033` و اصلاح reflow باید بررسی شود.
- هیچ تغییری در `main`، شاخهٔ پایه یا محیط عملیاتی انجام نشده است.

## اقدام بعدی

1. پروندهٔ بازیابی را پیش از PR با همین SHA و وضعیت به‌روز نگه دار.
2. Draft PR از `fix/alpha-2.8-audit-r01-r07` به `review/alpha-2.8-ported-chatgpt` باز کن.
3. workflow را برای HEAD دقیق `c0f67bb342abb07ef160cffea7f6db195471e7cd` بررسی کن؛ همهٔ jobهای مرتبط و logهای خطا را بخوان.
4. در صورت شکست، فقط همان علت را با patch کوچک اصلاح کن، تست مربوطه را دوباره اجرا کن و این پرونده را با commit/run جدید به‌روزرسانی کن.
5. پس از تأیید بستهٔ 01، از R-03 و سپس R-02 ادامه بده. R-04 تا تعیین سیاست مالک، فقط مستندسازی و تحلیل می‌شود.

## موارد ممنوع و خارج از دامنه

- از روی blobهای یتیم یا draftهای قدیمی کد را بازیابی و commit نکن؛ فقط سورس دقیق شاخه و patchهای commit‌شده معتبرند.
- هیچ تغییری در `main`، production، secrets یا تنظیمات Railway ایجاد نکن.
- اجرای VPS شبیه‌سازی‌شده روی GitHub runner را تست VPS واقعی معرفی نکن.
- فایل `wifiyar/selftest.py` بدون نیاز مستقیم و آزمون مرتبط تغییر نکند.
