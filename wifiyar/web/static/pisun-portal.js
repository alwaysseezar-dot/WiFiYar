/* Keep the supplied full wordmark intact; it already contains the Cafe Pi emblem. */
(function () {
  var img = document.querySelector('body.pi > header .brand img');
  if (!img || img.getAttribute('src') === '/static/logo.webp') return;
  var NS = 'http://www.w3.org/2000/svg', PI = '31415926535897932384626433832795', N = PI.length;
  function el(p, t, a) { var e = document.createElementNS(NS, t); for (var k in a) e.setAttribute(k, a[k]); p.appendChild(e); return e; }
  var svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('viewBox', '0 0 400 400'); svg.setAttribute('class', 'pi-sun'); svg.setAttribute('aria-hidden', 'true');
  for (var i = 0; i < N; i++) {
    var a = i / N * 2 * Math.PI - Math.PI / 2, c = Math.cos(a), s = Math.sin(a), r = 125 + +PI[i] * 4.5;
    el(svg, 'line', { x1: 200 + 112 * c, y1: 200 + 112 * s, x2: 200 + r * c, y2: 200 + r * s });
    var t = el(svg, 'text', { x: 200 + 183 * c, y: 200 + 183 * s });
    t.textContent = i ? PI[i] : '۳٫'; t.style.animationDelay = -(i % 8) * 0.33 + 's';
  }
  el(svg, 'circle', { cx: 200, cy: 200, r: 100 });
  el(svg, 'image', { href: img.getAttribute('src'), x: 115, y: 120, width: 170, height: 160 });
  img.replaceWith(svg);
})();

/* Order ticket: the pi sun fills ray by ray as the order moves on, and glows when it is ready. */
(function () {
  var ticket = document.getElementById('ticket'), st = document.getElementById('tstatus');
  if (!ticket || !st) return;
  var NS = 'http://www.w3.org/2000/svg', box = document.createElement('div'), svg = document.createElementNS(NS, 'svg'), num = document.getElementById('tnum'), rays = [];
  box.className = 'pi-progress'; svg.setAttribute('viewBox', '0 0 200 200'); svg.setAttribute('aria-hidden', 'true');
  for (var i = 0; i < 32; i++) {
    var a = i / 32 * 2 * Math.PI - Math.PI / 2, l = document.createElementNS(NS, 'line');
    l.setAttribute('x1', 100 + 66 * Math.cos(a)); l.setAttribute('y1', 100 + 66 * Math.sin(a));
    l.setAttribute('x2', 100 + 90 * Math.cos(a)); l.setAttribute('y2', 100 + 90 * Math.sin(a)); svg.appendChild(l); rays.push(l);
  }
  box.appendChild(svg); ticket.insertBefore(box, ticket.firstChild);
  if (num) box.appendChild(num);
  function paint() {
    var s = (st.className.match(/st-(\w+)/) || [])[1], f = { paid: .3, preparing: .65, ready: 1, delivered: 1 }[s] || 0;
    rays.forEach(function (l, i) { l.setAttribute('class', i < Math.round(f * 32) ? 'on' : ''); });
    box.classList.toggle('ready', s === 'ready');
  }
  new MutationObserver(paint).observe(st, { attributes: true, attributeFilter: ['class'] });
  paint();
})();
