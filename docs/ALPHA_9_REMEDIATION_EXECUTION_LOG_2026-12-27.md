# گزارش اجرای پیگیری‌های Alpha 9 — ۲۰۲۶-۱۲-۲۷

## مبنا و دامنه

- مخزن: \`alwaysseezar-dot/WiFiYar\`
- شاخهٔ پایه: \`main\`
- SHA پایهٔ بررسی‌شده: \`f40dc4191c7dcb0350deb3a8f1112583f0cc23fc\`
- شاخهٔ کاری: \`alpha_9_accessibility_rbac_edgecases_2026_12_27\`
- نسخهٔ برنامه عمداً بدون تغییر: \`alpha-7.2.0\`
- هیچ commit مستقیم روی \`main\`، merge، tag، release، deployment یا عملیات روی secretهای production در این مرحله انجام نمی‌شود.

## تغییرات کد/تست در شاخه

- [ ] دسترس‌پذیری سایت رزرو و پورتال/پنل: skip link، main landmark، live region، label و dialog semantics.
- [ ] مدیریت صفحه‌کلید modal: focus trap، Escape و بازگرداندن focus؛ dialog انتخاب زمان/صندلی نیز نام‌گذاری و focus-aware شده است.
- [ ] گروه تاریخ شمسی و label روز/ماه/سال؛ نگهبان contrast رنگ‌های پایه.
- [ ] قفل regression برای ماتریس دقیق نقش‌ها؛ هیچ permission فعلی تغییر نکرده است.
- [ ] ردکردن کلید توسعه‌ای \`dev-\` در production.
- [ ] اسکنر تاریخچهٔ ZIPها با گزارش redacted، محدودیت اندازه و آزمون‌های آن.
- [ ] گسترش تست‌های guest internet، RouterOS، پرداخت نامعلوم/retry/reconcile، infrastructure/backup recovery و مرورگر/چاپگر.
- [ ] workflow عملیاتی برای full-history archive scan و آزمون‌های accessibility/RBAC.
- [ ] مستندات طراحی جداسازی identity رزرو، پیگیری امنیت credentialها و ورودی‌های محتوای سایت.

## نتایج آزمون

- Branch guard روی SHA `a7b99bf075534d36013e8d48b0cc47ad52c2d38c` موفق شد.
- اولین اجرای full-history scan در workflow `52148480691`، فایل شناخته‌شدهٔ `data/.dev_secret_key` را گزارش کرد و ۱۱۶ تطبیق کم‌اطمینان از assignment عمومی در کد/تست/نمونه‌ها یافت. هیچ مقدار محرمانه چاپ نشد. طبقه‌بندی اسکنر اصلاح شد تا این ۱۱۶ مورد را `credential-assignment-review` ثبت کند، نه credential افشاشده؛ `--strict` فقط روی الگوهای قوی‌تر fail می‌کند.
- اجرای بعدی روی آخرین SHA پس از این اصلاح لازم است. جزئیات workflowها تا پایان اجرا تکمیل می‌شود؛ هیچ نتیجهٔ پیشین `main` به SHA جدید تعمیم داده نمی‌شود.

## مواردی که این شاخه به‌تنهایی نمی‌بندد

- آزمون واقعی NVDA، VoiceOver و TalkBack؛ CI فقط Chromium و محافظ‌های ایستای HTML/CSS/JS را اجرا می‌کند.
- تصمیم مالک برای مجوزهای حساس cashier/support؛ ماتریس فعلی فقط regression-lock شده است.
- پیاده‌سازی migration/data-plane برای identity مستقل هر reservation؛ سند طراحی و معیار پذیرش تهیه شده، تغییر schema انجام نشده است.
- rotation/revoke credentialهای فعال production؛ دسترسی secret manager و تأیید اپراتور لازم است.
- عکس واقعی گالری، شمارهٔ عمومی و متن نهایی قوانین؛ ورودی مالک لازم است.
- hAP ax³ واقعی، گوشی‌ها/captive portal واقعی، printer driver/کاغذ، VPS/ISP، gateway زنده و remote restore؛ این gateها همچنان Beta هستند.

## تاریخچهٔ اجرا

- شروع کار: ۲۰۲۶-۱۲-۲۷؛ شاخه از SHA پایهٔ بالا ساخته شد.
- Commit روی شاخه: در انتظار.
- PR: در انتظار.
- CI نهایی: در انتظار.
