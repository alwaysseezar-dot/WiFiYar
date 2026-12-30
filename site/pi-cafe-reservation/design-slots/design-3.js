/* Pi Sun over the pool: restore the original live sky, stars and rippling-water canvas.
   Decorative only; booking rules and availability stay in app.js. */
(function () {
  "use strict";
  var DESIGN = "design-3", root = document.documentElement;
  var box = document.querySelector(".hero-photo"), hero = box && box.closest(".hero");
  if (!box || !hero) return;
  var NS = "http://www.w3.org/2000/svg";
  var calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  function active() { return root.getAttribute("data-site-design") === DESIGN; }
  function el(parent, tag, attrs, value) {
    var out = document.createElementNS(NS, tag);
    Object.keys(attrs || {}).forEach(function (key) { out.setAttribute(key, attrs[key]); });
    if (value) out.textContent = value;
    parent.appendChild(out);
    return out;
  }

  var digits = "31415926535897932384626433832795", count = digits.length;
  var svg = el(document.createDocumentFragment(), "svg", {
    viewBox: "0 0 400 400", "class": "ring-mark", "data-design-art": DESIGN,
    "aria-hidden": "true", "focusable": "false"
  });
  var ring = el(svg, "g", { "class": "ring" });
  function point(index, radius) {
    var angle = index / count * 2 * Math.PI - Math.PI / 2;
    return [200 + radius * Math.cos(angle), 200 + radius * Math.sin(angle)];
  }
  for (var i = 0; i < count; i++) {
    var digit = Number(digits.charAt(i)), n = i + 1, prime = n > 1;
    for (var d = 2; d * d <= n; d++) if (n % d === 0) { prime = false; break; }
    var a = point(i, 103), b = point(i, 112 + digit * 5.2), c = point(i, 181);
    el(ring, "line", {
      x1: a[0].toFixed(2), y1: a[1].toFixed(2), x2: b[0].toFixed(2), y2: b[1].toFixed(2),
      "class": prime ? "p" : "r"
    });
    el(ring, "text", {
      x: c[0].toFixed(2), y: c[1].toFixed(2), "class": i === 0 ? "first" : ""
    }, i === 0 ? "۳." : "۰۱۲۳۴۵۶۷۸۹".charAt(digit));
  }
  box.appendChild(svg);

  var logo = document.createElement("img");
  logo.src = "img/logo.webp";
  logo.alt = "";
  logo.setAttribute("aria-hidden", "true");
  logo.setAttribute("data-design-art", DESIGN);
  box.appendChild(logo);

  var cv = document.createElement("canvas");
  cv.className = "pool-water";
  cv.setAttribute("data-design-art", DESIGN);
  cv.setAttribute("aria-hidden", "true");
  hero.appendChild(cv);

  var stars = document.createElement("div");
  stars.className = "stars";
  stars.setAttribute("data-design-art", DESIGN);
  stars.setAttribute("aria-hidden", "true");
  hero.appendChild(stars);
  [
    ["e<sup>iπ</sup>+1=0", 4, 14], ["πr²", 70, 8], ["√π", 42, 34],
    ["π²/6", 8, 74], ["2πr", 82, 62], ["sin π=0", 76, 118], ["2π√(L/g)", 3, 140]
  ].forEach(function (item, index) {
    var star = document.createElement("span");
    star.innerHTML = item[0];
    star.style.left = item[1] + "%";
    star.style.top = item[2] + "px";
    star.style.animationDelay = -index * .7 + "s";
    stars.appendChild(star);
  });

  var K = [
    [10, "#2f86d8", "#a9dbf7", "#2aa5b5", "#0d5c80", "#ffffff", "#ffc24b"],
    [14, "#1f74cc", "#a5d8fb", "#22a2bd", "#0a577f", "#fff6d8", "#ffc24b"],
    [17, "#3468ae", "#ffc469", "#2a8ea6", "#0c466d", "#ffe3b8", "#ff9d3d"],
    [19, "#353a78", "#ff8b55", "#3d5f8f", "#14305a", "#ffc9cc", "#ff7d5c"],
    [22, "#060f36", "#20336f", "#143a6b", "#06142f", "#d5e0ff", "#ffd98a"]
  ];
  var dm = window.matchMedia("(prefers-color-scheme: dark)");
  var vars = ["--sky1", "--sky2", "--w1", "--w2", "--ray", "--prime"];
  var colors = [], night = 0;
  var cur = dm.matches ? (calm ? 21.5 : 17) : 13;
  var velocity = 0, target = dm.matches ? 21.5 : 13, picked = false;
  function mix(a, b, t) {
    return "#" + [1, 3, 5].map(function (i) {
      return ("0" + Math.round(parseInt(a.substr(i, 2), 16) * (1 - t) + parseInt(b.substr(i, 2), 16) * t).toString(16)).slice(-2);
    }).join("");
  }
  function sky(hour) {
    var n = 1;
    while (n < K.length - 1 && K[n][0] < hour) n++;
    var a = K[n - 1], b = K[n];
    var t = Math.max(0, Math.min(1, (hour - a[0]) / (b[0] - a[0])));
    vars.forEach(function (name, index) {
      colors[index] = mix(a[index + 1], b[index + 1], t);
      if (dm.matches) colors[index] = mix(colors[index], "#050c28", index < 4 ? .42 : .18);
      hero.style.setProperty(name, colors[index]);
    });
    night = Math.max(0, Math.min(1, (hour - 18.5) / 2));
    stars.style.opacity = night;
    if (active()) {
      var set = Math.max(0, Math.min(1, (hour - 14) / 7));
      box.style.transform = "translateY(" + set * set * 100 + "px)";
    } else {
      box.style.removeProperty("transform");
    }
  }

  var g = cv.getContext("2d"), rings = [], W = 0, H = 0, last = 0, seen = true;
  var running = false, frameId = 0;
  function size() {
    var top = box.offsetTop + box.offsetHeight - 2, wide = window.innerWidth > 720;
    cv.style.top = wide ? "" : top + "px";
    cv.style.height = wide ? "" : (hero.clientHeight - top) + "px";
    W = cv.width = cv.clientWidth;
    H = cv.height = cv.clientHeight;
  }
  function draw(t) {
    if (!W || !H) return;
    var gradient = g.createLinearGradient(0, 0, 0, H);
    gradient.addColorStop(0, colors[2]);
    gradient.addColorStop(1, colors[3]);
    g.globalAlpha = 1;
    g.fillStyle = gradient;
    g.fillRect(0, 0, W, H);
    g.strokeStyle = colors[5];
    g.lineCap = "round";
    g.lineWidth = 3;
    for (var i = 0, y = 8; y < H && i < 18; i++, y += 8) {
      var width = (30 + i * 5) * (.55 + .45 * Math.sin(t / 850 + i * 1.7));
      var x = box.offsetLeft + box.offsetWidth / 2 - cv.offsetLeft + Math.sin(t / 1400 + i * .9) * (6 + i * 1.6);
      g.globalAlpha = Math.max(0, .8 - i * .045) * (W < 720 ? .55 : 1);
      g.beginPath(); g.moveTo(x - width / 2, y); g.lineTo(x + width / 2, y); g.stroke();
    }
    g.lineWidth = 2;
    rings = rings.filter(function (item) { item.r += 3.2; return item.r < 130; });
    rings.forEach(function (item) {
      if (item.r < 0) return;
      g.globalAlpha = 1 - item.r / 130;
      g.beginPath(); g.ellipse(item.x, item.y, item.r, item.r * .34, 0, 0, 7); g.stroke();
    });
  }
  // The canvas is intentionally display:none while Pi Sun is inactive. Its first
  // size() call can therefore see a zero-width box. Observe its transition back
  // into layout so activation always initializes the backing bitmap dimensions.
  if (window.ResizeObserver) {
    var canvasLayoutObserver = new ResizeObserver(function (entries) {
      if (active() && entries.some(function (entry) { return entry.contentRect.width > 0; })) {
        size(); draw(window.performance.now());
      }
    });
    canvasLayoutObserver.observe(cv);
  }

  function frame(t) {
    frameId = 0;
    if (!active() || !seen || document.hidden) { running = false; return; }
    frameId = window.requestAnimationFrame(frame);
    var dt = (t - last) / 1000;
    if (dt < .032) return;
    last = t;
    dt = Math.min(dt, .05);
    if (!picked) target = dm.matches ? 21.5 : 15.5 - 5.5 * Math.cos(t / 12000 + 1.1);
    var q = !picked && dm.matches ? .7 : 2;
    velocity += (q * q * (target - cur) - 2 * q * velocity) * dt;
    cur += velocity * dt;
    sky(cur);
    draw(t);
  }
  function run() {
    if (!running && !calm && active() && seen && !document.hidden) {
      running = true;
      frameId = window.requestAnimationFrame(frame);
    }
  }
  function syncDesign() {
    if (active()) {
      hero.classList.add("alive");
      size(); sky(cur); draw(window.performance.now()); run();
    } else {
      if (frameId) window.cancelAnimationFrame(frameId);
      frameId = 0; running = false;
      hero.classList.remove("alive");
      box.style.removeProperty("transform");
    }
  }

  cv.addEventListener("pointerdown", function (event) {
    if (!active()) return;
    [0, -18, -36].forEach(function (radius) {
      rings.push({ x: event.offsetX, y: event.offsetY, r: radius });
    });
  });
  document.addEventListener("click", function (event) {
    var button = event.target.closest && event.target.closest("#pie button");
    var label = button && (button.querySelector("span") || (button.previousElementSibling && button.previousElementSibling.querySelector("span")));
    if (!label) return;
    var hour = parseInt(label.textContent.replace(/[۰-۹]/g, function (c) {
      return "۰۱۲۳۴۵۶۷۸۹".indexOf(c);
    }), 10);
    if (hour >= 0) {
      picked = true; target = hour;
      if (calm && active()) { sky(hour); draw(0); }
      run();
    }
  }, true);
  window.addEventListener("resize", function () { size(); draw(0); });
  window.addEventListener("load", function () { size(); draw(0); });
  document.addEventListener("visibilitychange", run);
  if (dm.addEventListener) dm.addEventListener("change", function () {
    if (!picked) { target = dm.matches ? 21.5 : 13; if (calm) cur = target; }
    sky(cur); draw(0); run();
  });
  if (window.IntersectionObserver) new IntersectionObserver(function (entries) {
    seen = entries[0].isIntersecting;
    if (seen) run();
    else {
      if (frameId) window.cancelAnimationFrame(frameId);
      frameId = 0; running = false;
    }
  }).observe(hero);
  if (window.MutationObserver) new MutationObserver(syncDesign).observe(root, {
    attributes: true, attributeFilter: ["data-site-design"]
  });
  hero.classList.remove("alive");
  sky(cur); size(); draw(0); syncDesign();
})();