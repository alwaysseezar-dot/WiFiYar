# دروازهٔ پذیرش شبیه‌سازی سخت‌افزار و زیرساخت — Alpha

## هدف و تصمیم نسخه‌بندی

در Alpha، هدف پذیرش **رفتار نرم‌افزار در برابر دستگاه‌ها و سرویس‌های شبیه‌سازی‌شده** است. دسترسی به روتر، VPS، درگاه پرداخت، چاپگر یا ISP فیزیکی برای عبور از gate آلفا لازم نیست. تمام پذیرش فیزیکی به برنامهٔ Beta منتقل شده است.

این تصمیم ادعای سازگاری کامل با سخت‌افزار واقعی نیست. شبیه‌سازها قرارداد پروتکل و رفتارهای کلیدی را در محیط کنترل‌شده می‌آزمایند؛ تفاوت firmware، RF/Wi-Fi، captive portal سیستم‌عامل، driver چاپگر، رفتار بیرونی بانک و کیفیت شبکه باید در Beta بررسی شود.

## ماتریس شبیه‌سازی Alpha

| حوزه | شبیه‌ساز و مسیر واقعی آزموده‌شده | پوشش لازم در CI | محدودیت |
|---|---|---|---|
| MikroTik / RouterOS | `tests/support/fake_routeros.py`؛ سرور TCP محلی با framing پروتکل باینری RouterOS API و hotspot semantics | اتصال/ورود، TLS و fingerprint، مدیریت user/profile، limit-uptime، limit-bytes، rate profile، shared-users، counters، قطع و reconnect، reboot، outage، recovery و idempotency | جایگزین firmware واقعی، radio، RF، DHCP/DNS شبکهٔ واقعی یا captive portal گوشی نیست |
| پرداخت / Zarinpal | `tests/support/fake_zarinpal.py`؛ HTTP server محلی با ساختار request/verify/unVerified نسخهٔ v4 و hookهای خطا/timeout | درخواست و verify، callback replay، concurrency، مبلغ نامنطبق، پاسخ قطعی/مبهم، دیررسیدن پرداخت، retry/backoff و reconciliation | اتصال واقعی merchant، redirect بیرونی، بانک، شبکهٔ پرداخت و تسویه را ثابت نمی‌کند |
| چاپگر | Playwright/Chromium؛ صفحهٔ label، iframe هم‌مبدأ و `window.print` | صفحه به‌تنهایی چاپ نشود؛ با اقدام درست print فراخوانی شود؛ محتوا و رفتار browser-test معتبر بماند | driver ویندوز، spooler، مدل چاپگر، عرض کاغذ، برش و تمام‌شدن کاغذ را ثابت نمی‌کند |
| VPS / سرویس‌ها | تست‌های `web_supervisor`، `web_liveness`، `web_watchdog` و `worker_systemd_progress` | liveness/readiness، stale heartbeat، restart signaling، grace period، retry و recovery | بوت واقعی VPS، systemd روی میزبان نهایی، firewall و پایش بیرونی را ثابت نمی‌کند |
| خطاهای زیرساخت | `tests.beta_simulation.test_infrastructure_simulations` | DNS/TCP قطع و وصل، پاسخ نامعلوم پرداخت، remote-copy stand-in، ENOSPC، فشار bounded RAM/CPU، certificate policy، backoff، clock skew و هم‌زمانی HTTP | fault model کنترل‌شده است و outage واقعی اینترنت یا cloud را اثبات نمی‌کند |
| Backup / restore | `tests/test_backup_restore.py` و `TestMigrationsBackupRestore` در `tests/test_units.py` | restore به DB مستقل، safety backup، integrity، audit-chain و رد فایل tamper شده | هر دو DB روی runner هستند؛ مقصد بیرونی و ماشین دوم نیست |
| بار و چندکاربر | `tools/benchmark_portal.py` در workflow عملیاتی Alpha 8 | ۷۰ کلاینت مجازی با یک source IP، ثبت p95، خطای 5xx و 429 | ۷۰ گوشی یا ۷۰ ایستگاه Wi-Fi فیزیکی نیست |

## فرمان‌های اجرا

### RouterOS و مسیر hotspot

```bash
python -m unittest -v \
  tests.test_units.TestRouterOSClient \
  tests.test_routeros_limits \
  tests.test_router_update \
  tests.test_selftest \
  tests.test_selftest_alpha7 \
  tests.test_selftest_vps \
  tests.test_waiting_connect \
  tests.test_guest_internet \
  tests.test_e2e_journeys.TestCashierTokenJourney \
  tests.test_e2e_journeys.TestLimits \
  tests.test_e2e_journeys.TestRouterResilience
```

### Payment gateway

```bash
python -m unittest -v \
  tests.test_payment_hardening \
  tests.test_edge_case_regressions \
  tests.test_payment_verify_codes \
  tests.test_live_payment_reuse \
  tests.test_reservation_payment \
  tests.test_e2e_journeys.TestOnlinePayment \
  tests.test_e2e_journeys.TestRefundAndAccounting
```

### Infrastructure و recovery

```bash
python -m unittest -v \
  tests.test_backup_restore \
  tests.test_units.TestMigrationsBackupRestore \
  tests.beta_simulation.test_infrastructure_simulations \
  tests.test_web_liveness \
  tests.test_web_supervisor \
  tests.test_web_watchdog \
  tests.test_worker_systemd_progress
```

### Browser print

```bash
python -m pip install -r requirements-lock.txt
python -m pip install playwright==1.66.1
python -m playwright install --with-deps chromium
python -m unittest -v \
  tests.test_portal_browser.TestPortalPagesInBrowser.test_label_page_prints_itself_only_when_asked \
  tests.test_portal_browser.TestPortalPagesInBrowser.test_portal_and_staff_shells_have_accessible_landmarks_and_labels \
  tests.test_site_browser.TestSiteInBrowser.test_skip_link_jalali_group_and_booking_dialog_keyboard_focus \
  tests.test_site_browser.TestSiteInBrowser.test_public_layout_stays_within_phone_tablet_and_desktop_widths

python -m unittest -v tests.test_accessibility_audit
```

همین گروه‌ها در workflow اختصاصی `.github/workflows/alpha8-simulated-hardware.yml` به‌صورت jobهای مستقل اجرا می‌شوند. Workflow عملیاتی Alpha 8 نیز تست‌های responsive، POS، screenshot و benchmark هفتاد کلاینت را اجرا می‌کند.

## دسترس‌پذیری و اسکن credentialهای تاریخی

- ممیزی ایستای RTL/ARIA/label/contrast: \`tests.test_accessibility_audit\`.
- سناریوهای keyboard/focus و عرض‌های سایت/پورتال در Chromium: تست‌های تازهٔ \`tests.test_site_browser\` و \`tests.test_portal_browser\`.
- اسکن ZIPهای قابل‌دسترسی در Git history: \`python tools/audit_historical_archives.py --strict\`. این job به checkout کامل Git history نیاز دارد و فقط مسیر archive/member و نوع finding را گزارش می‌کند؛ مقدار secret چاپ نمی‌شود.
- محافظ production: \`SECRET_KEY\` با پیشوند \`dev-\` رد می‌شود. هیچ‌یک از این تست‌ها جایگزین rotation کلیدهای فعال یا آزمون واقعی screen reader نیست.

## معیار عبور Alpha

1. تمام jobهای RouterOS، Payment، Infrastructure/Recovery و Browser/Printer در workflow شبیه‌سازی موفق باشند.
2. workflow عملیاتی Alpha 8، branch guard و focused recovery/self-test روی همان SHA موفق باشند.
3. سبک کد، بررسی module references و تست‌های مرتبط موفق باشند.
4. نتیجه‌ها به commit SHA دقیق، workflow run و job مربوط نسبت داده شوند؛ نتیجهٔ SHA قبلی به SHA جدید تعمیم داده نشود.
5. محدودیت شبیه‌سازها و موارد منتقل‌شده به Beta در گزارش پذیرش و changelog باقی بمانند.

## برنامهٔ Beta: تست‌های فیزیکی الزامی

- hAP ax³ و RouterOS 7 Stable واقعی، API-SSL/fingerprint، Hotspot و Wi-Fi.
- captive portal با گوشی‌های Android/iOS/Windows و رفتار واقعی اتصال/قطع.
- VPS واقعی، DNS عمومی، TLS/ACME، firewall، systemd، reboot و پایش بیرونی.
- Zarinpal sandbox واقعی و سپس پرداخت کنترل‌شده با callback بیرونی، reconciliation و refund.
- چاپگر حرارتی واقعی: driver، فارسی/RTL، عرض کاغذ، برش، paper-out و reconnect.
- backup به فضای ابری یا ماشین دوم و restore از همان مقصد.
- ISP، ظرفیت واقعی و پایلوت چندروزه در محل؛ همهٔ نتایج با شاهد ثبت شوند.

**مرز مهم:** سبزشدن Alpha فقط پذیرش نرم‌افزار در محدودهٔ شبیه‌سازی است. ورود به Beta و سپس go-live نیازمند gateهای فیزیکی و تأیید جداگانه است.
