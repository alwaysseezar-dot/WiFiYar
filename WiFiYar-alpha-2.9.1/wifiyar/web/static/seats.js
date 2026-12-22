// Seats page: shows each seated customer's elapsed time every second, refreshes cards from the fragment URL.
(function(){
  var wrap=document.getElementById("seats-wrap"); if(!wrap)return;
  function fmt(s){var h=Math.floor(s/3600),m=Math.floor(s%3600/60),x=s%60; return (h?h+":":"")+(h&&m<10?"0":"")+m+":"+(x<10?"0":"")+x}
  function tick(){document.querySelectorAll(".elapsed[data-start]").forEach(function(e){var s=Math.max(0,Math.floor((Date.now()-new Date(e.dataset.start))/1000)); e.textContent=fmt(s).replace(/\d/g,function(d){return "۰۱۲۳۴۵۶۷۸۹"[d]})})}
  function refresh(){fetch("/admin/seats/fragment",{cache:"no-store",credentials:"same-origin"}).then(function(r){if(!r.ok)throw 0; return r.text()}).then(function(h){
    var focus=document.activeElement; if(focus&&wrap.contains(focus)&&/^(INPUT|SELECT|TEXTAREA)$/.test(focus.tagName))return;          // never wipe what the cashier is typing
    wrap.innerHTML=h; tick()}).catch(function(){})}
  tick(); setInterval(tick,1000); setInterval(refresh,15000);
})();
