# راهنمای برنامه‌نویس سایت: اتصال سایت/اپ به وای‌فای‌یار

اصل: **نرم‌افزار یگانه منبع حقیقت است.** مشتری، قیمت، سیاست، رزرو و بدهی فقط اینجا ذخیره می‌شوند؛ سایت یک «نمای» روی همین API است و دیتابیس جداگانه برای این داده‌ها لازم ندارد.

## ۱) کلید API
مالک در پنل (یا `POST /api/v1/api-keys`) کلیدی با دامنه‌های لازم می‌سازد و **فقط یک‌بار** می‌بیند. کلید را فقط در Backend سایت نگه دارید، نه در جاوااسکریپت مرورگر.
`Authorization: Bearer wyk_...`

| کار | دامنه (scope) |
|---|---|
| ثبت‌نام/یافتن مشتری | `customers:write` |
| رزرو برای مشتری، مشاهده و تأیید | `reservations:write` / `reservations:read` |
| تغییر قیمت بسته‌ها | `plans:write` |
| خواندن/تغییر سیاست‌ها | `settings:read` / `settings:write` |
| بدهی/خرید کافه | `tab:read` / `tab:write` |
| حسابداری | `accounting:read` / `accounting:write` |
| منو، میز و اتاق | `menu:write`، `resources:write` |

## ۲) نمایش قیمت‌ها و قوانین (عمومی، بدون کلید)
`GET /api/v1/public/config` ⇒ `{version, currency, timezone, policies, plans, resources, menu}`
* پاسخ هدر `ETag` دارد. درخواست بعدی را با `If-None-Match: "<version>"` بفرستید؛ اگر چیزی عوض نشده باشد `304` می‌گیرید.
* `version` با **هر** تغییر قیمت/منو/میز/سیاست بالا می‌رود (حتی تغییر مستقیم دیتابیس؛ تریگر دیتابیس این را تضمین می‌کند). پس نمایش سایت و پنل هیچ‌وقت ناهماهنگ نمی‌ماند.
* برای اطلاع فوری: Webhook با رویداد `config.changed` (`POST /api/v1/webhooks`) و سپس دوباره `public/config` را بگیرید.

## ۳) حساب مشتری (یک نفر = یک حساب در همه‌جا)
```
POST /api/v1/customers/register      (کلید با customers:write)
{"name":"سارا","phone":"09121234567","ext_ref":"id-در-سایت"}   → 201 ساخته شد / 200 از قبل بود
```
* این مسیر مدیریتی برای اتصال سامانهٔ مورداعتماد است؛ حساب را بر اساس شمارهٔ تماس پیدا/ایجاد می‌کند و **رمز عبور موجود را هرگز بازنویسی نمی‌کند**. برای ثبت‌نام مستقیم مشتری از `/public/register` استفاده کنید.
* حساب مشتری برای ورود مستقیم با نام کاربری و رمز عبور کار می‌کند: `POST /api/v1/customer/login {"username","password"}` ⇒ `access_token` (Bearer). در حساب‌های قدیمی، شمارهٔ موبایل به‌عنوان شناسهٔ موقت ورود پذیرفته می‌شود تا مشتری نام کاربری انتخاب کند.
* ثبت‌نام عمومی: `POST /api/v1/public/register {"username","name","phone"?, "password"}`. نام کاربری یکتا و ۳ تا ۳۲ نویسه است؛ حروف فارسی/لاتین، عدد، نقطه، خط تیره و زیرخط پذیرفته می‌شود. شمارهٔ تلفن اختیاری و فقط راه تماس است.
* رمز مشتری حداقل ۱۲ و حداکثر ۱۲۸ نویسه است؛ الزام اجباری برای حروف بزرگ/کوچک، عدد یا نماد ندارد. گذرواژه‌های رایج و بسیار ساده رد می‌شوند. هش رمز با scrypt ذخیره می‌شود.
* ورود سایت/پورتال از `username + password` استفاده می‌کند. حساب‌های قدیمی بدون نام کاربری تا زمان مهاجرت داوطلبانه می‌توانند با شمارهٔ قبلی و رمز فعلی وارد شوند؛ سپس از صفحهٔ حساب نام کاربری را انتخاب کنند.
* این سیاست در PR #30 در ۲۰۲۶-۱۲-۲۷ به `main` ادغام شده است (SHA: `b0f36d8f8b293de170318b8863014cebd9cda6bb`؛ شناسهٔ برنامه همچنان `alpha-7.2.0` است).
* **هشدار امنیتی مستقل در `main`:** ورود شماره + کد رزرو، در PR #30 اصلاح نشد و در baseline فعلی `main` همچنان باید تا ادغام اصلاح امنیتی، دسترسی محدود به همان رزرو فرض نشود. شاخهٔ پیشنهادی `security/reservation-code-scope-2026-12-27` نشست مرورگر را به همان رزرو محدود می‌کند، اما تا ادغام PR مربوط، این رفتار در `main` فعال نیست. این تغییر، هویت و تجمیع اعتبار در RouterOS را از حساب مشتری جدا نمی‌کند؛ جداسازی کامل بسته‌های اینترنتی دیگر همان حساب نیازمند طراحی مستقل شبکه و آزمون روتر واقعی است.
پس از دریافت `access_token`، در هدر `Authorization: Bearer` بفرستید و از این مسیرها استفاده کنید:
`GET /customer/credit` (اعتبار اینترنت + `balance_due`)، `GET /customer/tab`، `GET/POST /customer/reservations`، `POST /customer/reservations/{public_id}/cancel`، `POST /customer/orders` (خرید آنلاین بسته) و `POST /customer/redeem` (توکن).

## ۴) رزرو
1. `GET /api/v1/public/availability?resource_id=1&date=2026-11-05` ⇒ برای هر بازه تعداد جای خالی.
2. `POST /api/v1/customer/reservations` با هدر **`Idempotency-Key`** (توصیه می‌شود)
```
{"resource_id":1,"start":"2026-11-05T10:00","hours":2,"people":1,"note":"..."}
```
`start` به وقت محلی کافه است (یا ISO با offset). وضعیت اولیه `pending` (یا `confirmed` اگر سیاست «تأیید خودکار» روشن باشد).
3. صندوقدار فوراً در **تلگرام** پیام با دکمه‌های ✅/❌ می‌گیرد (یا از پنل)؛ سایت وضعیت را با `GET /customer/reservations` می‌خواند یا Webhook `reservation.status_changed`.
4. خطاها `422` با پیام فارسی قابل نمایش‌اند («ظرفیت کافی ندارد»، «خارج از ساعت کاری»...).
* ظرفیت **بازه‌به‌بازه** و داخل یک تراکنش بررسی می‌شود؛ دو مشتریِ همزمان هرگز یک جای آخر را نمی‌گیرند.
* هزینه هنگام «ورود مشتری» روی حساب او (بدهی) ثبت و در صندوق دریافت می‌شود. جریمهٔ لغو دیرهنگام/عدم حضور طبق سیاست‌ها خودکار ثبت می‌شود.

## ۵) تغییر قیمت و سیاست از سایت (توسط مدیر)
* `PATCH /api/v1/plans/{id}` `{"price": 18000}` (دامنه `plans:write`) · `POST /plans`.
* `PUT /api/v1/settings` `{"cancel_late_fee_percent": 25, "open_time": "09:00"}` (دامنه `settings:write`) — همه یا هیچ؛ مقدار نامعتبر `422` می‌دهد و چیزی ذخیره نمی‌شود.
* خرید قبلی مشتری‌ها با قیمت زمان خرید می‌ماند (Snapshot)؛ تغییرات فقط برای آینده است.
* مدیر همین مقادیر را در پنل «تنظیمات»/«بسته‌ها»/«منو»/«منابع» ویرایش می‌کند؛ هر دو مسیر یک جدول را می‌نویسند.

## ۶) حسابداری
1. **اتصال حساب‌ها:** برای هر مشتری شناسهٔ نرم‌افزار حسابداری را ثبت کنید: `PUT /api/v1/links/{system}/customer/{id}` `{"ref":"C-1001"}`؛ جستجو: `GET /links/{system}/customer?ref=C-1001`. (ref در هر سیستم یکتاست؛ `409` اگر برای مشتری دیگر ثبت شده باشد.)
2. **دریافت اسناد:** `GET /api/v1/accounting/journal?after_id=N` — دفتر روزنامهٔ متوازن (فروش اینترنت، فروش کافه ۴۰۱۰، رزرو ۴۰۲۰، دریافت‌ها، برگشت‌ها، بدهی مشتریان ۱۳۰۰). `GET /accounting/chart` سرفصل‌ها.
3. **تأیید دریافت:** پس از ثبت در حسابداری `POST /accounting/ack {"system":"x","up_to_id":N}` (فقط به جلو می‌رود).
4. **مغایرت‌گیری:** `GET /accounting/reconcile?system=x` ⇒ `customers_unlinked`، `debtors_unlinked`، `journal_unacked`، `receivables_total`، `receivables_match_ledger`، `balanced`. هدف: همه صفر/true.
5. بدهکاران: `GET /api/v1/receivables`.
* برای اتصال به یک نرم‌افزار حسابداری مشخص (مثل همکاران‌سیستم، هلو، سپیدار، حسابفا) یک «مبدل» کوچک لازم است که این API را به API/فایل همان نرم‌افزار ترجمه کند؛ ساختار آن آماده است ولی مبدل خاص هر نرم‌افزار نوشته نشده است.

## ۷) قواعد عمومی
خطا: `{"error":{"code","message"}}` · پول: عدد صحیح (تومان) · زمان‌ها UTC با پسوند `Z` (به‌جز ورودی `start` که محلی هم می‌پذیرد) · تکرار امن: هدر `Idempotency-Key` · محدودیت نرخ: `429`.


## ۸) سایت بدون Backend (مثل سایت استاتیک کافه پای) — API عمومی مهمان
اگر سایت فقط HTML/JS است، کلید API را **نباید** در آن گذاشت. این مسیرها بدون کلید و بدون لاگین کار می‌کنند و برای همین محدودیت دارند:
| مسیر | کار |
|---|---|
| `GET /public/config` | فضاها (با `code`، قیمت پایه، `peak_price_per_hour`، `peak_from/to`، `whole_only`، `needs_approval`)، قوانین، بسته‌ها، منو. `ETag` دارد. |
| `GET /public/quote?resource=r1&start=2026-11-05T18:00&minutes=120&people=2` | **مبلغ را سرور حساب می‌کند** (ساعت شلوغ هر فضا بازه‌به‌بازه) + معتبر بودن + آزاد بودن + دلیل خطا. هرگز در سایت قیمت را دوباره پیاده نکنید. |
| `GET /public/availability?resource=r1&date=YYYY-MM-DD` | جای خالی هر بازه |
| `GET /public/availability/summary?date=YYYY-MM-DD` | وضعیت همهٔ فضاها برای رنگ‌کردن نقشه (`free/partial/full`) |
| `POST /public/reservations` | درخواست رزرو مهمان: `{name, phone, resource, start, minutes\|hours, people, note, website:""}` ← همیشه `pending` |
| `GET /public/reservations/{public_id}?phone=...` | پیگیری (کد + شماره لازم است) |
| `POST /public/reservations/{public_id}/cancel` `{phone}` | لغو |
* `resource` می‌تواند شناسهٔ عددی یا `code` پایدار فضا باشد (`r1`…`event`)؛ در پنل ▸ «اتاق‌ها و میزها» ▸ «اتصال به سایت» تعیین می‌شود.
* **CORS:** فقط Originهای فهرست `SITE_ORIGINS` (در `.env` سرور کافه) اجازه دارند؛ بقیهٔ API خصوصی هرگز CORS نمی‌گیرد.
* **ضدسوءاستفاده:** فیلد مخفی `website` باید خالی باشد؛ سقف ۶۰ درخواست/ساعت برای هر IP؛ ۴ درخواست موفق/ساعت و ۳ درخواست باز برای هر شماره؛ خطای ورودی هیچ‌کس را قفل نمی‌کند. هدر `Idempotency-Key` برای تکرار امن.
* **هشدار:** شمارهٔ تماس تأیید نمی‌شود (بدون OTP). برای همین رزرو مهمان قطعی نمی‌شود مگر با تأیید صندوقدار.


## ۹) صفحهٔ تقویم (رزرو سینمایی) و پرداخت آنلاین
| مسیر | کار |
|---|---|
| `GET /public/day?date=YYYY-MM-DD` | **یک فراخوانی برای کل صفحه:** همهٔ فضاها (با `map_x/map_y` برای پین‌ها) و هر نیم‌ساعت: `state` (`free/taken/past`)، `rate` (نرخ ساعتی با قانون‌های قیمت)، `price` (قیمت همان بازه)، `rule` (نام قانون اعمال‌شده). |
| `POST /public/reservations` | همان قبلی + `return_url` (باید با یکی از `SITE_ORIGINS` شروع شود). پاسخ: `payment: {required, url, amount, pay_by}`؛ اگر `required` بود مرورگر را به `url` بفرستید. |
| `POST /public/reservations/{id}/pay` `{phone, return_url}` | پرداخت مجدد (پرداخت ناتمام یا پیش‌پرداخت اختیاری) |
| `GET /public/reservations/{id}?phone=` | وضعیت + `paid_amount`، `awaiting_payment`، `can_pay`، `amount_due` |
| `POST /public/register` / `POST /public/login` | ثبت‌نام با نام کاربری یکتا و رمز عبور / ورود با `username + password` ← `access_token`. تلفن در ثبت‌نام اختیاری است؛ حساب‌های قدیمی تا زمان انتخاب نام کاربری می‌توانند با شمارهٔ قبلی وارد شوند. سپس `Authorization: Bearer` برای `/customer/*` (CORS برای `SITE_ORIGINS` فعال است). |
| `/customer/reservations` (GET/POST)، `/customer/reservations/{id}/pay`، `/cancel`، `/customer/credit` | رزروها، پرداخت، لغو، اعتبار اینترنت و بدهی کافه |
* **بازگشت از بانک:** Callback به سرور کافه می‌آید و مرورگر با `303` به `return_url?rsv=<public_id>&result=success|failed|pending` برمی‌گردد.
* **سیاست‌ها (`/public/config` ▸ `policies`):** `prepay_mode` (۰/۱/۲)، `deposit_percent`، `pay_hold_minutes`؛ `payments_enabled` نشان می‌دهد درگاه تنظیم است. بدون درگاه هرگز پرداخت اجباری نمی‌شود.
* **قیمت‌گذاری شناور برای سایت‌ساز:** `GET /public/config` ▸ `price_rules` فهرست قانون‌ها را به‌صورت جمله‌های فارسی می‌دهد؛ مبلغ نهایی را فقط از `/public/quote` یا `/public/day` بگیرید. مدیریت قانون‌ها با کلید `resources:write`: `GET/POST /price-rules`، `PATCH/DELETE /price-rules/{id}`، و `GET /price-preview` (چرا این مبلغ؟).
* **برگشت وجه:** `GET /reservation-refunds?status=due` و `POST /reservation-refunds/{id}/done` (نیاز به دسترسی بازپرداخت).
