/* Blue Glaze: restore the supplied mosaic, live Tehran sky and selectable-hour π sun.
   Decorative only; all booking state remains in the shared application. */
(function () {
  "use strict";
  var DESIGN = "design-2", root = document.documentElement;
  var box = document.querySelector(".hero-photo"), hero = box && box.closest(".hero");
  if (!box || !hero) return;
  var PI = "31415926535897932384626433832795";
  var calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var K = [
    [10, "#3f97e3", "#e2f5ff", "#ffc24b", "#ffffff"],
    [14, "#2a86da", "#c9ecff", "#ffb300", "#ffffff"],
    [17, "#2f74c4", "#ffe3ae", "#ffa726", "#fff3d6"],
    [19, "#2a55a8", "#f3b98c", "#ff8a4c", "#ffe0cc"],
    [21, "#10245f", "#3f6fc0", "#e9b45a", "#cfe0ff"]
  ];
  var MOON = ["", "#070d22", "#101c40", "#9c8450", "#66759c"];
  function active() { return root.getAttribute("data-site-design") === DESIGN; }
  function mix(a, b, t) {
    return "#" + [1, 3, 5].map(function (i) {
      return Math.round(parseInt(a.substr(i, 2), 16) * (1 - t) + parseInt(b.substr(i, 2), 16) * t).toString(16).padStart(2, "0");
    }).join("");
  }
  function at(h) {
    var j = 1;
    while (j < K.length - 1 && K[j][0] < h) j++;
    var a = K[j - 1], b = K[j], t = Math.min(1, Math.max(0, (h - a[0]) / (b[0] - a[0])));
    return [h, mix(a[1], b[1], t), mix(a[2], b[2], t), mix(a[3], b[3], t), mix(a[4], b[4], t)];
  }
  function tehran() {
    var value = new Intl.DateTimeFormat("en-GB", { hour: "numeric", hourCycle: "h23", timeZone: "Asia/Tehran" }).format(new Date());
    return Math.min(21, Math.max(10, +value));
  }
  var sun = document.createElement("canvas");
  var glaze = document.createElement("canvas");
  var x = sun.getContext("2d"), logo = new Image();
  sun.className = "glaze-sun";
  sun.setAttribute("data-design-art", DESIGN);
  sun.setAttribute("aria-hidden", "true");
  glaze.className = "glaze";
  glaze.setAttribute("data-design-art", DESIGN);
  glaze.setAttribute("aria-hidden", "true");
  box.appendChild(sun);
  hero.prepend(glaze);
  logo.src = "img/logo.webp";

  var note = document.createElement("p");
  note.className = "sun-note";
  note.setAttribute("data-design-art", DESIGN);
  note.textContent = "طول پرتوها رقم‌های π است و پرتوهای طلایی، عددهای اول.";
  box.appendChild(note);

  var row = document.createElement("div");
  row.className = "skyhours";
  row.setAttribute("data-design-art", DESIGN);
  row.setAttribute("role", "group");
  row.setAttribute("aria-label", "آسمانِ ساعت‌ها");
  hero.appendChild(row);

  var pick = null, fromPie = false, hour = tehran(), lit = root.hasAttribute("data-night") ? 0 : 1;
  var W = 0, raf = 0, last = 0, seen = true, moving30 = true;
  function night() { return root.hasAttribute("data-night"); }
  function choose(h, pie) {
    pick = h; fromPie = !!pie;
    Array.prototype.forEach.call(row.children, function (button) {
      button.setAttribute("aria-pressed", h !== null && +button.dataset.h === Math.floor(h) ? "true" : "false");
    });
    sky(); wake();
  }
  function sky() {
    var c = night() ? MOON : at(pick === null ? tehran() : pick);
    hero.style.setProperty("--sky1", c[1]);
    hero.style.setProperty("--sky2", c[2]);
  }
  for (var h = 10; h < 22; h++) {
    var button = document.createElement("button");
    button.type = "button";
    button.dataset.h = h;
    button.textContent = h.toLocaleString("fa-IR");
    button.setAttribute("aria-label", "دیدن آسمان ساعت " + button.textContent);
    button.setAttribute("aria-pressed", "false");
    button.addEventListener("click", function () {
      var value = +this.dataset.h;
      choose(this.getAttribute("aria-pressed") === "true" ? null : value, false);
    });
    row.appendChild(button);
  }

  var pie = document.getElementById("pie"), pieObserver = null;
  function syncPie() {
    if (!pie) return;
    var selected = pie.querySelector("button.sel");
    if (selected) choose(10 + Number(selected.dataset.p) / 2, true);
    else if (fromPie) choose(null, false);
  }
  if (pie && window.MutationObserver) {
    pieObserver = new MutationObserver(syncPie);
    pieObserver.observe(pie, { childList: true, subtree: true, attributes: true, attributeFilter: ["class", "data-p"] });
  }

  function draw(t) {
    if (!W) return false;
    var target = pick === null ? tehran() : pick;
    var on = !night() || pick !== null ? 1 : 0;
    var k = calm ? 1 : .09;
    hour += (target - hour) * k;
    lit += (on - lit) * k;
    var c = at(hour), gold = mix(MOON[3], c[3], lit), ray = mix(MOON[4], c[4], lit);
    var R = W / 2, d = sun.width / W;
    x.setTransform(d, 0, 0, d, 0, 0);
    x.clearRect(0, 0, W, W);
    x.translate(R, R);
    var gradient = x.createRadialGradient(0, 0, R * .4, 0, 0, R);
    gradient.addColorStop(0, gold + (lit > .5 ? "99" : "33"));
    gradient.addColorStop(1, gold + "00");
    x.fillStyle = gradient;
    x.beginPath(); x.arc(0, 0, R, 0, 7); x.fill();
    x.textAlign = "center"; x.textBaseline = "middle"; x.direction = "ltr"; x.lineCap = "round";
    var spin = calm ? 0 : t / 120000 * 6.2832;
    var grow = calm ? 1 : Math.min(1, t / 1400);
    for (var i = 0; i < 32; i++) {
      var angle = i / 32 * 6.2832 - 1.5708 + spin;
      var co = Math.cos(angle), si = Math.sin(angle), n = i + 1, prime = n > 1;
      for (var q = 2; q * q <= n; q++) if (n % q === 0) prime = false;
      var radius = R * (.56 + Number(PI[i]) * .028 * grow);
      x.strokeStyle = prime ? gold : ray;
      x.lineWidth = R * (prime ? .034 : .018);
      x.beginPath(); x.moveTo(co * R * .53, si * R * .53); x.lineTo(co * radius, si * radius); x.stroke();
      x.fillStyle = i ? ray : gold;
      x.font = "700 " + R * (i ? .11 : .15) + "px Vazirmatn,Tahoma,sans-serif";
      x.fillText(i ? PI[i] : PI[i] + ".", co * R * .92, si * R * .92);
    }
    x.fillStyle = "#14204a"; x.beginPath(); x.arc(0, 0, R * .5, 0, 7); x.fill();
    x.globalAlpha = .72 + .28 * lit;
    if (logo.naturalWidth) {
      var w = R * .92, hh = w * logo.naturalHeight / logo.naturalWidth;
      x.drawImage(logo, -w / 2, -hh / 2, w, hh);
    }
    x.globalAlpha = 1;
    return Math.abs(target - hour) + Math.abs(on - lit) > .01;
  }

  function mosaic() {
    var w = hero.clientWidth, h = hero.clientHeight;
    if (!w || !h) return;
    var d = Math.min(window.devicePixelRatio || 1, 1.5), g = glaze.getContext("2d");
    glaze.width = w * d; glaze.height = h * d; g.scale(d, d);
    var u = w > 800 ? 30 : 22;
    var colors = ["#123a9c", "#1b56c4", "#0f7f95", "#17a9b5", "#3fd0c9", "#7cc4f2", "#123a9c", "#eef8ff", "#0c2b78", "#2a6fd6"];
    function rnd(i) { var value = Math.sin(i * 127.1 + 311.7) * 43758.5453; return value - Math.floor(value); }
    for (var j = 0; j * u < h; j++) {
      for (var i = 0; i * u < w; i++) {
        var key = j * 977 + i;
        var edge = Math.max(Math.abs((i + .5) * u / w - .5) * 2, Math.abs((j + .5) * u / h - .5) * 1.8);
        var keep = Math.min(1, (edge - .86 + (rnd(key) - .5) * .3) * 3.4);
        if (keep <= .05) continue;
        g.globalAlpha = keep;
        g.fillStyle = colors[Number(PI[(i * 3 + j * 7) % 32])];
        g.beginPath();
        [[0, 0], [1, 0], [1, 1], [0, 1]].forEach(function (point, n) {
          g.lineTo((i + point[0] * .86 + (rnd(key + n) - .5) * .3) * u,
            (j + point[1] * .86 + (rnd(key + n + 9) - .5) * .3) * u);
        });
        g.fill();
      }
    }
  }

  function size() {
    var width = sun.clientWidth;
    if (!width) return;
    var d = Math.min(window.devicePixelRatio || 1, 2);
    W = width;
    sun.width = sun.height = Math.round(width * d);
    mosaic();
    draw(window.performance.now());
    wake();
  }
  function frame(t) {
    raf = 0;
    if (!active() || !seen || document.hidden) return;
    var moving = moving30;
    if (t - last > (moving30 ? 32 : 80)) { last = t; moving30 = draw(t); }
    if (!calm || moving) raf = window.requestAnimationFrame(frame);
  }
  function wake() {
    if (active() && seen && !document.hidden && !raf) raf = window.requestAnimationFrame(frame);
  }
  function syncDesign() {
    if (active()) {
      size(); sky(); draw(window.performance.now()); wake();
    } else if (raf) {
      window.cancelAnimationFrame(raf); raf = 0;
    }
  }

  sun.addEventListener("pointerdown", function (event) {
    if (!active()) return;
    var ripple = document.createElement("span");
    ripple.className = "rip";
    ripple.style.left = event.clientX + "px";
    ripple.style.top = event.clientY + "px";
    document.body.appendChild(ripple);
    window.setTimeout(function () { if (ripple.parentNode) ripple.parentNode.removeChild(ripple); }, 950);
  });
  window.addEventListener("resize", size);
  window.addEventListener("load", size);
  document.addEventListener("visibilitychange", wake);
  document.addEventListener("pi-theme", function () { sky(); wake(); });
  if (window.IntersectionObserver) new IntersectionObserver(function (entries) {
    seen = entries[0].isIntersecting;
    if (seen) wake();
    else if (raf) { window.cancelAnimationFrame(raf); raf = 0; }
  }).observe(hero);
  if (window.ResizeObserver) new ResizeObserver(size).observe(hero);
  if (window.MutationObserver) new MutationObserver(syncDesign).observe(root, {
    attributes: true, attributeFilter: ["data-site-design", "data-night"]
  });
  logo.onload = size;
  sky(); size(); syncDesign();
})();