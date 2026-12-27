# پیگیری امنیت credentialهای تاریخی — Alpha 9

تاریخ: ۲۰۲۶-۱۲-۲۷  
مبنای بررسی: \`main\` در SHA \`f40dc4191c7dcb0350deb3a8f1112583f0cc23fc\`

## آنچه با شواهد فعلی می‌دانیم

- فایل‌های ZIP قدیمی از درخت جاری \`main\` حذف شده‌اند، اما هنوز در Git ancestry قابل دسترسی‌اند.
- بررسی مستندات پروژه یک فایل \`data/.dev_secret_key\` را در یکی از بسته‌های قدیمی گزارش کرده است. مقدار آن باید سوخته تلقی شود و هرگز دوباره استفاده نشود.
- وجود آن فایل ثابت نمی‌کند که مقدارش در production استفاده شده باشد.
- برخی audit logها append-only هستند؛ پاک‌کردن یا بازنویسی history راه‌حل نیست. باید فقط credentialهای فعال مرتبط با رویدادهای قدیمی را شناسایی و rotate/revoke کرد.

## محافظ و اسکنر افزوده‌شده در این شاخه

- \`wifiyar/config.py\` حالا هر \`SECRET_KEY\` با پیشوند توسعه‌ای \`dev-\` را در \`APP_ENV=production\` رد می‌کند.
- \`tools/audit_historical_archives.py\` همهٔ ZIPهای قابل‌دسترسی از refهای محلی Git را بدون extractکردن، با محدودیت حجم archive/member بررسی می‌کند. فایل‌های متنی و SQLite داخلی برای الگوهای رایج credential جست‌وجو می‌شوند.
- خروجی فقط نام archive/member و نوع یافته را می‌دهد؛ هیچ مقدار credential چاپ یا در JSON ذخیره نمی‌شود.
- اسکنر، تطبیق‌های عمومی assignment را با برچسب `credential-assignment-review` به‌عنوان نامزد بررسی گزارش می‌کند؛ چون نام متغیرهایی مانند password در تست‌ها و کد عادی هم دیده می‌شود، این گروه به‌تنهایی CI را fail نمی‌کند. الگوهای با اطمینان بالاتر (private key، tokenهای شناخته‌شده، JWT و credential داخل URL) با `--strict` باعث exit non-zero می‌شوند. فایل development key شناخته‌شده به‌صورت finding مجزا گزارش می‌شود.
- تست‌های \`tests/test_historical_secret_scan.py\` رفتار redact و تشخیص فایل کلید را کنترل می‌کنند.
- Workflow باید با checkout کامل history اجرا شود؛ نتیجهٔ واقعی اسکن باید از GitHub Actions روی SHA دقیق همین شاخه ثبت شود.

## آنچه هنوز انجام نشده

این شاخه به محیط production دسترسی نداشته و هیچ secret یا credential زنده‌ای را نخوانده، تغییر نداده یا revoke نکرده است. اپراتور مجاز باید موارد زیر را در secret manager و محیط نصب بررسی کند:

1. \`SECRET_KEY\`: آیا مقدار فعلی با مقدار توسعه‌ای قدیمی برابر است یا از آن مشتق شده؟ در صورت هرگونه تطابق/ابهام، کلید تازه و مستقل تنظیم شود؛ باطل‌شدن sessionهای امضاشده در برنامهٔ نگهداری پیش‌بینی شود.
2. \`MASTER_KEY\`: فقط پس از backup معتبر و برنامهٔ decrypt/re-encrypt داده‌های secret store rotate شود. تغییر سادهٔ آن می‌تواند رمزهای RouterOS/webhook ذخیره‌شده را غیرقابل‌خواندن کند.
3. Router API passwords، Zarinpal merchant credentials، Telegram/alert tokens، webhook secrets، API keys و هر credential دیگر که در log/archive قدیمی شناسایی می‌شود: مالک credential، دامنهٔ اثر و active بودن مشخص شود؛ سپس rotate/revoke و اتصال مجدد سرویس آزموده شود.
4. backup و sidecarهای audit/metadata از نظر وجود مقادیر حساس بررسی شوند؛ فایل backup کامل در گزارش عمومی یا issue ضمیمه نشود.

**ممنوع:** چاپ مقادیر واقعی در CI، PR، chat، issue یا log. در صورت یافتن یک مقدار واقعی، آن را redacted گزارش و مستقیم از secret manager/provider revoke کنید.

**وضعیت:** guard و scanner source اضافه شده‌اند؛ نتیجهٔ اسکن کامل و rotation محیط عملیاتی هنوز تأیید نشده است. تاریخچهٔ Git در این batch بازنویسی نمی‌شود.
