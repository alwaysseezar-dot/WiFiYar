/* Drifting, slowly reshaping clouds and (on the portal) a strip of water with the sun's reflection. Decoration only. */
(function () {
  var calm = matchMedia('(prefers-reduced-motion:reduce)').matches, dm = matchMedia('(prefers-color-scheme:dark)');
  var hero = document.querySelector('.hero'), brand = document.querySelector('body.pi:not(.cafe-order) > header .brand');
  var host = hero || (document.body.classList.contains('pi') && document.body);
  if (!host) return;
  function night() { return hero ? document.documentElement.hasAttribute('data-night') : dm.matches; }
  function canvas(cls, parent, before) { var c = document.createElement('canvas'); c.className = cls; c.setAttribute('aria-hidden', 'true'); parent.insertBefore(c, before); return c; }
  var sky = canvas('pi-clouds', host, hero ? hero.firstElementChild.nextSibling : host.firstChild), water = brand && canvas('pi-water', brand.parentNode, brand.nextSibling), rings = [];
  var N = 24, C = [[.12, 30, 4.6, 0], [.62, 74, 3.6, 1], [.86, 18, 3, 2]];   // start, height, speed px/s, shape
  function shape(k, i) {   // the pictures a cloud slowly gathers into: pi, heart, crescent
    var u = i / N, a = u * 2 * Math.PI;
    if (k === 0) return i < 10 ? [-24 + i * 5.3, -15 + (i ? 0 : 4)] : i < 17 ? [-11 - (i - 10) * (i > 14 ? 1.6 : .4), -10 + (i - 10) * 5] : [11 + (i > 21 ? (i - 21) * 3 : 0), -10 + (i - 17) * 5 - (i > 21 ? 4 : 0)];
    if (k === 1) return [1.5 * 16 * Math.pow(Math.sin(a), 3), -1.5 * (13 * Math.cos(a) - 5 * Math.cos(2 * a) - 2 * Math.cos(3 * a) - Math.cos(4 * a))];
    var h = i % 12 / 11 * 4.4 + .94, out = i < 12;
    return [(out ? 23 : 17) * Math.cos(h) + (out ? 0 : 9), (out ? 23 : 17) * Math.sin(h)];
  }
  function sm(x) { x = Math.max(0, Math.min(1, x)); return x * x * (3 - 2 * x); }
  function cloud(g, t, c, x) {
    var p = (t / 1000 + 36 - 16 - c[3] * 12) % 36, m = calm ? 0 : sm((p - 18) / 6) * (1 - sm((p - 30) / 6)), i;
    g.beginPath();
    for (i = 0; i < N; i++) {
      var w = Math.sin(t / 2600 + i * 1.9 + c[3]), q = shape(c[3], i);
      var nx = (i % 8 - 3.5) * 6 + 3 * Math.sin(i * 2.4 + t / 4100), ny = (i < 8 ? 3 : i < 16 ? -2 : 0) - (i % 8 > 1 && i % 8 < 6 ? (i >> 3) * 3 : 0) + 1.5 * w;
      var px = x + nx + (q[0] * .85 - nx) * m, py = c[1] + ny + (q[1] * .85 - ny) * m, r = (i % 8 > 1 && i % 8 < 6 ? 6.5 : 4.5) * (1 + .18 * w) * (1 - m) + 2.9 * m;
      g.moveTo(px + r, py); g.arc(px, py, r, 0, 7);
    }
    g.fill();
  }
  function tint(g, w, dark) {   // the sky follows the real hour, very gently
    var h = new Date().getHours(), col = dark ? (h >= 17 && h < 21 ? '150,80,140' : null) : h >= 5 && h < 10 ? '255,190,140' : h >= 16 && h < 19 ? '255,150,90' : h >= 19 || h < 5 ? '150,140,215' : null;
    if (!col) return;
    var gr = g.createLinearGradient(0, 0, 0, 230); gr.addColorStop(0, 'rgba(' + col + ',.12)'); gr.addColorStop(.45, 'rgba(' + col + ',.34)'); gr.addColorStop(1, 'rgba(' + col + ',0)');
    g.fillStyle = gr; g.fillRect(0, 0, w, 230);
  }
  function stars(g, w, t) {   // a few small silver pi formulas at night
    g.fillStyle = '#d5e0ff'; g.font = '11px Georgia,serif'; g.direction = 'ltr';
    [['cos π=−1', .04, 34], ['πr²', .84, 22], ['√π', .76, 108], ['π²/6', .09, 120]].forEach(function (f, i) { g.globalAlpha = .28 + .22 * Math.sin(t / 1600 + i * 2.1); g.fillText(f[0], f[1] * w, f[2]); });
    [[.22, 70], [.3, 16], [.68, 48], [.93, 76], [.14, 92]].forEach(function (p, i) { g.globalAlpha = .4 + .3 * Math.sin(t / 900 + i * 3); g.fillRect(p[0] * w, p[1], 1.6, 1.6); });
  }
  window.piLily = function (g, x, y, k, color, t) {
    y += calm ? 0 : Math.sin(t / 900 + x) * 1.2;
    g.save(); g.translate(x, y); g.scale(k, k); g.globalAlpha = .95;
    g.fillStyle = '#2f8f6b'; g.beginPath(); g.moveTo(0, 3); g.ellipse(0, 3, 14, 4.5, 0, .5, 6); g.fill();
    g.fillStyle = color;
    [-1.15, -.6, 0, .6, 1.15].forEach(function (a) { g.save(); g.rotate(a); g.beginPath(); g.ellipse(0, -5, 2.4, 6, 0, 0, 7); g.fill(); g.restore(); });
    g.fillStyle = '#ffc24b'; g.beginPath(); g.arc(0, -1.5, 2, 0, 7); g.fill(); g.restore();
  };
  function fit(c) { var w = c.clientWidth, h = c.clientHeight, d = Math.min(devicePixelRatio || 1, 2); if (c.width !== w * d || c.height !== h * d) { c.width = w * d; c.height = h * d; } var g = c.getContext('2d'); g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, w, h); return { g: g, w: w, h: h }; }
  function draw(t) {
    var s = fit(sky), g = s.g, dark = night();
    if (!hero) { tint(g, s.w, dark); if (dark) stars(g, s.w, t); }
    g.fillStyle = dark ? '#9fb4e8' : '#ffffff'; g.globalAlpha = dark ? .12 : .42;
    if (hero) {
      var mobile = s.w <= 720, sun = hero.querySelector('.hero-photo'), sr = sun.getBoundingClientRect(), cr = sky.getBoundingClientRect();
      var cx = sr.left + sr.width / 2 - cr.left, cy = sr.top + sr.height / 2 - cr.top;
      var radius = Math.min(sr.width, sr.height) * .49 + 3;
      // The circular cut-out protects the Pi dial; desktop text boxes are also excluded.
      g.save(); g.beginPath(); g.rect(0, 0, s.w, s.h); g.moveTo(cx + radius, cy); g.arc(cx, cy, radius, 0, Math.PI * 2);
      if (!mobile) {
        hero.querySelectorAll('.tag, h1, p, .hero-actions').forEach(function (el) {
          var b = el.getBoundingClientRect(), pad = 4;
          g.rect(b.left - cr.left - pad, b.top - cr.top - pad, b.width + pad * 2, b.height + pad * 2);
        });
      }
      g.clip('evenodd');
      if (mobile) {
        [[36, 0, 0, 0, 26], [112, 0, 0, 1, s.w - 26], [174, 0, 0, 2, 26]].forEach(function (c, i) {
          cloud(g, t, c, c[4] + Math.sin(t / 4600 + i * 2) * 5, .58);
        });
      } else {
        [[14, 0, 0, 0, s.w * .42], [23, 0, 0, 1, s.w * .47], [10, 0, 0, 2, s.w * .52]].forEach(function (c, i) {
          cloud(g, t, c, c[4] + Math.sin(t / 5200 + i * 2) * 14, .64);
        });
      }
      g.restore();
    } else {
      C.forEach(function (c) { cloud(g, t, c, (c[0] * s.w + t * c[2] / 1000) % (s.w + 110) - 55, 1); });
    }
    if (!water) return;
    var w = fit(water), q = w.g, x, y, i, mid = w.w / 2;
    var gr = q.createLinearGradient(0, 0, 0, w.h);
    gr.addColorStop(0, dark ? '#173f70' : '#35b0c2'); gr.addColorStop(.6, dark ? 'rgba(12,40,82,.75)' : 'rgba(33,130,170,.6)'); gr.addColorStop(1, 'rgba(20,110,150,0)');
    q.fillStyle = gr; q.beginPath(); q.moveTo(0, w.h);
    for (x = 0; x <= w.w + 8; x += 8) q.lineTo(x, 5 + 2.2 * Math.sin(x / 34 + t / 900) + 1.2 * Math.sin(x / 13 - t / 600));
    q.lineTo(w.w, w.h); q.fill();
    q.lineCap = 'round'; q.strokeStyle = '#ffd76e'; q.lineWidth = 2.5;
    for (i = 0, y = 10; y < w.h - 6; i++, y += 6) {   // broken reflection of the sun
      var len = (56 - i * 6) * (.6 + .4 * Math.sin(t / 700 + i * 1.7)), off = Math.sin(t / 1100 + i) * (4 + i * 2);
      q.globalAlpha = .85 - i * .13; q.beginPath(); q.moveTo(mid + off - len / 2, y); q.lineTo(mid + off + len / 2, y); q.stroke();
    }
    q.strokeStyle = '#fff'; q.lineWidth = 1.2;
    for (i = 0; i < 9; i++) { x = (i * 97 + t / 90) % w.w; y = 12 + (i * 13) % Math.max(1, w.h - 24); q.globalAlpha = .25 + .2 * Math.sin(t / 500 + i); q.beginPath(); q.moveTo(x, y); q.lineTo(x + 9, y); q.stroke(); }
    rings = rings.filter(function (o) { return t - o.t < 1100; });
    rings.forEach(function (o) { var a = (t - o.t) / 1100; q.globalAlpha = 1 - a; q.beginPath(); q.ellipse(o.x, o.y, 6 + 70 * a, 2 + 18 * a, 0, 0, 7); q.stroke(); });
    [[.07, 24, 1, '#f48fb1'], [.19, 33, .7, '#fff5fb'], [.83, 30, .8, '#c6a6ff'], [.93, 20, .65, '#ffd35c']].forEach(function (l) { window.piLily(q, l[0] * w.w, l[1], l[2], l[3], t); });
    q.globalAlpha = 1;
  }
  var last = -99;
  function frame(t) { requestAnimationFrame(frame); if (document.hidden || t - last < 50) return; last = t; draw(t); }
  if (water) water.addEventListener('pointerdown', function (e) { rings.push({ x: e.offsetX, y: e.offsetY, t: performance.now() }); });
  draw(0);
  if (!calm) requestAnimationFrame(frame);
  addEventListener('resize', function () { draw(last); });
  dm.addEventListener && dm.addEventListener('change', function () { draw(last); });
  document.addEventListener('pi-mode', function () { draw(last); });
})();
