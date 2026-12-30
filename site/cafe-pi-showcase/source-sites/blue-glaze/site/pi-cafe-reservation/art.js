/* Hero: static glaze mosaic, the π sun (ray n is as long as the n-th digit; primes are golden), and the hour that lights it. */
(function () {
  "use strict";
  var box = document.querySelector(".hero-photo"), hero = box && box.closest(".hero"); if (!box) return;
  var PI = "31415926535897932384626433832795", root = document.documentElement;
  var calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  // hour, sky top, sky low, gold, ray
  var K = [[10, "#3f97e3", "#e2f5ff", "#ffc24b", "#ffffff"], [14, "#2a86da", "#c9ecff", "#ffb300", "#ffffff"], [17, "#2f74c4", "#ffe3ae", "#ffa726", "#fff3d6"],
    [19, "#2a55a8", "#f3b98c", "#ff8a4c", "#ffe0cc"], [21, "#10245f", "#3f6fc0", "#e9b45a", "#cfe0ff"]];
  var MOON = ["", "#070d22", "#101c40", "#9c8450", "#66759c"];
  function mix(a, b, t) { return "#" + [1, 3, 5].map(function (i) { return Math.round(parseInt(a.substr(i, 2), 16) * (1 - t) + parseInt(b.substr(i, 2), 16) * t).toString(16).padStart(2, "0"); }).join(""); }
  function at(h) {
    var j = 1; while (j < K.length - 1 && K[j][0] < h) j++;
    var a = K[j - 1], b = K[j], t = Math.min(1, Math.max(0, (h - a[0]) / (b[0] - a[0])));
    return [h, mix(a[1], b[1], t), mix(a[2], b[2], t), mix(a[3], b[3], t), mix(a[4], b[4], t)];
  }
  function tehran() { var p = new Intl.DateTimeFormat("en-GB", { hour: "numeric", hourCycle: "h23", timeZone: "Asia/Tehran" }).format(new Date()); return Math.min(21, Math.max(10, +p)); }
  var sun = document.createElement("canvas"), glaze = document.createElement("canvas"), x = sun.getContext("2d"), logo = new Image();
  sun.setAttribute("aria-hidden", "true"); glaze.className = "glaze"; glaze.setAttribute("aria-hidden", "true");
  box.appendChild(sun); hero.prepend(glaze); logo.src = "img/logo.webp";
  var note = document.createElement("p"); note.className = "sun-note"; note.textContent = "طول پرتوها رقم‌های π است و پرتوهای طلایی، عددهای اول."; box.appendChild(note);
  var row = document.createElement("div"); row.className = "skyhours"; row.setAttribute("role", "group"); row.setAttribute("aria-label", "آسمانِ ساعت‌ها"); hero.appendChild(row);

  var pick = null, fromPie = false, hour = tehran(), lit = root.hasAttribute("data-night") ? 0 : 1, W = 0, raf = 0, last = 0, seen = true;
  function night() { return root.hasAttribute("data-night"); }
  function choose(h, pie) {
    pick = h; fromPie = !!pie;
    [].forEach.call(row.children, function (b) { b.setAttribute("aria-pressed", h !== null && +b.dataset.h === Math.floor(h)); });
    sky(); wake();
  }
  // the sky is a registered CSS property, so the browser does the smooth transition
  function sky() {
    var c = night() ? MOON : at(pick === null ? tehran() : pick);
    hero.style.setProperty("--sky1", c[1]); hero.style.setProperty("--sky2", c[2]);
  }
  for (var h = 10; h < 22; h++) {
    var b = document.createElement("button"); b.type = "button"; b.dataset.h = h; b.textContent = h.toLocaleString("fa-IR");
    b.setAttribute("aria-label", "دیدن آسمان ساعت " + b.textContent); b.setAttribute("aria-pressed", "false");
    b.onclick = function () { var v = +this.dataset.h; choose(this.getAttribute("aria-pressed") === "true" ? null : v); };
    row.appendChild(b);
  }
  var pie = document.getElementById("pie");
  if (pie) new MutationObserver(function () {
    var s = pie.querySelector("button.sel");
    if (s) choose(10 + s.dataset.p / 2, true); else if (fromPie) choose(null);
  }).observe(pie, { childList: true });

  function draw(t) {
    var target = pick === null ? tehran() : pick, on = !night() || pick !== null ? 1 : 0, k = calm ? 1 : .09;
    hour += (target - hour) * k; lit += (on - lit) * k;
    var c = at(hour), gold = mix(MOON[3], c[3], lit), ray = mix(MOON[4], c[4], lit), R = W / 2, d = sun.width / W;
    x.setTransform(d, 0, 0, d, 0, 0); x.clearRect(0, 0, W, W); x.translate(R, R);
    var g = x.createRadialGradient(0, 0, R * .4, 0, 0, R); g.addColorStop(0, gold + (lit > .5 ? "99" : "33")); g.addColorStop(1, gold + "00");
    x.fillStyle = g; x.beginPath(); x.arc(0, 0, R, 0, 7); x.fill();
    x.textAlign = "center"; x.textBaseline = "middle"; x.direction = "ltr"; x.lineCap = "round";
    var spin = calm ? 0 : t / 120000 * 6.2832, grow = calm ? 1 : Math.min(1, t / 1400);
    for (var i = 0; i < 32; i++) {
      var a = i / 32 * 6.2832 - 1.5708 + spin, co = Math.cos(a), si = Math.sin(a), n = i + 1, prime = n > 1;
      for (var q = 2; q * q <= n; q++) if (n % q === 0) prime = false;
      var r = R * (.56 + PI[i] * .028 * grow);
      x.strokeStyle = prime ? gold : ray; x.lineWidth = R * (prime ? .034 : .018);
      x.beginPath(); x.moveTo(co * R * .53, si * R * .53); x.lineTo(co * r, si * r); x.stroke();
      x.fillStyle = i ? ray : gold; x.font = "700 " + R * (i ? .11 : .15) + "px Vazirmatn,Tahoma,sans-serif";
      x.fillText(i ? PI[i] : PI[i] + ".", co * R * .92, si * R * .92); // digits stay upright
    }
    x.fillStyle = "#14204a"; x.beginPath(); x.arc(0, 0, R * .5, 0, 7); x.fill();
    x.globalAlpha = .72 + .28 * lit;
    if (logo.naturalWidth) { var w = R * .92, hh = w * logo.naturalHeight / logo.naturalWidth; x.drawImage(logo, -w / 2, -hh / 2, w, hh); }
    x.globalAlpha = 1;
    return Math.abs(target - hour) + Math.abs(on - lit) > .01;
  }
  // 30 frames a second at most, and nothing at all when the hero is off screen or the tab is hidden
  function frame(t) {
    raf = 0; if (!seen || document.hidden) return;
    var moving = moving30;
    if (t - last > (moving30 ? 32 : 80)) { last = t; moving30 = draw(t); }
    if (!calm || moving) raf = requestAnimationFrame(frame);
  }
  function wake() { if (!raf && W) raf = requestAnimationFrame(frame); }

  // the mosaic is painted once per size; CSS dims it at night and moves the glint
  function mosaic() {
    var w = hero.clientWidth, h = hero.clientHeight, d = Math.min(devicePixelRatio || 1, 1.5), g = glaze.getContext("2d");
    glaze.width = w * d; glaze.height = h * d; g.scale(d, d);
    var u = w > 800 ? 30 : 22, col = ["#123a9c", "#1b56c4", "#0f7f95", "#17a9b5", "#3fd0c9", "#7cc4f2", "#123a9c", "#eef8ff", "#0c2b78", "#2a6fd6"];
    function rnd(i) { var v = Math.sin(i * 127.1 + 311.7) * 43758.5453; return v - Math.floor(v); }
    for (var j = 0; j * u < h; j++) for (var i = 0; i * u < w; i++) {
      var k = j * 977 + i, edge = Math.max(Math.abs((i + .5) * u / w - .5) * 2, Math.abs((j + .5) * u / h - .5) * 1.8);
      var keep = Math.min(1, (edge - .86 + (rnd(k) - .5) * .3) * 3.4); if (keep <= .05) continue;
      g.globalAlpha = keep; g.fillStyle = col[+PI[(i * 3 + j * 7) % 32]]; g.beginPath();
      [[0, 0], [1, 0], [1, 1], [0, 1]].forEach(function (p, n) { g.lineTo((i + p[0] * .86 + (rnd(k + n) - .5) * .3) * u, (j + p[1] * .86 + (rnd(k + n + 9) - .5) * .3) * u); });
      g.fill();
    }
  }
  function size() {
    var w = sun.clientWidth; if (!w) return;
    var d = Math.min(devicePixelRatio || 1, 2); W = w; sun.width = sun.height = Math.round(w * d); mosaic(); draw(performance.now()); wake();
  }
  var moving30 = true, timer; new ResizeObserver(function () { clearTimeout(timer); timer = setTimeout(size, 100); }).observe(hero);
  new IntersectionObserver(function (e) { seen = e[0].isIntersecting; wake(); }).observe(hero);
  document.addEventListener("visibilitychange", wake);
  document.addEventListener("pi-theme", function () { sky(); wake(); });
  logo.onload = size; sky(); size();
})();
