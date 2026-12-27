# فهرست نسخه‌ها و مستندات انتشار WiFiYar

## وضعیت شاخهٔ یکپارچه‌سازی
- PR یکپارچهٔ #33 برای review باز است؛ head بررسی‌شده `7c8efd0f1fd8cee34cd33257679018ed0b72372b` و هر پنج workflow CI روی همان SHA موفق هستند. هنوز به `main` ادغام نشده است.


## baseline جاری در main
- **Alpha 7.2.0** — شناسهٔ برنامه: `alpha-7.2.0`؛ baseline نرم‌افزاری از طریق PR #20 در ۲۰۲۶-۱۲-۲۶ به شاخهٔ canonical و محافظت‌شدهٔ `main` ادغام شد.
- شاخهٔ منبع `alpha_7_2_fail_safe` حفظ شده است؛ این شاخه، محل استقرار جاری نیست.
- **به‌روزرسانی حساب مشتری پس از baseline:** PR #30 در ۲۰۲۶-۱۲-۲۷ با روش squash به `main` ادغام شد؛ قابلیت username-first، رمز ۱۲ تا ۱۲۸ نویسه، گذار سازگار حساب‌های قدیمی و جست‌وجوی مشتریان را اضافه کرد. SHA ادغام PR #30 برابر `b0f36d8f8b293de170318b8863014cebd9cda6bb` بود؛ PR #31 مستندات و راهنمای مخزن را به‌روز کرد و SHA فعلی `main` را به `3ef137e95edc1b67caf0ce42cc65affacd469ead` رساند. این تغییرها شناسهٔ برنامه را از `alpha-7.2.0` تغییر ندادند و نسخهٔ انتشار مستقلی ایجاد نکردند. اصلاح امنیتی ورود کد رزرو (PR #32)، قابلیت‌های Alpha 8 (PR #19) و آزمون مجازی CHR (PR #17) در شاخهٔ مستقل `alpha_8_consolidated_integration_2026-12-27` ادغام شده‌اند؛ این شاخه هنوز به `main` نرفته است.
- خلاصهٔ تغییرات: [CHANGELOG_ALPHA_7_2_0_FA.md](../CHANGELOG_ALPHA_7_2_0_FA.md).
- مبنای محتوای سایت: [ALPHA_7_CONTENT_BASELINE_FA.md](ALPHA_7_CONTENT_BASELINE_FA.md).
- وضعیت و موارد باز: [STATUS.md](../STATUS.md).
- changelog استاندارد: [CHANGELOG.md](../CHANGELOG.md).
- نقشهٔ راه: [ALPHA_ROADMAP_FA.md](../ALPHA_ROADMAP_FA.md).
- پذیرش سخت‌افزاری آلفای آینده: [HARDWARE_ACCEPTANCE_FA.md](HARDWARE_ACCEPTANCE_FA.md).

**مرز انتشار:** PR #20 و به‌روزرسانی PR #30 به `main` ادغام شده‌اند، اما Git tag، GitHub Release یا deployment ایجاد نشده است. candidate Alpha 8 شامل PR #19/#32/#17 فقط در شاخهٔ `alpha_8_consolidated_integration_2026-12-27` قرار دارد و هنوز به `main` منتقل نشده است. workflow مجازی CHR در run `52100697023` موفق شد؛ این نتیجه production-ready یا پذیرش فیزیکی نیست. ماتریس ۸ job Alpha 7.2 شامل macOS نبود؛ سازگاری macOS برای آن baseline تأیید نشده است.

## کار در جریان
- **Alpha 8 consolidated candidate:** PR #19 با merge SHA `11b7d5bd435b1d7927f923c1b6ae5f36de1bea96` به شاخهٔ `alpha_8_consolidated_integration_2026-12-27` ادغام شده است، نه `main`. PR #32 (merge SHA `84ac6e6ec2b12c5695318e6d5b4629109d834db8`) و PR #17 (merge SHA `b34ae5f07dcb2c5a22772c8a43b431c0645a17fc`) نیز در همین candidate هستند. کلاینت Android Alpha 0.3 از PR #14 فقط به‌صورت انتخابی در `android/` اضافه شده و backend قدیمی Android وارد نشده است. وضعیت CI نهایی و پذیرش مجازی را در `STATUS_ALPHA_8_FA.md` بررسی کنید.

## نسخه‌های قبلی
- **Alpha 7.0.0** — محتوای عمومی سایت و ساعت/نشانی کافه؛ [CHANGELOG_ALPHA_7_0_0_FA.md](../CHANGELOG_ALPHA_7_0_0_FA.md).
- **Alpha 6.0.1** — سخت‌کاری امنیتی، کنترل occupancy و سیاست RouterOS؛ [CHANGELOG_ALPHA_6_0_1_FA.md](../CHANGELOG_ALPHA_6_0_1_FA.md).
- دفترچهٔ سخت‌کاری امنیتی: [SECURITY_HARDENING_EXECUTION_LOG.md](../SECURITY_HARDENING_EXECUTION_LOG.md).
- گزارش Bandit: [BANDIT_TRIAGE_2026-12-25_FA.md](BANDIT_TRIAGE_2026-12-25_FA.md).

## تاریخچه و فرآیند
- Alpha 4.0.1: [CHANGELOG_ALPHA_4_0_1_FA.md](../CHANGELOG_ALPHA_4_0_1_FA.md).
- Alpha 4.0.2: [CHANGELOG_ALPHA_4_0_2_FA.md](../CHANGELOG_ALPHA_4_0_2_FA.md).
- یکپارچه‌سازی Alpha 5 و اصلاح‌های Alpha 4: [ALPHA5_ALPHA4_INTEGRATION_REVIEW_FA.md](ALPHA5_ALPHA4_INTEGRATION_REVIEW_FA.md).
- Alpha 3 و قدیمی‌تر: فایل‌های تاریخی `CHANGELOG_ALPHA_*` در ریشهٔ مخزن.

## مستندات فنی
- نقشهٔ کد: [CODE_MAP_FA.md](CODE_MAP_FA.md).
- فرآیند بازبینی: [REVIEW_PROCESS_FA.md](REVIEW_PROCESS_FA.md).
- چک‌لیست پذیرش نرم‌افزار: [ACCEPTANCE_CHECKLIST_FA.md](ACCEPTANCE_CHECKLIST_FA.md).
