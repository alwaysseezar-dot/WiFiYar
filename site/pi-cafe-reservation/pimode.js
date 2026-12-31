/* Display mode (auto, light, always dark) and the one-time arrival frame. Loaded in <head> to avoid a flash. */
(function () {
  var root = document.documentElement, mq = matchMedia("(prefers-color-scheme: dark)"), mode = "dark";
  var names = { auto: "خودکار", light: "روشن", dark: "همیشه تاریک" }, order = ["auto", "light", "dark"];
  try { mode = localStorage.getItem("pi-mode") || "dark"; } catch (e) {}
  if (!names[mode]) mode = "auto";
  function apply() { root.toggleAttribute("data-night", mode === "dark" || (mode === "auto" && mq.matches)); document.dispatchEvent(new Event("pi-mode")); }
  apply(); mq.addEventListener("change", apply);
  document.addEventListener("DOMContentLoaded", function () {
    var head = document.querySelector("header.top .who") || document.querySelector("header.top");
    if (head) {
      var b = document.createElement("button"); b.type = "button"; b.className = "pi-mode";
      var label = function () { b.textContent = "نمایش: " + names[mode]; };
      b.onclick = function () { mode = order[(order.indexOf(mode) + 1) % 3]; try { localStorage.setItem("pi-mode", mode); } catch (e) {} apply(); label(); };
      label(); head.appendChild(b);
    }
    var seen = false; try { seen = sessionStorage.getItem("pi-framed"); sessionStorage.setItem("pi-framed", "1"); } catch (e) {}
    if (seen || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    var f = document.createElement("div"); f.className = "pi-frame"; f.setAttribute("aria-hidden", "true");
    f.addEventListener("animationend", function () { f.remove(); }); document.body.appendChild(f);
  });
})();
