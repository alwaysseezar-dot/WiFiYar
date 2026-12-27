# فهرست نسخه‌ها و مستندات انتشار WiFiYar

## baseline جاری در main
- **Alpha 7.2.0** — شناسهٔ برنامه: `alpha-7.2.0`؛ baseline نرم‌افزاری از طریق PR #20 در ۲۰۲۶-۱۲-۲۶ به شاخهٔ canonical و محافظت‌شدهٔ `main` ادغام شد.
- شاخهٔ منبع `alpha_7_2_fail_safe` حفظ شده است؛ این شاخه، محل استقرار جاری نیست.
- **به‌روزرسانی حساب مشتری پس از baseline:** PR #30 در ۲۰۲۶-۱۲-۲۷ با روش squash به `main` ادغام شد؛ قابلیت username-first، رمز ۱۲ تا ۱۲۸ نویسه، گذار سازگار حساب‌های قدیمی و جست‌وجوی مشتریان را اضافه کرد. SHA ادغام PR #30 برابر `b0f36d8f8b293de170318b8863014cebd9cda6bb` بود؛ PR #31 مستندات و راهنمای مخزن را به‌روز کرد و SHA فعلی `main` را به `3ef137e95edc1b67caf0ce42cc65affacd469ead` رساند. این تغییرها شناسهٔ برنامه را از `alpha-7.2.0` تغییر ندادند و نسخهٔ انتشار مستقلی ایجاد نکردند. اصلاح امنیتی ورود کد رزرو در شاخهٔ `security/reservation-code-scope-2026-12-27` پیشنهاد شده و هنوز ادغام نشده است.
- خلاصهٔ تغییرات: [CHANGELOG_ALPHA_7_2_0_FA.md](../CHANGELOG_ALPHA_7_2_0_FA.md).
- مبنای محتوای سایت: [ALPHA_7_CONTENT_BASELINE_FA.md](ALPHA_7_CONTENT_BASELINE_FA.md).
- وضعیت و موارد باز: [STATUS.md](../STATUS.md).
- changelog استاندارد: [CHANGELOG.md](../CHANGELOG.md).
- نقشهٔ راه: [ALPHA_ROADMAP_FA.md](../ALPHA_ROADMAP_FA.md).
- پذیرش سخت‌افزاری آلفای آینده: [HARDWARE_ACCEPTANCE_FA.md](HARDWARE_ACCEPTANCE_FA.md).

**مرز انتشار:** PR #20 و به‌روزرسانی PR #30 به `main` ادغام شده‌اند، اما Git tag، GitHub Release یا deployment ایجاد نشده است. این وضعیت production-ready یا پذیرش سخت‌افزاری محسوب نمی‌شود. ماتریس ۸ job Alpha 7.2 شامل macOS نبود؛ سازگاری macOS برای این baseline تأیید نشده است.

## کار در جریان
- **Alpha 8** در PR #19 به `main` باز است و هنوز ادغام نشده؛ شواهد و gateهای آن باید از خود PR و `STATUS_ALPHA_8_FA.md` خوانده شوند. PR مستقل Android نیز جداگانه باقی می‌ماند.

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
