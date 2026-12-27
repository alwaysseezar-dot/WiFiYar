/* Public Café Pi hours: read the same schedule used by the booking and food-order services. */
(function () {
  "use strict";
  var cfg = window.CAFE_CONFIG || {};
  var base = String(cfg.API_BASE || "").replace(/\/$/, "");
  if (!base) return;

  function minutes(value, offset) {
    var parts = String(value || "").split(":");
    if (parts.length !== 2) return null;
    var total = Number(parts[0]) * 60 + Number(parts[1]) + offset;
    return ((total % 1440) + 1440) % 1440;
  }
  function display(value) {
    var h = Math.floor(value / 60), m = value % 60;
    return (h < 10 ? "0" : "") + h + ":" + (m < 10 ? "0" : "") + m;
  }
  function persian(value) {
    return String(value).replace(/[0-9]/g, function (d) { return "۰۱۲۳۴۵۶۷۸۹"[Number(d)]; });
  }
  function set(selector, value) {
    document.querySelectorAll(selector).forEach(function (node) { node.textContent = value; });
  }
  fetch(base + "/public/config", { headers: { Accept: "application/json" } })
    .then(function (response) {
      if (!response.ok) throw new Error("hours unavailable");
      return response.json();
    })
    .then(function (payload) {
      var policy = payload && payload.data && payload.data.policies;
      if (!policy || !policy.open_time || !policy.close_time) return;
      var open = persian(policy.open_time), close = persian(policy.close_time);
      var orderOpen = minutes(policy.open_time, -30), orderClose = minutes(policy.close_time, -30);
      set("[data-cafe-hours]", open + " تا " + close);
      set("[data-booking-hours]", "هر روز از " + open + " تا " + close);
      set("[data-booking-close-note]", "بازه‌های رزرو بر اساس ساعات فعالیت کافه هستند؛ پایان کار " + close + ".");
      set("[data-order-hours]", "سفارش آنلاین: " + persian(display(orderOpen)) + " تا " + persian(display(orderClose)));
    })
    .catch(function () {});
})();
