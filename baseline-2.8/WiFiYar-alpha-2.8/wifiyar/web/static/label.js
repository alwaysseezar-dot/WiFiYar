// Café order label page: the print button, and automatic printing when the body has data-auto=1.
(function(){var b=document.getElementById("printbtn"); if(b)b.addEventListener("click",function(){window.print()});
  if(document.body.dataset.auto==="1"){window.addEventListener("load",function(){setTimeout(function(){window.print()},200)})}})();
