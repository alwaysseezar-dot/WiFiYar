# گزارش اجرای تست و اعتبارسنجی شاخه optimization

**تاریخ گزارش:** ۲۰ دسامبر ۲۰۲۶  
**مخزن:** `alwaysseezar-dot/WiFiYar`  
**شاخه:** `optimization`  
**محیط‌های CI:** GitHub Actions، Ubuntu 24.04، Windows Latest و macOS Latest  
**محدوده:** آزمون‌های خودکار نرم‌افزار و بار آزمایشی محلی؛ نه آزمون پذیرش روی زیرساخت واقعی

## جمع‌بندی وضعیت

نسخه از نظر رگرسیون اصلی، تست مرورگر و آزمون‌های اختصاصی occupancy تأییدهای موفق دارد. آزمون بار ۵۰ کاربر PASS است. آزمون اولیهٔ ۱۰۰ کاربر با سرور توسعهٔ Werkzeug معیار latency را رد کرد، اما بررسی نشان داد آن اجرا با سرور عملیاتی همسان نبود. پس از اصلاح بنچمارک برای استفاده از تنظیمات واقعی Gunicorn، آزمون ۱۰۰ کاربر نیز PASS شد (p95 کلی ۰٫۸۶ ثانیه). این نتیجه مربوط به بار آزمایشی محلی با دیتابیس و روتر شبیه‌سازی‌شده است، نه پذیرش روی VPS یا روتر واقعی.

## ماتریس سیستم‌عامل و نسخهٔ Python

| محیط | نوع آزمون | نتیجه | اجرای GitHub Actions |
|---|---|---|---|
| Ubuntu 24.04 / Python 3.11 | مجموعهٔ کامل رگرسیون | PASS | [Run 50621653789](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/50621653789) |
| Ubuntu 24.04 / Python 3.13 | مجموعهٔ کامل رگرسیون | PASS | [Run 50621653789](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/50621653789) |
| Windows Latest / Python 3.12 | Smoke tests | PASS | [Run 50621653789](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/50621653789) |
| macOS Latest / Python 3.12 | مجموعهٔ کامل رگرسیون | PASS | [Run 50621653769](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/50621653769) |
| Ubuntu 24.04 / Python 3.12 | رگرسیون کامل + مرورگر + benchmarkها | رگرسیون و مرورگر و دو benchmark اول PASS؛ occupancy ابتدا به‌علت خطای مسیر import اجرا نشد | [Run 50623004763](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/50623004763) |

در اجرای Python 3.12، مراحل setup، نصب وابستگی‌ها، reflow، compile، مجموعهٔ کامل تست‌های غیرمرورگری، نصب Chromium، تست مرورگر واقعی، benchmark اتصال SQLite و benchmark محدودکنندهٔ نرخ موفق بودند. benchmark اشغال رزرو پیش از اجرای الگوریتم متوقف شد؛ به همین دلیل مراحل بار همان Job اجرا نشدند.

## خطای occupancy و اصلاح آن

**علت خطا:** فایل `tools/benchmark_occupancy.py` هنگام اجرای مستقیم از مسیر `tools/`، ریشهٔ مخزن را در `sys.path` قرار نمی‌داد و Python نمی‌توانست بستهٔ `wifiyar` را import کند. پیام ثبت‌شده:

```text
ModuleNotFoundError: No module named 'wifiyar'
```

این خطا شکست الگوریتم محاسبهٔ اشغال نبود؛ benchmark اصلاً به مرحلهٔ مقایسهٔ الگوریتم‌ها نرسیده بود.

**اصلاح:** افزودن مسیر ریشهٔ پروژه به `sys.path`، مطابق الگوی سایر ابزارهای benchmark.  
**Commit اصلاح:** `467f9136af6aedd5a9496128668071e2f4525fe6`

**اعتبارسنجی متمرکز پس از اصلاح:**

- دستور تست صحت: `python -m unittest tests.test_reservation_occupancy -v`
- نتیجه: ۴ تست موفق.
- دستور benchmark: `python tools/benchmark_occupancy.py --intervals 2500 --slots 64 --repeats 5`
- نتیجهٔ برابری خروجی با الگوریتم مرجع: PASS.
- میانهٔ الگوریتم مرجع: ۶٫۴۷۴ میلی‌ثانیه.
- میانهٔ sweep-line: ۱٫۸۴۰ میلی‌ثانیه.
- نسبت سرعت در همان Runner: ۳٫۵۲ برابر.

[اجرای متمرکز occupancy، Run 50624244432](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/50624244432)

این benchmark مصنوعی و CPU-only است؛ نسبت ۳٫۵۲ برابر، ادعای سرعت انتهابه‌انتهای محصول نیست.

## آزمون بار پورتال

این آزمون‌ها از یک Flask محلی، دادهٔ آزمایشی و MikroTik شبیه‌سازی‌شده استفاده می‌کنند. هیچ حساب واقعی یا روتر فیزیکی در آن‌ها به کار نرفته است.

معیار ابزار بار: نبود پاسخ 5xx یا خطای شبکه، نبود 429 در درخواست‌های وب‌سایت رزرو، و p95 کلی کمتر از ۲ ثانیه.

| سناریو | سرور بنچمارک | p95 کلی | p95 ورود | p95 ثبت‌نام | 5xx / خطای شبکه | 429 | نتیجه |
|---|---|---:|---:|---:|---:|---:|---|
| ۵۰ کاربر هم‌زمان | Werkzeug (اجرای اولیه) | ۱٫۱۷ ثانیه | — | — | ۰ | ۰ | PASS |
| ۱۰۰ کاربر هم‌زمان | Werkzeug (اجرای اولیه) | ۲٫۲۵ ثانیه | ۳٫۱۶ ثانیه | ۳٫۰۲ ثانیه | ۰ | ۰ | FAIL؛ اجرای اولیه با سرور عملیاتی همسان نبود |
| ۱۰۰ کاربر هم‌زمان | Gunicorn با تنظیمات سرویس عملیاتی | ۰٫۸۶ ثانیه | ۰٫۷۹ ثانیه | ۰٫۹۹ ثانیه | ۰ | ۰ | PASS |

**علت اصلاح بنچمارک:** اجرای اولیه از Werkzeug تک‌پردازشی استفاده می‌کرد، درحالی‌که سرویس استقرار در فایل deploy/wifiyar-web.service با Gunicorn، سه worker و هشت thread برای هر worker اجرا می‌شود. نتیجهٔ اولیه برای مقایسه با محیط عملیاتی معتبر نبود. بنچمارک اکنون آرگومان‌های Gunicorn را مستقیماً از فایل سرویس می‌خواند؛ فقط پورت bind و ماژول WSGI را برای اجرای محلی تغییر می‌دهد. هر worker به همان دیتابیس موقت تست متصل می‌شود و MikroTik همچنان شبیه‌سازی‌شده است.

در اجرای اصلاح‌شده، p95 مسیرهای دیگر نیز زیر ۰٫۶ ثانیه بود: home برابر ۰٫۴۳، account برابر ۰٫۳۹، connect برابر ۰٫۵۶، net_state برابر ۰٫۲۳، site_config برابر ۰٫۲۲ و site_day برابر ۰٫۱۹ ثانیه. هیچ پاسخ 5xx، خطای شبکه یا 429 ثبت نشد.

[اجرای اولیهٔ بار ۵۰ و ۱۰۰ کاربر، Run 50624360419](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/50624360419)  
[اجرای اصلاح‌شدهٔ فقط ۱۰۰ کاربر با Gunicorn، Run 50625450120](https://github.com/alwaysseezar-dot/WiFiYar/actions/runs/50625450120)  
[تست قرارداد همسانی آرگومان‌های Gunicorn با سرویس عملیاتی](https://github.com/alwaysseezar-dot/WiFiYar/blob/optimization/.github/portal_benchmark_contract_test.py)

## جداسازی تست از ZIP

- `.github/workflows/optimization-ci.yml` فقط برای تست است و Job ساخت ZIP ندارد.
- `.github/workflows/optimization-package.yml` روند بسته‌بندی مستقلی است؛ ساخت ZIP به‌تنهایی نتیجهٔ تست محسوب نمی‌شود.
- دو workflow متمرکز occupancy و بار پورتال، فقط آزمون‌های باقیماندهٔ مربوط به خود را اجرا می‌کنند.
- triggerهای تست برای تغییرات مستندات و فایل‌های workflow فیلتر شده‌اند؛ تغییرات صرفاً مستنداتی/CI ماتریس قبلی را دوباره اجرا نمی‌کنند.
- خطای آزمون ۱۰۰ کاربر دیگر در CI اصلی با `continue-on-error` پنهان نمی‌شود.

## مواردی که این گزارش تأیید نمی‌کند

این نتایج جایگزین آزمون روی MikroTik واقعی، VPS واقعی، اینترنت عمومی، TLS و دامنهٔ واقعی، درگاه پرداخت واقعی، شبکهٔ کافه یا رفتار در قطع برق نیستند. هیچ استقرار production در این گزارش انجام نشده است.

## وضعیت بستهٔ ZIP

در بررسی Artifacts اجرای قبلی، Artifact بستهٔ منبعی وجود نداشت. workflow بسته‌بندی مستقل به مخزن اضافه شده، اما هنوز به‌طور مستقل اجرا نشده است؛ بنابراین این گزارش ادعای وجود ZIP تأییدشدهٔ CI را مطرح نمی‌کند.
