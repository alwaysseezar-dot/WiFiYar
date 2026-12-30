/* The golden pie: another view of the slot grid. A slice clicks its grid button, so booking rules stay in app.js. */
(function () {
  "use strict";
  var grid = document.getElementById("grid"), box = document.getElementById("pie"), tabs = document.getElementById("pieRooms"), code = null, from = null;
  function fa(n) { return Number(n).toLocaleString("fa-IR", { useGrouping: false }); }
  function at(deg, r) { var a = deg * Math.PI / 180; return [(50 + r * Math.sin(a)).toFixed(2), (50 - r * Math.cos(a)).toFixed(2)]; }
  function slot(i) { return grid.querySelector('.slot[data-code="' + code + '"][data-i="' + i + '"]'); }
  function draw() {
    var rows = [].slice.call(grid.querySelectorAll(".rname")), sel = grid.querySelector(".slot.sel");
    if (!rows.length) { box.innerHTML = tabs.innerHTML = ""; return; }
    if (sel) code = sel.dataset.code;
    if (!rows.some(function (r) { return r.dataset.rowcode === code; })) code = rows[0].dataset.rowcode;
    var focus = box.contains(document.activeElement) ? document.activeElement.dataset.p : null;
    tabs.innerHTML = ""; rows.forEach(function (r) {
      var b = document.createElement("button"); b.type = "button"; b.textContent = r.querySelector("b").textContent;
      b.setAttribute("aria-pressed", r.dataset.rowcode === code); b.onclick = function () {      // table 7 has its own picker (time, then chairs): same as tapping it on the map
        var t = r.dataset.rowcode === "s7" && document.querySelector('.pin[data-code="s7"]');
        if (t) t.click(); else pick(r.dataset.rowcode);
      }; tabs.appendChild(b);
    });
    var list = grid.querySelectorAll('.slot[data-code="' + code + '"]'), heads = grid.querySelectorAll(".hh"), step = 360 / list.length, count = 0;
    box.innerHTML = "";
    [].forEach.call(list, function (s, i) {
      var b = document.createElement("button"), a = i * step, pts = [[50, 50]], k;
      for (k = 0; k <= 4; k++) pts.push(at(a + (step - .8) * k / 4, 50));
      b.type = "button"; b.dataset.p = i; b.disabled = s.disabled; b.className = (s.classList.contains("sel") ? "sel" : s.classList.contains("hi") ? "hi" : "");
      if (b.className === "sel") count++;
      b.style.clipPath = "polygon(" + pts.map(function (p) { return p[0] + "% " + p[1] + "%"; }).join(",") + ")";
      b.setAttribute("aria-label", s.getAttribute("aria-label"));
      if (heads[i] && heads[i].textContent !== "·") { var t = document.createElement("span"), p = at(a + step / 2, 42); t.textContent = heads[i].textContent; t.style.left = p[0] + "%"; t.style.top = p[1] + "%"; b.appendChild(t); }
      box.appendChild(b);
    });
    // the chosen hours leave the pie together, as one slice
    var chosen = [].slice.call(box.querySelectorAll("button.sel"));
    if (chosen.length) {
      var mid = (chosen.reduce(function (t, b) { return t + +b.dataset.p; }, 0) / chosen.length + .5) * step * Math.PI / 180;
      chosen.forEach(function (b) { b.style.setProperty("--dx", (14 * Math.sin(mid)).toFixed(1) + "px"); b.style.setProperty("--dy", (-14 * Math.cos(mid)).toFixed(1) + "px"); });
    }
    var hub = document.createElement("div"); hub.className = "hub";
    hub.innerHTML = "<b>π</b><div></div>"; hub.lastChild.textContent = count ? fa(count * minutes(heads) / 60) + " ساعت" : "برشت رو بردار";
    box.appendChild(hub);
    var next = document.getElementById("pieNext"), on = document.querySelector(".dchip.on"), after = on && on.nextElementSibling;
    if (next) next.remove();
    if (list.length && ![].some.call(list, function (s) { return !s.disabled; })) {
      var today = on && on.classList.contains("today");
      hub.lastChild.textContent = today ? "امروز تمام شد" : "این روز پر است";
      if (after) {
        next = document.createElement("button"); next.type = "button"; next.id = "pieNext"; next.className = "pienext";
        next.textContent = today ? "دیدن ساعت‌های فردا" : "دیدن روز بعد"; next.onclick = function () { after.click(); };
        box.parentNode.insertBefore(next, box.nextSibling);
      }
    }
    if (focus !== null && box.querySelector('[data-p="' + focus + '"]')) box.querySelector('[data-p="' + focus + '"]').focus();
    [].forEach.call(document.querySelectorAll(".pin[data-code]"), function (p) { p.classList.toggle("on", p.dataset.code === code); });
  }
  function minutes(heads) { return heads.length > 1 && heads[1].textContent === "·" || heads.length > 1 && heads[0].textContent === "·" ? 30 : 60; }
  function pick(c) { code = c; var clear = document.getElementById("sumClear"); if (grid.querySelector('.slot.sel:not([data-code="' + c + '"])')) clear.click(); draw(); }
  function tap(i) { var s = slot(i); if (s && !s.disabled) s.click(); }
  box.addEventListener("pointerdown", function (e) { var b = e.target.closest("button"); if (b) { from = +b.dataset.p; tap(from); } });
  document.addEventListener("pointerup", function (e) {      // dragging from one slice to another picks the end too
    var el = from !== null && document.elementFromPoint(e.clientX, e.clientY), b = el && el.closest("#pie button");
    if (b && +b.dataset.p !== from) tap(+b.dataset.p); from = null;
  });
  box.addEventListener("click", function (e) { var b = e.target.closest("button"); if (b && e.detail === 0) tap(+b.dataset.p); });
  document.addEventListener("click", function (e) { var p = e.target.closest(".pin[data-code], .rname"); if (p) pick(p.dataset.code || p.dataset.rowcode); });
  new MutationObserver(draw).observe(grid, { childList: true });
  new MutationObserver(draw).observe(document.getElementById("pins"), { childList: true });
})();
