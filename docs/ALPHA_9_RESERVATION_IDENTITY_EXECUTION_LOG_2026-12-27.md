# گزارش اجرای Alpha 9 — هویت مستقل رزرو

## مشخصات اجرا

- مخزن: `alwaysseezar-dot/WiFiYar`
- شاخه: `alpha_9_reservation_identity_2026_12_27`
- شاخهٔ پایه: `main`
- SHA پایهٔ تأییدشده: `f40dc4191c7dcb0350deb3a8f1112583f0cc23fc`
- دامنه: جداسازی hotspot user، grant، session، usage و device-limit هر رزرو از کیف پول حساب و رزروهای دیگر.
- سیاست: فقط شاخهٔ کاری؛ بدون merge به main، deployment، migration محیط واقعی یا تغییر secret.

## موارد تغییر در این patch

- [آماده‌سازی‌شده] migration 0038 و جدول principal رزرو.
- [آماده‌سازی‌شده] جداسازی query/summary/activation/usage grant در لایهٔ اعتبار.
- [آماده‌سازی‌شده] اتصال portal رزرو به هویت تصادفی و مستقل RouterOS.
- [آماده‌سازی‌شده] reconciliation، counter booking، session tracking و device limit در سطح رزرو.
- [آماده‌سازی‌شده] آزمون‌های fake RouterOS برای دو رزرو از یک حساب و لغو مستقل.
- [آماده‌سازی‌شده] workflow متمرکز Alpha 9 و راهنمای فارسی.
- [در انتظار] اجرای CI روی commit دقیق patch، بررسی نتایج و ثبت SHA نهایی.

## محدودیت‌های خارج از دسترس این patch

- چرخش و ابطال secretهای production و بازرمزگذاری `MASTER_KEY` نیازمند دسترسی مدیر مجاز به secret manager و طرح backup/re-encryption است.
- تصمیم نهایی مجوزهای cashier/support نیازمند تأیید مالک محصول است.
- عکس‌های اصلی، شمارهٔ تماس عمومی و متن مصوب لغو/بازپرداخت و قوانین وب‌سایت باید از مالک دریافت شوند.
- تست screen reader واقعی، MikroTik/hAP ax³، گوشی، درگاه پرداخت زنده، چاپگر فیزیکی، VPS و offsite restore تست عملیاتی/Beta هستند.
- این شاخه merge یا deploy نمی‌شود مگر با دستور صریح مالک.
