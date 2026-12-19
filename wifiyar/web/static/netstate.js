// Account page: polls network state with a bounded request lifetime; stale XHRs must never block future polls.
(function () {
  var el = document.getElementById("netbanner"); if (!el) return;
  var url = el.getAttribute("data-poll"), state = el.getAttribute("data-state"), busy = false;
  function tick() {
    if (busy || document.hidden) return; busy = true;
    var x = new XMLHttpRequest(); x.open("GET", url, true); x.withCredentials = true;
    x.timeout = 8000;
    function finish() { busy = false; }
    x.onload = function () { finish(); try { var d = JSON.parse(x.responseText); if (d.state && d.state !== "unknown" && d.state !== state) location.reload(); } catch (e) { return; } };
    x.onerror = finish;
    x.ontimeout = finish;
    x.onabort = finish;
    try { x.send(); } catch (e) { finish(); }
  }
  if (state !== "connected") setInterval(tick, 4000);
})();
