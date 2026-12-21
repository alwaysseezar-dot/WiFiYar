# alpha-1.5 — کامنت‌گذاری بقیهٔ کد (بدون تغییر رفتار)

نسخهٔ پایه: alpha-1. این نسخه **هیچ رفتاری را عوض نمی‌کند**؛ فقط docstring/کامنت انگلیسی اضافه شده و نسخه `alpha-1.5` شده است.

## چه شد
- **۲۶۵ docstring تازه**؛ حالا **هر ۸۲۲ تابع** و هر ۵۷ ماژول `wifiyar/` docstring دارد (در alpha-1: ۵۵۷ از ۸۲۲).
- بخش‌های تازه‌مستندشده: `services/` (accounts، shifts، food، seats، reservations، reports، pricing، plans، wallet، credits، tab، orders، network، guest، prepay، rsv_internet، events)، `routeros/` (api، adapter)، `sync/` (queue، reconcile)، `worker`، `telegram`، `selftest`، `settings`، `health`، `backup`، `routers`، `cli`، `config`، `webhooks`، `alerts`، `preflight`، `rbac`، `secrets_store`.
- هر یک از ۹ فایل JS استاتیک پنل یک خط کامنت سرفایل دارد (صفحه‌ای که به آن مربوط است و کارش). سایت رزرو و `app.css` از قبل سرفایل داشتند.
- تست محافظ `FULLY_DOCUMENTED` حالا کل بستهٔ `wifiyar` را می‌پوشاند: تابع بدون docstring دیگر از تست رد نمی‌شود.
- اثبات «فقط کامنت»: `tools/verify_comment_only.py` روی ۱۲۵ فایل `.py` فقط دو تفاوت می‌بیند: مقدار `__version__` و فهرست الگوهای تست محافظ. باقی کد یکسان است.

## تست‌های مرورگری
Playwright (۱.۶۳) و Chromium در محیط کار هست. `python tools/run_tests.py --all browser` اجرا شد: ۲۰ تست در ۲ فایل (`test_portal_browser`، `test_site_browser`) پاس شد و هیچ‌کدام skip نشد. جمله‌های کهنه‌ای که می‌گفتند این تست‌ها اجرا نشدند یا مرورگر نیست (`docs/SECURITY_REVIEW_FA.md`، `tools/run_tests.py`، `CHANGELOG_V5_8_2_FA.md`) اصلاح شدند؛ این اصلاح فقط متن است و کدی عوض نشد.

## نقشهٔ راه
`ALPHA_ROADMAP_FA.md` در ریشهٔ پروژه اضافه شد (مرجع اصلی آلفا ۱ تا ۱۰)؛ بخش نقشهٔ `docs/ALPHA_PLAN_FA.md` به آن اشاره می‌کند.

## نکته‌هایی که هنگام کامنت‌گذاری دیده شد (بدون تغییر)
- در `services/seats.py::start` هشدار اشغال‌بودن یک اتاق/میز با گزینهٔ «با وجود هشدار ثبت کن» (`force`) قابل رد شدن است. قاعدهٔ «هر اتاق فقط یک گروه» طبق `docs/ALPHA_PLAN_FA.md` باید در آلفای ۶ بررسی شود که برای صندوقدار سخت‌گیرانه باشد یا نه. رزرو آنلاین از قبل اتاق‌های «کامل‌اشغال» را با هر رزرو پر می‌شمارد.
- کمک‌تابع‌های تکراری: `_gateway_origin` (در `web/portal.py` و `web/order.py`)، `_tz`، `_clean`، `_bs`، `_int`.

## هنوز مانده (آلفای ۲)
کامنت‌های «چرا» برای بخش‌های حساس، کامنت قالب‌های Jinja، نقشهٔ کد برای برنامه‌نویس و اصلاح مستندات کهنه.
