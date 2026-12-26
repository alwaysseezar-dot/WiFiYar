# وضعیت WiFiYar — Alpha 8 operational reliability

آخرین به‌روزرسانی: ۲۰۲۶-۱۲-۲۷

## شاخه، مبنا و وضعیت PR
- شاخهٔ کاری: `alpha_8_operational_reliability_release-2026-12-26`.
- شاخه با یک merge commit واقعی با `main` همگام شده است؛ SHA شاخهٔ main که در زمان همگام‌سازی به‌عنوان parent دوم ثبت شد: `329ed074908b1dd9d0e0bff111f0861d962e9749`. درخت ادغام، مستندات جدید main را حفظ می‌کند و تغییرات Alpha 8 را روی آن اعمال می‌کند.
- PR #19: https://github.com/alwaysseezar-dot/WiFiYar/pull/19 — باز و ادغام‌نشده؛ مقصد `main` است.
- head شاخه پیش از همگام‌سازی: `6c6ecb1d211fa3e51dbdb998c0564c4e1b9145d2`. آخرین commit محصول/تست Alpha 8: `6d3ebd0b0a54de2ebf5b98d512d6076601fd8aaf`.
- آخرین CI سبز پیش از همگام‌سازی روی head قبلی ثبت شده است؛ اجرای مجدد checkها روی head جدید باید قبل از ادغام تأیید شود.
- این شاخه release نیست؛ tag، GitHub Release، deployment یا تغییر live router/payment ایجاد نشده است.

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
- Alpha 8 operational checks، run `52019653070` روی head مستنداتی `00abf40...`: موفق.
- focused self-test/recovery، run `52019653137`: موفق؛ branch guard، run `52019653079`: موفق.
- ۱۰۰ تست هدفمند Python: موفق.
- ۷ تست style/module-reference: موفق.
- تست مرورگر Worker warning در ۳۲۰/۳۶۰/۱۴۴۰ پیکسل: موفق.
- تست مرورگر POS focus shortcuts و seating sounds در ۳۲۰/۳۶۰/۱۴۴۰ پیکسل: موفق.
- screenshot artifact: https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/52018510312/artifacts/17938898515
- benchmark با ۷۰ مشتری مجازی از یک IP مبدأ مشترک، یک round و Gunicorn با پیکربندی سرویس: همهٔ endpointها بدون 5xx/network error و بدون HTTP 429؛ p95 تجمیعی در تکرار موفق ۰٫۶۷ ثانیه بود.
- اجرای اول همان benchmark روی همان commit به دلیل p95 تجمیعی ۲٫۲۹ ثانیه (بیشتر از حد ۲ ثانیه) fail شد؛ اجرای مجدد همان job روی همان SHA با p95 برابر ۰٫۶۷ ثانیه پاس شد. آستانه تغییر نکرده است؛ نتیجهٔ اول به‌عنوان نوسان مشاهده‌شده حفظ می‌شود، نه اینکه از گزارش حذف شود.
- Alpha 7.2 branch guard، run `52019653079`: موفق.
- focused self-test/recovery، run `52019653137`: موفق.
- اجرای قبلی روی commit محصول/تست، runهای `52018510377` و `52018510329` نیز موفق بودند.
- اجرای تاریخی baseline Alpha 8، run `52002320808` روی commit قدیمی‌تر `acf49e66dd9759de051ab6c094d51c4aaf0fe256` نیز موفق بود؛ آن نتیجه جایگزین شواهد exact-head بالا نیست.

## موارد باقی‌مانده
- SMS OTP provider: نیازمند انتخاب مالک، حساب، credential و تصمیم هزینه/مسیر ارسال.
- remote/offsite backup: نیازمند مقصد بیرونی و credential و آزمون restore از همان مقصد. تست فعلی فقط دیتابیس مقصد مستقل روی runner را پوشش می‌دهد.
- ممیزی گستردهٔ accessibility/RTL: screen reader، contrast، صفحه‌کلید، تاریخ شمسی و بازبینی بیشتر اندازه‌های نمایش؛ آزمون ۳۲۰ پیکسل فقط بخشی از این کار است.
- VPS واقعی، پایش بیرونی outage کامل VPS، MikroTik hAP ax³/RouterOS/Wi-Fi، درگاه پرداخت live، printer/accounting و ISP در پذیرش بیرونی/فیزیکی باقی‌اند.

## مرز پذیرش
Alpha 8 از نظر بخش نرم‌افزاری آزموده‌شده روی commit مشخص، اکنون CI هدفمند سبز دارد؛ این موضوع به معنی production-ready، پذیرش سخت‌افزاری، remote backup یا استقرار عملیاتی نیست. PR #19 تا بازبینی و تأیید جداگانه ادغام نمی‌شود.
