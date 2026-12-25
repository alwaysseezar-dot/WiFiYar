"use strict";
(function () {
  var dur = document.getElementById("dur"), open = null;
  var pins, audio = null, heard = {};
  function place() {
    pins = document.querySelectorAll(".pin");
    pins.forEach(function (p) { p.style.left = p.dataset.x + "%"; p.style.top = p.dataset.y + "%"; });
    mark();
  }
  function beep() {      // browsers allow sound only after a tap on the page
    var fresh = [].filter.call(document.querySelectorAll("[data-due]"), function (d) { return !heard[d.dataset.due]; });
    if (!fresh.length || !audio || audio.state !== "running") return;
    fresh.forEach(function (d) { heard[d.dataset.due] = true; });
    [0, .35, .7].forEach(function (at) {
      var o = audio.createOscillator(); o.frequency.value = 880; o.connect(audio.destination);
      o.start(audio.currentTime + at); o.stop(audio.currentTime + at + .2);
    });
  }
  // swaps the parts in place (no reload), so warnings arrive even while a panel is open and sound stays allowed
  function refresh() {
    fetch(location.pathname).then(function (r) { return r.text(); }).then(function (html) {
      var doc = new DOMParser().parseFromString(html, "text/html");
      if (!doc.getElementById("dues")) return location.reload();      // signed out
      ["#dues", ".map"].forEach(function (q) { document.querySelector(q).innerHTML = doc.querySelector(q).innerHTML; });
      if (!open) {
        document.querySelectorAll("body > section, body > .bills").forEach(function (n) { n.remove(); });
        var script = document.querySelector("body > script");
        doc.querySelectorAll("body > section, body > .bills").forEach(function (n) { document.body.insertBefore(n, script); });
      }
      place(); beep();
    }).catch(function () {});
  }
  function mark() {
    pins.forEach(function (p) { p.classList.toggle("free", p.dataset.busy === "0" && +p.dataset.free >= +dur.value); });
    document.querySelectorAll(".planned").forEach(function (i) { i.value = dur.value; });
  }
  var sound = document.getElementById("sound");
  if (window.AudioContext) sound.hidden = false;
  sound.addEventListener("click", function () {
    audio = audio || new AudioContext();
    audio.resume().then(function () { sound.hidden = true; beep(); });
  });
  document.addEventListener("click", function (e) {
    var pin = e.target.closest("[data-open]");
    if (pin) { if (open) open.hidden = true; open = document.getElementById(pin.dataset.open); open.hidden = false; }
    else if (e.target.closest("[data-close]")) { open.hidden = true; open = null; }
  });
  dur.addEventListener("change", mark);
  place();
  setInterval(function () {
    document.querySelectorAll(".t").forEach(function (t) { t.textContent = Math.floor((Date.now() - Date.parse(t.dataset.since)) / 60000) + "′"; });
  }, 20000);
  setInterval(refresh, 30000);
})();
