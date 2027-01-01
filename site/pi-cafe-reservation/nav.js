(function(){
  var call=document.getElementById("waiterCallBtn");
  if(call){
    call.addEventListener("click",function(e){e.preventDefault();});
    if(location.hash==="#waiter")call.click();
  }
  var nav=document.querySelector("header.top nav");
  if(!nav)return;
  var b=document.createElement("button");
  b.type="button";b.className="nav-more";b.textContent="بیشتر";b.setAttribute("aria-expanded","false");
  nav.appendChild(b);nav.classList.add("has-more");
  b.addEventListener("click",function(){b.setAttribute("aria-expanded",String(nav.classList.toggle("open")));});
})();
