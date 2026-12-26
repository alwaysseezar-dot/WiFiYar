/* Staff theme: automatic (follows the device), dark or light. Kept in a cookie so it also works inside the Android app. */
(function(){
  var order=["auto","dark","light"],names={auto:"خودکار",dark:"تیره",light:"روشن"},media=window.matchMedia("(prefers-color-scheme: dark)");
  var m=document.cookie.match(/(?:^|; )theme=(dark|light)/),choice=m?m[1]:"auto";
  function apply(){document.documentElement.dataset.theme=choice==="auto"?(media.matches?"dark":"light"):choice;
    var b=document.getElementById("theme");if(b){b.textContent="◐ "+names[choice];b.hidden=false}}
  apply();media.addEventListener&&media.addEventListener("change",apply);
  document.addEventListener("DOMContentLoaded",apply);
  document.addEventListener("click",function(e){if(!e.target.closest("#theme"))return;
    choice=order[(order.indexOf(choice)+1)%3];
    document.cookie="theme="+choice+";path=/;max-age="+(choice==="auto"?0:31536000)+";SameSite=Lax";apply()});
})();
