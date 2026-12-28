# راهبرد پذیرش مجازی RouterOS با GitHub Actions

**وضعیت:** زیرساخت CHR ابتدا در PR #17 به شاخهٔ `alpha_8_consolidated_integration_2026-12-27` اضافه شد. در 2026-12-28 workflow برای Alpha 9 گسترش یافت. run موفق [52243768304](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52243768304) روی SHA دقیق `b9efecf4858586b7eddaa8adec2063baf7f50203` شامل migration 0038 روی SQLite disposable و دو تست RouterOS API/R-12 روی CHR 7.25.3 بود؛ boot، تست‌ها و stop/remove VM همگی PASS شدند. این پذیرش مجازی RouterOS است، نه پذیرش فیزیکی hAP ax³ یا production.
**تاریخ مبنا:** ۲۰۲۶-۱۲-۲۶
**نسخهٔ پایهٔ RouterOS:** 7.25.3 — کانال Stable در تاریخ بالا.

## هدف و تصمیم

خرید یا دسترسی به روتر فیزیکی نباید مانع توسعه و آزمون بخش‌هایی شود که می‌توان آن‌ها را با CI یا RouterOS مجازی به‌طور معتبر بررسی کرد.

فرایند سه سطح پذیرش دارد:

| سطح | محیط | چه چیزی را اثبات می‌کند؟ |
|---|---|---|
| ۱ — نرم‌افزار | GitHub-hosted Ubuntu/Windows، تست Python، Playwright، شبیه‌سازی و بررسی امنیت | منطق برنامه، نصب، سرویس‌ها، API، مرورگر، بازیابی، بار و سازگاری سیستم‌عامل |
| ۲ — سخت‌افزار مجازی | MikroTik CHR روی QEMU در GitHub Actions | رفتار واقعی RouterOS، API، پروفایل و کاربر HotSpot، تنظیمات، فرمان‌ها و بازیابی مجازی |
| ۳ — سخت‌افزار فیزیکی | hAP ax³، گوشی، چاپگر و شبکهٔ واقعی | رادیو و پوشش Wi-Fi، درایور/سوئیچ خاص دستگاه، کابل و برق، captive portal واقعی گوشی، مکانیک چاپگر و پذیرش نهایی سرویس |

سطح ۱ و ۲ باید بیشتر نیازهای روزمرهٔ اعتبارسنجی را پوشش دهند. سطح ۳ فقط برای ویژگی‌هایی نگه داشته می‌شود که واقعاً به سخت‌افزار یا محیط عملیاتی وابسته‌اند.

## چرا CHR و QEMU TCG؟

CHR نسخهٔ مجازی RouterOS است و بخش عمدهٔ قابلیت‌های مدیریتی، مسیریابی، فایروال، VPN و HotSpot را در VM اجرا می‌کند. تصویر RAW رسمی با قالب chr-<version>.img.zip برای QEMU/KVM مناسب است.

در GitHub-hosted runner نباید وجود /dev/kvm یا nested virtualization را فرض کنیم؛ GitHub استفاده از nested VM را پشتیبانی رسمی نمی‌کند. برای مرحلهٔ اول از **QEMU TCG** استفاده می‌کنیم: اجرای مهمان با شبیه‌سازی CPU نرم‌افزاری، بدون نیاز به KVM. این روش کندتر است، اما آزمون‌ها روی runner معمولی اجرا می‌شوند.

برای مدیریت عمر VM از ابزار متن‌باز QuickCHR استفاده می‌شود که نسخهٔ آن دقیقاً روی 0.10.0 pin شده است. این ابزار QEMU را با شتاب‌دهندهٔ tcg اجرا می‌کند و ماشین را پس از تست حذف می‌کند.

## محدودیت‌های مهم

- مجوز رایگان CHR دائمی است، اما ترافیک ارسالی هر رابط را به ۱ مگابیت‌برثانیه محدود می‌کند. این محیط برای API، مدیریت و آزمون کنترل‌پلین مناسب است؛ معیار throughput یا performance محسوب نمی‌شود.
- CHR روی x86_64 اجرا می‌شود؛ جایگزین hAP ax³ نیست و رادیو، پوشش، تداخل، درایور Wi-Fi، سوئیچ‌چیپ، hardware offload، رفتار برق و پایداری فیزیکی را آزمایش نمی‌کند.
- API بدون TLS فقط در این VM موقت و از طریق port-forward محلی روی 127.0.0.1 استفاده می‌شود. هیچ API یا credential به اینترنت عمومی باز نمی‌شود. آزمون TLS و fingerprint در تست‌های مستقل موجود می‌ماند و برای روتر واقعی اجباری است.
- اجرای CHR در QEMU TCG برای آزمون منطق و سازگاری API است؛ نتایج آن برای سرعت، تأخیر یا ظرفیت واقعی روتر قابل تعمیم نیست.

## مرحلهٔ اول — CHR روی GitHub-hosted runner

Workflow: `.github/workflows/routeros-chr-integration.yml` — push در شاخه‌های مجاز Alpha 7.2، Alpha 8 و Alpha 9، به‌علاوهٔ اجرای دستی `workflow_dispatch`.

مقادیر pin شده:

| جزء | نسخه / مقدار |
|---|---|
| Runner | Ubuntu 24.04 x86_64 |
| RouterOS CHR | 7.25.3 Stable |
| شتاب‌دهنده | QEMU TCG |
| حافظهٔ VM | 512 MiB |
| QuickCHR | 0.10.0 |
| Bun | 1.4.3 |
| API آزمایشی | TCP 18003 به guest port 8728، فقط loopback |

مراحل workflow:
1. نصب QEMU و ابزار image؛ نصب نسخه‌های pin شدهٔ Bun و QuickCHR.
2. دریافت تصویر رسمی CHR 7.25.3 از منبع MikroTik و boot با TCG.
3. فعال‌کردن RouterOS API فقط در شبکهٔ محلی QEMU و ساخت کاربر موقت با مجوزهای حداقلی read,write,api.
4. بررسی اینکه دستگاه واقعاً CHR است و نسخهٔ RouterOS همان نسخهٔ مورد انتظار است.
5. اجرای تست یکپارچه با RouterOSAdapter: خواندن resource/HotSpot، ساخت و اصلاح profile/user، بررسی محدودیت زمان/حجم و حذف منابع آزمایشی.
6. در شاخه‌های Alpha 9، اجرای تست migration 0038 روی SQLite disposable از schema 37 به 38؛ بررسی عدم انتساب حدسی session/usage قدیمی و foreign-key integrity.
7. اجرای تست R-12 روی CHR: ایجاد دو reservation principal مستقل، بررسی user و time/data limits روی RouterOS، wallet isolation و revoke مستقل رزرو؛ سپس خاموش‌کردن و حذف VM حتی در صورت شکست.


تست یکپارچه فقط در workflow اختصاصی اجرا می‌شود. در اجرای عادی تست‌ها، کلاس آن به‌صورت skip باقی می‌ماند تا CI معمولی به RouterOS خارجی وابسته نشود.



### پذیرش افزوده‌شدهٔ Alpha 9 — R-12

برای شاخه‌های `integration/alpha9-consolidation-2026-12-28` و `alpha_9_r12_github_acceptance_2026_12_28`، workflow دو job مجزا اجرا می‌کند:

- **R-12 migration 0038 / disposable SQLite:** بدون GitHub Environment secret یا database endpoint، فایل SQLite تازه می‌سازد، migrationهای 0001 تا 0037 را اعمال می‌کند و سپس 0038 واقعی را اجرا و سازگاری داده‌های تاریخی و FKها را بررسی می‌کند.
- **RouterOS CHR / QEMU TCG / API integration:** CHR 7.25.3 را در runner می‌سازد؛ target را به‌عنوان CHR و نسخه را verify می‌کند؛ API موقت را فقط روی loopback در دسترس می‌گذارد؛ تست پایهٔ adapter و تست R-12 reservation principal را اجرا می‌کند؛ و در پایان VM را حذف می‌کند.

شواهد run [52243768304](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52243768304) روی SHA `b9efecf4858586b7eddaa8adec2063baf7f50203`، هر دو job را PASS ثبت کرده است. تست CHR دو هویت رزرو مستقل را روی RouterOS ایجاد و لغو مستقل را بررسی کرد. این روش برای تکرار خودکار دیتابیس و RouterOS control-plane به سخت‌افزار، self-hosted runner یا production secret وابسته نیست.

این workflow migration را فقط روی SQLite disposable اجرا می‌کند. هیچ migration به production اعمال نمی‌کند. CHR هم جایگزین hAP ax³ فیزیکی نیست؛ Wi-Fi/radio، offload، throughput، captive portal گوشی و اتصال واقعی ISP همچنان خارج از محدودهٔ آن هستند.

## مرحلهٔ دوم — پوشش عمیق‌تر RouterOS

پس از موفقیت مرحلهٔ اول:
- افزودن HotSpot واقعی روی رابط دوم CHR و شبیه‌سازی client در شبکهٔ مجازی؛
- آزمون login، active session، kick/disconnect، time limit و byte limit؛
- آزمون قطع API، reboot و reconnect؛
- آزمون export/restore تنظیمات و رفتار پس از reboot؛
- افزودن ماتریس نسخه‌ای فقط در صورت مشاهدهٔ نیاز سازگاری؛ نسخهٔ Stable pin شده همچنان مرجع پذیرش است.

## مرحلهٔ سوم — پذیرش فیزیکی محدود

پس از تکمیل سطح ۱ و ۲، فقط این موارد روی hAP ax³ و تجهیزات واقعی باقی می‌مانند:
- Wi-Fi، پوشش، تداخل و اتصال گوشی‌ها؛
- captive portal سیستم‌عامل‌های موبایل و قطع/وصل واقعی؛
- Ethernet، کابل، خاموشی برق و reboot سخت‌افزاری؛
- رفتار وابسته به مدل و offload؛
- چاپ رسید و تست end-to-end با درگاه و ISP واقعی.

## قواعد امنیتی

- VM در هر run تازه است؛ دادهٔ تولیدی، router password یا key واقعی وارد آن نمی‌شود.
- هیچ PR یا branch ناشناخته‌ای به روتر واقعی یا runner دارای secret دسترسی نمی‌گیرد.
- ارتباط API آزمایشی فقط از QEMU port-forward محلی است؛ port-forward روی 127.0.0.1 می‌ماند.
- user آزمایشی کم‌اختیار و password تصادفی همان run است.
- prefix منابع آزمایشی یکتا است و cleanup در finally انجام می‌شود.
- اجرای workflow و تست آن، مجوز deployment یا تغییر تنظیمات روتر کافه نیست.

## معیار موفقیت و گزارش

نتایج هر سطح جدا ثبت می‌شود:
- **Level 1:** تست‌های نرم‌افزاری/CI روی SHA دقیق؛
- **Level 2:** نسخهٔ CHR، QEMU TCG، تست‌های API و نتیجهٔ cleanup؛
- **Level 3:** فهرست آزمون فیزیکی انجام‌شده، مدل دستگاه و شواهد.

قبولی Level 1 یا 2 هرگز به معنی پذیرش فیزیکی یا production-ready بودن نیست.

## منابع رسمی و ابزار

- [CHR installation](https://manual.mikrotik.com/docs/getting-started/installation-and-upgrade/install/chr-installation/)
- [CHR licensing](https://manual.mikrotik.com/docs/getting-started/routeros-licensing/chr/chr-licensing/)
- [MikroTik Stable changelog](https://mikrotik.com/download/changelogs?channelFilter=stable)
- [RouterOS API](https://manual.mikrotik.com/docs/developer-guides/api/)
- [GitHub-hosted runners](https://docs.github.com/en/actions/concepts/runners/github-hosted-runners)
- [QuickCHR upstream](https://github.com/tikoci/quickchr) — pinned to release 0.10.0 (MIT).
