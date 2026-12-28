// Seats page: live timers, fragment refresh and opt-in entry/exit sounds.
(function () {
  var wrap = document.getElementById("seats-wrap");
  if (!wrap) return;

  var entryForm = document.querySelector('form[action="/admin/seats/start"]');
  if (entryForm) {
    var resourceSelect = entryForm.querySelector('select[name="resource"]');
    var chairPicker = entryForm.querySelector("#seat-chair-picker");
    var peopleInput = entryForm.querySelector("#seat-people-count");
    var chairInputs = chairPicker ? Array.prototype.slice.call(chairPicker.querySelectorAll('input[name="chair"]')) : [];
    function syncChairPicker() {
      var selected = resourceSelect && resourceSelect.options[resourceSelect.selectedIndex];
      var active = !!(selected && selected.dataset.code === "mid-seat");
      if (chairPicker) chairPicker.hidden = !active;
      if (peopleInput) peopleInput.readOnly = active;
      if (!active) chairInputs.forEach(function (input) { input.checked = false; });
      if (active && peopleInput) {
        peopleInput.value = String(chairInputs.filter(function (input) { return input.checked; }).length || 1);
      } else if (peopleInput) {
        peopleInput.value = peopleInput.value || "1";
      }
    }
    chairInputs.forEach(function (input) {
      input.addEventListener("change", function () {
        if (peopleInput) peopleInput.value = String(chairInputs.filter(function (x) { return x.checked; }).length || 1);
      });
    });
    if (resourceSelect) resourceSelect.addEventListener("change", syncChairPicker);
    syncChairPicker();
  }

  var soundButton = document.getElementById("seat-sound-toggle");
  var audio = null;
  // The choice and the known cards live in sessionStorage: entry, exit and payment are form posts that reload
  // this page, and the change they made must still be heard afterwards.
  var STORE = "wy-seat-sound";
  var saved = null;
  try { saved = JSON.parse(window.sessionStorage.getItem(STORE)); } catch (error) {}
  var soundEnabled = !!(saved && saved.on);
  var states = soundEnabled ? saved.states : null;
  var waiting = [];

  function save() {
    if (!soundEnabled) return;
    try { window.sessionStorage.setItem(STORE, JSON.stringify({ on: true, states: states })); } catch (error) {}
  }

  function fmt(seconds) {
    var h = Math.floor(seconds / 3600);
    var m = Math.floor(seconds % 3600 / 60);
    var x = seconds % 60;
    return (h ? h + ":" : "") + (h && m < 10 ? "0" : "") +
      m + ":" + (x < 10 ? "0" : "") + x;
  }

  function tick() {
    document.querySelectorAll(".elapsed[data-start]").forEach(function (element) {
      var seconds = Math.max(0, Math.floor((Date.now() - new Date(element.dataset.start)) / 1000));
      element.textContent = fmt(seconds).replace(/\d/g, function (digit) {
        return "۰۱۲۳۴۵۶۷۸۹"[digit];
      });
    });
  }

  function label() {
    soundButton.textContent = audio && audio.state === "running"
      ? "🔔 صدای ورود و خروج فعال است"
      : "🔕 برای پخش صدا، صفحه را یک بار لمس کنید";
  }

  function flush() {
    label();
    if (audio.state === "running") waiting.splice(0).forEach(beep);
  }

  // Browsers may keep audio suspended after a reload until the next touch or key press.
  function activate() {
    try {
      var AudioContextClass = window.AudioContext || window.webkitAudioContext;
      if (!AudioContextClass) {
        soundButton.textContent = "صدا در این مرورگر پشتیبانی نمی‌شود";
        return false;
      }
      audio = audio || new AudioContextClass();
      if (audio.state === "suspended" && audio.resume) Promise.resolve(audio.resume()).then(flush, function () {});
      flush();
      return true;
    } catch (error) {
      soundButton.textContent = "فعال‌سازی صدا ممکن نشد";
      return false;
    }
  }

  function beep(frequency) {
    if (!soundEnabled || !audio) return;
    if (audio.state !== "running") {
      waiting = waiting.concat(frequency).slice(-2);
      return;
    }
    try {
      var oscillator = audio.createOscillator();
      var gain = audio.createGain();
      oscillator.connect(gain);
      gain.connect(audio.destination);
      oscillator.frequency.value = frequency;
      gain.gain.value = 0.12;
      oscillator.start();
      window.setTimeout(function () {
        try { oscillator.stop(); } catch (error) {}
      }, 160);
    } catch (error) {
      // Audio is an optional courtesy signal; it must never disrupt cashier work.
    }
  }

  function scanTransitions() {
    var latest = {};
    wrap.querySelectorAll(".seatcard[data-session-id]").forEach(function (card) {
      var id = card.dataset.sessionId;
      if (id) latest[id] = !card.classList.contains("due");
    });

    if (states === null) {
      states = latest;
      save();
      return;
    }

    Object.keys(states).forEach(function (id) {
      if (states[id] && latest[id] === undefined) {
        beep(440);
        delete states[id];
      } else if (states[id] && latest[id] === false) {
        beep(440);
        states[id] = false;
      } else if (!states[id] && latest[id] === true) {
        beep(880);
        states[id] = true;
      }
    });

    Object.keys(latest).forEach(function (id) {
      if (states[id] === undefined) {
        states[id] = latest[id];
        if (latest[id]) beep(880);
      }
    });
    save();
  }

  function refresh() {
    fetch("/admin/seats/fragment", { cache: "no-store", credentials: "same-origin" })
      .then(function (response) {
        if (!response.ok) throw new Error("Seat refresh failed");
        return response.text();
      })
      .then(function (html) {
        var focused = document.activeElement;
        if (focused && wrap.contains(focused) && /^(INPUT|SELECT|TEXTAREA)$/.test(focused.tagName)) return;
        wrap.innerHTML = html;
        tick();
        scanTransitions();
      })
      .catch(function () {});
  }

  if (soundButton) {
    soundButton.addEventListener("click", function () {
      if (!activate()) return;
      soundEnabled = true;
      soundButton.setAttribute("aria-pressed", "true");
      beep(660);
      save();
    });
    if (soundEnabled) {
      soundButton.setAttribute("aria-pressed", "true");
      activate();
      var wake = function () { if (audio && audio.state !== "running") activate(); };
      document.addEventListener("pointerdown", wake);
      document.addEventListener("keydown", wake);
    }
  }

  tick();
  scanTransitions();
  window.addEventListener("focus", refresh);
  document.addEventListener("visibilitychange", function () {
    if (!document.hidden) refresh();
  });
  window.setInterval(tick, 1000);
  window.setInterval(refresh, 15000);
})();
