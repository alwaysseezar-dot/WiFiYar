> ## استخراج نسخهٔ مستقل Alpha 2.9 — 2026-12-21
>
> سورس مستقل در شاخهٔ `alpha-2.9-chatgpt` از کل پوشهٔ `ported-2.8/WiFiYar-alpha-2.8-ported/`
> در شاخهٔ `fix/alpha-2.8-audit-r01-r07` و HEAD `7617043a252e012d852158d203b5c32479180160`
> استخراج شده است؛ نه از ریشهٔ شاخهٔ Audit.
> مبنای Ported در تاریخچه `review/alpha-2.8-ported-chatgpt` با SHA
> `feaa020bbd0b8c7a8b4c2ae60b2bca754965c77a` است.
> در این استخراج، ۴۲۱ فایل پروژه به ریشه منتقل شده و ۱۶ گزارش موجود در `results/`
> حفظ شده‌اند. نسخهٔ کد در `wifiyar/__init__.py` برابر `alpha-2.9` است.
>
> **وضعیت آزمون تاریخی:** Run #110، شناسهٔ `50824743329`، روی SHA کد
> `c73ab0a942e02549040bf4177271e79ba0a88c59` در Audit اجرا شد؛ ۱۱ job تکمیل‌شده
> موفق بودند و job مک/Python 3.12 در صف بود. این نتیجهٔ تاریخی است و جایگزین CI روی
> commit مستقل Alpha 2.9 نیست؛ نتیجهٔ جدید باید با SHA خودش ثبت شود.
>
> **فایل محافظت‌شده:** `wifiyar/selftest.py` بدون تغییر نگه داشته می‌شود؛ SHA:
> `01dfe293d67dadb983cfba238a0af2c3d28f2091`.
>
> ---
>
# پروندهٔ بازیابی اجرای اصلاحات WiFiYar Alpha 2.8

> ## آخرین checkpoint معتبر — 2026-12-21، پس از تکمیل 11 job از Run #110
>
> این بخش مرجع جاری است و بر تمام checkpointهای پیشین همین پرونده تقدم دارد. هیچ تاریخچه‌ای حذف نشده است.
>
> ### نسخه و شاخه
>
> - Repository: `alwaysseezar-dot/WiFiYar`
> - شاخهٔ اصلاحات: `fix/alpha-2.8-audit-r01-r07`
> - آخرین HEAD کد/تست: `c73ab0a942e02549040bf4177271e79ba0a88c59`
> - Base branch: `review/alpha-2.8-ported-chatgpt`
> - Base SHA: `feaa020bbd0b8c7a8b4c2ae60b2bca754965c77a`
> - اختلاف شاخه: 138 commit جلو، صفر commit عقب؛ PR #4 شامل 39 فایل تغییر است.
> - PR #4 همچنان Open و Draft است؛ merge نشده است.
> - `wifiyar/selftest.py` بدون تغییر باقی مانده؛ SHA: `01dfe293d67dadb983cfba238a0af2c3d28f2091`.
> - main، base branch و production دست‌نخورده‌اند.
>
> ### اصلاحات بعد از checkpoint قبلی
>
> | Commit | دامنه |
> |---|---|
> | `989666f8188e8459399e9a7a0bafe0c26b580f10` | کنترل مستقیم branch در HTML برای درخواست برداشت کیف پول، ثبت پرداخت بازپرداخت سفارش و ابطال توکن؛ تست مثبت/منفی بین شعبه‌ای اضافه شد. |
> | `b0e533ad56e61ef190f25ed660aaea25d0bd45de` | اصلاح fixture تست: پرداخت بازپرداخت با gateway به شیفت صندوق نیاز ندارد؛ setup غیرضروری حذف شد. |
> | `c73ab0a942e02549040bf4177271e79ba0a88c59` | تکمیل کنترل شعبه در HTML برای حساب مشتری، بدهی/کیف پول، رزرو، بازپرداخت رزرو، ساخت رزرو با منبع شعبهٔ دیگر و عملیات بازبینی/بستن اجباری شیفت؛ دو تست جدید اضافه شد. |
>
> ### پوشش تست شعبه
>
> - `tests/test_branch_isolation.py`: 23 تست؛ SHA فایل: `90cca45488adb9bf2188e071b08fc4ccdccf6bda`.
> - تست‌های تازه، هم رد شناسهٔ متعلق به شعبهٔ دیگر و عدم تغییر داده را بررسی می‌کنند و هم باقی‌ماندن مسیر مجاز در شعبهٔ خود را.
> - دسترسی حساب مشترک عمداً حفظ شده است: مشاهده و عملیات بدهی/اعتبار مطابق قرارداد سرویس برای حساب مشترک مجاز است؛ اما تغییر وضعیت/رمز حساب مشترک و ویژگی‌های سراسری دستگاه به مدیر شعبه داده نمی‌شود.
> - ساخت رزرو، قبل از upsert مشتری، منبع/اتاق را اعتبارسنجی می‌کند تا درخواست نامعتبر حساب یتیم نسازد.
> - عملیات رزرو و بازپرداخت رزرو هم branch resource و هم branch account را کنترل می‌کند.
> - تست فایل جدید هیچ خط بیش از 110 کاراکتر ندارد.
>
> ### CI نهایی روی HEAD فعلی
>
> **Run #110 — `50824743329` — SHA دقیق `c73ab0a942e02549040bf4177271e79ba0a88c59`**
>
> | Job | نتیجه |
> |---|---|
> | Ubuntu 24.04 / Python 3.11 full regression | موفق؛ 69/69 فایل تست |
> | Ubuntu 24.04 / Python 3.12 full regression | موفق؛ 69/69 فایل تست |
> | Ubuntu 24.04 / Python 3.13 full regression | موفق؛ 69/69 فایل تست |
> | Windows / Python 3.12 smoke | موفق |
> | Playwright browser regression | موفق |
> | Format / compile / static checks | موفق |
> | SQLite connection benchmark | موفق |
> | Reservation occupancy benchmark | موفق |
> | Concurrent rate-limit benchmark | موفق |
> | Portal load: 50 virtual clients | موفق |
> | Portal load: 100 virtual clients | موفق |
> | macOS / Python 3.12 full regression | **queued؛ هنوز اجرا نشده** |
>
> Run #110 در سطح run هنوز `queued` گزارش می‌شود چون job مربوط به macOS صف است؛ این وضعیت به معنی شکست نیست، اما به معنی تأیید کامل همهٔ محیط‌ها نیز نیست. 11 job تکمیل‌شده موفق‌اند؛ یک job منتظر runner است.
>
> ### وضعیت R-01 تا R-07
>
> | شناسه | وضعیت |
> |---|---|
> | R-01 | اصلاح و تست‌های اختصاصی موجود؛ رگرسیون کامل در Run #110 روی سه نسخهٔ Linux موفق است. |
> | R-02 | اصلاح API، service و HTML ثبت شده؛ ماتریس branch isolation با 23 تست در هر سه نسخهٔ Linux موفق است. تأیید macOS باقی است. |
> | R-03 | سیاست retry دستورات مبهم اصلاح شده؛ regression کامل Linux در Run #110 موفق است؛ تأیید macOS باقی است. |
> | R-04 | استفاده از HotSpot server پیکربندی‌شده و حفظ `all` صریح؛ regression کامل Linux در Run #110 موفق است؛ تأیید macOS باقی است. |
> | R-05 | شمارش recovery در تلاش‌های صف اصلاح شده؛ regression کامل Linux در Run #110 موفق است؛ تأیید macOS باقی است. |
> | R-06 | یکتایی نشست باز و migration مربوطه پیاده‌سازی شده؛ regression کامل Linux در Run #110 موفق است؛ تأیید macOS باقی است. |
> | R-07 | پوشش تست افزایش یافته؛ Run #110 روی Linux سه نسخه، Windows، browser و static موفق است؛ فقط macOS pending است. |
>
> ### ادامهٔ کار دقیقاً از اینجا
>
> 1. Run #110 را فقط برای job macOS زیر نظر بگیر: `156856229214`. تا وقتی شروع/تمام نشده، آن را pass ثبت نکن.
> 2. اگر macOS شکست خورد، لاگ همان job و SHA checkoutشده را بخوان؛ فقط علت واقعی را در patch کوچک اصلاح کن، تست متناظر را اضافه کن و اسناد را با SHA جدید جلو ببر.
> 3. اگر runner macOS همچنان queued ماند، نتیجه را صریحاً «تأیید نشده به دلیل نبود runner» ثبت کن؛ به‌جای آن نتیجهٔ Linux را تکرار نکن.
> 4. پس از تعیین تکلیف macOS، بازبینی route inventory و پذیرش نهایی را انجام بده.
> 5. سپس ZIP کامل پروژه را از HEAD تأییدشده بساز، `selftest.py` را حفظ کن، SHA256 بگیر و changelog/این پرونده را با hash فایل تحویلی تکمیل کن.
>
> **خارج از دامنه و ممنوع:** Railway، Remote Desktop، main/base branch، production، secrets و تغییر `wifiyar/selftest.py`.
>
> ---
>
> ## آخرین checkpoint معتبر — 2026-12-21، ساعت 14:27 UTC
>
> این checkpoint جدیدترین مرجع وضعیت است و بر تمام checkpointهای قدیمی‌تر همین پرونده تقدم دارد. هیچ تاریخچه‌ای حذف نشده است.
>
> ### شناسهٔ نسخه و وضعیت مخزن
>
> - Repository: `alwaysseezar-dot/WiFiYar`
> - شاخهٔ اصلاحات: `fix/alpha-2.8-audit-r01-r07`
> - شاخهٔ مبنا: `review/alpha-2.8-ported-chatgpt`
> - Base SHA: `feaa020bbd0b8c7a8b4c2ae60b2bca754965c77a`
> - آخرین HEAD کد و آزمون: `569637836796d37a1a49a337586922bae4a2577a`
> - PR #4 به‌صورت Draft و Open است؛ merge نشده است.
> - Compare در HEAD فعلی: 134 commit جلو، 0 عقب، 39 فایل تغییرکرده در PR.
> - `wifiyar/selftest.py` بدون تغییر است؛ SHA آن در base و HEAD هر دو `01dfe293d67dadb983cfba238a0af2c3d28f2091` است.
> - هیچ تغییری در main، base branch یا production انجام نشده است.
>
> ### تغییرات ثبت‌شده پس از checkpoint قبلی
>
> | Commit | محدوده | نتیجه |
> |---|---|---|
> | `197cc73e80515ad82455856734f6fe74f7f1354b` | اصلاح reflow، طول خطوط و docstring helper روتر؛ 6 فایل | در Run #103، static/compile و Windows smoke موفق شدند. |
> | `a7d6720f6ae4dee8155c21c60ef9746780398cda` | سخت‌گیری branch در ابطال شارژ HTML و تست مثبت/منفی | کد و تست commit شد؛ آزمون کامل آن اجرا در Run #104 هنوز کامل نبود. |
> | `ec6462cc6fa7089811d8127f77c54a7a89510a14` | رفع سه علت شکست Linux: نام نمایشی بسته در fixture، pagination با `r.id` و حفظ قرارداد پاسخ quote عمومی | Run #105 روی همین SHA؛ static، Windows، browser و benchmarkها پاس شده‌اند؛ Linux 3.11/3.12/3.13 هنگام ثبت هنوز در حال اجرا، macOS queued بود. |
> | `569637836796d37a1a49a337586922bae4a2577a` | qualify کردن فیلتر وضعیت به `r.status` و تست فیلتر وضعیت رزرو | آخرین HEAD کد/تست؛ Run #106 روی همین SHA ایجاد شده است. |
>
> ### وضعیت CI بر اساس SHA دقیق
>
> **Run #103 — `50820612733` — SHA `197cc73e...`**
>
> - موفق: Static/format/compile، Windows smoke، Playwright، بار 50 و 100 کاربر، SQLite benchmark، rate-limit benchmark و reservation occupancy benchmark.
> - ناموفق: سه رگرسیون کامل Linux/Python 3.11، 3.12 و 3.13؛ در هر سه 66 از 69 فایل تست پاس شده بود.
> - سه علت دقیق:
>   1. assertion تست پنل دنبال `branch-a-plan` می‌گشت، درحالی‌که صفحه نام بسته را نمایش می‌دهد و fixture هر دو نام را `Plan` گذاشته بود؛ fixture اکنون نام‌های متمایز `Branch A Plan` و `Branch B Plan` دارد.
>   2. `GET /api/v1/reservations` پس از JOIN سه جدول، از `id` بدون qualifier استفاده می‌کرد؛ SQLite ستون شناسه را مبهم می‌دید و 500 می‌داد. به `r.id` تغییر کرد.
>   3. `/public/quote` پیش از فراخوانی سرویس قیمت، resource را جداگانه resolve و برای resource نامعتبر error envelope برمی‌گرداند؛ قرارداد سرویس، پاسخ موفق با `data.valid=false` و دلیل قابل‌نمایش است. pre-validation تکراری حذف شد و سرویس مرجع واحد شد.
>
> **Run #105 — `50821981068` — SHA `ec6462cc...`**
>
> - موفق: Static/format/compile، Windows smoke، Playwright، SQLite، reservation occupancy، rate-limit، load 50 و 100 کاربر.
> - در زمان ثبت این checkpoint، Linux regressionهای 3.11، 3.12 و 3.13 هنوز in progress و macOS queued بودند؛ بنابراین R-02/R-07 هنوز بسته نیستند.
>
> **Run #106 — `50822184049` — SHA فعلی `56963783...`**
>
> - موفق در زمان ثبت: Static/format/compile، SQLite، reservation occupancy، rate-limit و load 50 و 100 کاربر.
> - در حال اجرا: Windows smoke، Playwright و Linux regressionهای Python 3.11/3.12/3.13.
> - macOS هنوز queued است.
> - چون Run #106 هنوز کامل نشده، هیچ نتیجهٔ نهایی برای HEAD فعلی اعلام نمی‌شود.
>
> ### وضعیت R-01 تا R-07
>
> | شناسه | وضعیت اجرایی |
> |---|---|
> | R-01 | اصلاح قبلی معتبر؛ Run #25 رگرسیون Linux/Python 3.11/3.12/3.13 را گذرانده بود. تأیید مجدد روی HEAD نهایی همچنان لازم است. |
> | R-02 | اصلاحات API/service/HTML و کنترل منابع چندشعبه‌ای commit شده‌اند؛ ماتریس branch isolation اکنون 20 تست دارد. چند خطای تست کشف‌شده اصلاح شده؛ تأیید Run #106 pending است. |
> | R-03 | اصلاح قبلی معتبر؛ Run #27 رگرسیون Linux سه نسخه، Windows، browser و static را گذرانده بود؛ macOS در آن اجرا cancelled بود. |
> | R-04 | Adapter از `hotspot_server` ذخیره‌شده برای add و set استفاده می‌کند و مقدار صریح `all` را حفظ می‌کند؛ تست اختصاصی در suite است. تأیید Run #106 pending است. |
> | R-05 | اصلاح قبلی معتبر؛ Run #25 رگرسیون Linux سه نسخه را گذرانده بود. تأیید مجدد روی HEAD نهایی لازم است. |
> | R-06 | اصلاح قبلی معتبر و migration `0033_unique_open_router_session.sql` موجود است؛ Run #25 رگرسیون Linux سه نسخه را گذرانده بود. تأیید مجدد روی HEAD نهایی لازم است. |
> | R-07 | پوشش گسترش یافته؛ `test_branch_isolation.py` شامل 20 تست است و `test_reservations.py` تست فیلتر status را هم دارد. تکمیل زمانی است که Run #106 regression کامل را پاس کند و macOS تعیین تکلیف شود. |
>
> ### نکات فنی جدید برای جلوگیری از تکرار
>
> 1. هر query که پس از افزودن JOIN چند جدول دارد، ستون‌های مشترک مانند `id` و `status` باید با alias مشخص شوند؛ برای هر filter و pagination تست مسیر جداگانه وجود داشته باشد.
> 2. endpointهای wrapper نباید validation سرویس را تکرار کنند اگر سرویس پاسخ دامنه‌ای معنادار مانند `valid=false` تولید می‌کند. قرارداد HTTP و JSON API باید تست شود، نه فقط منطق داخلی.
> 3. assertionهای HTML باید فیلدی را بررسی کنند که واقعاً در صفحه نمایش داده می‌شود (برای این جدول `name`، نه `code`)؛ fixture باید مقادیر قابل‌تشخیص و متمایز داشته باشد.
> 4. نتیجهٔ تست فقط برای SHAای معتبر است که runner همان را checkout کرده باشد. وضعیت run قبلی را به HEAD بعدی منتقل نکن.
> 5. قبل از patch: HEAD را fetch کن؛ قبل از update ref از expected SHA استفاده کن؛ بعد از commit فایل‌ها و HEAD را دوباره بخوان.
> 6. هیچ test pass تا وقتی conclusion=success و job کامل نشده ثبت نشود. queued/in_progress/cancelled معادل pass نیست.
>
> ### ادامهٔ کار از این checkpoint
>
> 1. ابتدا Run #106 را تا تکمیل jobها بررسی کن؛ به‌ویژه Linux/Python 3.11/3.12/3.13، Windows و Playwright.
> 2. اگر تستی شکست خورد، لاگ همان job را بخوان، علت را به مسیر و line دقیق محدود کن، patch کوچک روی HEAD تازه بساز و تست رگرسیون را همان بسته اضافه کن.
> 3. پس از Run #106، macOS را تعیین تکلیف کن. اگر runner همچنان queued ماند، نتیجه را «تأیید نشده» ثبت کن، نه pass.
> 4. پس از موفقیت regressionها، تمام route inventory را یک بار نهایی مرور کن و سپس changelog و این پرونده را با SHA نهایی به‌روزرسانی کن.
> 5. ZIP کامل، hash فایل تحویلی و بستهٔ نهایی فقط بعد از عبور تمام دروازه‌های تست ساخته شود.
>
> **خارج از دامنه و ممنوع:** Railway، Remote Desktop، main/base branch، production، secrets و `wifiyar/selftest.py`.
>
> ---
>
> ## وضعیت جاری و مبنای ادامه — بازبینی 2026-12-21، ساعت 13:45 UTC
>
> این بخش مرجع وضعیت جاری است و بر هر یادداشت قدیمی‌تر در همین پرونده که SHA یا وضعیت را متفاوت اعلام می‌کند تقدم دارد. یادداشت‌های قدیمی برای حفظ تاریخچه حذف نشده‌اند.
>
> - مخزن: `alwaysseezar-dot/WiFiYar`
> - شاخهٔ کار: `fix/alpha-2.8-audit-r01-r07`
> - شاخهٔ مبنا: `review/alpha-2.8-ported-chatgpt`
> - SHA مبنا: `feaa020bbd0b8c7a8b4c2ae60b2bca754965c77a`
> - آخرین HEAD کد و آزمون پیش از این commit مستندسازی: `5354b2ddeec65f4d338e685a745baa869507f7b5`
> - PR شمارهٔ 4 باز و Draft است؛ Merge نشده است.
> - مقایسه در این HEAD: 109 commit جلوتر از مبنا، 0 عقب‌تر، 37 فایل تغییر یافته در PR.
> - فایل `wifiyar/selftest.py` در مبنا و HEAD هر دو SHA برابر `01dfe293d67dadb983cfba238a0af2c3d28f2091` دارد؛ نباید تغییر کند.
>
> ### وضعیت یافته‌ها در این نقطه
>
> | شناسه | وضعیت جاری | مدرک و محدودیت |
> |---|---|---|
> | R-01 | اصلاح‌شده؛ تست CI موفق | Run #25، `50801931869`؛ رگرسیون کامل Linux/Python 3.11، 3.12 و 3.13، هر یک 68/68 فایل پاس. |
> | R-02 | اصلاحات کد/آزمون commit شده؛ تأیید نهایی در انتظار | کنترل‌های API، service، admin، food/kitchen، shift، token، wallet و گزارش‌ها در شاخه ثبت شده‌اند. Run #85 باید همین HEAD کد/تست را اعتبارسنجی کند؛ تا آن زمان بسته اعلام نشود. |
> | R-03 | اصلاح‌شده؛ تست CI موفق با محدودیت macOS | Run #27، `50803690906` روی SHA `6a8c8125cbb7442b5ad25b05a843695ec793e722`؛ Linux/Python 3.11، 3.12، 3.13، Windows smoke، browser و static موفق؛ macOS در آن اجرا cancelled و بدون step بود. |
> | R-04 | اصلاح کد و تست commit شده؛ CI pending | Commit `5354b2ddeec65f4d338e685a745baa869507f7b5`. Adapter مقدار `hotspot_server` ذخیره‌شده را برای add و set استفاده می‌کند؛ مقدار صریح `all` حفظ می‌شود. تست `test_upsert_user_uses_configured_hotspot_server_on_add_and_update` اضافه شده است. |
> | R-05 | اصلاح‌شده؛ تست CI موفق | Run #25، رگرسیون کامل Linux/Python 3.11، 3.12 و 3.13. |
> | R-06 | اصلاح‌شده؛ تست CI موفق | Run #25، رگرسیون کامل Linux/Python 3.11، 3.12 و 3.13؛ migration شمارهٔ 0033 در همین بسته. |
> | R-07 | ناقص؛ در حال تکمیل | تست‌های اختصاصی R-01/R-03/R-05/R-06 اجرا شده‌اند؛ تست جداسازی شعب و تست R-04 اضافه شده‌اند، اما ماتریس نهایی branch isolation و CI روی HEAD کد/تست جاری هنوز باید تأیید شود. |
>
> ### وضعیت اجرای دقیق HEAD
>
> - GitHub Actions Run #85: `50814181324`
> - SHA آزمون‌شده: `5354b2ddeec65f4d338e685a745baa869507f7b5`
> - وضعیت هنگام ثبت: `queued`؛ هر 12 job در صف و بدون نتیجه. این اجرا نه موفق است نه شکست‌خورده؛ هنوز اجرا نشده است.
> - اجرای قدیمی Run #67، `50811114444`، روی SHA `66340866d0ebcb853a263bb5354edd50ef823ed0` شکست Windows/style و static داشت. این شواهد به SHA قدیمی مربوط است و به‌تنهایی شکست HEAD جاری را ثابت نمی‌کند. Run #85 باید همان checks را روی کد جدید اجرا کند.
>
> ### بستهٔ R-04 — مسیر فایل و شناسه‌ها
>
> | فایل | SHA قبل | SHA بعد | تغییر |
> |---|---|---|---|
> | `wifiyar/routeros/adapter.py` | `7362f8fab77dc8a6adafbc42d235e9e4b51385f0` | `6e3d43ec9d299e39e0879d964f6bbc563237fb83` | از `self.server` در ویژگی `server` برای add و set استفاده می‌شود. |
> | `tests/test_units.py` | `8dc4978d0ebba27b9b776f92facd249280d7bd39` | `f56f96452907269bc2af9781ab7cf1a67acf7159` | تست تنظیم `hotspot1` و `all` برای ساخت/به‌روزرسانی حساب افزوده شد. |
>
> ### خطاهای روندی که باید از تکرارشان جلوگیری شود
>
> 1. پروندهٔ بازیابی قبلاً از HEAD شاخه عقب ماند؛ بنابراین قبل از هر patch و هر ازسرگیری، HEAD واقعی از GitHub خوانده و با SHA ثبت‌شده مقایسه شود.
> 2. شاخه حین ساخت patch حرکت کرد؛ expected-SHA update ref درست آن را رد کرد. در این حالت باید patch را روی HEAD تازه بازسازی کرد؛ هرگز force یا ادامه روی SHA کهنه انجام نشود.
> 3. عبارت‌های جایگزینی مستندات با متن واقعی فایل تطبیق نداشتند؛ نوشتن متوقف شد. از این پس به‌جای replace گسترده، فایل واقعی fetch و diff کوچک و دقیق تهیه شود؛ اگر یک anchor دقیقاً یک‌بار پیدا نشد، هیچ write انجام نشود.
> 4. وضعیت‌های تاریخی «pending» با موفقیت بعدی R-03 در متن پرونده تناقض پیدا کرده بودند. از این پس وضعیت جاری در بالای پرونده و تاریخچهٔ قبلی با برچسب تاریخی نگهداری شود.
> 5. اضافه‌شدن کد یا تست با اجرای موفق اشتباه نشود. تنها Run/Jobهایی که روی SHA دقیق اجرا و با conclusion موفق بسته شده‌اند، pass محسوب می‌شوند.
> 6. Run #85 هنوز queued است؛ اجرای مجدد موازی صرفاً برای دور زدن صف ممنوع است. نخست همین اجرا بررسی شود و فقط در صورت شکست واقعی، job یا patch مربوطه هدفمند رسیدگی شود.
>
> ### گام بعد
>
> 1. Run #85 را تا تعیین وضعیت jobها بررسی کن؛ نتیجهٔ Windows و static/reflow را جداگانه بخوان.
> 2. سه regression کامل Linux/Python 3.11، 3.12، 3.13 و Playwright را فقط در صورت completed/success ثبت کن.
> 3. اگر R-02 branch-isolation یا R-04 تست RouterOS شکست خورد، log همان job را بخوان و فقط علت مربوط را با patch کوچک رفع کن.
> 4. پس از تأیید R-02 و R-04، ماتریس R-07 را مرور و gapهای باقی‌مانده را ببند.
> 5. R-04 فقط در انتظار CI است؛ تصمیم محصول جدیدی از کاربر لازم نیست، چون رفتار از مقدار صریح ذخیره‌شدهٔ هر روتر پیروی می‌کند.
>
> محدودهٔ ممنوع: Railway، Remote Desktop، main، شاخهٔ پایه، production، secrets و `wifiyar/selftest.py` تغییر نکنند. PR تا پایان بررسی Draft بماند.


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
