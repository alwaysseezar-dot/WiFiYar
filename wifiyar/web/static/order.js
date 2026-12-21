// Café order form: recalculates the total, enables the pay buttons once an item is chosen (0 to 10 each).
(function(){
  var f=document.getElementById("order-form"); if(!f)return;
  var tot=document.getElementById("total"), btn=document.getElementById("pay-btn");
  function fa(n){return n.toLocaleString("fa-IR")}
  function recalc(){var sum=0,cnt=0;f.querySelectorAll("input.qty").forEach(function(i){var q=Math.max(0,Math.min(10,parseInt(i.value||"0",10)||0));sum+=q*parseInt(i.dataset.price,10);cnt+=q});
    if(tot)tot.textContent=fa(sum); if(btn)btn.disabled=cnt===0;
    var wb=document.getElementById("walbal"), w=document.getElementById("wal-btn"); if(w)w.disabled=cnt===0||sum>parseInt(wb.dataset.bal,10)}
  f.addEventListener("click",function(e){var b=e.target.closest(".step"); if(!b)return; var i=b.parentNode.querySelector("input.qty"); var v=(parseInt(i.value||"0",10)||0)+parseInt(b.dataset.d,10); i.value=Math.max(0,Math.min(10,v)); recalc()});
  f.addEventListener("input",recalc); f.addEventListener("submit",function(){if(btn){btn.disabled=true; setTimeout(function(){btn.disabled=false},8000)}});
  recalc();
})();
