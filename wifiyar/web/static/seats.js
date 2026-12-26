// Seats page: live timers, fragment refresh and opt-in entry/exit sounds.
(function () {
  var wrap = document.getElementById("seats-wrap");
  if (!wrap) return;

  var soundButton = document.getElementById("seat-sound-toggle");
  var audio = null;
  var soundEnabled = false;
  var states = null;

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

  function beep(frequency) {
    if (!soundEnabled || !audio) return;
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
      try {
        var AudioContextClass = window.AudioContext || window.webkitAudioContext;
        if (!AudioContextClass) {
          soundButton.textContent = "صدا در این مرورگر پشتیبانی نمی‌شود";
          return;
        }
        audio = audio || new AudioContextClass();
        if (audio.state === "suspended" && audio.resume) audio.resume();
        soundEnabled = true;
        soundButton.setAttribute("aria-pressed", "true");
        soundButton.textContent = "🔔 صدای ورود و خروج فعال است";
        beep(660);
      } catch (error) {
        soundButton.textContent = "فعال‌سازی صدا ممکن نشد";
      }
    });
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
