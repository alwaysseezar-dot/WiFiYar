# API مرکزی `/api/v1`

پاسخ موفق: `{"data": ..., "next_after_id"?}` · خطا: `{"error": {"code","message"}}`.

کدهای خطای رایج: `unauthorized` (۴۰۱)، `forbidden` (۴۰۳)، `not_found` (۴۰۴؛ شامل شناسهٔ عددی بزرگ‌تر از ۹٬۲۲۳٬۳۷۲٬۰۳۶٬۸۵۴٬۷۷۵٬۸۰۷ در آدرس)، `rate_limited` (۴۲۹)، `too_large` (۴۱۳) و `invalid_input` (۴۲۲: فیلدی از نوع اشتباه، مثلاً عدد یا بولین به‌جای متن، یا عددی خارج از محدودهٔ مجاز). ورودی نامعتبر هرگز ۵۰۰ نمی‌دهد؛ `internal_error` (۵۰۰) فقط خطای واقعی سرور است و شناسهٔ درخواست را برای پیگیری در لاگ می‌آورد.

**احراز هویت** (یکی از سه):
1. نشست کارمند: `POST /auth/login` ⇒ کوکی HttpOnly + هدر `X-CSRF-Token` (از `GET /csrf` یا پاسخ login) روی درخواست‌های نوشتنی.
2. **API Key** برای سایت/حسابداری: `Authorization: Bearer wyk_<id>.<secret>` با دامنه‌های (scope) مشخص: `plans:read orders:read orders:write customers:read customers:write reports:read accounting:read accounting:write sessions:read tokens:read health:read`. کلید فقط یک‌بار نمایش داده می‌شود و هش آن ذخیره می‌شود.
3. **توکن مشتری** برای اپ موبایل: `POST /customer/login` ⇒ `Authorization: Bearer <access_token>`.

## ثبت‌نام و ورود حساب مشتری

- ثبت‌نام عمومی: `POST /api/v1/public/register` با بدنهٔ `{ "username": "sara", "name": "Sara", "phone": "0912...", "password": "..." }`؛ `phone` اختیاری است.
- ورود حساب مشتری: `POST /api/v1/customer/login` با `{ "username": "sara", "password": "..." }` و دریافت `access_token` برای هدر `Authorization: Bearer`.
- نام کاربری ۳ تا ۳۲ نویسه، یکتا و بدون حساسیت به بزرگی/کوچکی حروف است؛ حروف فارسی/لاتین، رقم و جداکننده‌های `.`, `_`, `-` پشتیبانی می‌شوند.
- رمز جدید مشتری ۱۲ تا ۱۲۸ نویسه است؛ اجبار ترکیب حروف/عدد/نماد وجود ندارد، اما گذرواژه‌های رایج و بسیار ساده رد می‌شوند. هش با scrypt نگه‌داری می‌شود.
- حساب قدیمی که هنوز نام کاربری نگرفته است، تا زمان انتخاب نام کاربری می‌تواند با شمارهٔ ثبت‌شده و رمز قبلی وارد شود. پس از تعیین نام کاربری، شناسهٔ ورود آن حساب نام کاربری است.
- شمارهٔ تماس برای ثبت‌نام عمومی اختیاری و صرفاً اطلاعات تماس است؛ جریان خرید و رزرو مهمان همچنان بدون ساخت حساب وجود دارد.
- توکن Bearer مشتری از ورود username/password صادر می‌شود. نشست مرورگر ساخته‌شده با شماره + کد رزرو مجوز `/api/v1/customer/*` یا `/api/v1/me` نیست و با `403 reservation_scope` رد می‌شود؛ برای API حساب مشتری، ورود رمزدار لازم است. این محدودیت در کد فعلی `main` اعمال شده و regressionهای `tests/test_reservation_internet.py` و `tests/test_security_review.py` آن را پوشش می‌دهند.

| مسیر | مجوز کارمند / scope |
|---|---|
| `GET /public/plans` | عمومی |
| `GET/POST/PATCH /plans`, `POST /discounts` | `plans.view/manage`, `discounts.manage` / `plans:read` |
| `GET/POST /customers`, `GET /customers/{id}`, `POST /customers/{id}/status|credit|kick|password` | `customers.*`, `credit.adjust`, `sessions.kick`, `customers.reset_password` |
| `GET /sessions`, `POST /devices/{id}/block` | `sessions.view`, `devices.manage` |
| `POST /sales` (**هدر `Idempotency-Key` اجباری**؛ برای توکن: `redeem_days` اختیاری) | `sales.create` / `orders:write` |
| `GET /orders?after_id=&limit=&status=&channel=`, `GET /orders/{id}`, `POST /orders/{id}/correct` (بدنه: `reason`، و `new_plan_id` برای مشتری بدون حساب؛ ۴۲۲ اگر استفاده شده باشد) | `sales.view`, `sales.correct` |
| `GET /order-refunds?status=due`، `POST /order-refunds/{id}/done` (بدنه: `{"method": "gateway"\|"cash"\|"pos"\|"transfer"}`؛ ۴۲۲ برای روش ناشناخته، ۴۰۹ اگر آن برگشت وجه منتظر نباشد) | `sales.refund` (دامنه: `accounting:read` / `accounting:write`) |
| `GET /tokens`, `POST /tokens/{id}/revoke` | `tokens.view/revoke` |
| `GET /reports/sales|usage|liability?start=YYYY-MM-DD&end=` | `reports.view` / `reports:read` |
| `GET /accounting/journal?after_id=` · `/trial-balance` · `/chart` | `accounting.view` / `accounting:read` |
| `POST/GET /webhooks` | `webhooks.manage` |
| `GET/POST /routers`, `POST /routers/{id}/test|sync` | `routers.view/manage` (رمز هرگز برگردانده نمی‌شود) |
| `GET /health`, `GET /audit`, `GET /audit/verify` | `health.view`, `audit.view` |
| `POST/GET/DELETE /api-keys`, `GET/POST /staff`, `POST/GET /backups` | فقط owner |
| `GET /customer/credit`, `POST /customer/redeem`, `POST /customer/orders` | توکن مشتری |
| `POST /customer/logout` | توکن مشتری (همان نشست را در سرور باطل می‌کند؛ دستگاه‌های دیگر می‌مانند) |

## اتصال به نرم‌افزار حسابداری
* **Pull (بدون از دست رفتن رویداد):** `GET /accounting/journal?after_id=<آخرین next_after_id>` — دفتر روزنامهٔ دوطرفه، غیرقابل ویرایش (تریگر دیتابیس)، هر تراکنش متوازن. نمودار حساب‌ها: `/accounting/chart` (۱۱۰۰ نقد، ۱۱۱۰ کارتخوان، ۱۱۲۰ کارت‌به‌کارت، ۱۲۰۰ درگاه، ۴۰۰۰ فروش، ۴۰۹۰ تخفیف، ۴۱۰۰ بازگشت فروش).
* **Push:** `POST /webhooks` ⇒ رویدادهای `order.paid`، `order.refunded` (فیلد `status`: `due` یا `done`)، `order.refund_done`، `health.changed` با امضای `X-WifiYar-Signature: t=<ts>,v1=HMAC_SHA256(secret, "<ts>.<body>")`، تلاش مجدد با backoff نمایی، حداکثر ۱۰ بار.

## بررسی ورودی‌ها
- شیء یا فهرست در فیلد متنی: `422 invalid_input`.
- `POST /api-keys`: `name` متن غیرخالی؛ `scopes` فهرستی از متن؛ `per_minute` عدد صحیح ۱ به بالا؛ `expires_at` اختیاری، ISO 8601 همراه منطقهٔ زمانی (مثلاً `2027-01-31T23:59:59Z`).
- `PUT /settings`: کلید روشن/خاموش فقط `true/false/0/1/yes/no/on/off`؛ عدد بدون کسر؛ متن فقط متن.
- `GET /public/quote`: رد به‌خاطر قانون رزرو، پاسخ ۲۰۰ با `valid=false` و `reason` است.
- `POST /customer/logout`: هم توکن Bearer و هم نشست کوکی را روی سرور می‌بندد (نشست کوکی به `X-CSRF-Token` نیاز دارد).
