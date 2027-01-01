/* Café Pi - online reservation. Everything (spaces, prices, rules, availability, payment) comes from the café system; nothing is priced or stored here. */
(function () {
  "use strict";
  var CFG = window.CAFE_CONFIG || {}, API = String(CFG.API_BASE || "/api/v1").replace(/\/$/, "");
  var $ = function (id) { return document.getElementById(id); };
  var fa = function (n) { return Number(n).toLocaleString("fa-IR"); }, money = function (n) { return fa(n) + " تومان"; };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  var STATUS = { pending: "در انتظار تأیید کافه", confirmed: "قطعی شد", rejected: "رد شد", cancelled: "لغو شد", checked_in: "حاضر", completed: "انجام شد", no_show: "عدم حضور" };
  var S = { config: null, date: null, day: null, sel: null, selectedSeats: [], quote: null, quoteSeq: 0, token: lsGet("piCafeToken"), customer: lsJson("piCafeCustomer"), idem: null, busy: false, wallet: undefined, gen: 0, dev: null };

  function focusableDialogNodes(dialog) {
    return Array.prototype.slice.call(dialog.querySelectorAll(
      'a[href],button:not([disabled]),input:not([disabled]):not([type="hidden"]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])'
    )).filter(function (node) {
      return !node.hidden && node.getAttribute("aria-hidden") !== "true" && node.getClientRects().length > 0;
    });
  }
  var dialogFocusReturn = {};
  function showAccessibleDialog(id, focusSelector) {
    var dialog = $(id);
    dialogFocusReturn[id] = document.activeElement;
    dialog.style.display = "block";
    var target = focusSelector ? dialog.querySelector(focusSelector) : null;
    if (!target || target.disabled || target.hidden) target = focusableDialogNodes(dialog)[0];
    if (target) target.focus();
  }
  function hideAccessibleDialog(id) {
    var dialog = $(id);
    if (!dialog || window.getComputedStyle(dialog).display === "none") return;
    dialog.style.display = "none";
    var prior = dialogFocusReturn[id];
    delete dialogFocusReturn[id];
    if (prior && prior.isConnected && typeof prior.focus === "function") prior.focus();
  }
  function activeAccessibleDialog() {
    var sheet = $("sheet");
    if (sheet) return sheet;
    var ids = ["modal", "acctModal", "waiterModal"];
    for (var i = 0; i < ids.length; i++) {
      var dialog = $(ids[i]);
      if (dialog && window.getComputedStyle(dialog).display !== "none") return dialog;
    }
    return null;
  }
  function trapAccessibleDialogKeyboard(e) {
    var dialog = activeAccessibleDialog();
    if (!dialog) return;
    if (e.key === "Escape") {
      e.preventDefault();
      if (dialog.id === "sheet") closeSheet();
      else hideAccessibleDialog(dialog.id);
      return;
    }
    if (e.key !== "Tab") return;
    var nodes = focusableDialogNodes(dialog);
    if (!nodes.length) {
      e.preventDefault();
      dialog.focus();
      return;
    }
    var first = nodes[0], last = nodes[nodes.length - 1];
    if (e.shiftKey && (document.activeElement === first || !dialog.contains(document.activeElement))) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  }

  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { if (v == null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (e) { } }
  function lsJson(k) { try { return JSON.parse(lsGet(k) || "null"); } catch (e) { return null; } }
  function newIdem() {
    return (window.crypto && crypto.randomUUID) ? crypto.randomUUID() :
      String(Date.now()) + Math.random().toString(16).slice(2);
  }
  var PENDING_WAITER_CALL_KEY = "piCafePendingWaiterCall";
  var waiterCallKeyInMemory = null;
  function getPendingWaiterCallKey() {
    var key = waiterCallKeyInMemory || lsGet(PENDING_WAITER_CALL_KEY);
    if (!/^[A-Za-z0-9_-]{16,64}$/.test(key || "")) key = newIdem();
    waiterCallKeyInMemory = key;
    lsSet(PENDING_WAITER_CALL_KEY, key);
    return key;
  }
  function setPendingWaiterCallKey(key) {
    waiterCallKeyInMemory = key;
    lsSet(PENDING_WAITER_CALL_KEY, key);
  }
  function clearPendingWaiterCallKey(key) {
    if (waiterCallKeyInMemory === key) waiterCallKeyInMemory = null;
    if (lsGet(PENDING_WAITER_CALL_KEY) === key) lsSet(PENDING_WAITER_CALL_KEY, null);
  }
  var PENDING_BOOKING_KEY = "piCafePendingBooking", PENDING_BOOKING_TTL_MS = 30 * 60 * 1000;
  function pendingBookingLoad() {
    var raw = lsGet(PENDING_BOOKING_KEY), p = lsJson(PENDING_BOOKING_KEY);
    if (!raw) return null;
    var age = p && typeof p.savedAt === "number" ? Date.now() - p.savedAt : -1;
    var validPath = p && (p.path === "/public/reservations" || p.path === "/customer/reservations");
    var validBody = p && p.body && p.body.name && p.body.phone && p.body.resource &&
      p.body.start && p.body.minutes && p.body.people;
    if (!p || !p.idem || !validPath || !validBody || !p.device ||
        !/^[A-Za-z0-9_-]{16,64}$/.test(p.device) || p.device !== deviceId() ||
        age < 0 || age > PENDING_BOOKING_TTL_MS ||
        (p.auth && !p.customerId)) {
      lsSet(PENDING_BOOKING_KEY, null);
      return null;
    }
    return p;
  }
  function pendingBookingSave(p) {
    lsSet(PENDING_BOOKING_KEY, JSON.stringify(p));
    var saved = lsJson(PENDING_BOOKING_KEY);
    return !!(saved && saved.idem === p.idem && saved.device === deviceId());
  }
  function pendingBookingClear(idem) {
    var p = lsJson(PENDING_BOOKING_KEY);
    if (!p || !idem || p.idem === idem) lsSet(PENDING_BOOKING_KEY, null);
  }
  function deviceId() {
    // This site is on another origin, so it sends its own stable device ID to the API.
    if (S.dev) return S.dev;
    var id = lsGet("piCafeDevice");
    if (!id || !/^[A-Za-z0-9_-]{16,64}$/.test(id)) {
      var pending = lsJson(PENDING_BOOKING_KEY);
      if (pending && /^[A-Za-z0-9_-]{16,64}$/.test(pending.device || "")) {
        id = pending.device;
      } else {
        try {
          var a = new Uint8Array(18);
          crypto.getRandomValues(a);
          id = Array.prototype.map.call(a, function (b) {
            return ("0" + b.toString(16)).slice(-2);
          }).join("");
        } catch (e) {
          id = (String(Date.now()) + Math.random().toString(16).slice(2) + "0000000000000000")
            .replace(/[^0-9a-f]/g, "").slice(0, 32);
        }
      }
      lsSet("piCafeDevice", id);
    }
    S.dev = id;
    return id;
  }
  function call(path, o) {
    o = o || {}; var init = { method: o.method || "GET", headers: {} };
    if (o.body) { init.method = "POST"; init.headers["Content-Type"] = "application/json"; init.headers["X-Wifiyar-Device"] = deviceId(); init.body = JSON.stringify(o.body); }
    if (o.idem) init.headers["Idempotency-Key"] = o.idem; if (o.auth && S.token) init.headers.Authorization = "Bearer " + S.token;
    return fetch(API + path, init).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { return { ok: r.ok, status: r.status, code: j.error ? j.error.code : null, data: j.data, error: j.error ? j.error.message : (r.ok ? null : "خطای ارتباط با سرور") }; });
    }, function () { return { ok: false, status: 0, error: "ارتباط با سرور کافه برقرار نشد. اینترنت خود را بررسی کنید و دوباره تلاش کنید." }; });
  }
  function banner(id, msg, cls) { var b = $(id); b.hidden = !msg; b.className = "banner" + (cls ? " " + cls : ""); b.setAttribute("role", cls === "warn" ? "alert" : "status"); b.setAttribute("aria-live", cls === "warn" ? "assertive" : "polite"); b.setAttribute("aria-atomic", "true"); b.textContent = msg || ""; }
  function fmtDate(iso) { try { return new Date(iso).toLocaleString("fa-IR", { timeZone: S.config ? S.config.timezone : "Asia/Tehran", dateStyle: "medium", timeStyle: "short" }); } catch (e) { return iso; } }
  function fmtTime(iso) { try { return new Date(iso).toLocaleTimeString("fa-IR", { timeZone: S.config ? S.config.timezone : "Asia/Tehran", hour: "2-digit", minute: "2-digit" }); } catch (e) { return ""; } }
  function dur(min) { if (min >= 1440 && min % 1440 === 0) return fa(min / 1440) + " روز"; if (min >= 60 && min % 60 === 0) return fa(min / 60) + " ساعت"; return fa(min) + " دقیقه"; }
  function rulesText() {
    // Cancellation and refund conditions belong only in the legal section, not booking screens or tickets.
    var p = policy(), t = [];
    if (p.noshow_fee_percent) t.push("عدم حضور بیش از " + dur(p.noshow_grace_minutes || 30) + " بعد از شروع: " + fa(p.noshow_fee_percent) + "٪ مبلغ کسر می‌شود.");
    return t.join(" ");
  }
  function addDays(ymd, n) { var d = new Date(ymd + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); }
  function todayCafe() { try { return new Date().toLocaleDateString("en-CA", { timeZone: S.config.timezone }); } catch (e) { return new Date().toISOString().slice(0, 10); } }
  function persianDay(ymd, opt) { return new Intl.DateTimeFormat("fa-IR-u-ca-persian", Object.assign({ timeZone: "UTC" }, opt)).format(new Date(ymd + "T12:00:00Z")); }
  var policy = function () { return (S.config && S.config.policies) || {}; };

  /* ---------- config: spaces, tariffs, rules ---------- */
  function loadConfig() {
    return call("/public/config").then(function (r) {
      if (!r.ok) { banner("apiError", r.error); return false; } banner("apiError", null);
      var changed = !S.config || S.config.version !== r.data.version; S.config = r.data; if (changed) { renderCards(); applyPolicies(); renderWaiterResources(); } return true;
    });
  }
  function applyPolicies() {
    var p = policy(); if (p.welcome_text) $("welcome").textContent = p.welcome_text; renderContact(p); 
    renderDates();
  }
  /* Contact details are optional settings; keep the useful static footer fallbacks when they are blank. */
  function renderContact(p) {
    var contact = $("contact");
    var address = contact.querySelector("[data-contact-address]");
    if (address) {
      var configuredAddress = typeof p.site_address === "string" ? p.site_address.trim() : "";
      var fallbackAddress = address.getAttribute("data-fallback-address") || "";
      var addressLabel = document.createElement("b");
      addressLabel.textContent = "نشانی:";
      while (address.firstChild) address.removeChild(address.firstChild);
      address.appendChild(addressLabel);
      address.appendChild(document.createTextNode(" " + (configuredAddress || fallbackAddress)));
    }

    function setContactLink(key, href, label, external, direction) {
      var selector = "[data-contact-" + key + "]";
      var link = contact.querySelector(selector);
      if (!href || !label) {
        if (link) link.parentNode.removeChild(link);
        return;
      }
      if (!link) {
        link = document.createElement("a");
        link.setAttribute("data-contact-" + key, "");
        contact.appendChild(link);
      }
      link.href = href;
      link.textContent = label;
      if (external) {
        link.target = "_blank";
        link.rel = "noopener";
      } else {
        link.removeAttribute("target");
        link.removeAttribute("rel");
      }
      if (direction) link.dir = direction;
      else link.removeAttribute("dir");
    }

    var phone = typeof p.support_phone === "string" ? p.support_phone.trim() : "";
    var telephone = phone.replace(/[^\d+]/g, "");
    setContactLink("phone", telephone ? "tel:" + telephone : "", phone, false, "ltr");

    var instagram = String(p.site_instagram || "").replace(/^@/, "").replace(/[^\w.]/g, "");
    setContactLink(
      "instagram",
      instagram ? "https://instagram.com/" + encodeURIComponent(instagram) : "",
      instagram ? "اینستاگرام" : "",
      true
    );

    var mapHref = "";
    try {
      var map = new URL(String(p.site_map_url || ""));
      if (map.protocol === "https:" && map.hostname && !map.username && !map.password) {
        mapHref = map.href;
      }
    } catch (e) {
      mapHref = "";
    }
    setContactLink("map", mapHref, mapHref ? "مسیریابی" : "", true);
  }
  function wholeOnlyResource(resource) {
    return !!resource.whole_only || (resource.code === "s7" && !policy().chair_booking_enabled);
  }
  function displayResourceName(resource) {
    var name = String(resource && resource.name || "");
    if (!wholeOnlyResource(resource)) return name;
    return name.replace(/\s*[（(]\s*[0-9۰-۹٠-٩]+\s*نفره\s*[)）]\s*$/, "").trim();
  }
  function renderCards() {
    $("cards").innerHTML = (S.config.resources || []).map(function (s) {
      var cap = wholeOnlyResource(s) ? (s.kind === "event" ? "رزرو یک‌جای کل میز" : "رزرو یک‌جای فضا") : "ظرفیت " + fa(s.capacity) + " نفر";
      return '<article data-resource-code="' + esc(s.code || s.id) + '" class="card ' + (s.needs_approval ? "event-card" : "") + '"><h3>' + esc(displayResourceName(s)) + "</h3><p>" + esc(s.description || "") + " " + esc(cap) + '</p><div class="card-foot"><span>' + (s.code === "s7" ? "کل میز " : "") + 'از <b>' + money(s.price_per_hour) + "</b> / ساعت</span></div></article>";
    }).join("");
    $("rules").innerHTML = (S.config.price_rules || []).map(function (q) { return "<li>" + esc(q.text) + "</li>"; }).join("");
  }


  function renderWaiterResources() {
    var select = $("waiterResource");
    if (!select) return;
    var current = select.value;
    var resources = (S.config && S.config.resources || []).filter(function (r) {
      return r.active !== false && !r.walkin_only;
    });
    select.innerHTML = '<option value="">میز یا فضای خود را انتخاب کنید</option>' +
      resources.map(function (r) {
        var value = r.code || r.id;
        return '<option value="' + esc(value) + '">' + esc(displayResourceName(r)) + '</option>';
      }).join("");
    if (resources.some(function (r) { return String(r.code || r.id) === current; })) select.value = current;
  }

  /* ---------- 1) days ---------- */
  function renderDates() {
    var n = Math.min(policy().max_days_ahead || 14, 21), t = todayCafe(), html = "";
    if (!S.date) S.date = t;
    for (var i = 0; i <= n; i++) {
      var d = addDays(t, i); html += '<button type="button" class="dchip' + (d === S.date ? " on" : "") + (i === 0 ? " today" : "") + '" data-date="' + d + '" aria-pressed="' + (d === S.date ? "true" : "false") + '"><small>' + esc(persianDay(d, { weekday: "short" })) + "</small><b>" + esc(persianDay(d, { day: "numeric" })) + "</b><small>" + esc(persianDay(d, { month: "short" })) + "</small></button>";
    }
    $("dates").innerHTML = html; $("otherDate").min = t; $("otherDate").max = addDays(t, policy().max_days_ahead || 30); $("otherDate").value = S.date;
  }
  function setDate(d) { if (!d || d === S.date) return; S.date = d; S.sel = null; S.selectedSeats = []; S.quote = null; renderDates(); renderSummary(); loadDay(); }

  /* ---------- 2+3) the day: pins + slot grid ---------- */
  function loadDay() {
    var d = S.date; if (!d) return Promise.resolve();
    return call("/public/day?date=" + encodeURIComponent(d)).then(function (r) {
      if (d !== S.date) return; if (!r.ok) { banner("apiError", r.error); return; } banner("apiError", null);
      S.day = r.data; $("weekdayNote").textContent = r.data.weekday + " · " + persianDay(d, { day: "numeric", month: "long" }); renderGrid(); renderPins(); renderSummary();
    });
  }
  function resOf(code) { return ((S.day && S.day.resources) || []).filter(function (r) { return r.code === code || String(r.id) === String(code); })[0]; }
  function statusOf(r) {
    var live = r.slots.filter(function (s) { return s.state !== "past"; }); if (!live.length) return "full"; var free = live.filter(function (s) { return s.state === "free"; });
    return !free.length ? "full" : (free.length === live.length ? "free" : "partial");
  }
  function seatState(chair) {
    if (!chair || !chair.slots || !chair.slots.length) return "taken";
    if (S.sel && S.sel.code === "s7") {
      for (var i=S.sel.start;i<=S.sel.end;i++) if (chair.slots[i] !== "free") return chair.slots[i] === "past" ? "past" : "taken";
      return "free";
    }
    return chair.slots.indexOf("free") >= 0 ? "free" : (chair.slots.every(function(x){return x === "past";}) ? "past" : "taken");
  }
  function renderPins() {
    var resources = S.day.resources.filter(function (r) { return r.code !== "s7" && r.map_x != null && r.map_y != null; });
    var html = resources.map(function (r) {
      var st = statusOf(r); return '<button type="button" class="pin ' + (r.kind === "event" ? "event " : "") + (st === "full" ? "full" : st === "partial" ? "partial" : "") + '" data-code="' + esc(r.code || r.id) + '" style="left:' + r.map_x + '%;top:' + r.map_y + '%">' + esc(displayResourceName(r).split(/[·(]/)[0].trim()) + "<small>" + (st === "full" ? "پر" : st === "partial" ? "بخشی پر" : "آزاد") + "</small></button>";
    }).join("");
    var table = resOf("s7");
    if (table) {
      var ts = statusOf(table);
      html += '<button type="button" class="pin event ' + (ts === "free" ? "" : ts) + '" data-code="s7" style="left:' + table.map_x + '%;top:' + table.map_y + '%">۷<small>' + (ts === "full" ? "پر" : "انتخاب") + '</small></button>';
    }
    $("pins").innerHTML = html;
  }
  function renderGrid() {
    var rs = S.day.resources; if (!rs.length) { $("grid").innerHTML = ""; return; } var n = rs[0].slots.length, h = '<div class="corner" style="grid-column:1">اتاق / ساعت</div>';
    $("grid").style.gridTemplateColumns = "var(--namew,170px) repeat(" + n + ",minmax(44px,1fr))";
    rs[0].slots.forEach(function (s) { h += '<div class="hh">' + (s.local.slice(3) === "00" ? fa(+s.local.slice(0, 2)) : "·") + "</div>"; });
    rs.forEach(function (r) {
      var code = r.code || r.id, sel = S.sel && S.sel.code === code;
      var wholeOnly = wholeOnlyResource(r);
      h += '<div class="rname' + (sel ? " hl" : "") + '" data-rowcode="' + esc(code) + '"><b>' + esc(displayResourceName(r)) + "</b><small>" + (wholeOnly ? "رزرو یک‌جا · " : "تا " + fa(r.capacity) + " نفر · ") + "از " + money(r.base_rate) + "</small></div>";
      r.slots.forEach(function (s, i) {
        var cls = "slot " + s.state + (s.state === "free" ? (s.rate > r.base_rate ? " hi" : s.rate < r.base_rate ? " lo" : "") : "") + (sel && i >= S.sel.start && i <= S.sel.end ? " sel" : "");
        var label = s.local + " · " + (s.state === "free" ? money(s.rate) + " در ساعت" + (s.rule ? " (" + s.rule + ")" : "") : s.state === "taken" ? "پر است" : "گذشته");
        h += '<button type="button" class="' + cls + '" data-code="' + esc(code) + '" data-i="' + i + '"' + (s.state !== "free" ? " disabled" : "") + ' title="' + esc(label) + '" aria-label="' + esc(displayResourceName(r) + " " + label) + '"></button>';
      });
    });
    $("grid").innerHTML = h; $("grid").dataset.date = S.day.date;      // which day the grid shows (lets tests and scripts wait for the right one)
  }
  function toast(msg) { banner("apiError", msg, "warn"); setTimeout(function () { if ($("apiError").classList.contains("warn")) banner("apiError", null); }, 3500); }
  function rangeOk(r, a, b) { for (var i = a; i <= b; i++) if (!r.slots[i] || r.slots[i].state !== "free") return false; return true; }
  function clickSlot(code, i) {
    var r = resOf(code), p = policy(), step = S.day.slot_minutes, minN = p.min_slots || 2, maxN = Math.floor((p.max_hours || 8) * 60 / step); if (!r || r.slots[i].state !== "free") return;
    var s = S.sel;
    if (s && s.code === code && i > s.end) { if (i - s.start + 1 > maxN) { toast("حداکثر مدت رزرو " + fa(p.max_hours) + " ساعت است."); return; } if (!rangeOk(r, s.start, i)) { toast("بین این ساعت‌ها زمان پر وجود دارد."); return; } s.end = i; }
    else if (s && s.code === code && i === s.start && s.end > s.start) { S.sel = null; }
    else { if (!rangeOk(r, i, i + minN - 1)) { toast("برای این ساعت حداقل " + fa(minN * step) + " دقیقه پشت‌سرهم آزاد نیست."); return; } S.sel = { code: code, start: i, end: i + minN - 1 }; }
    if (code !== "s7") S.selectedSeats = [];
    S.quote = null; renderGrid(); renderPins(); renderSummary();
    if (code !== "s7" || S.selectedSeats.length) requestQuote(false);
  }
  /* ---------- stepped picker: time, then table or chairs; the booking dialog is the last step ---------- */
  var K = null;
  function hhmm(r, i) { return r.slots[i].local; }
  function openSheet(code, start) {
    var r = resOf(code); if (!r) return;
    K = { code: code, start: start == null ? null : start, len: policy().min_slots || 2, step: 1, seats: [], priceSeq: 0, returnFocus: document.activeElement };
    drawSheet();
  }
  function closeSheet() { var prior = K && K.returnFocus; K = null; var el = $("sheet"); if (el) el.remove(); if (prior && prior.isConnected && typeof prior.focus === "function") prior.focus(); }
  function chairFree(n) {
    var c = (resOf("s7").chairs || []).find(function (x) { return Number(x.number) === n; });
    if (!c) return false;
    for (var i = K.start; i < K.start + K.len; i++) if (c.slots[i] !== "free") return false;
    return true;
  }
  function sheetQuote(seats) {
    var r = resOf("s7");
    var minutes = K.len * S.day.slot_minutes;
    var start = S.date + "T" + hhmm(r, K.start);
    var url = "/public/quote?resource=s7&start=" + encodeURIComponent(start) +
      "&minutes=" + minutes + "&people=" + seats.length +
      "&seats=" + encodeURIComponent(seats.join(","));
    return call(url).then(function (response) {
      return response.ok ? response.data : { valid: false, reason: response.error };
    });
  }
  function refreshSheetPrices() {
    if (!K || K.code !== "s7" || K.step !== 1 || K.start == null) return;
    var state = K, seq = ++state.priceSeq;
    var chairPrice = $("sheetChairPrice"), wholePrice = $("sheetWholePrice");
    var chairButton = document.querySelector('#sheet [data-mode="chairs"]');
    var wholeButton = document.querySelector('#sheet [data-mode="whole"]');
    if (chairPrice) chairPrice.textContent = "در حال محاسبه…";
    if (wholePrice) wholePrice.textContent = "در حال محاسبه…";
    if (chairButton) chairButton.disabled = true;
    if (wholeButton) wholeButton.disabled = true;
    var chairs = [1], all = [1,2,3,4,5,6,7,8,9,10,11,12,13];
    var chairRequest = sheetQuote(chairs);
    var wholeRequest = sheetQuote(all);
    Promise.all([chairRequest, wholeRequest]).then(function (quotes) {
      if (K !== state || state.step !== 1 || state.priceSeq !== seq) return;
      var chair = quotes[0], whole = quotes[1];
      if (chairPrice) chairPrice.textContent = chair && chair.valid ? money(chair.amount) : "قیمت در دسترس نیست";
      if (wholePrice) wholePrice.textContent = whole && whole.valid ? money(whole.amount) : "قیمت در دسترس نیست";
      if (chairButton) chairButton.disabled = !(S.day.chair_booking !== false && chair && chair.valid);
      var allFree = all.every(function (number) { return chairFree(number); });
      if (wholeButton) wholeButton.disabled = !(allFree && whole && whole.valid && whole.available);
    }).catch(function () {
      if (K !== state || state.step !== 1 || state.priceSeq !== seq) return;
      if (chairPrice) chairPrice.textContent = "قیمت در دسترس نیست";
      if (wholePrice) wholePrice.textContent = "قیمت در دسترس نیست";
      if (chairButton) chairButton.disabled = true;
      if (wholeButton) wholeButton.disabled = true;
    });
  }
  function drawSheet(focusSelector) {
    var r = resOf(K.code), min = policy().min_slots || 2, max = Math.floor((policy().max_hours || 8) * 60 / S.day.slot_minutes);
    var chairsOn = K.code === "s7" && S.day.chair_booking !== false, h = "";
    if (K.start != null && !rangeOk(r, K.start, K.start + K.len - 1)) K.start = null;
    var el = $("sheet"); if (!el) { el = document.createElement("div"); el.id = "sheet"; el.setAttribute("role", "dialog"); el.setAttribute("aria-modal", "true"); el.setAttribute("aria-labelledby", "sheetTitle"); document.body.appendChild(el); }
    if (K.step === 1) {
      var lens = ""; for (var n = min; n <= max; n++) lens += '<option value="' + n + '"' + (n === K.len ? " selected" : "") + '>' + fa(n * S.day.slot_minutes / 60) + ' ساعت</option>';
      var times = r.slots.map(function (x, i) { return rangeOk(r, i, i + K.len - 1) ? '<button type="button" data-t="' + i + '" class="' + (i === K.start ? "on" : "") + '">' + x.local.replace(/\d/g, function (d) { return fa(d); }) + '</button>' : ""; }).join("");
      h = '<label>چه مدت؟ <select id="sheetLen">' + lens + '</select></label><p>از چه ساعتی؟</p><div class="times">' + (times || "برای این مدت ساعت آزادی نیست.") + '</div>';
      if (K.code === "s7" && K.start != null) {
        h += '<p class="muted">قیمت‌ها برای مدت و ساعت انتخاب‌شده محاسبه می‌شوند.</p><div class="tabs" role="group" aria-label="نوع رزرو میز وسط">';
        if (chairsOn) {
          h += '<button type="button" data-mode="chairs" disabled><b>رزرو صندلی</b><span id="sheetChairPrice">در حال محاسبه…</span><small>قیمت یک صندلی برای این بازه</small></button>';
        }
        h += '<button type="button" data-mode="whole" disabled><b>رزرو کل میز</b><span id="sheetWholePrice">در حال محاسبه…</span><small>قیمت کل میز برای این بازه</small></button></div>';
      }
    } else {
      var btns = "";
      for (var c = 1; c <= 13; c++) { var free = chairFree(c); btns += '<button type="button" data-c="' + c + '" class="c' + c + (K.seats.indexOf(c) >= 0 ? " on" : "") + '"' + (free ? "" : " disabled") + '>' + fa(c) + '</button>'; }
      h = '<p id="sheetChairCount" aria-live="polite">تعداد صندلی انتخاب‌شده: ' + fa(K.seats.length) + ' از ۱۳</p><p>صندلی‌های آزاد را انتخاب کنید (خاکستری = رزرو شده):</p><div class="chairs">' + btns + '<i>میز ۷</i></div>';
    }
    var isTable = K.code === "s7";
    var back = K.step === 2 ? '<button type="button" data-back class="alt">بازگشت</button>' : "";
    var next = K.step === 2
      ? '<button type="button" data-next' + (K.seats.length ? "" : " disabled") + '>ادامه با ' + fa(K.seats.length) + ' صندلی</button>'
      : (!isTable
        ? '<button type="button" data-next' + (K.start != null ? "" : " disabled") + '>ادامه</button>'
        : (K.start == null ? '<button type="button" data-next disabled>ابتدا ساعت را انتخاب کنید</button>' : ""));
    el.innerHTML = '<div class="box"><header><b id="sheetTitle">' + esc(displayResourceName(r)) + '</b><button type="button" data-x aria-label="بستن">✕</button></header>' + h + '<footer>' + back + next + '</footer></div>';
    var focusTarget = focusSelector ? el.querySelector(focusSelector) : null;
    if (!focusTarget || focusTarget.disabled) {
      focusTarget = K.step === 1
        ? (K.start != null ? el.querySelector('[data-t="' + K.start + '"]') : el.querySelector("#sheetLen"))
        : el.querySelector(".chairs button:not([disabled])");
    }
    if (!focusTarget || focusTarget.disabled) focusTarget = el.querySelector("[data-x]");
    if (focusTarget) focusTarget.focus();
    if (K.code === "s7" && K.step === 1 && K.start != null) refreshSheetPrices();
  }
  function finishSheet() {
    var k = K; closeSheet();
    S.sel = { code: k.code, start: k.start, end: k.start + k.len - 1 }; S.selectedSeats = k.seats.slice().sort(function (a, b) { return a - b; }); S.quote = null;
    renderGrid(); renderPins(); renderSummary();
    var p = requestQuote(false); if (p) p.then(openBooking);
  }
  document.addEventListener("click", function (e) {
    var el = e.target.closest("#sheet"); if (!el || !K) return;
    var b = e.target.closest("button"); if (e.target === el) return closeSheet(); if (!b || b.disabled) return;
    var all = [1,2,3,4,5,6,7,8,9,10,11,12,13];
    if (b.hasAttribute("data-x")) return closeSheet();
    var focusSelector = null;
    if (b.hasAttribute("data-back")) { K.step = 1; K.seats = []; focusSelector = "#sheetLen"; }
    else if (b.hasAttribute("data-t")) { K.start = +b.dataset.t; focusSelector = '[data-t="' + b.dataset.t + '"]'; }
    else if (b.dataset.c) { var at = K.seats.indexOf(+b.dataset.c); if (at >= 0) K.seats.splice(at, 1); else K.seats.push(+b.dataset.c); focusSelector = '[data-c="' + b.dataset.c + '"]'; }
    else if (b.dataset.mode === "chairs") { K.step = 2; K.seats = []; }
    else if (b.dataset.mode === "whole") { K.seats = all; return finishSheet(); }
    else if (b.hasAttribute("data-next")) { return finishSheet(); }
    drawSheet(focusSelector);
  });
  document.addEventListener("change", function (e) { if (K && e.target.id === "sheetLen") { K.len = +e.target.value; drawSheet("#sheetLen"); } });
  function selInfo() {
    if (!S.sel || !S.day) return null; var r = resOf(S.sel.code); if (!r) return null; var a = r.slots[S.sel.start], b = r.slots[S.sel.end], step = S.day.slot_minutes, minutes = (S.sel.end - S.sel.start + 1) * step, endMin = (+b.local.slice(0, 2)) * 60 + (+b.local.slice(3)) + step;
    var sum = 0; for (var i = S.sel.start; i <= S.sel.end; i++) sum += r.slots[i].price;
    return { r: r, start: a.local, end: String(Math.floor(endMin / 60)).padStart(2, "0") + ":" + String(endMin % 60).padStart(2, "0"), minutes: minutes, estimate: sum };
  }
  function renderSummary() {
    var i = selInfo(), box = $("summary"); box.hidden = !i; if (!i) return;
    var chairLabel = i.r.code === "s7" ? (S.selectedSeats.length ? " · صندلی‌های " + S.selectedSeats.map(fa).join("، ") : " · روی میز ۷ بزنید و صندلی انتخاب کنید") : "";
    $("sumWhat").textContent = displayResourceName(i.r) + chairLabel + " · " + S.day.weekday + " " + persianDay(S.date, { day: "numeric", month: "long" }); $("sumSub").textContent = "از " + i.start.replace(/\d/g, function (d) { return fa(d); }) + " تا " + i.end.replace(/\d/g, function (d) { return fa(d); }) + " (" + fa(i.minutes / 60) + " ساعت)";
    var q = S.quote;
    var sumPrice = q ? (q.valid ? money(q.amount) : "—") : (i.r.code === "s7" ? (S.selectedSeats.length ? "در حال محاسبه…" : "—") : money(i.estimate));
    $("sumPrice").textContent = sumPrice; $("sumGo").disabled = !(q && q.valid && q.available && (i.r.code !== "s7" || S.selectedSeats.length));
    if (q && (!q.valid || !q.available)) $("sumSub").textContent += " — " + q.reason;
  }
  function quoteUrl(i) { var people = i.r.code === "s7" ? S.selectedSeats.length : ($("people").value || 1); var url = "/public/quote?resource=" + encodeURIComponent(i.r.code || i.r.id) + "&start=" + encodeURIComponent(S.date + "T" + i.start) + "&minutes=" + i.minutes + "&people=" + people; if (i.r.code === "s7") url += "&seats=" + encodeURIComponent(S.selectedSeats.join(",")); return url; }
  function requestQuote(inModal, refresh) {
    var i = selInfo(); if (!i) return; var seq = ++S.quoteSeq; if (i.r.code === "s7" && !S.selectedSeats.length) { S.quote = null; renderSummary(); if (inModal) { $("total").textContent = "—"; $("quoteMsg").textContent = "روی میز ۷ بزنید و صندلی انتخاب کنید."; $("submitBtn").disabled = true; } return; } var before = S.quote && S.quote.valid ? S.quote.amount : null;
    return call(quoteUrl(i)).then(function (r) {
      if (seq !== S.quoteSeq) return; S.quote = r.ok ? r.data : { valid: false, reason: r.error }; renderSummary(); syncPayHow();
      if (inModal) { var q = S.quote; $("total").textContent = q.valid ? money(q.amount) : "—"; $("quoteMsg").className = q.valid && q.available ? "muted" : "err"; $("quoteMsg").textContent = q.valid ? (q.available ? (q.adjusted_minutes ? "شامل " + fa(q.adjusted_minutes) + " دقیقه با قیمت ویژه. " : "") : q.reason) : q.reason; $("submitBtn").disabled = !(q.valid && q.available);
        if (refresh && q.valid && before != null && q.amount !== before) $("quoteMsg").textContent = "مبلغ به‌روز شد: " + money(q.amount) + " (قبلاً " + money(before) + "). " + $("quoteMsg").textContent; }
    });
  }

  /* ---------- booking dialog ---------- */
  function payMode() { var p = policy(); return S.config && S.config.payments_enabled && p.prepay_mode ? { mode: p.prepay_mode, pct: p.deposit_percent || 100 } : null; }
  function openBooking() {
    var i = selInfo(); if (!i || !S.quote || !S.quote.valid) return; S.gen++; $("modalTitle").textContent = displayResourceName(i.r); $("modalWhen").textContent = S.day.weekday + " " + persianDay(S.date, { day: "numeric", month: "long" }) + " · " + i.start + " تا " + i.end;
    var pp = ""; for (var k = 1; k <= i.r.capacity; k++) pp += '<option value="' + k + '">' + fa(k) + " نفر</option>"; $("people").innerHTML = pp; $("peopleBox").hidden = i.r.code === "s7"; if (i.r.code !== "s7") $("people").value = "1";
    if (S.customer) { $("customer").value = S.customer.name || ""; $("phone").value = S.customer.phone || ""; }
    var pm = payMode(), note; if (pm && pm.mode === 2) note = "برای قطعی‌شدن رزرو " + (pm.pct >= 100 ? "کل مبلغ" : fa(pm.pct) + "٪ مبلغ") + " را آنلاین پرداخت می‌کنید؛ تا " + fa(policy().pay_hold_minutes || 15) + " دقیقه جای شما نگه داشته می‌شود."; else if (pm) note = "می‌توانید پیش‌پرداخت آنلاین کنید یا در کافه پرداخت کنید."; else note = "درخواست شما برای کافه ارسال می‌شود و پس از تأیید با شما تماس گرفته می‌شود. پرداخت هنگام حضور در کافه است.";
    if (i.r.code === "s7") note = "صندلی‌های انتخاب‌شده: " + S.selectedSeats.map(fa).join("، ") + " (" + fa(S.selectedSeats.length) + " نفر). " + note;
    if (i.r.needs_approval) note += " این فضا پس از پرداخت هم باید توسط کافه تأیید شود.";
    $("payNote").textContent = note + " " + rulesText(); $("submitBtn").textContent = pm && pm.mode === 2 ? "پرداخت و رزرو" : "ثبت رزرو"; $("toast").style.display = "none"; $("website").value = "";
    S.idem = newIdem(); showAccessibleDialog("modal", "#customer"); if (S.token && S.wallet === undefined) loadWallet(); syncPayHow(); requestQuote(true);
  }
  function syncPayHow() {
    var box = $("payHowBox"); if (!box) return; var pm = payMode(), w = S.wallet, q = S.quote, show = !!(S.token && w && w.enabled && pm && pm.mode === 2);
    box.hidden = !show; if (!show) { $("payOnline").checked = true; return; }
    $("walBal").textContent = money(w.balance); var enough = !!(q && q.valid && w.balance >= q.amount); $("payWallet").disabled = !enough;
    if (!enough && $("payWallet").checked) $("payOnline").checked = true; $("walHint").textContent = enough ? "" : (q && q.valid ? "اعتبار کافی نیست؛ می‌توانید آنلاین پرداخت کنید یا اول اعتبار را شارژ کنید." : "");
  }
  function closeModal() { S.gen++; hideAccessibleDialog("modal"); }
  function mineLoad() { return lsJson("piCafeMine") || []; }
  function mineAdd(x) { var l = mineLoad().filter(function (y) { return y.id !== x.id; }); l.unshift(x); lsSet("piCafeMine", JSON.stringify(l.slice(0, 20))); }
  var pendingRecoveryBusy = false;
  function pendingResourceName(p) {
    var id = String(p.body.resource);
    var resources = S.config && S.config.resources || [];
    var resource = resources.find(function (x) {
      return String(x.code || x.id) === id || String(x.id) === id;
    });
    return resource ? displayResourceName(resource) : id;
  }
  function recoverPendingBooking() {
    var p = pendingBookingLoad();
    if (!p || pendingRecoveryBusy || S.busy) return;
    if (p.auth && (
      !S.token || !S.customer || String(S.customer.id) !== String(p.customerId)
    )) {
      banner(
        "payBanner",
        "یک درخواست رزرو ناتمام برای حساب دیگری وجود دارد؛ برای بازیابی آن وارد همان حساب شوید.",
        "warn"
      );
      return;
    }
    pendingRecoveryBusy = true;
    S.busy = true;
    S.idem = p.idem;
    call(p.path, { body: p.body, idem: p.idem, auth: !!p.auth }).then(function (r) {
      if (!r.ok) {
        if (r.status === 401) {
          banner("payBanner", "برای بازیابی رزرو قبلی دوباره وارد همان حساب شوید.", "warn");
        } else if (
          r.code === "payment_starting" || r.status === 0 || r.status === 429 || r.status >= 500
        ) {
          banner(
            "payBanner",
            "نتیجهٔ رزرو هنوز از سرور دریافت نشده است؛ درخواست موقتاً در مرورگر نگه داشته شده است.",
            "warn"
          );
        } else {
          pendingBookingClear(p.idem);
          banner("payBanner", r.error || "بازیابی رزرو ممکن نشد.", "warn");
        }
        return;
      }
      var d = r.data, phone = p.body.phone, resourceName = pendingResourceName(p);
      mineAdd({ id: d.public_id, phone: phone, name: resourceName, at: d.starts_at });
      pendingBookingClear(p.idem);
      renderMine();
      loadDay();
      if ($("modal").style.display === "block" && S.sel) S.idem = newIdem();
      banner(
        "payBanner",
        "رزرو قبلی بازیابی شد؛ اگر پرداخت لازم است، آن را از «رزروهای من» به‌صورت دستی ادامه دهید.",
        "good"
      );
    }).then(function () {
      pendingRecoveryBusy = false;
      S.busy = false;
      if ($("modal").style.display === "block" && S.sel) requestQuote(true);
    }).catch(function () {
      pendingRecoveryBusy = false;
      S.busy = false;
      banner("payBanner", "بازیابی رزرو کامل نشد؛ درخواست موقتاً در مرورگر نگه داشته شد.", "warn");
    });
  }
  function submitBooking(e) {
    e.preventDefault();
    var i = selInfo();
    if (!i || S.busy) return;
    var name = $("customer").value.trim(), phone = $("phone").value.trim(), t = $("toast");
    t.style.display = "block";
    if (!name || !phone) {
      t.className = "toast err";
      t.textContent = "نام و شماره تماس را وارد کنید.";
      return;
    }

    var idem = S.idem, previous = pendingBookingLoad(), body, useWallet, path, auth, resourceName;
    if (previous && previous.idem !== idem) {
      t.className = "toast err";
      t.textContent = "درخواست رزرو قبلی هنوز تعیین تکلیف نشده است؛ ابتدا وضعیت آن بازیابی می‌شود.";
      recoverPendingBooking();
      return;
    }
    if (previous && previous.auth &&
        (!S.token || !S.customer || String(S.customer.id) !== String(previous.customerId))) {
      banner("payBanner", "برای ادامهٔ رزرو قبلی ابتدا وارد همان حساب شوید.", "warn");
      return;
    }
    if (previous) {
      body = previous.body;
      useWallet = false;
      path = previous.path;
      auth = !!previous.auth;
      phone = body.phone;
      resourceName = pendingResourceName(previous);
      idem = previous.idem;
    } else {
      body = {
        name: name,
        phone: phone,
        resource: i.r.code || i.r.id,
        start: S.date + "T" + i.start,
        minutes: i.minutes,
        people: i.r.code === "s7" ? S.selectedSeats.length : Number($("people").value),
        seat_numbers: i.r.code === "s7" ? S.selectedSeats.slice() : undefined,
        note: $("note").value,
        website: $("website").value,
        return_url: location.origin + location.pathname
      };
      useWallet = !!(S.token && !$("payHowBox").hidden && $("payWallet").checked);
      if (useWallet) body.pay_with = "wallet";
      path = S.token ? "/customer/reservations" : "/public/reservations";
      auth = !!S.token;
      resourceName = displayResourceName(i.r);
      var pendingBody = {
        name: name,
        phone: phone,
        resource: body.resource,
        start: body.start,
        minutes: body.minutes,
        people: body.people,
        seat_numbers: body.seat_numbers
      };
      var pending = {
        idem: idem,
        path: path,
        auth: auth,
        customerId: auth && S.customer ? S.customer.id : null,
        device: deviceId(),
        body: pendingBody,
        savedAt: Date.now()
      };
      if (!pendingBookingSave(pending)) {
        t.className = "toast err";
        t.textContent = "امکان ذخیرهٔ موقت درخواست در مرورگر نیست؛ تنظیمات ذخیره‌سازی مرورگر را بررسی کنید.";
        $("submitBtn").disabled = false;
        return;
      }
    }

    S.busy = true;
    $("submitBtn").disabled = true;
    t.className = "toast";
    t.textContent = "در حال ثبت…";
    var gen = S.gen, requestIdem = idem, tokenSnapshot = S.token;
    var customerSnapshot = S.customer && S.customer.id != null ? String(S.customer.id) : null;
    call(path, { body: body, idem: idem, auth: auth }).then(function (r) {
      S.busy = false;
      var customerStillSame = customerSnapshot ===
        (S.customer && S.customer.id != null ? String(S.customer.id) : null);
      var sessionStillSame = tokenSnapshot === S.token;
      if (gen !== S.gen || !customerStillSame || !sessionStillSame) {
        if (r.ok) {
          pendingBookingClear(requestIdem);
          if (customerStillSame || !auth) {
            mineAdd({ id: r.data.public_id, phone: phone, name: resourceName, at: r.data.starts_at });
            if (customerStillSame) renderMine();
          }
        } else if (r.status === 401 && customerStillSame && sessionStillSame) {
          logout();
        } else if (
          r.status >= 400 && r.status < 500 && r.status !== 429 && r.code !== "payment_starting"
        ) {
          pendingBookingClear(requestIdem);
        }
        loadDay();
        return;
      }
      if (!r.ok) {
        if (r.status === 401) logout();
        else if (
          r.status >= 400 && r.status < 500 && r.status !== 429 && r.code !== "payment_starting"
        ) {
          pendingBookingClear(requestIdem);
          S.idem = newIdem();
        }
        t.className = "toast err";
        t.textContent = r.error;
        $("submitBtn").disabled = false;
        loadDay();
        return;
      }
      var d = r.data;
      mineAdd({ id: d.public_id, phone: phone, name: resourceName, at: d.starts_at });
      if (useWallet) {
        call(
          "/customer/reservations/" + encodeURIComponent(d.public_id) + "/pay-wallet",
          { body: {}, auth: true }
        ).then(function (p) {
          if (p.ok || (p.status >= 400 && p.status < 500 && p.status !== 401 && p.status !== 429)) {
            pendingBookingClear(requestIdem);
          }
          var walletCustomerSame = customerSnapshot ===
            (S.customer && S.customer.id != null ? String(S.customer.id) : null);
          var walletSessionSame = tokenSnapshot === S.token;
          if (!walletCustomerSame || !walletSessionSame) {
            // The explicit wallet spend may already have committed, but its private
            // ticket must never be rendered in a different customer's session.
            loadWallet();
            loadDay();
            renderMine();
            return;
          }
          if (gen !== S.gen) {
            loadWallet();
            loadDay();
            renderMine();
            return;
          }
          if (!p.ok) {
            t.className = "toast err";
            t.textContent = p.error + " رزرو شما ثبت شده و تا پایان مهلت نگه داشته می‌شود؛ از «رزروهای من» ادامه دهید.";
            $("submitBtn").disabled = false;
            loadWallet();
            loadDay();
            renderMine();
            return;
          }
          pendingBookingClear(requestIdem);
          closeModal();
          S.sel = null; S.selectedSeats = [];
          renderSummary();
          loadWallet();
          loadDay();
          renderMine();
          showTicket(p.data, phone, true);
        });
        return;
      }
      pendingBookingClear(requestIdem);
      if (d.payment && d.payment.required && d.payment.url) {
        t.className = "toast okmsg";
        t.textContent = "در حال انتقال به درگاه پرداخت…";
        location.href = d.payment.url;
        return;
      }
      t.className = "toast okmsg";
      t.innerHTML = esc(d.message || "ثبت شد") + "<br>کد پیگیری: <b dir='ltr'>" + esc(d.public_id) + "</b> · مبلغ: " + money(d.amount);
      S.sel = null; S.selectedSeats = [];
      renderSummary();
      loadDay();
      renderMine();
    });
  }
  /* ---------- tracking / my reservations ---------- */
  function badge(d) { var label = d.status_label || (d.awaiting_payment && d.status === "pending" ? "منتظر پرداخت" : STATUS[d.status] || d.status), cls = d.awaiting_payment && d.status === "pending" ? "pending" : d.status; return '<span class="badge s-' + esc(cls) + '">' + esc(label) + "</span>"; }
  var LIVE = { confirmed: 1, checked_in: 1, completed: 1 }, TK = {};
  var trackGeneration = 0;
  function ticketHtml(d, phone, acct) {
    var p = policy(), net = p.rsv_internet_enabled ? '<p class="tk-net">🌐 <b>اینترنت همراه رزرو:</b> در ساعت رزرو به وای‌فای کافه وصل شوید، در صفحهٔ باز‌شده «رزرو دارم» را بزنید و شمارهٔ موبایل و کد بالا را وارد کنید.</p>' : "";
    var cancel = d.status === "pending" || d.status === "confirmed" ? '<button class="btn alt" type="button" data-cancel="' + esc(d.public_id) + '" data-phone="' + esc(phone) + '" data-acct="' + (acct ? 1 : 0) + '">لغو رزرو</button>' : "";
    return '<div class="ticketcard"><div class="tk-head"><span>' + esc(d.resource || "") + "</span>" + badge(d) + '</div><div class="tk-code" dir="ltr">' + esc(d.public_id) + '</div>'
      + '<div class="tk-row"><span>زمان</span><b>' + esc(fmtDate(d.starts_at)) + " تا " + esc(fmtTime(d.ends_at)) + '</b></div><div class="tk-row"><span>تعداد نفرات</span><b>' + fa(d.people || 1) + "</b></div>" + (d.seat_numbers && d.seat_numbers.length ? '<div class="tk-row"><span>شماره صندلی‌ها</span><b>' + d.seat_numbers.map(fa).join('، ') + '</b></div>' : "")
      + '<div class="tk-row"><span>مبلغ</span><b>' + money(d.amount) + (d.paid_amount ? " · پرداخت‌شده " + money(d.paid_amount) + (d.paid_from === "wallet" ? " از اعتبار" : "") : "") + "</b></div>" + (d.paid_from === "wallet" ? '<p class="tk-net">💳 این رزرو از اعتبار شما پرداخت شد.</p>' : "") + net + '<p class="tk-rules">' + esc(rulesText()) + "</p>"
      + '<div class="tk-act"><button class="btn" type="button" data-ics="' + esc(d.public_id) + '">افزودن به تقویم</button><button class="btn alt" type="button" data-copy="' + esc(d.public_id) + '">کپی کد</button><button class="btn alt" type="button" data-print="1">چاپ / ذخیره</button>' + cancel + "</div></div>";
  }
  function showTicket(d, phone, acct) { TK[d.public_id] = d; var box = $("trackResult"); box.innerHTML = ticketHtml(d, phone, acct); box.scrollIntoView({ behavior: "smooth", block: "center" }); }
  function icsStamp(iso) { return new Date(iso).toISOString().replace(/[-:]/g, "").replace(/\.\d+/, ""); }
  function icsDownload(d) {
    var text = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Cafe Pi//Reservation//FA", "BEGIN:VEVENT", "UID:" + d.public_id + "@cafe-pi", "DTSTAMP:" + icsStamp(new Date().toISOString()), "DTSTART:" + icsStamp(d.starts_at), "DTEND:" + icsStamp(d.ends_at),
      "SUMMARY:" + "رزرو " + (d.resource || "") + " - کافه پای", "DESCRIPTION:کد رزرو " + d.public_id, "END:VEVENT", "END:VCALENDAR"].join("\r\n");
    var a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([text], { type: "text/calendar;charset=utf-8" })); a.download = "reservation-" + d.public_id + ".ics"; document.body.appendChild(a); a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 500);
  }
  function copyCode(code, btn) {
    var done = function () { var t = btn.textContent; btn.textContent = "کپی شد ✓"; setTimeout(function () { btn.textContent = t; }, 1500); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(code).then(done, done); else { var i = document.createElement("input"); i.value = code; document.body.appendChild(i); i.select(); try { document.execCommand("copy"); } catch (e) { } i.remove(); done(); }
  }
  function pad2(n) { return (n < 10 ? "۰" : "") + fa(n); }
  function tickCd() {
    var late = false;
    document.querySelectorAll(".cd[data-by]").forEach(function (el) {
      var s = Math.floor((new Date(el.dataset.by) - Date.now()) / 1000);
      if (s > 0) { el.textContent = "مهلت پرداخت: " + pad2(Math.floor(s / 60)) + ":" + pad2(s % 60); return; }
      el.textContent = "مهلت پرداخت تمام شد"; if (!el.dataset.done) { el.dataset.done = "1"; late = true; }
    });
    if (late) { renderMine(); loadDay(); }
  }
  function oneRow(d, phone, viaAccount) {
    TK[d.public_id] = d; var act = "";
    if (d.awaiting_payment && d.status === "pending" && d.pay_by) act += ' <span class="cd" data-by="' + esc(d.pay_by) + '"></span>';
    if (LIVE[d.status]) act += ' <button class="btn alt" data-ticket="' + esc(d.public_id) + '" data-phone="' + esc(phone) + '" data-acct="' + (viaAccount ? 1 : 0) + '" type="button">بلیت</button>';
    if (d.can_pay) {
      act += ' <button class="btn" data-pay="' + esc(d.public_id) + '" data-phone="' + esc(phone) + '" data-acct="' + (viaAccount ? 1 : 0) + '" type="button">پرداخت آنلاین</button>';
      if (viaAccount && S.wallet && S.wallet.enabled && S.wallet.balance >= d.amount_due) {
        act += ' <button class="btn alt" data-pay-wallet="' + esc(d.public_id) + '" type="button">پرداخت از اعتبار</button>';
      }
    }
    if (d.status === "pending" || d.status === "confirmed") act += ' <button class="btn alt" data-cancel="' + esc(d.public_id) + '" data-phone="' + esc(phone) + '" data-acct="' + (viaAccount ? 1 : 0) + '" type="button">لغو</button>';
    return '<div class="item" data-reservation-id="' + esc(d.public_id) + '"><span><b>' + esc(d.resource || "") + "</b> · " + esc(fmtDate(d.starts_at)) + " · " + money(d.amount) + (d.paid_amount ? ' · <span class="okmsg">پرداخت‌شده ' + money(d.paid_amount) + "</span>" : "") + '</span><span>' + badge(d) + act + "</span></div>";
  }
  function trackOne(id, phone, target) {
    var generation = trackGeneration, tokenSnapshot = S.token;
    var customerSnapshot = S.customer && S.customer.id != null ? String(S.customer.id) : null;
    return call("/public/reservations/" + encodeURIComponent(id) + "?phone=" + encodeURIComponent(phone)).then(function (r) {
      var customerStillSame = customerSnapshot ===
        (S.customer && S.customer.id != null ? String(S.customer.id) : null);
      if (generation !== trackGeneration || tokenSnapshot !== S.token || !customerStillSame) return r;
      target.innerHTML = r.ok
        ? (LIVE[r.data.status] && target.id === "trackResult"
          ? (TK[r.data.public_id] = r.data, ticketHtml(r.data, phone, false))
          : oneRow(r.data, phone, false))
        : '<p class="err">' + esc(r.status === 404 ? "رزروی با این کد و شماره پیدا نشد." : r.error) + "</p>";
      return r;
    });
  }
  var mineGeneration = 0;
  function renderMine() {
    var box = $("mine"), generation = ++mineGeneration, tokenSnapshot = S.token;
    if (tokenSnapshot) {
      var phoneSnapshot = S.customer && S.customer.phone;
      call("/customer/reservations", { auth: true }).then(function (r) {
        if (generation !== mineGeneration || tokenSnapshot !== S.token) return;
        if (r.status === 401) { logout(); return; } if (!r.ok) { box.innerHTML = '<p class="err">' + esc(r.error) + "</p>"; return; }
        box.innerHTML = r.data.length ? "<h3>رزروهای حساب شما</h3>" + r.data.map(function (d) { return oneRow(d, d.phone || phoneSnapshot, true); }).join("") : "<p class='muted'>هنوز رزروی ندارید.</p>";
      }); return;
    }
    var l = mineLoad(); if (!l.length) { box.innerHTML = ""; return; } box.innerHTML = "<h3>درخواست‌های اخیر در این دستگاه</h3>" + l.map(function (x, i) { return '<div id="mine' + i + '"></div>'; }).join("");
    l.forEach(function (x, i) { trackOne(x.id, x.phone, $("mine" + i)); });
  }
  function payAgain(id, phone, acct) {
    var tokenSnapshot = S.token;
    var customerSnapshot = S.customer && S.customer.id != null ? String(S.customer.id) : null;
    call(acct ? "/customer/reservations/" + encodeURIComponent(id) + "/pay" : "/public/reservations/" + encodeURIComponent(id) + "/pay", { body: { phone: phone, return_url: location.origin + location.pathname }, auth: !!acct }).then(function (r) {
      var customerStillSame = customerSnapshot ===
        (S.customer && S.customer.id != null ? String(S.customer.id) : null);
      if (tokenSnapshot !== S.token || !customerStillSame) {
        renderMine();
        return;
      }
      if (r.ok && r.data.payment) location.href = r.data.payment.url;
      else window.alert(r.error || "پرداخت ممکن نیست.");
    });
  }
  function payWalletAgain(id) {
    if (!S.token || !S.customer) return;
    var tokenSnapshot = S.token;
    var customerSnapshot = String(S.customer.id);
    call(
      "/customer/reservations/" + encodeURIComponent(id) + "/pay-wallet",
      { body: {}, auth: true }
    ).then(function (r) {
      var customerStillSame = customerSnapshot ===
        (S.customer && S.customer.id != null ? String(S.customer.id) : null);
      if (tokenSnapshot !== S.token || !customerStillSame) {
        loadWallet();
        renderMine();
        loadDay();
        return;
      }
      if (!r.ok) {
        window.alert(r.error || "پرداخت از اعتبار ممکن نیست.");
        loadWallet();
        renderMine();
        return;
      }
      loadWallet();
      renderMine();
      loadDay();
      showTicket(r.data, r.data.phone || S.customer.phone, true);
    });
  }
  function cancelRes(id, phone, acct) {
    if (!window.confirm("این رزرو لغو شود؟")) return;
    call(acct ? "/customer/reservations/" + encodeURIComponent(id) + "/cancel" : "/public/reservations/" + encodeURIComponent(id) + "/cancel", { body: { phone: phone }, auth: !!acct }).then(function (r) { if (!r.ok) window.alert(r.error); $("trackResult").innerHTML = ""; renderMine(); loadDay(); });
  }
  function handleReturn() {
    var q = new URLSearchParams(location.search), id = q.get("rsv"), res = q.get("result"); if (!id) return;
    history.replaceState(null, "", location.pathname + location.hash);
    var m = mineLoad().filter(function (x) { return x.id === id; })[0], msg = { success: ["پرداخت انجام شد ✓ رزرو شما ثبت شد؛ وضعیت را در «رزروهای من» ببینید.", "good"], failed: ["پرداخت انجام نشد یا لغو شد. جای شما تا چند دقیقه نگه داشته می‌شود؛ از «رزروهای من» دوباره پرداخت کنید.", "warn"], pending: ["پرداخت شما در حال بررسی است؛ اگر پول کسر شده، چند دقیقه بعد خودکار ثبت می‌شود.", "warn"] }[res] || ["", ""];
    banner("payBanner", msg[0], msg[1]); location.hash = "#track"; if (m) trackOne(id, m.phone, $("trackResult"));
  }

  /* ---------- account ---------- */
  function loadWallet() {
    var tokenSnapshot = S.token;
    if (!tokenSnapshot) { S.wallet = null; return; }
    S.wallet = null;
    call("/customer/wallet", { auth: true }).then(function (r) {
      if (tokenSnapshot !== S.token) return;
      S.wallet = r.ok ? r.data : null;
      syncPayHow();
      renderMine();
    });
  }
  function setCustomer(tok, c) {
    var oldCustomerId = S.customer && S.customer.id != null ? String(S.customer.id) : null;
    var newCustomerId = c && c.id != null ? String(c.id) : null;
    var identityChanged = oldCustomerId !== newCustomerId;
    S.wallet = undefined;
    S.token = tok;
    S.customer = c;
    lsSet("piCafeToken", tok);
    lsSet("piCafeCustomer", c ? JSON.stringify(c) : null);
    if (identityChanged) {
      // A booking form and tracking result belong to the identity that opened them.
      // Do not leave one customer's name, phone, selection or ticket visible.
      trackGeneration++;
      $("trackResult").innerHTML = "";
      banner("payBanner", null);
      $("modal").style.display = "none";
      $("customer").value = c ? (c.name || "") : "";
      $("phone").value = c ? (c.phone || "") : "";
      $("note").value = "";
      $("website").value = "";
      S.sel = null;
      S.quote = null;
      S.idem = null;
      renderGrid();
      renderSummary();
    }
    renderWho();
    renderMine();
    recoverPendingBooking();
  }
  function logout() { setCustomer(null, null); }
  /* the sign-out button: leave locally at once, and tell the server to end this session (a failing request changes nothing) */
  function signOut() { var t = S.token; logout(); if (t) fetch(API + "/customer/logout", { method: "POST", headers: { Authorization: "Bearer " + t } }).catch(function () { }); }
  function renderWho() {
    if (S.token && S.wallet === undefined) loadWallet();
    $("whoName").textContent = S.customer ? S.customer.name : ""; $("accountBtn").textContent = S.customer ? "خروج" : "ورود / ثبت‌نام";
    if (!S.token) { $("acct").textContent = ""; return; }
    var tokenSnapshot = S.token;
    call("/customer/credit", { auth: true }).then(function (r) {
      if (tokenSnapshot !== S.token) return;
      if (r.status === 401) { logout(); return; } if (!r.ok) return; var c = r.data.credit || {}, t = c.time_unlimited ? "نامحدود" : fa(Math.floor((c.time_left_s || 0) / 60)) + " دقیقه";
      $("acct").textContent = "اعتبار اینترنت: " + (c.usable ? t : "ندارید") + (r.data.balance_due ? " · بدهی کافه: " + money(r.data.balance_due) : "");
    });
  }

  var waiterSubmitBusy = false;
  function postWaiterCall(resource, note, idem, retriedConflict) {
    return call("/public/service-calls", {
      body: { resource: resource, note: note, website: $("waiterWebsite").value },
      idem: idem
    }).then(function (response) {
      if (response.status === 409 && response.code === "idempotency_conflict" && !retriedConflict) {
        var replacement = newIdem();
        setPendingWaiterCallKey(replacement);
        return postWaiterCall(resource, note, replacement, true);
      }
      return { response: response, idem: idem };
    });
  }
  function submitWaiterCall(e) {
    e.preventDefault();
    if (waiterSubmitBusy) return;
    var resource = $("waiterResource").value;
    var status = $("waiterToast");
    status.style.display = "block";
    if (!resource) {
      status.className = "toast err";
      status.textContent = "ابتدا میز یا فضای خود را انتخاب کنید.";
      return;
    }
    waiterSubmitBusy = true;
    $("waiterSubmit").disabled = true;
    status.className = "toast";
    status.textContent = "در حال ارسال درخواست…";
    var note = $("waiterNote").value.trim();
    postWaiterCall(resource, note, getPendingWaiterCallKey(), false).then(function (result) {
      var r = result.response;
      waiterSubmitBusy = false;
      $("waiterSubmit").disabled = false;
      status.className = "toast " + (r.ok ? "good" : "err");
      status.textContent = r.ok
        ? "درخواستت ثبت شد. تیم کافه آن را در صف درخواست‌ها می‌بیند و رسیدگی می‌کند."
        : (r.error || "ارسال درخواست انجام نشد. دوباره تلاش کن.");
      if (r.ok) {
        clearPendingWaiterCallKey(result.idem);
        $("waiterNote").value = "";
        $("waiterWebsite").value = "";
      }
    }, function () {
      waiterSubmitBusy = false;
      $("waiterSubmit").disabled = false;
      status.className = "toast err";
      status.textContent = "ارتباط برقرار نشد؛ اتصال اینترنت را بررسی و دوباره تلاش کن.";
    });
  }

  var acctMode = "login";
  function setAcctMode(m) {
    acctMode = m;
    $("tabLogin").classList.toggle("on", m === "login");
    $("tabReg").classList.toggle("on", m === "register");
    $("nameBox").hidden = m === "login";
    $("phoneBox").hidden = m === "login";
    $("acctSubmit").textContent = m === "login" ? "ورود" : "ساخت حساب";
    $("aPass").autocomplete = m === "login" ? "current-password" : "new-password";
    $("aPass").minLength = m === "login" ? 1 : 12;
    $("aPass").maxLength = m === "login" ? 256 : 128;
    $("aUsername").placeholder = m === "login" ? "نام کاربری یا شماره حساب قدیمی" : "نام کاربری دلخواه";
  }
  // Prevent duplicate login/register submissions and stale account responses after identity changes.
  var accountSubmitBusy = false;
  function submitAccount(e) {
    e.preventDefault(); if (accountSubmitBusy) return;
    accountSubmitBusy = true; $("acctSubmit").disabled = true;
    var t = $("acctToast"); t.style.display = "block"; t.className = "toast"; t.textContent = "در حال ارسال…";
    var body = { username: $("aUsername").value.trim(), password: $("aPass").value };
    if (acctMode === "register") {
      body.name = $("aName").value.trim();
      body.phone = $("aPhone").value.trim();
      body.website = $("aWebsite").value;
    }
    call(acctMode === "login" ? "/public/login" : "/public/register", { body: body }).then(function (r) {
      accountSubmitBusy = false; $("acctSubmit").disabled = false;
      if (!r.ok) { t.className = "toast err"; t.textContent = r.error; return; } $("acctModal").style.display = "none"; setCustomer(r.data.access_token, r.data.customer);
    }, function () {
      accountSubmitBusy = false; $("acctSubmit").disabled = false;
      t.className = "toast err"; t.textContent = "ارتباط برقرار نشد؛ وضعیت حساب را بررسی و دوباره تلاش کنید.";
    });
  }

  /* ---------- wiring (no inline handlers) ---------- */
  document.addEventListener("click", function (e) {
    var tk = e.target.closest("[data-ticket]"), ics = e.target.closest("[data-ics]"), cp = e.target.closest("[data-copy]"), pr = e.target.closest("[data-print]");
    if (tk) { var dd = TK[tk.dataset.ticket]; if (dd) showTicket(dd, tk.dataset.phone, tk.dataset.acct === "1"); return; }
    if (ics) { var d2 = TK[ics.dataset.ics]; if (d2) icsDownload(d2); return; } if (cp) { copyCode(cp.dataset.copy, cp); return; } if (pr) { window.print(); return; }
    var chip = e.target.closest(".dchip"), slot = e.target.closest(".slot"), pin = e.target.closest(".pin[data-code]"), row = e.target.closest(".rname"), pay = e.target.closest("[data-pay]"), walletPay = e.target.closest("[data-pay-wallet]"), can = e.target.closest("[data-cancel]");
    if (chip) setDate(chip.dataset.date); else if (slot && !slot.disabled) { if (slot.dataset.code === "s7") openSheet("s7", +slot.dataset.i); else clickSlot(slot.dataset.code, +slot.dataset.i); }
    else if (pin) openSheet(pin.dataset.code);
    else if (row) { var code = row.dataset.rowcode, el = $("grid").querySelector('.rname[data-rowcode="' + code + '"]'); if (el) { $("pie").scrollIntoView({ behavior: "smooth", block: "center" }); el.classList.add("hl"); setTimeout(function () { el.classList.remove("hl"); }, 1500); } }
    else if (walletPay) payWalletAgain(walletPay.dataset.payWallet);
    else if (pay) payAgain(pay.dataset.pay, pay.dataset.phone, pay.dataset.acct === "1");
    else if (can) cancelRes(can.dataset.cancel, can.dataset.phone, can.dataset.acct === "1");
  });
  $("otherDate").addEventListener("change", function () { setDate($("otherDate").value); });
  $("sumGo").addEventListener("click", openBooking); $("sumClear").addEventListener("click", function () { S.sel = null; S.selectedSeats = []; S.quote = null; renderGrid(); renderPins(); renderSummary(); });
  $("closeBtn").addEventListener("click", closeModal); $("modal").addEventListener("click", function (e) { if (e.target === $("modal")) closeModal(); });
  $("people").addEventListener("change", function () { requestQuote(true); });
  $("bookingForm").addEventListener("submit", submitBooking);
  $("accountBtn").addEventListener("click", function () { if (S.customer) signOut(); else { $("acctToast").style.display = "none"; showAccessibleDialog("acctModal", "#aUsername"); } });
  $("acctClose").addEventListener("click", function () { hideAccessibleDialog("acctModal"); }); $("tabLogin").addEventListener("click", function () { setAcctMode("login"); }); $("tabReg").addEventListener("click", function () { setAcctMode("register"); });
  $("acctForm").addEventListener("submit", submitAccount);
  $("waiterCallBtn").addEventListener("click", function () { $("waiterToast").style.display = "none"; showAccessibleDialog("waiterModal", "#waiterResource"); });
  $("waiterModalClose").addEventListener("click", function () { hideAccessibleDialog("waiterModal"); });
  $("waiterModal").addEventListener("click", function (e) { if (e.target === $("waiterModal")) hideAccessibleDialog("waiterModal"); });
  $("waiterForm").addEventListener("submit", submitWaiterCall);
  $("trackForm").addEventListener("submit", function (e) { e.preventDefault(); trackOne($("trackCode").value.trim(), $("trackPhone").value.trim(), $("trackResult")); });
  document.addEventListener("keydown", trapAccessibleDialogKeyboard);

  loadConfig().then(function (ok) {
    if (!ok) return;
    renderDates();
    loadDay();
    renderWho();
    renderMine();
    handleReturn();
    recoverPendingBooking();
  });
  setInterval(tickCd, 1000); setInterval(function () { if (document.visibilityState === "visible") { Promise.all([loadConfig(), loadDay()]).then(function () { if ($("modal").style.display === "block" && !S.busy && S.sel) requestQuote(true, true); }); } }, 30000);      // prices, rules and availability edited anywhere appear here within 30 s
})();
