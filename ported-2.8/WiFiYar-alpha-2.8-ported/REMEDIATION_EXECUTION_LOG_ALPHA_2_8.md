# پروندهٔ بازیابی اجرای اصلاحات WiFiYar Alpha 2.8

آخرین به‌روزرسانی: 2026-12-21

## محدوده و مبنا

- Repository: `alwaysseezar-dot/WiFiYar`
- Working branch: `fix/alpha-2.8-audit-r01-r07`
- Base / parent commit: `feaa020bbd0b8c7a8b4c2ae60b2bca754965c77a`
- آخرین HEAD تأییدشده: `66340866d0ebcb853a263bb5354edd50ef823ed0`
- مقایسهٔ GitHub: 89 commit جلوتر، 0 commit عقب‌تر از مبنا؛ دقیقاً 28 فایل در source subtree تغییر کرده است.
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
| R-01 | رقابت در ثبت delta مصرف روتر | اصلاح و تست در regression کامل 3.11/3.12/3.13 موفق؛ هر سه اجرا 68/68 فایل پاس |
| R-02 | کنترل محدودهٔ شعبه در مسیرهای مستقیم API/service | route و service، تفکیک API key سراسری از staff شعبه‌ای، انتساب مالی شعبه و آزمون دو شعبه commit شده؛ CI این بسته هنوز اجرا/تأیید نشده است |
| R-03 | retry کورکورانهٔ دستور RouterOS پس از قطع اتصال مبهم | اصلاح و regression کامل Linux/Python 3.11/3.12/3.13 موفق؛ Windows smoke، browser و static نیز موفق؛ macOS هنوز queued |
| R-04 | استفاده از `server=all` به‌جای سرور HotSpot پیکربندی‌شده | تصمیم محصول باز است؛ تا تعیین سیاست تغییر رفتاری انجام نشود |
| R-05 | بازیابی lease منقضی‌شده بدون افزایش attempts | اصلاح و تست در regression کامل 3.11/3.12/3.13 موفق؛ هر سه اجرا 68/68 فایل پاس |
| R-06 | race در درج نشست‌های فعال تکراری | اصلاح تراکنش، fallback identity و migration 0033؛ تست در regression کامل 3.11/3.12/3.13 موفق |
| R-07 | شکاف پوشش آزمون | تست‌های R-01/R-03/R-05/R-06 در سه نسخهٔ Linux پاس شده؛ ماتریس R-02 اضافه و اکنون منتظر CI است؛ ماتریس کامل سایر خطرها هنوز باید بازبینی شود |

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

**بستهٔ 01: committed / regression کامل Linux در Python 3.11، 3.12 و 3.13 پاس (68/68 فایل در هر اجرا)؛ static، Windows، Playwright و benchmarkهای این اجرا نیز موفق. macOS در run #25 هنوز queued و بدون runner بود. بستهٔ 02 (R-03) روی HEAD جدید commit شده و CI run #26 در حال اجراست؛ هنوز پاس‌شدن آن اعلام نمی‌شود.**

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

## وضعیت CI روی اصلاحات جدید

- Run #25: `50801931869`، commit `f22cc5d7cac188bb0ccf137fabb3f6a7d5d94c5e`.
- Ubuntu/Python 3.11: موفق، `68/68 files passed in 214s`; `test_audit_remediation` موفق.
- Ubuntu/Python 3.12: موفق، `68/68 files passed in 212s`; `test_audit_remediation` موفق.
- Ubuntu/Python 3.13: موفق، `68/68 files passed in 228s`; `test_audit_remediation` موفق.
- Static checks (reflow، compileall، check_code)، Windows smoke، Playwright، benchmark SQLite، reservation occupancy، rate-limit و portal-load 50/100 همگی موفق.
- macOS/Python 3.12 job `156777961032` در وضعیت queued و بدون step باقی ماند؛ بنابراین macOS پاس‌شده نیست.
- Run #26: `50803487860` بر اساس head اولیهٔ patch R-03 بود؛ در زمان بررسی، Linux/Windows/static/browser/benchmarks موفق و سه regression Linux در حال اجرا بودند.
- Run #27: `50803690906` روی HEAD نهایی `6a8c8125cbb7442b5ad25b05a843695ec793e722` اجرا شد. سه job کامل Linux Python 3.11، 3.12 و 3.13، هر یک در مرحلهٔ `Run complete non-browser regression suite` موفق شدند. Static، Windows smoke، Playwright و benchmarkها هم موفق بودند. macOS job `156783927295` هنوز queued بود و هیچ stepی اجرا نکرد.

## وضعیت CI تاریخی مبنا (فقط مقایسه، نه تأیید اصلاحات جدید)

- Workflow run: `50756141615`, commit مبنا `feaa020bbd0b8c7a8b4c2ae60b2bca754965c77a`.
- آزمون‌های Linux/Python 3.11, 3.12, 3.13، Windows smoke، browser regression، static checks و benchmarkها موفق بودند.
- Job کامل macOS پیش از اجرای stepها به‌علت تخصیص runner لغو شده بود؛ بنابراین نتیجهٔ کلی آن اجرا failure بود.
- این نتایج تاریخی‌اند و هیچ‌کدام شواهد پاس‌شدن اصلاحات فعلی نیستند.

## بستهٔ 02 — جلوگیری از ارسال دوبارهٔ فرمان RouterOS (R-03)

### تغییرات commit‌شده

| فایل | تغییر | commit |
|---|---|---|
| `wifiyar/routeros/api.py` | نوع خطای `RouterOSOutcomeUnknown` برای ثبت فرمانی که ممکن است اجرا شده باشد اما پاسخ آن گم شده | `93a2cf90c0d0c054213206ed02c540f08706f8e9` |
| `wifiyar/routeros/adapter.py` | retry فقط برای مسیرهای read-only با پسوند `/print`؛ خطای ارتباط در mutation به `RouterOSOutcomeUnknown` تبدیل می‌شود و command دوباره ارسال نمی‌شود | `f844a25124c722c062ecdfcf89e15881481e9f8a` |
| `tests/support/fake_routeros.py` | قابلیت یک‌بار قطع پاسخ پس از اجرای واقعی command با `drop_after_execute` | `c03cd6f908fe84e2553bc30c908ae47e68c2845a` |
| `tests/test_units.py` | سه آزمون: read retry پس از گم‌شدن پاسخ، عدم replay افزودن کاربر، عدم replay ورود HotSpot و جلوگیری از نشست تکراری | `6c55490cc2c5320f01d9b3fdc72d540a853dcca9` |

### سیاست فنی

- خطای اتصال قبل از ارسال command: اتصال دوباره برقرار می‌شود و ارسال یک‌بارهٔ command ایمن است.
- خطا هنگام اجرای `/print`: چون read-only است، یک بار پس از اتصال مجدد تکرار می‌شود.
- خطا پس از ارسال mutation (مانند `/add`، `/set`، `/remove` یا `/active/login`): هیچ retry خودکاری در Adapter انجام نمی‌شود؛ `RouterOSOutcomeUnknown` به مسیر بالادستی می‌رود تا وضعیت واقعی با read/reconciliation مشخص شود.
- صف و سرویس‌های شبکه این خطا را به‌عنوان `RouterOSConnectionError` می‌شناسند؛ پس backoff و reconcile حفظ می‌شوند.

### تست‌های در انتظار

- `python -m unittest tests.test_units.TestRouterOSClient`
- `python tools/reflow.py --check`
- `python -m compileall -q wifiyar tests tools`
- GitHub Actions run #26: `50803487860`؛ همهٔ jobهای مرتبط را بررسی و نتیجه را ثبت کن.

**وضعیت بستهٔ 02: committed / CI pending.** هیچ آزمون R-03 هنوز پاس‌شده اعلام نشده است.

## بستهٔ 03 — ایزوله‌سازی شعبه در API و سرویس‌ها (R-02)

### محدودهٔ تغییرات

- Routeها: `api_common.py`, `api_customers.py`, `api_commerce.py`, `api_catalog.py`, `api_operations.py`, `api_reservations.py`.
- سرویس‌ها: `accounts.py`, `orders.py`, `reservations.py`, `prepay.py`, `tab.py`, `network.py`, `reports.py`, `ledger.py`, `wallet.py`, `reconcile.py`, `food.py`.
- تست جدید: `tests/test_branch_isolation.py` (دو شعبه، مالک شعبه‌ای، API key سراسری، مشتری مشترک، سفارش/رزرو/توکن/بازپرداخت/شارژ/نشست و kick).

### قواعد اجرایی پیاده‌شده

- staff شعبه‌ای فقط دادهٔ همان شعبه را می‌خواند/تغییر می‌دهد؛ برای lookupهای شناسه‌محور پاسخ 404 داده می‌شود تا وجود رکورد شعبهٔ دیگر افشا نشود.
- دادهٔ مشترک `branch_id=NULL` در فهرست‌های مجاز قابل مشاهده است؛ اما staff شعبه‌ای نمی‌تواند تنظیمات سراسری، API key، audit log، backup یا webhook سراسری را بخواند/مدیریت کند.
- API keyهای بدون staff context و owner بدون شعبه همچنان سراسری می‌مانند. API-key sale فقط از global owner به‌عنوان actor استفاده می‌کند.
- رزرو با مالکیت resource و account کنترل می‌شود؛ session با مالکیت router و account کنترل می‌شود؛ sync روتر حساب متعلق به شعبهٔ دیگر را skip می‌کند.
- collection و void بدهی فقط برای شارژ متعلق به شعبه مجاز است؛ بدهی مشترک در نمایش مشتری قابل مشاهده است اما یک شعبه نمی‌تواند آن را به‌جای شعبهٔ دیگر تسویه/ابطال کند.
- انتساب دفترکل و کیف پول برای فروش، غذا، رزرو، بازپرداخت و وصول tab با شعبهٔ تراکنش هماهنگ شده؛ تراز مالی شعبه، ثبت‌های سراسری را چندباره نمی‌شمارد.
- kick شبکه برای staff شعبه‌ای فقط روی routerهای همان شعبه اجرا می‌شود.

### آزمون‌های در انتظار اجرا

- `python -m unittest tests.test_branch_isolation`
- `python -m unittest tests.test_audit_remediation`
- `python tools/reflow.py --check`
- `python -m compileall -q wifiyar tests tools`
- `python tools/check_code.py`
- سپس GitHub Actions کامل روی HEAD `66340866d0ebcb853a263bb5354edd50ef823ed0`؛ run ID، هر job و logهای خطا ثبت شود.

**وضعیت بستهٔ 03: committed / tests not yet run on this head.** هیچ نتیجهٔ پاس‌شده‌ای برای R-02 اعلام نشده است.

## کنترل‌های حفاظتی

- `wifiyar/selftest.py` در مبنا و HEAD هر دو blob SHA برابر `01dfe293d67dadb983cfba238a0af2c3d28f2091` دارد؛ **بدون تغییر**.
- مقایسهٔ branch نشان می‌دهد 28 فایل در source subtree تغییر کرده‌اند؛ این‌ها سه بستهٔ اصلاحی و مستندات مرتبط‌اند.
- Draft PR شمارهٔ 4 به `review/alpha-2.8-ported-chatgpt` باز است: https://github.com/alwaysseezar-dot/WiFiYar/pull/4 . آخرین HEAD ثبت‌شده `66340866d0ebcb853a263bb5354edd50ef823ed0` است؛ CI بستهٔ R-02 باید روی همین SHA بررسی شود.
- هیچ تغییری در `main`، شاخهٔ پایه یا محیط عملیاتی انجام نشده است.

## اقدام بعدی

1. پروندهٔ بازیابی را پیش از PR با همین SHA و وضعیت به‌روز نگه دار.
2. Draft PR از `fix/alpha-2.8-audit-r01-r07` به `review/alpha-2.8-ported-chatgpt` باز کن.
3. Run #27 برای R-03 تأیید شده است (Linux/Windows/browser/static؛ macOS queued). اکنون اجرای CI را برای HEAD دقیق `66340866d0ebcb853a263bb5354edd50ef823ed0` بررسی کن؛ R-02 فقط پس از پاس‌شدن این اجرا تکمیل اعلام شود.
4. در صورت شکست، فقط همان علت را با patch کوچک اصلاح کن، تست مربوطه را دوباره اجرا کن و این پرونده را با commit/run جدید به‌روزرسانی کن.
5. پس از تأیید R-02، کل route inventory و موارد R-07 را مرور کن. R-04 تا تعیین سیاست مالک، فقط مستندسازی و تحلیل می‌شود.

## موارد ممنوع و خارج از دامنه

- از روی blobهای یتیم یا draftهای قدیمی کد را بازیابی و commit نکن؛ فقط سورس دقیق شاخه و patchهای commit‌شده معتبرند.
- هیچ تغییری در `main`، production، secrets یا تنظیمات Railway ایجاد نکن.
- اجرای VPS شبیه‌سازی‌شده روی GitHub runner را تست VPS واقعی معرفی نکن.
- فایل `wifiyar/selftest.py` بدون نیاز مستقیم و آزمون مرتبط تغییر نکند.
