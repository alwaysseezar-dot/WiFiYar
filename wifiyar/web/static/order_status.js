// Order ticket page: polls the state URL, updates status and ETA, reloads once numbered, stops when final.
(function(){
  var t=document.getElementById("ticket"); if(!t||t.dataset.final==="1")return;
  function set(id,v){var e=document.getElementById(id); if(e&&v!=null)e.textContent=v}
  function tick(){
    fetch(t.dataset.stateUrl,{cache:"no-store"}).then(function(r){return r.json()}).then(function(s){
      set("tstatus",s.label); set("teta",s.eta_min?"زمان تقریبی: حدود "+s.eta_min+" دقیقه":"");
      var st=document.getElementById("tstatus"); if(st)st.className="tstatus st-"+s.status;
      if(s.number&&!document.getElementById("tnum")){location.reload();return}
      if(s.final){t.dataset.final="1";return}
      setTimeout(tick,s.status==="awaiting_payment"?3000:6000);
    }).catch(function(){setTimeout(tick,10000)});
  }
  setTimeout(tick,3000);
})();
