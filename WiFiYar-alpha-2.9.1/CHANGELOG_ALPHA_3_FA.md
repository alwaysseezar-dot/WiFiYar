# تغییرات WiFiYar Alpha 3

وضعیت: **کاندیدای توسعه Alpha 3؛ jobهای Linux/Windows/Browser، زیرساخت و release archive پاس شده‌اند؛ آزمون macOS به‌علت ندادن runner اجرا نشده و عمداً تا پس از ثبت این به‌روزرسانی مستندات به تعویق افتاده است؛ انتشار/tag انجام نشده است.**

## اصلاح‌های موجود در batch — در انتظار تأیید CI نهایی

### Q-301 — زمان‌بندی retry صف فرمان‌های RouterOS
- **ریشه:** `run_due()` زمان شروع batch را برای زمان retry و defer استفاده می‌کرد. درخواست RouterOS که تا پایان socket timeout طول می‌کشید ممکن بود قبل از ثبت failure، کل backoff ده‌ثانیه‌ای خود را مصرف کند.
- **تست قرمز پیش از اصلاح:** `tests/test_alpha_3_queue_backoff.py` روی Python 3.11، 3.12 و 3.13 همان assertion را شکست داد.
- **اصلاح:** موعد retry از زمان واقعی failure و موعد defer از زمان واقعی defer محاسبه می‌شود.
- **شاهد تاریخی پس از اصلاح:** run `51175923750` روی هر سه Python، 71/71 فایل را پاس کرد. این run قبل از تغییرات بعدی reservation/account بوده و جایگزین CI نهایی batch نیست.

### Q-302 — replay رزرو مهمان پس از رسیدن به سقف درخواست‌ها
- **ریشه:** endpoint رزرو مهمان قبل از lookup کلید idempotency، سقف سه رزرو باز/سقف‌های درخواست جدید را اعمال می‌کرد؛ replay همان درخواست 429 می‌گرفت.
- **تست قرمز پیش از اصلاح:** run `51178627531` روی Python 3.11/3.12/3.13 خطای `429 != 200` را ثبت کرد.
- **اصلاح:** replay بر اساس `guest:<device-id>` قبل از محدودیت‌های درخواست جدید تشخیص داده می‌شود؛ phone و payload identity بررسی می‌شود؛ سقف سیل IP باقی است؛ replay دروازهٔ پرداخت تازه ایجاد نمی‌کند.
- **تست‌های افزوده:** replay در سقف سه درخواست، scope مجزای device، و رد payload متفاوت با همان کلید.

### Q-303 — replay رزرو مشتری پس از سقف ۲۰ درخواست در ساعت
- **ریشه:** endpoint مشتری واردشده سهمیهٔ ۲۰ رزرو را قبل از lookup idempotency مصرف می‌کرد.
- **اصلاح:** replay دقیق همان رزرو مشتری پیش از سهمیهٔ درخواست جدید resolve می‌شود؛ replay خودش سقف‌های جداگانهٔ محدود حساب/IP دارد؛ درخواست تازه همچنان سهمیهٔ ۲۰تایی را رعایت می‌کند.
- **تست:** `test_customer_idempotent_replay_survives_the_new_booking_rate_cap`.

### E-02 — بازیابی رزرو پس از commit و گم‌شدن پاسخ مرورگر
- **ریشه:** شناسه و کلید idempotency فقط در حافظهٔ JavaScript بودند؛ reload پس از commit می‌توانست رزرو را از فهرست «رزروهای من» جا بیندازد.
- **اصلاح:** pending record با مهلت ۳۰ دقیقه، device ID و customer ID ذخیره می‌شود. فقط اطلاعات لازم برای بازپخش رزرو نگه‌داری می‌شود؛ note خصوصی، `return_url`، فیلد honeypot و payment choice ذخیره نمی‌شوند. پس از reload همان کلید replay می‌شود و booking به لیست بازمی‌گردد.
- **ایمنی پرداخت:** replay پرداخت درگاه تازه ایجاد نمی‌کند و wallet را خودکار debit نمی‌کند؛ ادامهٔ پرداخت wallet/online با اقدام صریح کاربر انجام می‌شود.
- **تست‌ها:** `test_guest_booking_is_recovered_after_commit_when_the_response_is_lost` و `test_wallet_booking_recovery_never_debits_without_a_fresh_click`.

### Q-304 — وضعیت شروع پرداخت هم‌زمان
- **ریشه:** `PrepayBusy` به خطای عمومی 422 تبدیل می‌شد، درحالی‌که reservation و claim پرداخت ممکن بود وجود داشته باشند.
- **اصلاح:** سرور `409 payment_starting` برمی‌گرداند؛ مرورگر pending key را حفظ می‌کند و پس از رفع رقابت، همان رزرو را replay می‌کند. هیچ پرداخت درگاه یا wallet تکراری ایجاد نمی‌شود.
- **تست:** `test_payment_starting_keeps_the_pending_booking_key_for_replay`.

### Q-305 — پاسخ رزرو دیرهنگام پس از تعویض حساب
- **ریشه:** callback رزرو، نسل modal را بررسی می‌کرد اما هویت مشتری و session جاری را مقایسه نمی‌کرد؛ پاسخ حساب A می‌توانست پس از ورود حساب B به UI/درگاه اثر بگذارد.
- **اصلاح:** پاسخ فقط برای customer و session snapshot صحیح قابل اعمال است؛ هنگام تعویض مشتری، فرم رزرو و اطلاعات خصوصی قبلی پاک می‌شود.
- **تست:** `test_late_booking_response_after_account_switch_never_redirects_new_account`.

### Q-306 — پاسخ‌های دیرهنگام پرداخت و رهگیری پس از تعویض حساب
- **ریشه:** callbackهای پرداخت آنلاین، پرداخت wallet از فهرست رزروها و رهگیری عمومی می‌توانستند بعد از عوض‌شدن حساب، پاسخ/بلیت رزرو قبلی را نمایش دهند یا مرورگر را به درگاه هدایت کنند.
- **اصلاح:** همهٔ این callbackها شناسهٔ مشتری و session token را snapshot و تطبیق می‌دهند. هنگام تغییر مشتری، ticket و رهگیری قبلی پاک و درخواست‌های رهگیری در حال اجرا invalid می‌شوند. پرداختی که کاربر قبلاً صریحاً آغاز کرده و سمت سرور ثبت شده، دوباره اجرا یا خودکار reverse نمی‌شود.
- **تست‌ها:** `test_late_wallet_payment_response_after_account_switch_is_not_shown`، `test_late_public_tracking_response_is_cleared_after_account_switch` و `test_abandoned_payment_can_be_retried_from_my_reservations` (پاسخ پرداخت آنلاین پس از ورود حساب دیگر).

## زیرساخت CI و lessons learned

> **به‌روزرسانی وضعیت:** به‌دلیل انتظار طولانی GitHub برای runner مک، مالک درخواست توقف تلاش فعلی را داده است. job هنوز در صف است و لغو آن تا این لحظه در GitHub تأیید نشده؛ بنابراین در این گزارش به‌عنوان queued/NOT RUN باقی می‌ماند. پس از لغو تأییدشده و commit این به‌روزرسانی مستندات، فقط job macOS دوباره اجرا خواهد شد.
- workflow ریشه‌ای `.github/workflows/alpha-3-ci.yml` با trigger batch ساخته شده است؛ commitهای عادی ماتریس کامل را اجرا نمی‌کنند. marker `.github/ALPHA3_TESTS_READY` تنها پس از تمام‌شدن fix batch ایجاد می‌شود.
- ماتریس شامل static checks، Python 3.11–3.13، Playwright، Windows smoke، macOS، SQLite/rate-limit/occupancy benchmark، بار ۵۰/۱۰۰ کاربر، beta fault simulations، Ubuntu deployment resilience (systemd/Gunicorn/Nginx/backup/restore/SQLite) و release ZIP verification است.
- workflowهای beta simulation و VPS resilience که قبلاً زیر پوشهٔ پروژه بودند، در workflow ریشه فعال شده‌اند؛ GitHub قبلاً آن فایل‌های تو‌در‌تو را به‌عنوان workflow کشف نمی‌کرد.
- **macOS:** run تاریخی `51175923750` پس از ۹۰۶ ثانیه، با `runner_id=0` و صفر step لغو شد. rerun در همان parent با HTTP 403 رد شد؛ پس از پایان parent فقط همان Mac job rerun شد. در CI نهایی run `51194785040` نیز تلاش نخست به‌دلیل تخصیص‌ندادن runner بدون اجرای step لغو شد. تلاش هدفمند دوم (job ID `158132609678`) در صف مانده و runner/step دریافت نکرد؛ مالک توقف آن را درخواست کرده، اما لغو واقعی هنوز در GitHub تأیید نشده است. این وضعیت NOT RUN باقی می‌ماند؛ پس از لغو تأییدشده و commit به‌روزرسانی مستندات، فقط همان job دوباره اجرا شود. هیچ retry برای jobی که step اجرا کرده باشد مجاز نیست.

## شواهد CI پیش از این batch
- [Run 51173220034](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/51173220034): خط مبنای pre-Q-301؛ تمام ۱۲ job پاس شدند و 70/70 فایل روی Python 3.11/3.12/3.13 اجرا شد.
- [Run 51173646975](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/51173646975): تست قرمز Q-301 پیش از اصلاح.
- [Run 51178627531](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/51178627531): تست قرمز Q-302 پیش از اصلاح.
- [Run 51179438118](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/51179438118): تست مرورگر E-02 قبل از اصلاح زمان انتظار recovery را timeout کرد؛ یکی از اجراهای اولیهٔ این تست فقط harness typo داشت که بعداً اصلاح شد.

### بازبینی واقع‌گرایی تست‌ها پس از اصلاح رفتار رزرو
- **صفر تست اجراشده:** اگر فایل انتخاب‌شده هیچ تستی کشف نکند یا خروجی نهایی unittest شمارش تست نداشته باشد، runner وضعیت `EMPTY` و exit code 1 می‌دهد؛ تست‌های جدید این دو false-green را پوشش می‌دهند.
- **Test runner:** انتخاب صفر فایل اکنون BLOCKED و exit code 2 است؛ اجرای فایل‌هایی که تست skip دارند دیگر PASS محسوب نمی‌شود و با exit code 1 گزارش می‌شود. این اصلاح مانع green کاذب در اجرای فیلتر اشتباه یا نبود Chromium می‌شود.
- **پرداخت در حال آغاز:** تست مرورگر اکنون رکورد claim واقعی با authority از نوع `pending:` در جدول پرداخت ایجاد می‌کند؛ پاسخ 409 و replay بعدی همان رزرو/claim را حفظ می‌کند و gateway call یا payment row دوم نمی‌سازد.
- **بازیابی پاسخ گم‌شده:** تست رزرو مهمان پس از reload علاوه بر عدم تکرار رزرو، ثابت می‌کند replay تراکنش پرداخت یا درخواست gateway تازه‌ای باز نمی‌کند.
- **دکمهٔ پرداخت اختیاری:** بررسی متن خام JavaScript حذف و با تست مرورگر end-to-end جایگزین شد: رزرو دارای `can_pay` از سمت API حتی با `awaiting_payment=0` دکمهٔ پرداخت دارد، countdown اجباری ندارد و بعد از لغو دیگر قابل پرداخت نیست.
- تست‌های مربوط به runner در `tests/test_run_tests_tool.py` رفتار skip و انتخاب خالی را قفل می‌کنند.

## وضعیت نهایی تست‌ها — ۲۰۲۶-۱۲-۲۳
[اجرای نهایی CI شمارهٔ 51194785040](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/51194785040)

- **Commit بررسی‌شده:** `0f0bb9ced4158d28c9e40f6f144c7d8e02acb2dc` روی شاخهٔ `alpha-3`.
- **Python regression:** Python 3.11، 3.12 و 3.13 هرکدام **71/71 فایل PASS**؛ در هر سه log، `test_run_tests_tool` نیز PASS شد. این مجموعه شامل سنجش zero-tests، نبود unittest summary، skipها و انتخاب خالی است.
- **Browser:** Playwright **2/2 فایل PASS**.
- **Windows:** smoke regression PASS.
- **Static:** compile، JavaScript syntax و reflow/style check PASS؛ `reflow.py --check` بدون فایل نیازمند تغییر.
- **Infrastructure / VPS:** deterministic failure simulations و Ubuntu 24.04 deployment-resilience smoke PASS.
- **Performance:** occupancy، SQLite و concurrent rate-limit benchmarkها PASS؛ load test با ۵۰ و ۱۰۰ مشتری مجازی PASS.
- **Release archive:** بررسی ایمنی ZIP ساخته‌شده PASS.
- **macOS:** **NOT RUN / تأییدنشده**؛ تلاش نخست با `runner_id=0` و صفر step به‌دلیل تخصیص‌ندادن runner لغو شد. تلاش هدفمند بعدی با job ID `158132609678` در صف ماند و هیچ runner یا step نگرفت. این انتظار طبق درخواست مالک متوقف/به تعویق انداخته می‌شود؛ پس از ثبت این تغییرات مستندات، تنها همان job برای تلاش بعدی rerun خواهد شد. تا زمان اجرای واقعی و PASS، پذیرش macOS باز می‌ماند.
- **وضعیت انتشار:** Alpha 3 همچنان candidate است؛ نه tag و نه release و نه merge به `main` انجام نشده است.

## پذیرش بیرونی
تست فیزیکی MikroTik/RouterOS، درگاه واقعی یا sandbox رسمی، VPS واقعی Ubuntu 24.04، WireGuard، گوشی iOS/Android و QA زندهٔ TinyFish به محیط خارجی نیاز دارند؛ تا تأمین آن‌ها BLOCKED/NOT RUN باقی می‌مانند. شبیه‌سازی و Ubuntu hosted runner ادعای پذیرش واقعی سخت‌افزار نیست.
