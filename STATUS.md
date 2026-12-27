# وضعیت WiFiYar — Alpha 7.2.0

آخرین به‌روزرسانی: ۲۰۲۶-۱۲-۲۸

## وضعیت زنده یکپارچه‌سازی Alpha 9

- **main canonical و محافظت‌شده:** `f40dc4191c7dcb0350deb3a8f1112583f0cc23fc`. در این فرایند هیچ commit یا تغییر تنظیماتی روی `main` انجام نشده است.
- **شاخهٔ کاری تجمیع:** `integration/alpha9-consolidation-2026-12-28`، ساخته‌شده از SHA دقیق بالا. پنج workstream و PRهای #36، #38، #37، #40 و #39 در همین شاخه ادغام شده‌اند؛ تمام شاخه‌های اصلی منبع حفظ شده‌اند.
- **PR #36:** accessibility، RBAC و security baseline، merge commit `5bfcb6f8e116bf93a84f8c6c20c0dd98736d0916`.
- **PR #38:** صفحهٔ عمومی قوانین کافه پای و لینک‌های پرداخت، merge commit `c8a8fcef6f5beb1db0ddd376fee8095ceb06003d`. صفحه در Chromium بررسی شد؛ run `52180819750` روی commit دقیق `60bf7bede0d63eaab3e6b571e24ddd402fa507d1` و run `52181262362` روی commit ادغام #40 هر دو PASS شدند. اجرای اول `52180249585` overflow در عرض ۳۶۰ پیکسل را پیدا کرد؛ CSS اصلاح شد و آزمون بدون تضعیف assertion موفق شد.
- **PR #37:** جداسازی هویت hotspot و اعتبار هر رزرو، migration `0038`، merge دووالدی `e3c8d51865107180d4d95d9617075a770d57cbd3`. تعارض‌های مشترک در درخت integration حل شد و شاخهٔ منبع تغییر نکرد. پنج workflow متمرکز روی head دقیق منبع PASS شدند؛ full suite نهایی در حال اعتبارسنجی روی شاخهٔ تجمیع است.
- **PR #40:** fixed-ZIP remediation و hardening، merge دووالدی `b8700cc2b60ebf64b73e98365818973629eecd19`. contact fallback، login throttling canonicalization، floor branch routing، input/API validation و cleanup آزمون مرورگر وارد شدند.
- **PR #39:** issue register و تصمیم‌های مالک، merge commit `deedfd5526720aae4963aec560fc125b803349e8`. این تغییر مستنداتی بود و product tests جداگانه اجرا نشدند.
- **Historical archive audit:** در PR #41، ۱۳۰ تست focused مربوط به Alpha 8 موفق شدند؛ strict archive scan یک URL با credential ساختگی در fixture تست و میزبان رزروشدهٔ `.example` را به‌عنوان high-risk تشخیص داد. ۱۲۹ مورد assignment برای review و یک نام فایل کلید توسعه نیز فقط به‌صورت redacted گزارش شدند. اصلاح scanner و دو regression test برای تفکیک host رزروشده از host غیررزروشده اضافه شد؛ نتیجهٔ rerun هنوز pending است.
- **Full CI diagnosis:** اجرای قبلی `52176272145` روی head منبع #40 به‌علت unittest discovery شکست خورد: `test_watchdog` با relative import به‌صورت top-level بارگذاری شد (۱ import error از ۱۱۳۶ تست). دستور اصلاح‌شده در full gate اکنون `python -m unittest discover -v -s tests -t . -p "test_*.py"` است؛ compile/style/Node، full Chromium/Python، pip-audit و Bandit در jobهای مستقل اجرا می‌شوند تا failure یک job مانع اجرای امنیتی‌ها نشود.
- **تصمیم‌های مالک برای پیاده‌سازی:** R-02 بدون تلفن‌سنجی؛ R-03 استفاده از نمایش میز و popup انتخاب صندلی؛ R-05 اعتبارنامهٔ انگلیسی/لاتین؛ R-08 فقط شمارهٔ ایرانی و canonicalization؛ R-09 قیمت منعطف ولی یکسان آنلاین/صندوق؛ R-10 سفارش از ۳۰ دقیقه قبل تا ۳۰ دقیقه قبل از بسته‌شدن؛ R-12 بررسی حضوری رزرو توسط متصدی بدون احراز مالکیت تلفن، درحالی‌که دسترسی مهمان محدود به همان رزرو است. این سیاست‌ها ثبت شده‌اند، ولی اجرای تمام موارد نیازمند تغییرات و تست‌های محصول جداگانه است.
- **مرز عملیاتی:** migration 0038 روی دیتابیس زنده اجرا نشده؛ هیچ روتر/سرویس production تغییر نکرده؛ نه release، نه deployment و نه merge به `main` انجام نشده است. پذیرش واقعی VPS، hAP ax³، گوشی/captive portal، پرداخت زنده، چاپگر و restore مستقل همچنان جداست.
---
## ادغام یکپارچه‌سازی Alpha 8 و Android به `main`

- PR [#33](https://github.com/alwaysseezar-dot/WiFiYar/pull/33) در ۲۰۲۶-۱۲-۲۷ با روش **squash merge** ادغام شد؛ SHA ادغام کد این PR `5f6d07f37aea41363d29b06b33c51a6771513da8` است. head دقیق PR پیش از merge برابر `2ab488f084bf27230952a88f360d0bc568161141` بود.
- PR #33 شامل ۸۴ فایل تغییرکرده، ۳۸۱۹ خط افزوده و ۲۷۷ خط حذف‌شده بود. شاخهٔ یکپارچه‌سازی و شاخه‌های منبع تاریخی حذف، reset یا force-push نشده‌اند.
- هر ۹ check run مربوط به head دقیق PR #33 موفق شدند: Alpha 8 operational، چهار job شبیه‌سازی سخت‌افزار به‌علاوهٔ ثبت مرز پذیرش، focused self-test/recovery، Android Alpha و Alpha 7.2 branch guard. شناسه‌ها و لینک‌ها در `docs/CONSOLIDATION_EXECUTION_LOG_2026-12-27.md` ثبت شده‌اند.
- CI پس از merge روی SHA دقیق `5f6d07f...` نیز تکمیل شد: Alpha 8 focused regressions، focused self-test/recovery، branch guard، Chromium label printing، Zarinpal simulator، infrastructure/backup recovery و RouterOS API/hotspot simulator همگی PASS شدند.
- PR #33 قابلیت‌های Alpha 8 عملیاتی/صندوق (PR #19)، محدودسازی نشست کد رزرو (PR #32)، زیرساخت مجازی MikroTik CHR/QEMU (PR #17)، راهنمای کار مخزن (PR #16) و کلاینت Android Alpha 0.3 (انتقال انتخابی PR #14) را یکپارچه کرد.

## وضعیت کنونی main و CI پس از PR #34

- PR [#34](https://github.com/alwaysseezar-dot/WiFiYar/pull/34) در ۲۰۲۶-۱۲-۲۷ به‌صورت squash merge و صرفاً برای همگام‌سازی مستندات ادغام شد؛ commit حاصل از PR #34 و SHA پایهٔ PR #35 پیش از ادغام: `f5d3bc945c804d93503e3ec7d75714d0c68bf914`. این commit مستندات را روی commit ادغام کد PR #33 یعنی `5f6d07f37aea41363d29b06b33c51a6771513da8` به‌روز کرد و کد اجرایی را تغییر نداد.
- روی SHA دقیق فعلی `main`، branch guard run `52107080800` و focused self-test/recovery run `52107080801` موفق شدند. شبیه‌سازی سخت‌افزار run `52107080792` نیز با هر پنج job موفق کامل شد.
- **Benchmark هفتاد دستگاه — attempt 1 FAIL، attempt 2 PASS:** run `52107080784` روی SHA پایهٔ `main` پیش از ادغام PR #35 ابتدا p95 تجمیعی `2.55s` داشت (شرط <`2.00s`)؛ 5xx/network error و 429 صفر بودند. فقط همان job retry شد؛ attempt 2/job `161125354428` موفق شد و p95 تجمیعی به `1.40s` رسید. مقادیر p95 attempt 2: entry `0.68s`، home `0.91s`، register `1.66s`، account `0.73s`، connect `0.49s`، net_state `0.26s`، site_config `0.55s` و site_day `0.20s`؛ 5xx/network error و 429 همچنان صفر. هر دو نتیجه حفظ می‌شوند؛ اجرای موفق روی GitHub-hosted runner و Gunicorn محلی است، نه VPS عملیاتی.
- نتیجهٔ پیشین همه‌سبز مربوط به commit ادغام PR #33 یعنی `5f6d07f...` و runهای `52105914420` تا `52105914461` است؛ آن نتیجه را به SHA پایهٔ PR #35 (`f5d3bc9...`) تعمیم ندهید.
- آزمون CHR/QEMU در run `52100697023` موفق بود: RouterOS CHR 7.25.3 روی QEMU TCG و تست adapter اجرا شدند و VM آزمایشی پاک‌سازی شد. این Level 2 software/control-plane evidence است، نه پذیرش فیزیکی hAP ax³ یا Wi-Fi.
- نشست کد رزرو اکنون به رزرو مشخص محدود است و API/عملیات کامل حساب از آن رد می‌شود؛ بااین‌حال identity هات‌اسپات RouterOS و تجمیع grantها همچنان account-scoped هستند و برای هر رزرو identity مستقل ساخته نمی‌شود.
- Android Alpha 0.3 فقط در مسیر `android/` با workflow مستقل اضافه شده است؛ backend/auth/installer قدیمی شاخهٔ Android وارد نشده است.
- شناسهٔ برنامه عمداً `alpha-7.2.0` باقی مانده است. این ادغام Git tag، GitHub Release، deployment یا تأیید production-ready ایجاد نکرد؛ پذیرش فیزیکی hAP ax³، گوشی، VPS، پرداخت زنده، چاپگر و restore از مقصد remote همچنان به برنامهٔ Beta منتقل است.
- جزئیات تاریخچه، تست‌ها، branchهای حفظ‌شده و مرزهای پذیرش در `docs/CONSOLIDATION_EXECUTION_LOG_2026-12-27.md` آمده است.



## نسخه و شاخه
- شناسهٔ کد: `alpha-7.2.0`.
- شاخهٔ canonical و مرجع یکپارچه‌سازی: `main` (محافظت‌شده). شناسهٔ برنامه همچنان `alpha-7.2.0` است؛ محتوای `main` علاوه بر baseline Alpha 7.2.0، به‌روزرسانی حساب‌های مشتری PR #30 را نیز دارد. شاخهٔ کاری منبع `alpha_7_2_fail_safe` حفظ شده و همچنان جداگانه محافظت می‌شود؛ ادغام کد به معنی انتشار نسخه نیست.
- مبنای مشترک با Alpha 7.1: `b4722a1c77a52dec1ce25ed133ac6095375adaa9`.
- bundle اصلی Claude با commit `244a09777a59d6427ddb6b2d17b54c1d6cef0fb5` وارد شد؛ اصلاح‌های بعدی در همین شاخه ثبت شده‌اند.
- PR #20 در ۲۰۲۶-۱۲-۲۶ با روش merge commit baseline Alpha 7.2.0 را به `main` منتقل کرد؛ SHA: `e3b34b6e24958d031b81fdd592a31cf58e485b97`.
- PR #30 در ۲۰۲۶-۱۲-۲۷ با روش squash، username-first customer accounts و سیاست رمز قوی‌تر را از شاخهٔ `customer_username_auth-2026-12-27` به `main` ادغام کرد؛ SHA فعلی `main`: `b0f36d8f8b293de170318b8863014cebd9cda6bb`. PR #30 بسته و merged است.
- PR #31 در ۲۰۲۶-۱۲-۲۷ با روش squash، همگام‌سازی مستندات و دستور اجباری به‌روزرسانی مستندات را ادغام کرد؛ SHA پس از آن `3ef137e95edc1b67caf0ce42cc65affacd469ead` بود. سپس PR #33 کد یکپارچه‌سازی را با SHA `5f6d07f37aea41363d29b06b33c51a6771513da8` وارد `main` کرد؛ PR #34 نیز در همان روز فقط مستندات را به‌روزرسانی کرد و `main` را در آن مقطع به `f5d3bc945c804d93503e3ec7d75714d0c68bf914` رساند.
- شاخهٔ منبع `alpha_7_2_fail_safe` در SHA `b398ab7ad58b37a6af04e93ca292875557e7ed82` حفظ شده است. وضعیت هر PR مستقل باید از GitHub دوباره بررسی شود.
- Git tag، GitHub Release یا deployment ایجاد نشده‌اند. ادغام PR #20 baseline نرم‌افزاری را منتقل کرد و PR #30 قابلیت حساب مشتری را روی همان baseline افزود؛ هیچ‌کدام به معنی production-ready یا پذیرش سخت‌افزاری نیست.

## اصلاح‌های انجام‌شده در این شاخه

| شناسه | تغییر |
|---|---|
| F-01 | تا صدور و بارگذاری موفق HTTPS، فقط چالش ACME روی HTTP باز است؛ مسیرهای برنامه 503 می‌دهند. |
| F-02 | اتصال webhook به IPهای تأییدشده pin می‌شود؛ hostname اصلی برای Host/SNI و بررسی گواهی TLS حفظ می‌شود؛ استفاده از proxyهای محیطی برای این اتصال غیرفعال است. |
| F-03 | webhook بعد از کارهای اصلی Worker اجرا می‌شود؛ هر چرخه حداکثر یک رخداد، با timeout محدود. |
| F-04 | DNS در پردازش فرزند با timeout سخت اجرا می‌شود؛ timeout، thread دائمی اشغال‌شده باقی نمی‌گذارد. |
| F-05 | branch guard همیشگی و حفاظت GitHub روی همین شاخه فعال است؛ check لازم، منع force-push/deletion و enforce برای مدیران فعال‌اند. |
| F-08 | health و watchdog در مرز دقیق stale، Worker را down اعلام می‌کنند؛ نظارت systemd و وب/API مستقل باقی مانده است. |
| F-09 | شش اسکرین‌شات Chromium در عرض ۳۶۰ و ۱۴۴۰ پیکسل ذخیره و بازبینی شده‌اند؛ artifact نهایی run `51996736412` با شناسهٔ `17930853817` ثبت شده است. |
| F-10 | پیگیری و لغو رزرو عمومی با رقم‌های ASCII، فارسی و عربی کار می‌کند؛ مقدار ذخیره‌شده تغییر نمی‌کند. |

جزئیات فنی و محدودیت‌ها در `CHANGELOG_ALPHA_7_2_0_FA.md` و راهنمای نصب آمده است.

## CI و اعتبارسنجی

- commit نهایی کد: `2252e423089d05cc8b1172850bdb415a02523c5b`.
- اجرای متمرکز `51996351697` موفق: ۲۵۱ تست هدفمند و ۷ تست سبک کد پاس شدند.
- اجرای کامل `51996736412` روی همین commit موفق: هر ۸ job شامل Python 3.11/3.12/3.13، Windows، Chromium، static/Nginx، dependency audit/Bandit و source package سبز شدند.
- **مرز ماتریس:** این ۸ job شامل macOS نبودند؛ هیچ PASS برای macOS روی commit Alpha 7.2.0 ثبت نشده است. macOS را نباید از عبارت «۸/۸» استنباط کرد.
- branch guard `51996351755` روی همین commit موفق است؛ شاخه حفاظت‌شده و check `Alpha 7.2 branch guard` الزامی است. حذف شاخه و force-push بسته‌اند؛ حفاظت برای مدیران نیز enforce می‌شود.
- artifact تصویری `17930853817` شامل شش PNG است و تا ۲۰۲۷-۰۱-۰۹ منقضی نمی‌شود؛ فایل‌ها بازبینی شدند و در بخش ۵ چک‌لیست پذیرش ثبت شده‌اند.
- لینک اجرای کامل: https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/51996736412

## به‌روزرسانی main پس از baseline Alpha 7.2 — حساب مشتری

- سیاست username-first برای حساب‌های مشتری از طریق PR #30 در ۲۰۲۶-۱۲-۲۷ به `main` ادغام شد (squash commit: `b0f36d8f8b293de170318b8863014cebd9cda6bb`).
- ثبت‌نام جدید username یکتای ۳ تا ۳۲ نویسه می‌گیرد؛ حروف فارسی/لاتین، رقم و `.`, `_`, `-` پشتیبانی می‌شوند. شمارهٔ تلفن اختیاری و اطلاعات تماس است.
- رمزهای جدید مشتری ۱۲ تا ۱۲۸ نویسه‌اند؛ الزام ترکیب اجباری حروف/عدد/نماد ندارد؛ گذرواژه‌های رایج/ساده رد می‌شوند و scrypt حفظ شده است.
- migration `0037_customer_usernames.sql` ستون nullable و ایندکس یکتای username را اضافه می‌کند؛ حساب‌های موجود و مانده‌ها/رزروها/تاریخچه حفظ می‌شوند. حساب قدیمی تا زمان انتخاب username با شماره + رمز فعلی وارد می‌شود؛ claim کردن نام کاربری نیازمند رمز فعلی است.
- ثبت‌نام حساب اجباری نیست؛ مسیرهای guest، خرید و رزرو بدون حساب حفظ شده‌اند. SMS یا احراز هویت هویتی اضافه نشده است.
- **CI پس از merge روی SHA دقیق main:** اجرای focused regression/style با شناسهٔ `52088796823` موفق شد؛ compile ماژول‌های تغییرکرده، تست‌های هدفمند، و style check همگی PASS شدند. branch guard با شناسهٔ `52088796885` نیز PASS شد.
- **وضعیت main پس از PR #33:** نشست ورود با کد رزرو به همان booking محدود شده، جزئیات حساب مشتری از آن مسیر پنهان است و API/عملیات کامل حساب از آن نشست رد می‌شود. محدودیت data-plane باقی است: RouterOS identity و تجمیع grantها در سطح حساب مشتری هستند و برای هر رزرو hotspot identity مستقل ایجاد نمی‌شود.
- این ادغام deployment یا release جدید ایجاد نکرد؛ `main` روی commit بالا است، ولی شناسهٔ برنامه همچنان `alpha-7.2.0` است.

## اصلاح امنیتی ورود با کد رزرو — واردشده به main از طریق PR #33

- تغییرات پیاده‌سازی‌شده در PR #32 ابتدا در شاخهٔ یکپارچه‌سازی جمع شدند و سپس همراه PR #33 با squash به `main` رسیدند؛ PR #32 به‌تنهایی یک merge مستقل به `main` نیست.
- پس از merge، نشست کد رزرو به شناسهٔ همان رزرو محدود است؛ صفحه فقط اطلاعات همان رزرو را نشان می‌دهد، API مشتری و عملیات کامل حساب با ۴۰۳ رد می‌شوند و اتصال اینترنت به grant همان رزرو و بازهٔ معتبرش مشروط است. عمر نشست حداکثر تا پایان رزرو است.
- **محدودیت باقیماندهٔ data-plane:** RouterOS و `credits.usable_grants(account_id)` هنوز entitlementها را در سطح حساب مشتری تجمیع می‌کنند؛ این تغییر یک hotspot identity مستقل برای هر رزرو ایجاد نمی‌کند.
- آزمون‌های هدفمند در `tests/test_security_review.py` و `tests/test_reservation_internet.py` توسعه یافتند. focused self-test run `52100347020` و branch guard run `52100347065` روی head تاریخی `32246abf49c14e7e5bbb7eea16a4111686d05cfd` PASS شدند؛ سپس PR #33 نیز تمام checkهای exact-head خود را PASS کرد.
- وضعیت فعلی: کد به `main` ادغام شده است؛ این موضوع deployment یا تغییر نسخه ایجاد نکرده است.



## پیگیری‌های امنیتی و عملیاتی منتقل‌شده از نسخه‌های قبلی

این موارد در changelogهای تاریخی ثبت شده‌اند، اما وضعیت فعلی آن‌ها باید از شواهد جدیدتر خوانده شود:

- **کلید توسعهٔ قدیمی:** در یک ZIP تاریخی داخل تاریخچهٔ Git، فایل `data/.dev_secret_key` گزارش شده است. مقدار آن باید سوخته تلقی شود و هرگز دوباره استفاده نشود. هر محیطی که ممکن است از آن مقدار استفاده کرده باشد باید با کلید تازه و مستقل پیکربندی شود؛ این مستندات وجود یا استفادهٔ آن در محیط production را اثبات نمی‌کنند.
- **اعتبارنامه‌های احتمالی در audit تاریخی:** رکوردهای audit append-only هستند و پاک‌سازی/بازنویسی آن‌ها راه‌حل نیست. باید کلیدها و اعتبارنامه‌های فعالِ مرتبط با مواردی که احتمال دارد در رخدادهای قدیمی ثبت شده باشند شناسایی و rotate/revoke شوند؛ وضعیت تکمیل این بازبینی هنوز شواهد ثبت‌شده ندارد.
- **بکاپ واقعاً offsite:** انتقال backup و sidecarها به مقصد بیرونیِ مستقل و restore از همان مقصد هنوز نیازمند مقصد/اعتبارنامه و تمرین عملی است. آزمون Alpha 8 فقط restore میان دو دیتابیس مستقل روی runner را نشان می‌دهد، نه ماشین دوم یا مقصد remote.
- **Benchmark پارامترهای scrypt:** ابزار سنجش وجود دارد، اما پارامتر تولیدی تا زمان benchmark روی VPS مقصد تغییر نکند. VPS عملیاتی برای سنجش هنوز در دسترس نبوده است.
- **سازگاری macOS:** ماتریس Alpha 7.2 macOS را اجرا نکرده است. سابقهٔ Alpha 2.8 یک PASS تاریخی و changelog Alpha 3 وضعیت NOT RUN را ثبت می‌کنند؛ هیچ‌کدام اثبات سازگاری کد Alpha 7.2 نیستند. workflow مستقل macOS نیز در درخت فعلی `main` تأیید نشده است. این مورد باید جداگانه تصمیم‌گیری/آزمایش شود و نباید به‌عنوان تست موفق گزارش شود.
- **DNS rebinding وبهوک:** follow-up قدیمی Alpha 6 در سطح کد Alpha 7.2 با pin کردن IP تأییدشده، حفظ TLS hostname و غیرفعال‌کردن proxy محیطی پوشش داده شده است؛ این ادعا مبتنی بر تست نرم‌افزاری است و جای پذیرش محیط زنده را نمی‌گیرد.

## یکپارچه‌سازی شاخه‌ها (F-06)

شاخهٔ Alpha 7.1 دو commit اضافه دارد که فقط workflow شبیه‌سازی Alpha 7.1 را تغییر می‌دهند؛ آن دو commit قدیمی به‌صورت خام ادغام نشدند. سپس baseline کامل Alpha 7.2 از طریق PR #20 به `main` منتقل شد. ادغام مستقیم با شاخهٔ Alpha 7.1 انجام نشده است.

## مواردی که هنوز پذیرش عملی می‌خواهند

- نصب و آزمون واقعی systemd، Gunicorn، Nginx، DNS و HTTPS روی VPS مقصد.
- آزمون restore پشتیبان روی ماشین دوم، با همان `MASTER_KEY` و `SECRET_KEY`.
- آزمون MikroTik hAP ax³ و RouterOS Stable، captive portal و Wi-Fi واقعی.
- آزمون سندباکس/واقعی زرین‌پال، چاپگر و گردش کار صندوق.
- پایش بیرونی برای خاموشی کامل VPS؛ timer محلی هنگام خاموشی قادر به ارسال هشدار نیست.
- تکمیل محتوای سایت فقط پس از دریافت عکس واقعی، تلفن عمومی و متن نهایی قوانین از مالک.

**وضعیت کلی در ۲۰۲۶-۱۲-۲۷:** `main` شاخهٔ canonical و محافظت‌شده است؛ SHA پایهٔ آن پیش از ادغام PR #35 برابر `f5d3bc945c804d93503e3ec7d75714d0c68bf914` بود. کد Alpha 8/رزرو/CHR/Android از PR #33 با SHA `5f6d07f37aea41363d29b06b33c51a6771513da8` ادغام شد و PR #34 فقط مستندات را به‌روز کرد. روی SHA پایهٔ PR #35، branch guard، focused self-test/recovery، پنج job شبیه‌سازی سخت‌افزار و Alpha 8 focused regressions (با retry هدفمند attempt 2) همگی PASS هستند. benchmark هفتاد دستگاه در attempt 1 با p95=۲٫۵۵s FAIL شد؛ retry همان job در attempt 2 با p95=۱٫۴۰s PASS شد. شناسهٔ برنامه همچنان `alpha-7.2.0` است؛ Git tag، GitHub Release یا deployment ایجاد نشده است. پذیرش واقعی VPS، restore مستقل offsite، hAP ax³/Wi-Fi، پرداخت زنده، چاپگر و پایلوت محل همچنان به Beta منتقل شده‌اند؛ محدودیت هویت hotspot در سطح حساب برای رزرو نیز باقی است.
