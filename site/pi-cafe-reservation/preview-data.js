/* Local-file preview adapter for Cafe Pi.
   Active only when index.html is opened directly with file://.
   It supplies non-persistent sample data so the complete interface can be inspected
   without the WiFiYar server. Real deployments keep using the real API. */
(function () {
  "use strict";
  if (window.location.protocol !== "file:") return;

  window.CAFE_PREVIEW_MODE = true;
  var realFetch = window.fetch ? window.fetch.bind(window) : null;
  var resources = [
    { id: 1, code: "s1", name: "اتاق ۱ (دونفره)", kind: "room", capacity: 2, price_per_hour: 220000, per_person: 0, whole_only: 1, needs_approval: 0, map_x: 49.3, map_y: 77.6, description: "فضای اختصاصی برای کار و مطالعه" },
    { id: 2, code: "s2", name: "اتاق ۲ (تک‌نفره)", kind: "room", capacity: 1, price_per_hour: 150000, per_person: 0, whole_only: 1, needs_approval: 0, map_x: 66.3, map_y: 77.6, description: "اتاق یک‌نفره" },
    { id: 3, code: "s3", name: "اتاق ۳ (تک‌نفره)", kind: "room", capacity: 1, price_per_hour: 150000, per_person: 0, whole_only: 1, needs_approval: 0, map_x: 80.9, map_y: 77.6, description: "اتاق یک‌نفره" },
    { id: 4, code: "s4", name: "اتاق ۴ (دونفره)", kind: "room", capacity: 2, price_per_hour: 200000, per_person: 0, whole_only: 1, needs_approval: 0, map_x: 68.6, map_y: 7.6, description: "فضای اختصاصی دونفره" },
    { id: 5, code: "s5", name: "اتاق ۵ (دونفره)", kind: "room", capacity: 2, price_per_hour: 200000, per_person: 0, whole_only: 1, needs_approval: 0, map_x: 49.1, map_y: 7.6, description: "فضای اختصاصی دونفره" },
    { id: 6, code: "s6", name: "اتاق ۶ (پنج‌نفره)", kind: "room", capacity: 5, price_per_hour: 250000, per_person: 0, whole_only: 1, needs_approval: 0, map_x: 31.3, map_y: 15.4, description: "فضای گروهی پنج‌نفره" },
    { id: 7, code: "s7", name: "میز وسط ۷ · انتخاب صندلی", kind: "event", capacity: 13, price_per_hour: 1500000, per_person: 0, whole_only: 0, needs_approval: 1, map_x: 83.4, map_y: 45.1, description: "۱۳ صندلی شماره‌دار؛ انتخاب صندلی‌ها روی پلان" }
  ];
  var policies = {
    timezone: "Asia/Tehran", open_time: "10:00", close_time: "22:30", slot_minutes: 30,
    min_slots: 2, max_hours: 8, max_days_ahead: 14, reservation_enabled: true,
    auto_confirm: false, hold_minutes: 15, cancel_free_minutes: 120,
    cancel_late_fee_percent: 0, noshow_fee_percent: 0, noshow_grace_minutes: 30,
    prepay_mode: null, deposit_percent: 100, pay_hold_minutes: 15,
    seat_block_minutes: 0, refund_text: "این صفحه فقط برای پیش‌نمایش است."
  };
  var priceRules = [{ id: 1, resource_id: null, text: "قیمت‌های این صفحه نمونه‌اند و در حالت عملیاتی از پنل کافه خوانده می‌شوند." }];
  var config = {
    version: "local-preview-1", currency: "IRR", timezone: "Asia/Tehran", policies: policies,
    payments_enabled: false, resources: resources, price_rules: priceRules, plans: [], menu: []
  };

  function pad(n) { return String(n).padStart(2, "0"); }
  function localDate() {
    try { return new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Tehran" }); }
    catch (_) { return new Date().toISOString().slice(0, 10); }
  }
  function dayData(date) {
    var slots = [];
    for (var m = 10 * 60; m < 22 * 60 + 30; m += 30) {
      var time = pad(Math.floor(m / 60)) + ":" + pad(m % 60);
      slots.push({ start: date + "T" + time + ":00+03:30", local: time, state: "free", free: 13, rate: 150000, price: 75000, rule: null });
    }
    var rows = resources.map(function (r) {
      var item = {
        id: r.id, code: r.code, name: r.name, kind: r.kind, capacity: r.capacity,
        whole_only: !!r.whole_only, needs_approval: !!r.needs_approval, per_person: !!r.per_person,
        base_rate: r.price_per_hour, map_x: r.map_x, map_y: r.map_y, description: r.description,
        slots: slots.map(function (s) {
          return { start: s.start, local: s.local, state: "free", free: r.capacity, rate: r.price_per_hour, price: Math.ceil(r.price_per_hour * 30 / 60), rule: null };
        })
      };
      if (r.code === "s7") {
        item.chairs = Array.from({ length: 13 }, function (_, i) {
          return { number: i + 1, slots: slots.map(function () { return "free"; }) };
        });
      }
      return item;
    });
    return {
      date: date,
      weekday: new Intl.DateTimeFormat("fa-IR-u-ca-persian", { weekday: "long", timeZone: "Asia/Tehran" }).format(new Date(date + "T12:00:00+03:30")),
      slot_minutes: 30, open_time: "10:00", close_time: "22:30",
      // The offline Cafe Pi preview mirrors the first-run seed, which enables chair sales unless an owner saved a choice.
      chair_booking: true, resources: rows
    };
  }
  function result(data, status) {
    status = status || 200;
    return Promise.resolve({
      ok: status >= 200 && status < 300,
      status: status,
      json: function () { return Promise.resolve(data); }
    });
  }
  function apiPath(input) {
    var raw = typeof input === "string" ? input : (input && input.url) || "";
    var url = new URL(raw, window.location.href);
    var marker = "/api/v1";
    var pos = url.pathname.indexOf(marker);
    return { path: pos >= 0 ? url.pathname.slice(pos + marker.length) : url.pathname, url: url };
  }
  window.fetch = function (input, init) {
    var req = apiPath(input), path = req.path, method = (init && init.method) || "GET";
    if (path === "/public/config") return result({ data: config });
    if (path === "/public/day") {
      var date = req.url.searchParams.get("date") || localDate();
      return result({ data: dayData(date) });
    }
    if (path === "/public/quote") {
      var code = req.url.searchParams.get("resource"), resource = resources.find(function (x) { return x.code === code || String(x.id) === code; });
      var start = req.url.searchParams.get("start") || "", minutes = Number(req.url.searchParams.get("minutes") || 0);
      var people = Number(req.url.searchParams.get("people") || 1);
      var seats = (req.url.searchParams.get("seats") || "").split(",").filter(Boolean).map(Number);
      var startTime = start.slice(11, 16), endMinute = (Number(startTime.slice(0, 2)) * 60 + Number(startTime.slice(3)) + minutes);
      var validHours = startTime >= "10:00" && endMinute <= 22 * 60 + 30;
      var validSeats = code !== "s7" || (seats.length === people && new Set(seats).size === seats.length && seats.every(function (n) { return n >= 1 && n <= 13; }));
      if (!resource || !minutes || minutes < 60 || minutes > 480 || minutes % 30 || !validHours || !validSeats) {
        return result({ error: { code: "invalid_preview_quote", message: "زمان یا صندلی انتخاب‌شده معتبر نیست." } }, 422);
      }
      var amount;
      if (code === "s7") {
        // Sample-only preview tariffs mirror the documented seed values; production always uses the server quote.
        var startMinute = Number(startTime.slice(0, 2)) * 60 + Number(startTime.slice(3));
        var chairTotal = 0, tableTotal = 0;
        for (var offset = 0; offset < minutes; offset += 30) {
          var hour = Math.floor((startMinute + offset) / 60);
          var peak = hour >= 18 && hour < 22;
          chairTotal += (peak ? 60000 : 40000) * people / 2;
          tableTotal += (peak ? 2200000 : 1500000) / 2;
        }
        amount = people >= 13 ? Math.ceil(tableTotal) : Math.ceil(Math.min(chairTotal, tableTotal));
      } else {
        amount = Math.ceil(resource.price_per_hour * minutes / 60) * (resource.per_person ? people : 1);
      }
      return result({ data: {
        valid: true, available: true, reason: null, amount: amount, currency: "IRR", minutes: minutes,
        peak_minutes: 0, adjusted_minutes: 0, breakdown: [], people: people,
        seat_numbers: seats, resource: { id: resource.id, code: resource.code, name: resource.name },
        needs_approval: !!resource.needs_approval
      } });
    }
    if (path === "/public/reservations" || path === "/customer/reservations") {
      return result({ error: { code: "preview_only", message: "این فقط پیش‌نمایش محلی است؛ برای ثبت رزرو واقعی، سایت باید به سرور WiFiYar متصل باشد." } }, 503);
    }
    if (path.indexOf("/public/") === 0 || path.indexOf("/customer/") === 0) {
      return result({ error: { code: "preview_only", message: "این قابلیت در پیش‌نمایش محلی فعال نیست؛ سایت عملیاتی باید به سرور WiFiYar متصل باشد." } }, 503);
    }
    return realFetch ? realFetch(input, init) : result({ error: { message: "Not found" } }, 404);
  };

  var notice = document.getElementById("previewNotice");
  if (notice) notice.hidden = false;
})();
