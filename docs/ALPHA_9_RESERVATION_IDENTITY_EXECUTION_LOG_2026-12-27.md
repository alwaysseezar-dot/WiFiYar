# گزارش اجرای Alpha 9 — هویت مستقل رزرو

## مشخصات اجرا

- مخزن: `alwaysseezar-dot/WiFiYar`
- شاخه: `integration/alpha9-consolidation-2026-12-28`
- شاخهٔ پایهٔ canonical: `main`؛ شاخهٔ تجمیع بر پایهٔ `f40dc4191c7dcb0350deb3a8f1112583f0cc23fc` ساخته شد.
- SHA پایهٔ `main`: `f40dc4191c7dcb0350deb3a8f1112583f0cc23fc`؛ head شاخهٔ integration پیش از ادغام PR #37: `c8a8fcef6f5beb1db0ddd376fee8095ceb06003d`.
- head شاخهٔ منبع PR #37 که کد آن از آن وارد integration شد: `cbaa68dda9caa8786ddec7f896f38761f69ed0e9`.
- PR: [#37 — reservation-scoped hotspot identity and credit isolation](https://github.com/alwaysseezar-dot/WiFiYar/pull/37)
- دامنه: جداسازی hotspot user، grant، session، usage و device-limit هر رزرو از کیف پول حساب و رزروهای دیگر.
- سیاست: فقط ادغام در شاخهٔ integration؛ بدون merge به `main`، deployment، اجرای migration در محیط واقعی یا تغییر secret.

## موارد اجراشده

- [تکمیل] Migration 0038 و جدول principal رزرو.
- [تکمیل] جداسازی query/summary/activation/usage grant در لایهٔ اعتبار.
- [تکمیل] اتصال portal رزرو به هویت تصادفی و مستقل RouterOS.
- [تکمیل] reconciliation، counter booking، session tracking و device limit در سطح رزرو.
- [تکمیل] آزمون‌های fake RouterOS برای دو رزرو از یک حساب، debit مستقل، لغو مستقل و عدم امتداد ساعت رزرو.
- [تکمیل] workflow مستقل Alpha 9 و ثبت در workflow شبیه‌سازی موجود.
- [تکمیل] به‌روزرسانی STATUS و CHANGELOG و مستند راهنمای فارسی.
- [تکمیل] ادغام PR #37 به‌صورت merge commit دووالدی در شاخهٔ integration؛ شاخهٔ منبع `alpha_9_reservation_identity_2026_12_27` و commitهای آن حفظ شدند. `main` بدون تغییر ماند.

## CI — نتایج head دقیق PR #37 یعنی `cbaa68dda9caa8786ddec7f896f38761f69ed0e9` (پیش از ادغام)

تمام workflowهای زیر روی head دقیق شاخهٔ منبع PR #37 PASS شدند. این نتایج مربوط به کد همان head هستند؛ آزمون یکپارچهٔ ترکیب‌شده با #36/#38 روی integration بعد از ادغام هنوز در انتظار full/focused validation است:

| Workflow | Run ID | نتیجه |
|---|---:|---|
| Alpha 7.2 branch guard | 52153863704 | PASS |
| Alpha 8 operational checks | 52153863714 | PASS |
| Alpha 7.x focused self-test and recovery | 52153863723 | PASS |
| Alpha 9 reservation identity isolation | 52153863737 | PASS |
| Alpha simulated-hardware acceptance | 52153863664 | PASS |

جزئیات قابل مشاهده در هر run:
- Alpha 9: compile ماژول‌های تغییرکرده، تست‌های reservation/guest internet/waiting device/wallet و style checks موفق.
- Alpha 8: 100 تست متمرکز، تست‌های مرورگر برای Worker warning در عرض‌های موبایل/دسکتاپ، میانبرهای POS و opt-in بودن صدا؛ همه موفق.
- Benchmark مشترک NAT: 70 کلاینت شبیه‌سازی‌شده، صفر 5xx/error، صفر 429 و aggregate p95 برابر 0.83 ثانیه.
- Focused Alpha 7 recovery/self-test: موفق.
- Simulated hardware: RouterOS API/hotspot، Zarinpal v4 HTTP stand-in، infrastructure/backup recovery و Chromium print lifecycle همگی موفق.
- این نتایج شبیه‌سازی و CI هستند، نه تأیید سخت‌افزار یا سرویس production.

## Migration و محدودیت rollout

- هر رزرو به یک روتر مشخص مقید است تا quota یکسان روی چند RouterOS instance تکرار نشود.
- session و usage تاریخی با `reservation_id=NULL` باقی می‌مانند؛ migration به‌صورت حدسی آن‌ها را به رزرو خاصی نسبت نمی‌دهد.
- نشست‌های زندهٔ نسخهٔ قدیمی که از account-level hotspot username استفاده می‌کنند، به یک رزرو خاص نسبت داده نمی‌شوند. پیش از rollout باید نشست‌های نسخهٔ قدیمی تخلیه شوند و مشتری در صورت نیاز با کد رزرو دوباره وارد شود.
- Migration روی پایگاه‌دادهٔ عملیاتی اجرا نشده و RouterOS فیزیکی/production تغییر نکرده است.

## موارد باقی‌مانده که نیازمند دسترسی یا ورودی مالک‌اند

- چرخش و ابطال secretهای production و بازرمزگذاری `MASTER_KEY` نیازمند دسترسی مدیر مجاز به secret manager، نسخهٔ پشتیبان و طرح re-encryption است. هیچ secret زنده‌ای در این کار خوانده یا تغییر داده نشد.
- تصمیم نهایی مجوزهای cashier/support نیازمند تأیید مالک محصول است؛ ماتریس RBAC عمداً بدون تصمیم مالک تغییر نکرده است.
- عکس‌های اصلی، شمارهٔ تماس عمومی و متن مصوب لغو/بازپرداخت، تأخیر/عدم حضور و قوانین وب‌سایت باید از مالک دریافت شوند؛ اطلاعات فرضی منتشر نشده است.
- screen reader واقعی، MikroTik/hAP ax³، گوشی و Wi-Fi واقعی، provider پرداخت زنده، چاپگر فیزیکی، VPS و offsite restore در آزمون Beta/عملیاتی انجام می‌شوند.
- ادغام این کد فقط در شاخهٔ کاری integration انجام شده است؛ merge به `main`، release و deployment همچنان نیازمند دستور صریح مالک‌اند.


## پذیرش GitHub بدون دیتابیس/روتر عملیاتی — 2026-12-28

### محیط و شاخه
- شاخهٔ مستقل پذیرش: `alpha_9_r12_github_acceptance_2026_12_28`
- پایه: integration SHA `8f9e2a60859bb62a1f5950d2572e6bb3450972f8`
- SHA دقیق پذیرش موفق: `b9efecf4858586b7eddaa8adec2063baf7f50203`
- Workflow: [run 52243768304](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52243768304)
- محیط: GitHub-hosted Ubuntu 24.04؛ Python 3.12؛ QEMU TCG؛ QuickCHR 0.10.0؛ MikroTik CHR 7.25.3.
- هیچ self-hosted runner، GitHub Environment secret، production secret، دیتابیس بیرونی یا روتر فیزیکی استفاده نشد.

### Level 1 — migration 0038 روی دیتابیس موقت
- تست: `python -m unittest -v tests.test_r12_migration_acceptance`.
- دیتابیس موقت از همهٔ migrationهای 0001 تا 0037 ساخته شد؛ سطرهای قدیمی session/usage پیش از اجرای migration 0038 اضافه شدند.
- PASS: migration 0038 اجرا شد و schema به نسخهٔ 38 رسید؛ داده‌های قدیمی با `reservation_id=NULL` باقی ماندند؛ رکوردهای reservation-scoped جدید قابل درج بودند؛ foreign-key integrity بدون خطا بود.
- نتیجهٔ job: PASS در run 52243768304.

### Level 2 — RouterOS CHR واقعی در کنترل‌پلین
- تست‌ها: `tests.chr_integration.test_chr_adapter` و `tests.chr_integration.test_chr_r12_reservation`.
- CHR نسخهٔ 7.25.3 روی QEMU TCG ساخته شد. پیش از هر mutation، board و نسخهٔ RouterOS بررسی شدند؛ API فقط از loopback runner در دسترس بود و password تصادفی همان run استفاده شد.
- PASS: هر دو تست اجرا شدند (2 tests, OK). تست دوم دو رزرو متعلق به یک حساب را روی RouterOS با دو HotSpot username مستقل و limits مستقل ایجاد/مقایسه کرد؛ grant رزروها وارد wallet عادی نشد؛ لغو رزرو اول فقط principal همان رزرو را حذف کرد و principal دوم باقی ماند.
- Cleanup: QuickCHR VM را stop و remove کرد؛ هر دو step موفق شدند.
- نتیجهٔ job: PASS در run 52243768304.

### تلاش ناموفق اولیه و اصلاح harness
- اولین اجرای database job در run 52243642373 به دلیل خطای خود تست harness شکست خورد: متغیر `db.MIGRATIONS_DIR` پس از ساخت schema 37 به مسیر موقت محدود مانده بود و اجرای migration 0038 واقعی را نمی‌دید.
- harness اصلاح شد تا پیش از migration 0038 مسیر اصلی migrations را بازیابی کند. اجرای بعدی روی SHA دقیق `b9efecf...`، شامل هر دو Level 1 و Level 2، کامل PASS شد.
- اجراهای میانی که با commit جدیدتر superseded شدند cancel شدند؛ آن‌ها به‌عنوان PASS شمرده نمی‌شوند.

### مرز پذیرش
- این نتایج، **Level 1 disposable database + Level 2 virtual RouterOS control-plane acceptance** هستند. CHR RouterOS واقعی را اجرا کرد، اما سخت‌افزار فیزیکی hAP ax³، Wi-Fi/radio، offload، throughput، captive portal گوشی، router failover و شبکه/ISP واقعی را تأیید نمی‌کند.
- migration 0038 روی دیتابیس production/عملیاتی اجرا نشده است؛ no production router/service changed، no secrets were read/rotated, no deployment/release/main merge occurred.
- این branch/PR فقط قابلیت تکرار آزمون acceptance را اضافه می‌کند؛ برای rollout عملیاتی همچنان لازم است backup قابل بازیابی، پنجرهٔ نگهداری، تخلیهٔ نشست‌های legacy، تغییر کنترل‌شدهٔ migration و پذیرش فیزیکی hAP ax³ جداگانه انجام شود.
