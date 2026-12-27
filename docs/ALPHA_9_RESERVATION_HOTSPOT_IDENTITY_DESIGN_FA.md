# طراحی جداسازی هویت اینترنت برای هر رزرو — Alpha 9

تاریخ: ۲۰۲۶-۱۲-۲۷  
وضعیت: محدودیت شناسایی‌شده و طراحی پیشنهادی؛ هنوز در data-plane پیاده‌سازی نشده است.

## وضعیت فعلی

نشست ورود با کد رزرو در لایهٔ پورتال به یک رزرو مشخص محدود شده است. این کار جلوی دسترسی session رزرو به حساب کامل مشتری را می‌گیرد؛ اما به‌تنهایی هویت مستقل شبکه ایجاد نمی‌کند:

- RouterOS hotspot username هنوز از حساب مشتری ساخته می‌شود.
- اتصال دستگاه از مسیر \`network.connect_device\` اعتبار را با \`credits.usable_grants(account_id, branch_id)\` می‌گیرد.
- grantها و تخصیص مصرف همچنان در سطح حساب مشتری تجمیع می‌شوند.
- بنابراین رزروهای متعدد یک مشتری، نشست‌های دستگاه و اعتبار اینترنت هنوز principal مستقل برای هر booking ندارند.

این محدودیت را نباید با افزودن یک شرط به صفحهٔ portal برطرف‌شده تلقی کرد.

## مدل پیشنهادی

### ۱. هویت رزرو

برای هر رزرو اینترنت‌دار، یک \`reservation_principal\` پایدار و یکتا ایجاد شود که به \`reservation_id\`، حساب مالک، router و branch مربوط باشد. شناسهٔ RouterOS باید مستقل و غیرقابل‌حدس باشد؛ از نام کاربری مشتری یا کد عمومی رزرو مستقیماً استفاده نشود.

اعتبار ورود RouterOS باید تصادفی و قوی باشد. اگر adapter به رمز برای authenticate نیاز دارد، فقط نسخهٔ رمزگذاری‌شده با سازوکار موجود secret-store نگه‌داری شود؛ رمز خام نباید وارد audit، log، API عمومی یا ticket چاپی شود.

### ۲. انتساب grant

- grantهای رزروی باید \`reservation_id\` داشته باشند؛ grantهای قدیمی با \`reservation_id=NULL\` رفتار فعلی account-scoped خود را حفظ کنند.
- تابع فعلی \`usable_grants(account_id)\` فقط grantهای عادی حساب را برگرداند.
- تابع جداگانه مانند \`usable_grants_for_reservation(reservation_id)\` فقط grantهای همان رزرو را انتخاب کند.
- اعتبار رزرو در جمع ماندهٔ حساب، خریدهای عادی و سایر رزروها وارد نشود؛ همچنان در دفتر حسابداری به مالک واقعی account وصل بماند.

### ۳. RouterOS و نشست دستگاه

- هر principal رزرو یک RouterOS hotspot identity مستقل داشته باشد.
- \`router_accounts\`، sessionها و ردیف‌های usage بتوانند \`reservation_id\` و principal مربوط را ثبت کنند.
- reconciliation مصرف را به grant همان principal تخصیص دهد؛ در صورت نبودن mapping نباید به grantهای حساب fallback کند.
- یک مشتری می‌تواند دو رزرو هم‌پوشان/غیرهم‌پوشان داشته باشد، بدون اینکه identity یا allowance یکی دیگری را باز کند.
- identity رزرو بعد از پایان/لغو/رد رزرو revoke و از router پاک‌سازی شود؛ تاریخچهٔ DB و دفتر مالی باقی بماند.

### ۴. سازگاری و مهاجرت

- migration افزایشی و nullable باشد؛ دادهٔ حساب‌ها، grantهای خریداری‌شدهٔ قدیمی و نشست‌های قدیمی بازنویسی معنایی نشوند.
- هیچ grant موجودی به رزرو نسبت داده نشود مگر با رابطهٔ معتبر و قابل‌ردیابی.
- rollback migration نباید اطلاعات مالی/usage را حذف کند.
- اگر RouterOS موقتاً در دسترس نیست، revoke/sync باید retry شود؛ DB باید principal لغوشده را فوراً غیرمجاز بداند تا reconnect ممکن نباشد.

## آزمون‌های پذیرش لازم

1. یک حساب، دو رزرو و دو principal مجزا؛ RouterOS username و grant pool مستقل باشند.
2. کد رزرو A هیچ session، grant، quota یا usage رزرو B را نبیند.
3. grant رزرو از اتصال عادی account-scoped قابل‌مصرف نباشد و برعکس.
4. اتصال مجدد، reboot روتر، تغییر IP/MAC، دو دستگاه و device limit در سطح policy صحیح آزمایش شوند.
5. شروع، پایان، cancel، reject، no-show، reschedule و refund رفتار principal را بدون مصرف اعتبار اشتباه کنترل کنند.
6. تعلیق حساب، تغییر branch/router و قطع موقت API با retry/reconciliation سازگار باشند.
7. دو درخواست هم‌زمان برای ایجاد principal یا مصرف grant نتیجهٔ idempotent داشته باشند.
8. آزمون کامل با RouterOS fake و سپس CHR مجازی؛ آزمون hAP ax³ واقعی در Beta باقی بماند.

## فایل‌ها و مرز تغییر

کدهای مرتبط: \`wifiyar/web/portal.py\`، \`wifiyar/network.py\`، \`wifiyar/reconcile.py\`، \`wifiyar/services/credits.py\`، schemaهای account/session/router/usage/grant و \`tests/test_reservation_internet.py\`.

**توصیه:** این کار به‌صورت یک feature مستقل با migration، مسیر dual-read کنترل‌شده، تست grant isolation و reconciliation تحویل شود؛ تغییر ناقص فقط در portal خطرناک است.
