// Account page: polls the network state (data-poll URL), reloads the page when the device's state changes.
(function () {
  var el = document.getElementById("netbanner"); if (!el) return;
  var url = el.getAttribute("data-poll"), state = el.getAttribute("data-state"), busy = false;
  function tick() {
    if (busy || document.hidden) return; busy = true;
    var x = new XMLHttpRequest(); x.open("GET", url, true); x.withCredentials = true;
    x.onload = function () { busy = false; try { var d = JSON.parse(x.responseText); if (d.state && d.state !== "unknown" && d.state !== state) location.reload(); } catch (e) { return; } };
    x.onerror = function () { busy = false; }; x.send();
  }
  if (state !== "connected") setInterval(tick, 4000);
})();
