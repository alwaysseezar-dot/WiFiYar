(function(){
  "use strict";
  var tabs=Array.prototype.slice.call(document.querySelectorAll("[data-about-tab]"));
  var panels=Array.prototype.slice.call(document.querySelectorAll("[data-about-panel]"));
  function activate(key,focus){
    tabs.forEach(function(tab){var active=tab.getAttribute("data-about-tab")===key;tab.classList.toggle("active",active);tab.setAttribute("aria-selected",active?"true":"false");tab.tabIndex=active?0:-1;if(active&&focus)tab.focus();});
    panels.forEach(function(panel){panel.hidden=panel.getAttribute("data-about-panel")!==key;});
  }
  tabs.forEach(function(tab,index){
    tab.addEventListener("click",function(){activate(tab.getAttribute("data-about-tab"),false);});
    tab.addEventListener("keydown",function(e){var next=index;if(e.key==="ArrowLeft")next=(index+1)%tabs.length;else if(e.key==="ArrowRight")next=(index-1+tabs.length)%tabs.length;else if(e.key==="Home")next=0;else if(e.key==="End")next=tabs.length-1;else return;e.preventDefault();activate(tabs[next].getAttribute("data-about-tab"),true);});
  });
})();
