# WiFiYar — برنامهٔ مرحله‌ای Beta تا بهره‌برداری

**هدف:** تبدیل آزمون‌های Beta به مسیر اجرایی، دارای ترتیب، مدرک و معیار عبور.  
**مرجع آزمون‌های تفصیلی تجهیزات:** \`docs/HARDWARE_ACCEPTANCE_FA.md\`  
**راهنمای VPS:** \`docs/SERVER_INSTALL_FA.md\`  
**شبیه‌سازی Alpha:** \`docs/ALPHA_SIMULATION_ACCEPTANCE_FA.md\`

> این سند برای اجرای واقعی روی VPS و تجهیزات Cafe Pi است. سبز شدن CI یا شبیه‌سازی به‌تنهایی پذیرش VPS، روتر، پرداخت واقعی، چاپگر فیزیکی یا go-live نیست.

## وضعیت شروع — ۲۹ دسامبر ۲۰۲۶

## Project audit checkpoint — 29 December 2026

- Protected `main` was verified at `1a912e3a5f0dfe565c85a3e18002466b3556ee46`. The application version identifier remains `alpha-7.2.0`; main software integration is substantially complete, but this is not Beta acceptance or production go-live.
- PR #59 (Cafe Pi/API findings) and PR #58 (live CORS evidence) are both open, unmerged, based on this main SHA, and have all four required checks green on their exact heads. Do not deploy unmerged branches.
- The live acceptance record confirms read-only site/configuration/availability/quote checks. It does not confirm a submitted reservation or full booking lifecycle. The live API was recorded with payments disabled and an empty menu.
- A separate test instance/database has not been evidenced. Reservation, cashier and payment write acceptance must remain blocked until test data is isolated from the customer database.
- The last owner-confirmed VPS source SHA in the status records is `f852d7e535f66a6b20b47b50b4f04050fd4d3719`; current main is newer. Verify actual deployed checkout, systemd environment, database target and backup before deployment/migration.
- **B0 remains incomplete.** Only VPS procurement/SSH availability is checked. Baseline, selected Beta SHA, PR/migration disposition, safe backup and test-data separation remain open. B1–B11 remain unaccepted until their documented evidence is recorded.
- Full ordered assessment: [docs/PROJECT_AUDIT_BETA_HANDOFF_2026-12-29.md](PROJECT_AUDIT_BETA_HANDOFF_2026-12-29.md).


- [x] VPS تهیه شده و دسترسی مدیریتی SSH از PuTTY برقرار است؛ خرید سرور تمام شده و نباید دوباره به‌عنوان کار باز مطرح شود.
- [ ] نسخهٔ دقیق Ubuntu، patchها، منابع، ساعت، دیسک، firewall و پیکربندی SSH ثبت شود.
- [ ] SHA دقیق کد اجراشده روی VPS با commit مورد تأیید GitHub تطبیق داده شود.
- [ ] وضعیت سرویس‌ها، دامنه/HTTPS، دیتابیس، backup و offsite backup با مدرک بررسی شود.
- [ ] داشتن VPS به معنی پذیرش Beta یا آمادگی بهره‌برداری نیست؛ gateهای عملیاتی بدون آزمایش واقعی تیک نخورند.

**قواعد ثبت نتیجه:** برای هر milestone تاریخ، اجراکننده، commit SHA یا نسخه، محیط/تجهیزات، نتیجه و پیوند لاگ/مدرک ثبت شود. مورد نامشخص «در انتظار» است، نه Pass.

---

## B0 — تثبیت مبنا و محدودهٔ آزمایش
### Source PRs and automated follow-up — 29 December 2026

- PR #61 mobile first-screen candidate is open/unmerged. Its current documentation-inclusive head `4a0f3e182b60f6d35674ebb09d319b38057531b8` passed all four main PR checks; 95 focused Chromium tests passed and screenshot evidence was uploaded (run `52571618556`, artifact `18166437741`). Real device and production-site acceptance are still required.
- PR #62 cancellation/Terms/settings privacy candidate is open/unmerged at `3707cbc4f601fc060966b05829670818fc03ba9f`; style/compile/JavaScript, Bandit and locked dependency audit passed, while the full Python/Chromium suite is running on the exact current head (run `52577532111`). The preceding head passed 1,200 tests, 2 skipped, 0 failures (run `52571489887`).
- Owner-approved cancellation rule has been recorded in Issue #52: seven-day no-fee period measured internally from reservation creation; short customer notice only in Terms. Candidate code is not live until reviewed, merged and deliberately deployed.
- PRs #58–#62 remain open/unmerged. Their existing CI evidence does not replace a new run for any later branch head.
- **Integration caution:** PRs #58–#62 are sibling branches from the same main SHA with overlapping STATUS/CHANGELOG edits, plus shared service/preview/browser-test files across #59/#61/#62. Do not merge them as an unreviewed batch; integrate one at a time, refresh/retest each remaining branch, and refresh this audit snapshot after their disposition.


- [ ] نسخه/commit نامزد Beta را از \`main\` انتخاب و SHA چهل‌رقمی آن را ثبت کنید.
- [ ] PRها و migrationهای منتظر اجرا را بررسی کنید؛ کد تأییدنشده یا PR باز روی VPS نصب نشود.
- [ ] محیط‌ها را مشخص کنید: VPS فعلی، دیتابیس، دامنهٔ پورتال، دامنهٔ سایت، روتر، درگاه sandbox و چاپگر.
- [ ] قبل از هر تغییر در سرور موجود، از env و دیتابیس نسخهٔ امن تهیه کنید؛ کلید و رمز وارد Git یا log نشود.
- [ ] دادهٔ آزمایشی را از دادهٔ مشتری واقعی جدا کنید. تست مخرب فقط روی محیط آزمایشی یا در پنجرهٔ نگهداری مجاز است.
- [ ] در صورت ایجاد staging، برای آن checkout/venv، env file، web و worker systemd unitهای مستقل، `DB_PATH` و `BACKUP_DIR` جدا، کلیدهای مستقل، listener محدود به loopback/VPN و دیتابیس synthetic تازه بسازید؛ `APP_ENV=production` و `PAYMENT_GATEWAY` خالی باشد و هیچ RouterOS/merchant/production credential یا webhook/Telegram واقعی در آن تنظیم نشود.
- [ ] پیش از staging هم‌زمان روی همان VPS، محدودیت bind ثابت `127.0.0.1:8000` را با issue [#63](https://github.com/alwaysseezar-dot/WiFiYar/issues/63) حل کنید یا از محیط/namespace شبکهٔ جدا استفاده کنید؛ watchdog/timer نیز باید محیط و مسیر دادهٔ مستقل داشته باشد.
- [ ] worker در هر محیط فقط یک‌بار اجرا شود؛ web/worker staging هرگز به DB، env یا پوشهٔ دادهٔ production اشاره نکنند. دیتابیس production را برای آزمایش کپی نکنید.
- [ ] این طراحی صرفاً از پشتیبانی `DB_PATH`/`BACKUP_DIR` در کد نتیجه شده است؛ تا زمان inventory و اجرای مجاز روی VPS، staging را ایجادشده یا پذیرفته‌شده علامت نزنید.

**معیار عبور:** نسخه و محیط مقصد معلوم است؛ backup اولیه قابل شناسایی است؛ دیتابیس staging از production جدا و synthetic است؛ تغییر زندهٔ مبهمی در صف نیست.

## B1 — تأیید پایهٔ VPS

- [ ] با SSH وارد شوید و نسخهٔ سیستم‌عامل را ثبت کنید؛ هدف نصب Ubuntu 24.04 و Python 3.11 یا جدیدتر است.
- [ ] hostname، timezone، NTP، معماری، CPU، RAM، فضای آزاد دیسک و inodeها را ثبت کنید.
- [ ] patchهای امنیتی و reboot موردنیاز را بازبینی کنید.
- [ ] کلید SSH مدیریتی را تأیید کنید؛ قبل از تغییر سیاست ورود، در نشست جداگانه ورود کلیدی را آزمایش کنید تا دسترسی قفل نشود.
- [ ] کاربر سرویس غیر-root، مالکیت پوشه‌ها و permission فایل env را بررسی کنید؛ برنامه و Worker نباید با root اجرا شوند.
- [ ] firewall ارائه‌دهنده و UFW را تطبیق دهید: فقط پورت‌های واقعاً لازم عمومی باشند؛ RouterOS API از اینترنت عمومی باز نشود.
- [ ] فضای backup، log rotation، محدودیت مصرف و هشدار پرشدن دیسک را بررسی کنید.

**معیار عبور:** VPS از نظر OS، زمان، منابع، دسترسی امن، کاربران و firewall مستند و قابل نگهداری است.

## B2 — استقرار کنترل‌شدهٔ برنامه روی VPS

- [ ] قبل از update یا اجرای installer، مسیر برنامه، venv، دیتابیس، env، نسخهٔ سرویس‌ها و SHA فعلی را ثبت کنید.
- [ ] مسیرهای مورد انتظار این استقرار را بررسی کنید: برنامه \`/opt/wifiyar\`، داده \`/var/lib/wifiyar\` و تنظیمات محرمانه \`/etc/wifiyar/wifiyar.env\`. اگر چیدمان واقعی فرق دارد، مسیر واقعی را ثبت کنید؛ نصب مجدد را برای بازنویسی وضعیت موجود اجرا نکنید.
- [ ] از commit تأییدشده deploy کنید؛ hash/commit و خروجی نسخهٔ برنامه ثبت شود.
- [ ] migrationها ابتدا روی کپی دیتابیس یا دیتابیس آزمایشی اجرا شوند؛ سازگاری و حفظ داده بررسی و مجوز migration مقصد زنده جداگانه ثبت شود.
- [ ] HTTPS، زنجیرهٔ گواهی، تمدید، redirect از HTTP و دامنه‌های portal/site را آزمایش کنید.
- [ ] سرویس‌های \`wifiyar-web\`، \`wifiyar-worker\` و \`wifiyar-watchdog.timer\` را بررسی کنید؛ وب باید \`/live\` پاسخ ۲۰۰ بدهد و سلامت Worker جداگانه دیده شود.
- [ ] راه‌اندازی مجدد VPS را در پنجرهٔ نگهداری انجام دهید و بالا آمدن سرویس‌ها و سلامت دیتابیس را تأیید کنید.

**معیار عبور:** نسخهٔ سرور با SHA تأییدشده منطبق است، HTTPS معتبر است، migration بدون ابهام است و هر سه جزء سرویس در وضعیت مورد انتظارند.

## B3 — امنیت و مرز دسترسی

- [ ] پنل \`/admin\` از اینترنت عمومی قابل دسترس نباشد؛ دسترسی مالک از WireGuard یا IP مدیریتی ثابت و کنترل‌شده انجام شود.
- [ ] از اتصال غیرمجاز، پاسخ منع دسترسی را تأیید کنید؛ IP عمومی مشترک کافه/مهمان را در \`ADMIN_ALLOW\` قرار ندهید.
- [ ] HTTPS، cookieهای Secure/HttpOnly/SameSite، CSRF، rate limit و lockout ورود را در محیط اجرا بررسی کنید.
- [ ] کلیدهای \`MASTER_KEY\` و \`SECRET_KEY\` بیرون از VPS نیز امن نگهداری و بازیابی آن‌ها تمرین شود.
- [ ] حساب‌های Owner/Manager/Developer، دامنهٔ مجوزها، audit و الزام TOTP را با حساب آزمایشی کنترل کنید؛ تغییر سیاست 2FA تصمیمی جداگانه و مستند می‌خواهد.
- [ ] هیچ token، password، API key، private key یا محتوای فایل env در لاگ، گزارش CI یا این سند قرار نگیرد.

**معیار عبور:** فقط اشخاص و مسیرهای مجاز به پنل می‌رسند؛ اسرار قابل بازیابی‌اند؛ رویدادهای حساس audit می‌شوند.

## B4 — پایش، هشدار و بازیابی سرویس

- [ ] سلامت \`/admin/health\`، لاگ Web/Worker، watchdog timer، heartbeat و retryها را ثبت کنید.
- [ ] کانال هشدار مستقل از محیط برنامه را تنظیم و پیام خرابی/بازیابی را آزمایش کنید.
- [ ] پایشگر بیرونی برای خاموشی VPS، قطع شبکه یا عدم پاسخ دامنه تنظیم کنید؛ watchdog محلی این خرابی‌ها را گزارش نمی‌کند.
- [ ] restart کنترل‌شدهٔ Web و Worker را در محیط آزمایشی یا پنجرهٔ نگهداری انجام دهید؛ عدم ایجاد پرداخت، فروش، رزرو یا فرمان تکراری تأیید شود.
- [ ] fault injection و توقف عمدی سرویس‌ها را فقط روی محیط آزمایشی اجرا کنید؛ recovery، heartbeat تازه و عدم restart loop را ثبت کنید.
- [ ] پرشدن دیسک، قطع DNS/شبکه و قطع کانال هشدار را روی محیط آزمایشی یا با آزمایش محدود و قابل بازگشت بررسی کنید.

**معیار عبور:** خرابی سرویس تشخیص و بازیابی می‌شود؛ هشدار بیرونی کار می‌کند؛ عملیات غیر idempotent تکرار نمی‌شود.

## B5 — backup، offsite و restore واقعی

- [ ] backup دیتابیس ساخته و فایل و manifest آن بررسی شود.
- [ ] مقصدی خارج از VPS تنظیم شود؛ backup روی همان VPS برای خرابی کامل سرور کافی نیست.
- [ ] سلامت \`backup_offsite\` تا وضعیت \`ok\` بررسی شود.
- [ ] \`MASTER_KEY\`، \`SECRET_KEY\` و رمز backup جدا از backup و در مخزن امن نگهداری شوند.
- [ ] یک VPS/ماشین دوم یا محیط کاملاً جدا بسازید و backup را با همان کلیدها restore کنید.
- [ ] پس از restore، رکوردها، حساب‌ها، مانده‌ها، رزروها، سفارش‌ها، توکن‌ها، audit chain و decrypt رمز روتر بررسی شوند.
- [ ] زمان بازیابی واقعی، مراحل دستی، خطاها و RPO/RTO مشاهده‌شده ثبت شود.

**معیار عبور:** حداقل یک restore کامل روی ماشین جداگانه موفق است و داده‌ها و کلیدها سازگارند. صرف موفقیت job پشتیبان‌گیری Pass نیست.

## B6 — روتر واقعی و تونل امن

- [ ] مدل روتر، معماری و نسخهٔ RouterOS ثبت شود؛ برای hAP ax³ آخرین نسخهٔ کانال Stable در روز نصب را بررسی کنید، نه Testing/Development.
- [ ] export و backup رمزدار روتر تهیه و پیش از تغییرات، روش restore/Netinstall و دسترسی کابلی آماده باشد.
- [ ] WireGuard بین VPS و روتر متصل شود؛ handshake، route، MTU و قطع/وصل مجدد بررسی شود.
- [ ] RouterOS API فقط از مسیر خصوصی/مجاز و با TLS و fingerprint یا CA معتبر استفاده شود؛ API عمومی باز نشود.
- [ ] ثبت روتر و preflight برنامه انجام شود؛ قطع کابل/شبکه و اتصال مجدد بدون مداخله بررسی شود.
- [ ] ساخت/حذف کاربر hotspot، پروفایل، محدودیت زمان/حجم/سرعت، device limit و قطع نشست را با حساب آزمایشی تأیید کنید.
- [ ] اگر حالت form استفاده می‌شود، host/action مجاز دقیقاً مطابق تنظیم ثبت‌شده باشد.
- [ ] reboot روتر، restart سرویس، قطع اینترنت VPS و برگشت ارتباط را کنترل کنید؛ دفتر برنامه و وضعیت روتر دوباره همگام شوند.

**معیار عبور:** کنترل واقعی RouterOS، محدودیت‌ها، بازیابی ارتباط و امنیت تونل موفق است. FakeRouterOS یا CHR جای آزمون فیزیکی را نمی‌گیرد.

## B7 — آزمون جریان‌های واقعی Cafe Pi

- [ ] ورود مشتری با گوشی Android و iOS و لپ‌تاپ Windows؛ بازشدن captive portal و برگشت از صفحهٔ پرداخت را آزمایش کنید.
- [ ] ثبت‌نام، ورود، رزرو، انتخاب صندلی/جایگاه، لغو و تاریخچهٔ رزرو را از دید مشتری آزمایش کنید.
- [ ] فروش اینترنت با voucher و مسیر دستی token؛ شروع زمان هنگام فعال‌سازی، پایان زمان/حجم و پیام قطع را کنترل کنید.
- [ ] چند دستگاه هم‌زمان، سقف دستگاه، ورود n+1، قطع یک دستگاه و ورود جایگزین را بررسی کنید.
- [ ] cashier، سفارش، kitchen/barista، رزرو coworking، پایان اعتبار و اعلان کارکنان را با گردش واقعی آزمایش کنید.
- [ ] ۱۰ ورود هم‌زمان واقعی را روی روتر انجام دهید؛ benchmark مجازی ۷۰ کلاینت جایگزین این تست نیست.
- [ ] قیمت، صورتحساب، گزارش فروش و audit با رویدادهای واقعی آزمایشی تطبیق داده شوند.

**معیار عبور:** سفر مشتری و کارکنان بدون مغایرت دسترسی، زمان/حجم، رزرو، حسابداری یا اعلان انجام می‌شود.

## B8 — درگاه پرداخت و تسویه

- [ ] ابتدا سناریوهای سندباکس زرین‌پال را طبق \`docs/HARDWARE_ACCEPTANCE_FA.md\` اجرا کنید.
- [ ] پرداخت موفق، انصراف، بسته‌شدن مرورگر، callback دیرهنگام، timeout استعلام، پرداخت تکراری و اختلاف مبلغ را بررسی کنید.
- [ ] سفارش/رزرو/کیف پول را با گزارش درگاه و رسید بانکی تطبیق دهید.
- [ ] بازپرداخت و پرداخت تکراری را ابتدا در sandbox تمرین کنید.
- [ ] قبل از فعال‌سازی live، merchant ID و callback URL و محدودیت‌های دسترسی را با مالک تأیید کنید؛ پرداخت واقعی ناخواسته ایجاد نکنید.
- [ ] تراکنش live کم‌مبلغ فقط پس از تأیید مالک و تعیین رویهٔ بازپرداخت انجام شود؛ settlement و برگشت وجه با پنل درگاه تطبیق داده شود.

**معیار عبور:** پرداخت و reconciliation در sandbox موفق است؛ فعال‌سازی live و تراکنش واقعی تأیید و مستند شده‌اند.

## B9 — صندوق و چاپگر فیزیکی

- [ ] چاپ رسید فارسی/RTL، برش کاغذ، چاپ مجدد و خطای قطع کاغذ را با چاپگر واقعی بررسی کنید.
- [ ] هنگام خطای چاپ، سفارش/پرداخت از بین نرود و فروش یا چاپ تکراری ایجاد نشود.
- [ ] باز و بستن شیفت، اختلاف نقد/کارت، لغو و بازپرداخت حضوری را انجام دهید.
- [ ] گزارش صندوق را با سفارش‌ها، رزروها و پرداخت‌ها تطبیق دهید.

**معیار عبور:** چاپگر و صندوق واقعی در شرایط عادی و خطا دادهٔ مالی را از بین نمی‌برند و مغایرت غیرقابل توضیح ندارند.

## B10 — عملکرد، ظرفیت و پایلوت محدود

- [ ] منابع VPS در بار معمول و peak ثبت شود: CPU، RAM، disk I/O، تعداد Workerها، latency و error rate.
- [ ] benchmark ۷۰ کلاینت مجازی به‌عنوان baseline نرم‌افزاری ثبت شود؛ این آزمایش معادل ۷۰ گوشی روی روتر واقعی نیست.
- [ ] بار واقعی روی روتر و شبکهٔ کافه مرحله‌ای افزایش یابد؛ throughput، packet loss، DNS و captive portal سنجیده شود.
- [ ] ابتدا پایلوت محدود با کاربران/کارکنان مشخص و سقف فروش/ظرفیت انجام شود.
- [ ] در پایلوت، پرداخت، رزرو، مصرف اینترنت، هشدار، backup، restore plan و پاسخ‌گویی کارکنان روزانه مرور شود.
- [ ] معیار توقف پایلوت و مسئول تصمیم rollback از قبل معلوم باشد.

**معیار عبور:** بار و عملیات روزانه در محدودهٔ توافق‌شده پایدار است؛ خطای بحرانی یا ریسک مالی/امنیتی ناشناخته وجود ندارد.

## B11 — تصمیم go-live یا توقف

فقط وقتی همهٔ gateهای الزامی زیر Pass شدند، go-live را تأیید کنید:

- [ ] B1 تا B10 با شواهد ثبت شده‌اند.
- [ ] restore واقعی روی ماشین جداگانه موفق بوده است.
- [ ] دسترسی پنل، SSH، RouterOS API و WireGuard بازبینی امنیتی شده است.
- [ ] پرداخت sandbox، تسویه و رویهٔ بازپرداخت پذیرفته شده‌اند؛ live با تأیید مستقل مالک فعال می‌شود.
- [ ] سرویس‌ها، هشدار بیرونی، backup offsite و مسئول on-call مشخص‌اند.
- [ ] برنامهٔ rollback نسخهٔ کد، دیتابیس، RouterOS و تنظیمات دامنه آماده و تمرین شده است.
- [ ] ریسک‌ها و محدودیت‌های Beta به‌صورت شفاف پذیرفته شده‌اند.
- [ ] مالک نتیجهٔ نهایی را با تاریخ و SHA نسخه تأیید کرده است.

**قانون توقف:** شکست backup/restore، دسترسی عمومی ناخواسته به پنل/API، مغایرت مالی، ضعف در محدودیت مصرف، از دست رفتن داده یا نبود rollback مانع go-live است.

---

## دفتر ثبت پذیرش Beta

رمز، token، IP خصوصی حساس یا محتوای env را در این جدول وارد نکنید.

| شناسه | تاریخ | commit/نسخه | محیط/تجهیزات | نتیجه | لینک شواهد/لاگ | اقدام باز |
|---|---|---|---|---|---|---|
| B1 | — | — | VPS | در انتظار | — | baseline |
| B2 | — | — | VPS | در انتظار | — | تطبیق SHA و سرویس‌ها |
| B3 | — | — | VPS/شبکه | در انتظار | — | مرز دسترسی |
| B4 | — | — | VPS | در انتظار | — | هشدار و recovery |
| B5 | — | — | ماشین جدا | در انتظار | — | restore واقعی |
| B6 | — | — | hAP ax³/RouterOS | در انتظار | — | پذیرش روتر |
| B7 | — | — | گوشی/لپ‌تاپ/کافه | در انتظار | — | سفر مشتری/کارکنان |
| B8 | — | — | زرین‌پال | در انتظار | — | sandbox و reconciliation |
| B9 | — | — | صندوق/چاپگر | در انتظار | — | پذیرش فیزیکی |
| B10 | — | — | VPS/شبکه | در انتظار | — | بار و پایلوت |
| B11 | — | — | تصمیم مالک | در انتظار | — | go-live یا توقف |
