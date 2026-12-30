(function () {
  "use strict";

  var STORAGE_KEY = "cafePiSiteDesign";
  var DEFAULT_DESIGN = "design-1";
  var ALLOWED_DESIGNS = ["design-1", "design-2", "design-3"];
  var group = document.getElementById("siteDesignSwitch");
  var buttons = group
    ? Array.prototype.slice.call(group.querySelectorAll("[data-design-choice]"))
    : [];
  var stylesheets = Array.prototype.slice.call(
    document.querySelectorAll("link[data-design-slot]")
  );
  var status = group && group.querySelector("[data-design-status]");

  function isAllowed(design) {
    return ALLOWED_DESIGNS.indexOf(design) !== -1;
  }

  function storedDesign() {
    try {
      var design = window.localStorage.getItem(STORAGE_KEY);
      return isAllowed(design) ? design : DEFAULT_DESIGN;
    } catch (error) {
      return DEFAULT_DESIGN;
    }
  }

  function applyDesign(design, persist) {
    if (!isAllowed(design)) design = DEFAULT_DESIGN;
    document.documentElement.setAttribute("data-site-design", design);
    stylesheets.forEach(function (link) {
      link.disabled = link.getAttribute("data-design-slot") !== design;
    });
    buttons.forEach(function (button) {
      var active = button.getAttribute("data-design-choice") === design;
      button.setAttribute("aria-pressed", active ? "true" : "false");
    });
    if (status) {
      status.textContent = design.replace("design-", "طرح ") + " انتخاب شده";
    }
    if (persist) {
      try {
        window.localStorage.setItem(STORAGE_KEY, design);
      } catch (error) {
        // The page remains usable when browser storage is unavailable.
      }
    }
  }

  applyDesign(storedDesign(), false);
  if (!group) return;

  group.addEventListener("click", function (event) {
    var button = event.target.closest("[data-design-choice]");
    if (!button || !group.contains(button)) return;
    applyDesign(button.getAttribute("data-design-choice"), true);
  });

  window.addEventListener("storage", function (event) {
    if (event.key === STORAGE_KEY) {
      applyDesign(isAllowed(event.newValue) ? event.newValue : DEFAULT_DESIGN, false);
    }
  });
})();
