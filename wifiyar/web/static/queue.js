// Café queue page: refreshes the cards, beeps for new orders, can auto-print labels (kept in localStorage).
(function(){
  var wrap=document.getElementById("cards-wrap"), snd=document.getElementById("snd"), ap=document.getElementById("autoprint"), stamp=document.getElementById("stamp");
  var seen={}, first=true, audio=null, sound=false;
  try{ap.checked=localStorage.getItem("wy_autoprint")==="1"}catch(e){}
  ap.addEventListener("change",function(){try{localStorage.setItem("wy_autoprint",ap.checked?"1":"0")}catch(e){}});
  function beep(){if(!audio)return; var o=audio.createOscillator(),g=audio.createGain(); o.connect(g); g.connect(audio.destination); o.frequency.value=880; g.gain.value=.2; o.start(); setTimeout(function(){o.stop()},350)}
  snd.addEventListener("click",function(){try{audio=audio||new (window.AudioContext||window.webkitAudioContext)(); sound=true; snd.textContent="🔔 صدا فعال است"; beep()}catch(e){}});
  function ids(){var c=document.getElementById("cards"); return (c&&c.dataset.new?c.dataset.new.split(","):[]).filter(Boolean)}
  function printLabel(id){var f=document.createElement("iframe"); f.className="hidden-frame"; f.src="/admin/queue/"+id+"/label?print=1"; document.body.appendChild(f); setTimeout(function(){f.remove()},15000)}
  function scan(){var fresh=ids().filter(function(i){return !seen[i]}); fresh.forEach(function(i){seen[i]=1});
    if(!first&&fresh.length){if(sound)beep(); if(ap.checked)fresh.forEach(printLabel)} first=false}
  function tick(){fetch("/admin/queue/fragment",{cache:"no-store",credentials:"same-origin"}).then(function(r){if(!r.ok)throw 0; return r.text()}).then(function(h){
      wrap.innerHTML=h; scan(); stamp.textContent="به‌روزرسانی: "+new Date().toLocaleTimeString("fa-IR")}).catch(function(){stamp.textContent="ارتباط با سرور قطع است…"});}
  scan(); setInterval(tick,5000);
})();
