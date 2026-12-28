# وضعیت WiFiYar — Alpha 8 operational reliability

## پیگیری‌های Alpha 9 آغاز شده‌اند — ۲۰۲۶-۱۲-۲۷

شاخهٔ کاری \`alpha_9_accessibility_rbac_edgecases_2026_12_27\` از main در SHA \`f40dc4191c7dcb0350deb3a8f1112583f0cc23fc\` ساخته شده است. این کار هنوز merge نشده است.

- کد دسترس‌پذیری/RTL و regressionهای keyboard، Jalali، contrast و responsive به شاخه افزوده شده‌اند؛ CI و آزمون screen reader واقعی هنوز نهایی نشده‌اند.
- ماتریس roleها با آزمون مستقل قفل می‌شود؛ دسترسی cashier/support تغییر نکرده و منتظر تأیید مالک است.
- RouterOS/guest internet، payment edge cases، network/recovery، backup/restore و browser printer coverage در workflow simulation گسترده‌تر شده‌اند.
- محدودیت reservation identity در data-plane همچنان باز است؛ طراحی کامل migration در \`docs/ALPHA_9_RESERVATION_HOTSPOT_IDENTITY_DESIGN_FA.md\` آمده است.
- full-history credential scanner و guard کلید توسعه در production به شاخه افزوده شده‌اند؛ اسکن CI و rotation/revoke محیط عملیاتی هنوز تأیید نشده‌اند.
- عکس واقعی، تلفن عمومی و متن نهایی قوانین همچنان از مالک درخواست می‌شوند.

برای وضعیت دقیق و مرزهای بسته‌نشده، \`STATUS.md\` و \`docs/ALPHA_9_REMEDIATION_EXECUTION_LOG_2026-12-27.md\` را ببینید.

آخرین به‌روزرسانی: ۲۰۲۶-۱۲-۲۷

## وضعیت ادغام، شاخه و پذیرش

- PR [#33](https://github.com/alwaysseezar-dot/WiFiYar/pull/33) در ۲۰۲۶-۱۲-۲۷ با روش **squash merge** ادغام کد شد؛ SHA ادغام `5f6d07f37aea41363d29b06b33c51a6771513da8` است. PR #34 به‌روزرسانی مستندات را ادغام کرد؛ SHA حاصل از PR #34 و پایهٔ PR #35 برابر `f5d3bc945c804d93503e3ec7d75714d0c68bf914` بود. head بررسی‌شدهٔ PR #33 پیش از merge برابر `2ab488f084bf27230952a88f360d0bc568161141` بود.
- PR #33 شامل Alpha 8 operational/POS (از PR #19)، محدودسازی نشست رزرو (PR #32)، زیرساخت مجازی CHR/QEMU (PR #17)، راهنمای مخزن (PR #16) و Android Alpha 0.3 به‌صورت selective import از PR #14 بود. backend/auth/installer قدیمی Android وارد نشد.

## پس‌آزمون CI پس از PR #34 — SHA پایهٔ PR #35

- PR #34 یک PR مستنداتی بود؛ commit مبنای PR #35 برابر `f5d3bc945c804d93503e3ec7d75714d0c68bf914` است. کد اجرایی نسبت به ادغام PR #33 تغییر نکرد.
- **PASS:** branch guard run `52107080800`; focused self-test/recovery run `52107080801`; هر پنج job شبیه‌سازی سخت‌افزار (RouterOS، Zarinpal، infrastructure/backup، Chromium label print و ثبت مرز پذیرش) در run `52107080792`.
- **FAIL — attempt 1:** Alpha 8 focused regressions run `52107080784`, job `161121237486`. The 70-client shared-IP benchmark reported aggregate p95 `2.55s` (required <`2.00s`), with zero 5xx/network errors and zero 429s.
- **PASS — attempt 2:** the same failed job was rerun separately, job `161125354428`, in workflow run [`52107080784`](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52107080784), on the same exact pre-merge base-main SHA `f5d3bc945c804d93503e3ec7d75714d0c68bf914` used by PR #35. Aggregate p95 improved to `1.40s` (PASS, threshold <`2.00s`); entry `0.68s`, home `0.91s`, register `1.66s`, account `0.73s`, connect `0.49s`, net_state `0.26s`, site_config `0.55s`, site_day `0.20s`. All endpoints had zero 5xx/network errors and zero 429s.
- The retry makes the current workflow attempt 2 successful. Preserve the attempt-1 failure as historical evidence; this is a GitHub-hosted runner benchmark against local Gunicorn, not a target-VPS performance measurement.
- runهای `52105914420` تا `52105914461` روی commit پیشین `5f6d07f...` شواهد موفق همان commit هستند و نباید جایگزین نتیجهٔ commit مبنای PR #35 شوند.
- هر ۹ check run روی head دقیق PR #33 موفق شدند. workflowهای اصلی: Alpha 8 operational run `52102271877`، simulated-hardware acceptance run `52102271837`، focused self-test/recovery run `52102271805`، Android Alpha run `52102271823` و branch guard run `52102271821`.
- post-merge CI روی SHA دقیق `5f6d07f...`: Alpha 8 focused regressions run `52105914420`، focused self-test/recovery run `52105914424`، branch guard run `52105914438`، و هر پنج job در run `52105914461` (RouterOS API/hotspot، Zarinpal، infrastructure/backup recovery، Chromium label print و ثبت مرز پذیرش) همگی PASS شدند.
- شاخهٔ `alpha_8_consolidated_integration_2026-12-27` و شاخه‌های تاریخی/منبع حفظ شده‌اند. هیچ branch reset یا force-push نشده است.
- CHR 7.25.3 روی QEMU TCG در run `52100697023` با تست RouterOS API adapter موفق شد و VM آزمایشی پاک‌سازی شد. این Level 2 software/control-plane acceptance است، نه اثبات عملکرد Wi-Fi/radio یا سخت‌افزار hAP ax³.
- نشست کد رزرو به همان booking محدود شده و API/عملیات حساب کامل از آن رد می‌شود؛ RouterOS identity و تجمیع grant هنوز account-scoped است و hotspot identity جداگانه برای هر رزرو ایجاد نمی‌شود.
- شناسهٔ برنامه عمداً `alpha-7.2.0` باقی مانده است. این ادغام tag، GitHub Release، deployment یا مجوز go-live ایجاد نکرده است؛ پذیرش فیزیکی، VPS، پرداخت زنده، چاپگر و restore از remote در Beta انجام می‌شوند.

## پیشینهٔ این batch
- Alpha 8 operational/صندوق از PR #19 به شاخهٔ یکپارچه‌سازی راه یافت؛ PR #32 و PR #17 نیز قبل از PR #33 در همان شاخه جمع شدند.
- headهای تاریخی و نتایج پیشین در ادامهٔ این سند نگه داشته شده‌اند؛ فقط نتایج exact-head جدیدتر برای ادعای وضعیت PR #33 استفاده می‌شوند.

## موارد تکمیل‌شده در این batch
- CSP payment origin مشترک با اعتبارسنجی strict.
- timezone و branch-scope helper مشترک، با حفظ compatibility wrapper و عدم ادغام helperهای دارای semantics متفاوت.
- هشدار Worker برای cashier/branch roles.
- restore rehearsal روی دیتابیس مقصد مستقل، safety backup و رد backup دست‌کاری‌شده.
- POS F2/F3 focus-only shortcuts.
- seating entry/exit sound به‌صورت opt-in و بدون side effect مالی.
- benchmark launcher هم‌تراز با Gunicorn واقعی سرویس.
- workflow عملیاتی Alpha 8 به PRهای مقصد `main` متصل شده؛ اجرای تکراری push روی feature branch حذف شده و تغییرات صرفاً browser-test نیز workflow را فعال می‌کنند.
- پوشش responsive در ۳۲۰، ۳۶۰ و ۱۴۴۰ پیکسل برای Worker warning و POS shortcuts؛ seating sounds نیز در همین سه اندازه آزموده می‌شود.

## آخرین اعتبارسنجی کامل موفق پیش از همگام‌سازی
- head تأییدشدهٔ قبلی PR: `6c6ecb1d211fa3e51dbdb998c0564c4e1b9145d2`; آخرین commit محصول/تست: `6d3ebd0b0a54de2ebf5b98d512d6076601fd8aaf`؛ تغییرات بعدی روی آن head مستنداتی بودند. این شواهد به head جدید پس از همگام‌سازی تعمیم داده نمی‌شوند.
- Alpha 8 operational checks، run `52019653070` روی head مستنداتی `00abf40...`: موفق؛ این شواهد مربوط به head قدیمی PR #19 است و جایگزین بررسی CI روی candidate تجمیع‌شده نمی‌شود.
- focused self-test/recovery، run `52019653137`: موفق؛ branch guard، run `52019653079`: موفق.
- ۱۰۰ تست هدفمند Python: موفق.
- ۷ تست style/module-reference: موفق.
- تست مرورگر Worker warning در ۳۲۰/۳۶۰/۱۴۴۰ پیکسل: موفق.
- تست مرورگر POS focus shortcuts و seating sounds در ۳۲۰/۳۶۰/۱۴۴۰ پیکسل: موفق.
- screenshot artifact: https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52018510312/artifacts/17938898515
- benchmark با ۷۰ مشتری مجازی از یک IP مبدأ مشترک، یک round و Gunicorn با پیکربندی سرویس: همهٔ endpointها بدون 5xx/network error و بدون HTTP 429؛ p95 تجمیعی در تکرار موفق ۰٫۶۷ ثانیه بود.
- اجرای اول همان benchmark روی همان commit به دلیل p95 تجمیعی ۲٫۲۹ ثانیه (بیشتر از حد ۲ ثانیه) fail شد؛ اجرای مجدد همان job روی همان SHA با p95 برابر ۰٫۶۷ ثانیه پاس شد. آستانه تغییر نکرده است؛ نتیجهٔ اول به‌عنوان نوسان مشاهده‌شده حفظ می‌شود، نه اینکه از گزارش حذف شود.
- Alpha 7.2 branch guard، run `52019653079`: موفق روی شاخهٔ Alpha 8 قدیمی. PR #32 نیز branch guard run `52100347065` را روی head `32246abf49c14e7e5bbb7eea16a4111686d05cfd` با موفقیت گذراند.
- focused self-test/recovery، run `52019653137`: موفق.
- اجرای قبلی روی commit محصول/تست، runهای `52018510377` و `52018510329` نیز موفق بودند.
- اجرای تاریخی baseline Alpha 8، run `52002320808` روی commit قدیمی‌تر `acf49e66dd9759de051ab6c094d51c4aaf0fe256` نیز موفق بود؛ آن نتیجه جایگزین شواهد exact-head بالا نیست.

## دروازهٔ پذیرش Alpha با شبیه‌سازی سخت‌افزار

- Alpha نیازی به روتر، VPS، درگاه، چاپگر یا ISP فیزیکی ندارد؛ پذیرش این تجهیزات به برنامهٔ Beta منتقل شده است.
- شبیه‌ساز RouterOS از مسیر پروتکل باینری واقعی و adapter برنامه استفاده می‌کند: `tests/support/fake_routeros.py`.
- شبیه‌ساز Zarinpal یک HTTP server محلی با endpointهای v4 است و adapter واقعی پرداخت را exercise می‌کند: `tests/support/fake_zarinpal.py`.
- چاپ برچسب در Chromium/Playwright با intercept کردن رفتار print آزموده می‌شود؛ درایور و کاغذ فیزیکی پوشش داده نمی‌شوند.
- آزمون‌های DNS/TCP، ENOSPC، فشار محدود CPU/RAM، clock skew، گواهی، restart/backoff، watchdog و backup روی runner در سطح شبیه‌سازی اجرا می‌شوند.
- restore بین دیتابیس‌های مستقل روی runner، safety copy و tamper detection را می‌سنجد؛ مقصد remote/ماشین دوم را اثبات نمی‌کند.
- workflow جدید `.github/workflows/alpha8-simulated-hardware.yml` این مجموعه را در jobهای مستقل RouterOS، payment، infrastructure/recovery و browser-printer اجرا می‌کند.
- workflow عملیاتی Alpha 8 همچنان browser/UI و benchmark هفتاد کلاینت را بررسی می‌کند؛ نتیجه‌های نهایی candidate تجمیع‌شده باید روی head نهایی PR تجمیع بررسی شوند. روی head قدیمی PR #19، operational checks و simulated-hardware workflow سبز بودند؛ این شواهد با نتیجهٔ CHR مستقل ادغام نمی‌شوند.

## موارد باقی‌مانده در Alpha
- ممیزی کامل accessibility/RTL شامل screen reader، contrast، صفحه‌کلید، تاریخ شمسی و اندازه‌های بیشتر.
- یافته‌های نرم‌افزاری شناسایی‌شده در اجرای شبیه‌سازها و بازبینی نهایی.
- OTP واقعی فقط در صورت تأیید مالک به دامنهٔ Alpha اضافه می‌شود؛ اتصال سرویس پیامک واقعی فعلاً شرط merge نیست.

## موارد منتقل‌شده به Beta
- hAP ax³/RouterOS واقعی، Wi-Fi و captive portal روی گوشی‌ها و سیستم‌عامل‌های واقعی.
- VPS واقعی، DNS عمومی، HTTPS/ACME، firewall، systemd و پایش بیرونی.
- پرداخت واقعی/تراکنش sandbox واقعی و callback بیرونی.
- چاپگر حرارتی واقعی، driver، کاغذ و برش.
- مقصد remote/offsite واقعی و restore روی ماشین دوم، ISP و پایلوت چندروزه در محل.

## مرز پذیرش
بخش اصلی تغییرات نرم‌افزاری Alpha 8 از طریق PR #33 به `main` ادغام شده است. این ادغام به معنی پذیرش فیزیکی، production-ready یا مجوز go-live نیست؛ آزمون واقعی hAP ax³/Wi-Fi، گوشی‌ها، VPS، پرداخت بیرونی، چاپگر مکانیکی و restore از remote در برنامهٔ Beta و با شواهد مستقل انجام می‌شوند. بررسی نرم‌افزاری accessibility/RTL، OTP در صورت تصمیم مالک و هر نقص نرم‌افزاری تازه همچنان follow-upهای باز هستند.
