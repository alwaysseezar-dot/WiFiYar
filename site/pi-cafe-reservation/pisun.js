/* Pi sun over the pool: decoration only. Booking rules stay in app.js. */
(function () {
  var hero = document.querySelector('.hero'), box = hero && hero.querySelector('.hero-photo');
  if (!box) return;
  var NS = 'http://www.w3.org/2000/svg', calm = matchMedia('(prefers-reduced-motion:reduce)').matches;
  function el(p, t, a, x) { var e = document.createElementNS(NS, t); for (var k in a) e.setAttribute(k, a[k]); if (x) e.textContent = x; p.appendChild(e); return e; }
  var svg = el(box, 'svg', { viewBox: '0 0 400 400', 'aria-hidden': 'true' }), ring = el(svg, 'g', { 'class': 'ring' });
  var PI = '31415926535897932384626433832795', N = PI.length;
  function at(i, r) { var a = i / N * 2 * Math.PI - Math.PI / 2; return [200 + r * Math.cos(a), 200 + r * Math.sin(a)]; }
  for (var i = 0; i < N; i++) {
    var d = +PI[i], k = i + 1, prime = k > 1, j, a = at(i, 103), b = at(i, 112 + d * 5.2), c = at(i, 181);
    for (j = 2; j < k; j++) if (k % j === 0) prime = false;
    el(ring, 'line', { x1: a[0], y1: a[1], x2: b[0], y2: b[1], 'class': prime ? 'p' : 'r' });
    el(ring, 'text', { x: c[0], y: c[1], 'class': i ? '' : 'first' }, i ? PI[i] : '3.');
  }
  var img = document.createElement('img'); img.src = 'img/logo.webp'; img.alt = ''; box.appendChild(img);
  var cv = document.createElement('canvas'); cv.className = 'pool-water'; cv.setAttribute('aria-hidden', 'true'); hero.appendChild(cv);
  var stars = document.createElement('div'); stars.className = 'stars'; stars.setAttribute('aria-hidden', 'true'); hero.appendChild(stars);
  (innerWidth > 720 ? [['e<sup>iπ</sup>+1=0', 4, 14], ['πr²', 36, 12], ['π²/6', 3, 78]] : [['πr²', 84, 40], ['π²/6', 3, 100]]).forEach(function (s, n) {
    var t = document.createElement('span'); t.innerHTML = s[0]; t.style.left = s[1] + '%'; t.style.top = s[2] + 'px'; t.style.animationDelay = -n * .7 + 's'; stars.appendChild(t);
  });
  // hour: top sky, low sky, water, deep water, rays, gold rays
  var K = [[10, '#2f86d8', '#a9dbf7', '#2aa5b5', '#0d5c80', '#ffffff', '#ffc24b'], [14, '#1f74cc', '#a5d8fb', '#22a2bd', '#0a577f', '#fff6d8', '#ffc24b'],
    [17, '#3468ae', '#ffc469', '#2a8ea6', '#0c466d', '#ffe3b8', '#ff9d3d'], [19, '#353a78', '#ff8b55', '#3d5f8f', '#14305a', '#ffc9cc', '#ff7d5c'], [22, '#060f36', '#20336f', '#143a6b', '#06142f', '#d5e0ff', '#ffd98a']];
  var dm = { get matches() { return document.documentElement.hasAttribute('data-night'); } };
  var V = ['--sky1', '--sky2', '--w1', '--w2', '--ray', '--prime'], col = [], night = 0, cur = dm.matches ? (calm ? 21.5 : 17) : 13, vel = 0, target = dm.matches ? 21.5 : 13, picked = false;
  function mix(a, b, t) { return '#' + [1, 3, 5].map(function (i) { return ('0' + Math.round(parseInt(a.substr(i, 2), 16) * (1 - t) + parseInt(b.substr(i, 2), 16) * t).toString(16)).slice(-2); }).join(''); }
  function sky(h) {
    var n = 1; while (n < K.length - 1 && K[n][0] < h) n++;
    var a = K[n - 1], b = K[n], t = Math.max(0, Math.min(1, (h - a[0]) / (b[0] - a[0])));
    V.forEach(function (v, i) { col[i] = mix(a[i + 1], b[i + 1], t); if (dm.matches) col[i] = mix(col[i], '#050c28', i < 4 ? .42 : .18); hero.style.setProperty(v, col[i]); });
    night = Math.max(0, Math.min(1, (h - 18.5) / 2)); stars.style.opacity = night;
    hero.piDusk = dm.matches ? 1 : Math.max(0, Math.min(1, (h - 17.4) / 1.4));
    var set = Math.max(0, Math.min(1, (h - 14) / 7)); box.style.transform = 'translateY(' + set * set * 100 + 'px)';
  }
  var g = cv.getContext('2d'), rings = [], W = 0, H = 0, last = 0, seen = true, running = false;
  function size() { var top = box.offsetTop + box.offsetHeight - 2, wide = innerWidth > 720; cv.style.top = wide ? "" : top + "px"; cv.style.height = wide ? "" : (hero.clientHeight - top) + "px"; W = cv.width = cv.clientWidth; H = cv.height = cv.clientHeight; }
  function draw(t) {
    var gr = g.createLinearGradient(0, 0, 0, H), i, y, w, x, cx = box.offsetLeft + box.offsetWidth / 2 - cv.offsetLeft;
    gr.addColorStop(0, col[2]); gr.addColorStop(1, col[3]); g.globalAlpha = 1; g.fillStyle = gr; g.fillRect(0, 0, W, H);
    g.strokeStyle = col[5]; g.lineCap = 'round'; g.lineWidth = 3;
    for (i = 0, y = 8; y < H && i < 18; i++, y += 8) {
      w = (30 + i * 5) * (.55 + .45 * Math.sin(t / 850 + i * 1.7)); x = cx + Math.sin(t / 1400 + i * .9) * (6 + i * 1.6);
      g.globalAlpha = Math.max(0, .8 - i * .045) * (W < 720 ? .55 : 1); g.beginPath(); g.moveTo(x - w / 2, y); g.lineTo(x + w / 2, y); g.stroke();
    }
    // one plain stone edge and the shade it throws on the water
    g.globalAlpha = .18; g.fillStyle = '#021b33'; g.fillRect(0, 5, W, 5);
    g.globalAlpha = dm.matches ? .45 : .95; g.fillStyle = '#f3e2bb'; g.fillRect(0, 0, W, 5);
    // [x, y, size, colour]; x is a share of the width on wide screens. White and blush only.
    var wide = innerWidth > 720, lilies = wide ? [[.05, 46, 1.35, '#f7b8c8'], [.105, 70, .95], [.56, 104, 1.45, '#fff5fb'], [.88, 60, 1.6, '#fff5fb'], [.935, 96, 1.05], [.815, 40, .95, '#f7b8c8']]
      : [[22, 22, .85, '#f7b8c8'], [W - 24, 24, .85, '#fff5fb']];
    if (window.piLily) lilies.forEach(function (l) {
      var lx = wide ? l[0] * W : l[0];
      if (wide && Math.abs(lx - cx) < 120) return;
      window.piLily(g, lx, l[1], l[2], l[3], t);
    });
    g.lineWidth = 2;
    rings = rings.filter(function (o) { o.r += 3.2; return o.r < 130; });
    rings.forEach(function (o) { if (o.r < 0) return; g.globalAlpha = 1 - o.r / 130; g.beginPath(); g.ellipse(o.x, o.y, o.r, o.r * .34, 0, 0, 7); g.stroke(); });
  }
  function frame(t) {
    if (!seen || document.hidden) { running = false; return; }
    requestAnimationFrame(frame);
    var dt = (t - last) / 1000; if (dt < .032) return; last = t; dt = Math.min(dt, .05);
    if (!picked) target = dm.matches ? 21.5 : 15.5 - 5.5 * Math.cos(t / 12000 + 1.1);
    var q = !picked && dm.matches ? .7 : 2;
    vel += (q * q * (target - cur) - 2 * q * vel) * dt; cur += vel * dt; sky(cur); draw(t);
  }
  function run() { if (!running && !calm) { running = true; requestAnimationFrame(frame); } }
  // listen on the whole hero: on phones the text lies over the water and would swallow the touch
  hero.addEventListener('pointerdown', function (e) {
    if (e.target.closest('a,button')) return;
    var b = cv.getBoundingClientRect(), x = e.clientX - b.left, y = e.clientY - b.top;
    if (y < 0 || y > b.height) return;
    [0, -18, -36].forEach(function (r) { rings.push({ x: x, y: y, r: r }); });
  });
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('#pie button'), s = b && (b.querySelector('span') || (b.previousElementSibling && b.previousElementSibling.querySelector('span'))); if (!s) return;
    var h = parseInt(s.textContent.replace(/[۰-۹]/g, function (c) { return '۰۱۲۳۴۵۶۷۸۹'.indexOf(c); }), 10);
    if (h >= 0) { picked = true; target = h; if (calm) { sky(h); draw(0); } run(); }
  }, true);
  document.addEventListener('pi-mode', function () { sky(cur); draw(0); run(); });
  hero.classList.add('alive'); size(); sky(cur); draw(0); run();
  addEventListener('resize', function () { size(); draw(0); });
  addEventListener('load', function () { size(); draw(0); });
  document.addEventListener('visibilitychange', run);
  if (dm.addEventListener) dm.addEventListener('change', function () { if (!picked) { target = dm.matches ? 21.5 : 13; if (calm) cur = target; } sky(cur); draw(0); run(); });
  if (window.IntersectionObserver) new IntersectionObserver(function (e) { seen = e[0].isIntersecting; if (seen) run(); }).observe(hero);
})();
