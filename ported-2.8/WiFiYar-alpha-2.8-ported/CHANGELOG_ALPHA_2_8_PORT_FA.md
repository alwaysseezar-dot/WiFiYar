# alpha-2.8 — انتقال اصلاح‌های دور آخر روی درخت بازآرایی‌شده

مبنا: درخت `alpha-2.8` (شاخهٔ `refactor/alpha-2.8-structure`، کامیت `08c56fc`). این بسته چیزهایی را که پس از `alpha-2.7-optimized` بسته شده بود و در این درخت نبود، منتقل می‌کند. شمارهٔ نسخهٔ کد عوض نشد (`alpha-2.8`).

| مورد | وضعیت | چه شد |
|---|---|---|
| R-206 محدودیت هر دستگاه در سایت با Origin جدا | **بسته** | سایت روی هر POST هدر `X-Wifiyar-Device` (شناسهٔ تصادفی پایدار در `localStorage`) می‌فرستد؛ سرور آن را فقط وقتی کوکی نیست و فقط برای شمارندهٔ هر دستگاه (`nat_limited` در `web/api_common.py`) می‌پذیرد، هرگز برای CSRF. کوکی واقعی بر هدر مقدم است؛ سقف IP سر جایش است. CORS هدر را مجاز می‌کند. |
| E-08 پاسخ دیررس رزرو بعد از بستن پنجره | **بسته** | هر پنجره یک «نسل» دارد؛ پاسخ درخواستی که پنجره‌اش بسته یا عوض شده، صفحه را حرکت نمی‌دهد، به بانک نمی‌فرستد و انتخاب تازه را پاک نمی‌کند؛ رزرو در «رزروهای من» ثبت می‌شود. |
| E-09 مبلغ قدیمی در پنجرهٔ باز | **بسته** | پس از تازه‌سازی ۳۰ ثانیه‌ای، قیمت پنجرهٔ باز دوباره گرفته می‌شود و تغییر مبلغ نوشته می‌شود. |
| R-203 IP عمومی کافه در `ADMIN_ALLOW` | **بسته (متن)** | `deploy/nginx.conf`، `deploy/install-server.sh`، `docs/SERVER_INSTALL_FA.md` و پیام راهنمای `selftest` حالا صریح می‌گویند IP عمومی کافه را نگذارید (مهمان‌ها همان IP را دارند)؛ راه پیشنهادی WireGuard است. رفتار کد عوض نشد. **توجه:** پیام در `wifiyar/selftest.py` عوض شد، پس SHA آن دیگر با نسخهٔ پایه یکی نیست (فقط یک رشتهٔ راهنما). |
| R-207 `http2` در nginx | **بسته (تصمیم)** | عوض نشد: `http2 on;` در nginx قدیمی‌تر از ۱٫۲۵٫۱ (Ubuntu 22.04 و 24.04) پذیرفته نمی‌شود. توضیح در `deploy/nginx.conf`. |
| Bandit | **بسته** | ۶۹ یافته (همان شمارهٔ پیش از بازآرایی)؛ هیچ‌کدام کد را عوض نمی‌کند: `docs/BANDIT_TRIAGE_2026-12-20_FA.md`. تصمیم باز مالک: ورود قدیمی MD5 روتر (RouterOS < 6.43). |
| R-208 | منتقل نشد | `requirements-lock.txt` این درخت کامل‌تر است؛ `constraints.txt` من کنار گذاشته شد. |

## تست
- تازه: ۵ تست سرور (`TestDeviceHeaderForAnotherOrigin`) و ۳ تست Chromium (هدر دستگاه، E-08 با پنجرهٔ بسته‌شده، E-09 با ساعت ساختگی). آزمایش جهش: با `app.js` پیش از انتقال هر سه شکست می‌خورند (E-08: کاربر به بانک می‌رفت).
- اجرا شد: `test_site_public_api`، `test_site_browser`، `test_reservation_wallet`، `test_selftest_vps`، `test_documented_commands`، `test_windows_scripts`، `test_v5_9_20`، `test_code_style`، `test_site_sessions` (۱۰۷ تست)؛ `reflow --check` و `check_code` تمیز (۷۶ ماژول، ۷۲۱ دستور SQL).
- اجرا نشد: کل مجموعه، `test_portal_browser`، CI چندسیستم‌عاملی، gunicorn 27 پشت nginx، روتر/درگاه/VPS واقعی.


## اصلاحات بازبینی پس از انتقال — 2026-12-21
- **R-02 — ایزوله‌سازی شعبه:** کنترل‌های شناسه‌محور در customer/order/reservation/router/resource/plan/menu/token/charge/refund/session و مسیرهای گزارش/حسابداری اضافه شدند. کنترل در سطح سرویس برای فروش، بازپرداخت، رزرو، وصول/ابطال tab، kick و sync نیز تقویت شد.
- API keyهای سراسری و owner بدون شعبه global باقی می‌مانند؛ staff شعبه‌ای از عملیات فاقد branch ownership (settings، backups، API keys، audit listing، webhooks و health کلی) منع شده است.
- انتساب branch برای عملیات wallet/ledger هماهنگ شد؛ تراز مالی شعبه فقط تراکنش‌های همان شعبه را جمع می‌زند و برای رزرو روی فضای مشترک از شعبهٔ حساب مشتری به‌عنوان fallback استفاده می‌شود.
- تست بین‌شعبه‌ای `tests/test_branch_isolation.py` اضافه شد: دو شعبه، حساب مشترک، دسترسی مستقیم به شناسه، سفارش/توکن/بازپرداخت، رزرو، session قدیمی cross-branch، وصول/ابطال شارژ و kick محدود به روتر شعبه. نتیجهٔ CI روی HEAD نهایی هنوز در انتظار است.


- **R-01:** محاسبهٔ اختلاف شمارنده‌ها و ثبت مصرف اکنون پس از گرفتن قفل نوشتن SQLite و با خواندن مجدد baseline در همان تراکنش انجام می‌شود؛ دو worker با baseline قدیمی نباید یک delta را دوباره ثبت کنند.
- **R-05:** بازیابی فرمان‌های مانده در وضعیت `running` اکنون یک تلاش را مصرف می‌کند، خطای نامعلوم‌بودن نتیجه را ثبت می‌کند و پیش از retry از backoff استفاده می‌کند؛ رسیدن به `max_attempts` فرمان را به `dead` می‌برد.
- **اصلاح پس از CI:** migration نشست‌ها در ابتدا به‌اشتباه شمارهٔ `0002` گرفت؛ پس از CI روشن شد `0027` نیز قبلاً برای `0027_payment_review_since.sql` استفاده شده است. فهرست کامل مهاجرت‌ها تا `0032` بررسی شد و فایل جدید به شمارهٔ آزاد بعدی، `0033_unique_open_router_session.sql`، منتقل شد. CI تازه باید این اصلاح را تأیید کند.
- **R-01/R-05/R-06 تأیید CI:** در GitHub Actions run #25، رگرسیون کامل 68/68 فایل در Python 3.11، 3.12 و 3.13 موفق شد؛ تست اختصاصی `test_audit_remediation` نیز در هر سه اجرا پاس شد. Static، Windows smoke، Playwright و benchmarkهای SQLite/رزرو/rate-limit و بار 50/100 کاربر نیز موفق بودند. job مک هنوز runner نگرفته و پاس محسوب نمی‌شود.
- **R-03 تأیید CI:** run #27 (`50803690906`) روی HEAD `6a8c8125cbb7442b5ad25b05a843695ec793e722` در regression کامل Linux/Python 3.11، 3.12 و 3.13 موفق شد؛ Windows smoke، Playwright، static و benchmarkها نیز موفق‌اند. macOS هنوز runner نگرفته و در صف است.
- **R-03:** retry کورکورانهٔ RouterOS حذف شد. اکنون فقط `/print` پس از گم‌شدن پاسخ یک بار تکرار می‌شود؛ برای mutationها `RouterOSOutcomeUnknown` ثبت می‌شود و همان command دوباره ارسال نمی‌شود. شبیه‌ساز و سه تست اثر-قبل-از-قطع-پاسخ اضافه شدند؛ run #27 در Linux 3.11/3.12/3.13، Windows، browser و static پاس شد؛ macOS به‌دلیل صف runner بدون تأیید مانده است.
- **R-06:** خواندن و به‌روزرسانی نشست‌های باز در یک تراکنش نوشتن انجام می‌شود؛ migration جدید ردیف‌های باز تکراری قدیمی را می‌بندد و برای هویت نشست فعال unique index می‌سازد. در پاسخ‌های ناقص RouterOS نیز کلید fallback پایدار استفاده می‌شود.
- تست‌های رگرسیون رقابت دو اتصال SQLite مستقل، بازیابی lease منقضی‌شده و ارتقای ردیف‌های نشست تکراری اضافه شد. نتیجهٔ اجرای CI روی commit این بسته پس از اجرای آن ثبت خواهد شد؛ اضافه‌شدن تست به‌معنای پاس‌شدن آن نیست.

- قفل سراسری `concurrency` از Workflowهای CI حذف شد؛ پیش‌تر یک Job معطلِ تخصیص runner مک می‌توانست کل Workflow و اجراهای جدید همان شاخه را پشت صف نگه دارد. اکنون Jobهای هر اجرا مستقل dispatch می‌شوند و صف macOS فقط همان Job را متوقف می‌کند، نه کل CI را.
- پروتکل کامل و عمومی `AI_WORKFLOW_PROTOCOL.md` از شاخهٔ بازآرایی بازیابی شد؛ نسخهٔ کوتاه‌شده‌ای که شاخهٔ `optimization` را به‌عنوان شاخهٔ پیش‌فرض معرفی می‌کرد، دیگر مبنای کار نیست.
- Workflow اصلی CI با حداقل مجوز اصلاح شد: `actions: write` فقط به Job retry مک داده می‌شود.
- Workflow تست شبیه‌سازی‌های Beta و Workflow آزمون نصب/بازیابی VPS به سورس پورت‌شده بازگردانده می‌شوند.
- برای بررسی در GitHub، Workflowهای ریشه به‌صورت wrapper اجرا می‌شوند و `working-directory` آن‌ها به درخت استخراج‌شدهٔ پورت‌شده اشاره می‌کند؛ بنابراین تست‌ها سورس درست را هدف می‌گیرند.
- مستند ساختار با تغییر صرفاً راهنمایی در `selftest.py` هماهنگ شد. منطق اجرایی selftest تغییر داده نشده است.
- fallback قدیمی MD5 در RouterOS کمتر از 6.43 عمداً حذف نشده؛ این مورد به‌عنوان تصمیم باز مالک باقی می‌ماند تا سازگاری سخت‌افزار بدون تأیید شکسته نشود.

### وضعیت اجرای این اصلاحات

نتیجهٔ تست‌ها، شمارهٔ Workflow و SHA نهایی پس از اجرای CI روی commit نهایی در همین بخش ثبت می‌شود. تا پیش از آن، نتیجهٔ CI این شاخه **تأییدنشده** است.


## ثبت تکمیلی وضعیت R-02 تا R-07 — 2026-12-21

- **مبنای وضعیت:** کد/تست تا commit `5354b2ddeec65f4d338e685a745baa869507f7b5` روی شاخهٔ اختصاصی اصلاحات ثبت شده است؛ این commit نسبت به مبنای `feaa020bbd0b8c7a8b4c2ae60b2bca754965c77a`، 109 commit جلو و 37 فایل تغییر در PR دارد.
- **R-02:** کنترل شعبه به لایه‌های API، service و پنل‌های admin/food/kitchen/shift/token گسترش یافته است. این تغییرات هنوز تا اجرای موفق regression روی HEAD جاری بسته اعلام نمی‌شوند.
- **R-03:** Run #27 (`50803690906`) روی SHA `6a8c8125cbb7442b5ad25b05a843695ec793e722` در Linux/Python 3.11، 3.12، 3.13، Windows smoke، browser و static موفق بود. macOS در آن اجرا بدون اجرای stepها cancelled شد؛ بنابراین تأیید macOS نداریم.
- **R-04:** commit `5354b2ddeec65f4d338e685a745baa869507f7b5`؛ Adapter اکنون مقدار ذخیره‌شدهٔ `hotspot_server` را برای فرمان‌های ساخت و به‌روزرسانی کاربر RouterOS می‌فرستد. مقدار صریح `all` مجاز می‌ماند. تست `test_upsert_user_uses_configured_hotspot_server_on_add_and_update` اضافه شده است. Run #85 (`50814181324`) روی همین commit هنگام ثبت queued است؛ نتیجهٔ آن pending است.
- **R-07:** ماتریس branch isolation و تست R-04 به suite اضافه شده‌اند؛ بازبینی نهایی ماتریس و تأیید CI روی HEAD کد/تست جاری در انتظار است.
- **محدودیت‌های اجرای فعلی:** Run #67 (`50811114444`) روی SHA قدیمی `66340866d0ebcb853a263bb5354edd50ef823ed0` در Windows style و static failed شد؛ این نتیجه نباید به HEAD جدید تعمیم داده شود. اجرای Run #85 باید دقیقاً بررسی شود.
- **حفاظت فایل:** `wifiyar/selftest.py` از ابتدای شاخهٔ اصلاحات تا commit `5354b2d` دست‌نخورده و SHA آن برابر `01dfe293d67dadb983cfba238a0af2c3d28f2091` باقی مانده است.
- PR #4 باز و Draft است؛ تا تکمیل آزمون‌ها merge یا deploy انجام نشود.

 
## ادامهٔ اصلاحات پس از checkpoint 13:45 — 2026-12-21، 14:27 UTC

- **Code/test HEAD:** `569637836796d37a1a49a337586922bae4a2577a`; base `feaa020bbd0b8c7a8b4c2ae60b2bca754965c77a`; 134 commits ahead, 0 behind; PR #4 شامل 39 فایل تغییر است و هنوز Draft/Open است.
- **R-02 HTML charge void:** commit `a7d6720f6ae4dee8155c21c60ef9746780398cda` مسیر `/admin/charges/<id>/void` را قبل از فراخوانی سرویس به branch مقید می‌کند؛ تست خارجی/محلی اضافه شد.
- **CI static/style:** در commit `197cc73e80515ad82455856734f6fe74f7f1354b` خطوط بلند، reflow و docstring helper روتر اصلاح شد. Run #103 static/compile و Windows smoke را با موفقیت گذراند.
- **سه شکست رگرسیون Linux در Run #103:** 66/69 فایل پاس شده بود؛ باقی‌مانده‌ها شامل assertion نادرست نام بسته در تست HTML، SQL pagination مبهم در reservations و pre-validation تکراری public quote بود. در commit `ec6462cc6fa7089811d8127f77c54a7a89510a14` این موارد اصلاح شدند.
- **SQL status filter:** بازبینی تکمیلی نشان داد فیلتر `status` نیز پس از JOIN می‌تواند به‌خاطر ستون `accounts.status` ambiguous باشد. commit `569637836796d37a1a49a337586922bae4a2577a` آن را به `r.status` تغییر داد و تست status-filter به `tests/test_reservations.py` افزوده شد.
- **تست شعب:** `tests/test_branch_isolation.py` اکنون 20 تست دارد. fixture نام‌های `Branch A Plan` و `Branch B Plan` را نمایش می‌دهد و از مقایسهٔ code داخلی با HTML جلوگیری می‌کند.
- **Run #105:** `50821981068` روی SHA `ec6462cc...`؛ static، Windows، browser و benchmarkها موفق؛ Linux 3.11/3.12/3.13 و macOS هنگام ثبت هنوز کامل نشده‌اند.
- **Run #106:** `50822184049` روی HEAD کد فعلی `56963783...`؛ static، SQLite، reservation occupancy، rate-limit و load 50/100 در زمان ثبت موفق؛ Windows/Browser/Linux در حال اجرا و macOS queued.
- **selftest حفاظت شد:** SHA `01dfe293d67dadb983cfba238a0af2c3d28f2091` بدون تغییر باقی مانده است. هیچ merge یا deployی انجام نشده است.
- **تحویل نهایی:** تا تکمیل Run #106، تعیین تکلیف macOS و بستن R-01 تا R-07، ZIP نهایی و SHA256 تحویلی ساخته/اعلام نمی‌شود.
