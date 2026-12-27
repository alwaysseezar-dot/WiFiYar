# فهرست نسخه‌ها و مستندات انتشار WiFiYar

## وضعیت ادغام یکپارچه‌سازی Alpha 8 و Android
- PR #33 در ۲۰۲۶-۱۲-۲۷ با روش squash ادغام کد را با SHA `5f6d07f37aea41363d29b06b33c51a6771513da8` انجام داد. PR #34 یک follow-up مستنداتی بود که با squash ادغام شد؛ SHA پایهٔ `main` برای PR #35 پس از PR #34: `f5d3bc945c804d93503e3ec7d75714d0c68bf914`.
- head دقیق PR #33 پیش از merge برابر `2ab488f084bf27230952a88f360d0bc568161141` بود و هر ۹ check run روی همان SHA موفق شدند. روی commit PR #33 یعنی `5f6d07f...` post-merge CI کامل موفق شد. روی SHA پایهٔ PR #35 پس از PR #34 نیز branch guard، self-test/recovery، پنج job شبیه‌سازی سخت‌افزار و Alpha 8 focused regressions در attempt 2 همگی PASS شدند. benchmark attempt 1 با p95=۲٫۵۵s fail و retry attempt 2 با p95=۱٫۴۰s pass شد؛ جزئیات در execution log آمده است.

## baseline و وضعیت فعلی در main
- **شناسهٔ برنامه:** همچنان `alpha-7.2.0` است؛ ادغام PR #33 نسخهٔ شماره‌گذاری‌شده یا tag جدید ایجاد نکرد.
- **Baseline:** Alpha 7.2.0 از طریق PR #20 ادغام شد؛ سپس PR #30 حساب‌های مشتری username-first و PR #31 راهنمای مخزن و سیاست مستندسازی را به `main` افزودند.
- **یکپارچه‌سازی نرم‌افزاری Alpha 8:** PR #33 قابلیت‌های operational/POS از PR #19، محدودسازی نشست رزرو از PR #32، CHR/QEMU از PR #17، راهنمای مخزن و کلاینت Android Alpha 0.3 را با import انتخابی به `main` آورد. backend/auth/installer قدیمی Android وارد نشد.
- **حفظ تاریخچه:** شاخهٔ `alpha_8_consolidated_integration_2026-12-27`، شاخه‌های اصلی منبع و شاخه‌های تاریخی حفظ شده‌اند؛ هیچ branch reset یا force-push انجام نشده است.
- **مرز پذیرش:** CHR/QEMU فقط آزمون کنترل‌پلین مجازی RouterOS است. hAP ax³/Wi-Fi، گوشی واقعی، VPS، پرداخت بیرونی، مکانیک چاپگر، remote backup/restore و پایلوت عملیاتی در Beta ارزیابی می‌شوند.
- خلاصهٔ وضعیت: [STATUS.md](../STATUS.md)، [STATUS_ALPHA_8_FA.md](../STATUS_ALPHA_8_FA.md)، [CHANGELOG.md](../CHANGELOG.md)، [CHANGELOG_ALPHA_8_FA.md](../CHANGELOG_ALPHA_8_FA.md)، [ALPHA_ROADMAP_FA.md](../ALPHA_ROADMAP_FA.md).

**مرز انتشار:** PR #33 کد را ادغام کرد و PR #34 فقط مستندات را همگام کرد؛ هیچ Git tag، GitHub Release، deployment یا مجوز go-live ایجاد نشد. ماتریس Alpha 7.2 شامل macOS نبود؛ سازگاری macOS برای آن baseline همچنان تأیید نشده است.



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
