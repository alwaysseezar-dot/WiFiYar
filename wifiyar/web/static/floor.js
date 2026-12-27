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
  function chairPickerUpdate(picker) {
    var selected = picker.querySelectorAll("[data-chair-option].selected");
    var count = selected.length;
    var countText = picker.querySelector("[data-chair-count]");
    var confirm = picker.querySelector("[data-chair-confirm]");
    var summary = picker.querySelector("[data-chair-summary]");
    if (countText) countText.textContent = count + " صندلی انتخاب شده";
    if (confirm) confirm.disabled = count === 0;
    if (summary) summary.textContent = count
      ? count + " صندلی انتخاب شده؛ برای ثبت، تأیید صندلی‌ها را بزنید."
      : "برای شروع، صندلی‌های موردنظر یا کل میز را در پنجرهٔ انتخاب مشخص کنید.";
  }
  function chairPickerClose(picker) {
    var dialog = picker.querySelector(".chair-picker-dialog");
    var button = picker.querySelector("[data-chair-open]");
    if (dialog) dialog.hidden = true;
    if (button) { button.setAttribute("aria-expanded", "false"); button.focus(); }
  }
  function chooseResource(form, code) {
    var select = form.querySelector('select[name="resource"]');
    if (!select) return false;
    var option = Array.prototype.find.call(select.options, function (o) { return o.dataset.code === code; });
    if (!option) return false;
    select.value = option.value;
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  }
  function chairPickerSave(picker, whole) {
    var form = picker.closest("form");
    var choice = form.querySelector("[data-chair-choice]");
    var inputs = picker.querySelector("[data-chair-inputs]");
    var people = form.querySelector('[name="people"]');
    var summary = picker.querySelector("[data-chair-summary]");
    if (inputs) inputs.innerHTML = "";
    if (whole) {
      if (!chooseResource(form, "mid-table")) {
        if (summary) summary.textContent = "انتخاب کل میز در این شعبه در دسترس نیست.";
        return;
      }
      if (choice) choice.value = "whole";
      if (people) people.value = "13";
      if (summary) summary.textContent = "کل میز انتخاب شد (۱۳ صندلی).";
    } else {
      var selected = Array.prototype.map.call(
        picker.querySelectorAll("[data-chair-option].selected"),
        function (button) { return button.dataset.chairOption; }
      );
      if (!selected.length) return;
      if (!chooseResource(form, "mid-seat")) {
        if (summary) summary.textContent = "رزرو تک‌صندلی فعلاً فعال نیست؛ می‌توانید کل میز را انتخاب کنید.";
        return;
      }
      if (choice) choice.value = "chairs";
      selected.forEach(function (number) {
        var input = document.createElement("input");
        input.type = "hidden"; input.name = "chair"; input.value = number;
        inputs.appendChild(input);
      });
      if (people) people.value = String(selected.length);
      if (summary) summary.textContent = selected.length + " صندلی انتخاب شد: " + selected.join("، ");
    }
    picker.querySelectorAll("[data-chair-option]").forEach(function (button) {
      button.classList.remove("selected"); button.setAttribute("aria-pressed", "false");
    });
    chairPickerClose(picker);
  }
  document.addEventListener("click", function (e) {
    var openPicker = e.target.closest("[data-chair-open]");
    if (openPicker) {
      var picker = openPicker.closest("[data-chair-picker]");
      var dialog = picker.querySelector(".chair-picker-dialog");
      dialog.hidden = false;
      openPicker.setAttribute("aria-expanded", "true");
      var grid = picker.querySelector(".chair-picker-grid");
      var count = picker.querySelector("[data-chair-count]");
      var confirm = picker.querySelector("[data-chair-confirm]");
      if (picker.dataset.chairEnabled !== "1") {
        if (grid) grid.hidden = true;
        if (count) count.hidden = true;
        if (confirm) confirm.hidden = true;
      }
      var first = picker.querySelector("[data-chair-option]:not([disabled])");
      if (first && picker.dataset.chairEnabled === "1") first.focus();
      else picker.querySelector("[data-chair-whole]").focus();
      return;
    }
    var chairButton = e.target.closest("[data-chair-option]");
    if (chairButton) {
      var chairPicker = chairButton.closest("[data-chair-picker]");
      if (chairButton.disabled) return;
      var active = chairButton.classList.toggle("selected");
      chairButton.setAttribute("aria-pressed", active ? "true" : "false");
      chairPickerUpdate(chairPicker);
      return;
    }
    var confirmChairs = e.target.closest("[data-chair-confirm]");
    if (confirmChairs) {
      chairPickerSave(confirmChairs.closest("[data-chair-picker]"), false);
      return;
    }
    var wholeTable = e.target.closest("[data-chair-whole]");
    if (wholeTable) {
      chairPickerSave(wholeTable.closest("[data-chair-picker]"), true);
      return;
    }
    var cancelPicker = e.target.closest("[data-chair-close],[data-chair-cancel]");
    if (cancelPicker) {
      chairPickerClose(cancelPicker.closest("[data-chair-picker]"));
      return;
    }
    var pin = e.target.closest("[data-open]");
    if (pin) { if (open) open.hidden = true; open = document.getElementById(pin.dataset.open); open.hidden = false; }
    else if (e.target.closest("[data-close]")) { open.hidden = true; open = null; }
  });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    var dialog = document.querySelector(".chair-picker-dialog:not([hidden])");
    if (dialog) chairPickerClose(dialog.closest("[data-chair-picker]"));
  });
  dur.addEventListener("change", mark);
  place();
  setInterval(function () {
    document.querySelectorAll(".t").forEach(function (t) { t.textContent = Math.floor((Date.now() - Date.parse(t.dataset.since)) / 60000) + "′"; });
  }, 20000);
  setInterval(refresh, 30000);
})();
