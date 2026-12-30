/* Night mode: the visitor's saved choice, else the device setting. Loaded in <head> so there is no light flash. */
(function () {
  var root = document.documentElement, mq = matchMedia("(prefers-color-scheme: dark)"), saved = null;
  try { saved = localStorage.getItem("pi-theme"); } catch (e) {}
  function set(night) { root.toggleAttribute("data-night", night); document.dispatchEvent(new Event("pi-theme")); }
  set(saved ? saved === "night" : mq.matches);
  mq.addEventListener("change", function () { if (!saved) { fade(); set(mq.matches); } });
  function fade() { root.classList.add("shift"); setTimeout(function () { root.classList.remove("shift"); }, 1300); }
  document.addEventListener("DOMContentLoaded", function () {
    var nav = document.querySelector("header.top"); if (!nav) return;
    var b = document.createElement("button"); b.type = "button"; b.className = "moon";
    function label() { var n = root.hasAttribute("data-night"); b.textContent = n ? "☀" : "☾"; b.setAttribute("aria-label", n ? "حالت روز" : "حالت شب"); }
    b.onclick = function () { fade(); saved = root.hasAttribute("data-night") ? "day" : "night"; try { localStorage.setItem("pi-theme", saved); } catch (e) {} set(saved === "night"); label(); };
    label(); nav.appendChild(b);
  });
  /* touch or click anywhere: a ripple on the glaze (transform and opacity only) */
  document.addEventListener("pointerdown", function (e) {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches || document.querySelectorAll(".rip").length > 5) return;
    var r = document.createElement("i"); r.className = "rip"; r.setAttribute("aria-hidden", "true");
    r.style.left = e.clientX + "px"; r.style.top = e.clientY + "px";
    r.addEventListener("animationend", function (ev) { if (ev.target === r && !ev.pseudoElement) r.remove(); });
    (document.querySelector("dialog[open]") || document.body).appendChild(r);
  }, { passive: true });
})();
