# وضعیت WiFiYar — Alpha 8 operational reliability

آخرین به‌روزرسانی: ۲۰۲۶-۱۲-۲۶

## شاخه و مبنا
- شاخهٔ کاری: `alpha_8_operational_reliability_2026-12-26`
- مبنای Alpha 7.2: `alpha_7_2_fail_safe`، commit `b398ab7ad58b37a6af04e93ca292875557e7ed82`
- آخرین commit ثبت‌شده هنگام این گزارش: `a2ad9cda6c2506a8f28c0128aeccb12b7e7a8a85`
- این شاخهٔ کاری/PR candidate است، نه release؛ merge، tag، GitHub Release، deployment یا تغییر `main` انجام نشده است.

## موارد تکمیل‌شده در این batch
- CSP payment origin مشترک با اعتبارسنجی strict.
- timezone و branch-scope helper مشترک، با حفظ compatibility wrapper و عدم ادغام helperهای دارای semantics متفاوت.
- هشدار Worker برای cashier/branch roles.
- restore rehearsal روی دیتابیس مقصد مستقل، safety backup و رد backup دست‌کاری‌شده.
- POS F2/F3 focus-only shortcuts.
- seating entry/exit sound به‌صورت opt-in و بدون side effect مالی.
- benchmark launcher هم‌تراز با Gunicorn واقعی سرویس.
- ۷۰ کلاینت مجازی با یک source IP؛ ۰ خطای 5xx/network، ۰ پاسخ 429 و aggregate p95=1.01s.
- شواهد browser در ۳۶۰ و ۱۴۴۰ پیکسل برای Worker، POS و seats.

## اعتبارسنجی
- run موفق: https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52001333628
- commit آزموده‌شده: `a2ad9cda6c2506a8f28c0128aeccb12b7e7a8a85`
- ۱۰۰ تست هدفمند Python: موفق.
- ۷ تست style/reference: موفق.
- browser testهای Worker، POS shortcuts و seating sound: موفق.
- benchmark ۷۰ دستگاه مشترک-IP: موفق.
- artifact تصویری: https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52001333628/artifacts/17932803325

## موارد باقی‌مانده
- SMS OTP provider: نیازمند انتخاب مالک، حساب و credential.
- remote/offsite backup: نیازمند مقصد بیرونی/حساب/credential و آزمون restore از همان مقصد.
- ممیزی کامل accessibility/RTL: screen reader، contrast، صفحه‌کلید، تاریخ شمسی و صفحه‌های کوچک‌تر.
- VPS واقعی، پایش بیرونی outage کامل VPS، MikroTik hAP ax³/RouterOS/Wi-Fi، درگاه پرداخت live، printer/accounting و ISP در پذیرش بیرونی/فیزیکی باقی‌اند.

## یادداشت
Alpha 7.2 همچنان مرجع آخرین کد با full matrix سبز است؛ Alpha 8 اینجا فقط روی شاخهٔ جداگانه توسعه و اعتبارسنجی شده است. CI شبیه‌سازی‌شده معادل پذیرش فیزیکی یا production نیست.
