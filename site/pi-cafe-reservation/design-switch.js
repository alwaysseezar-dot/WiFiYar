(function () {
  "use strict";
  var STORAGE_KEY="cafePiSiteDesign",DEFAULT_DESIGN="design-1",ALLOWED=["design-1","design-2","design-3"];
  var group=document.getElementById("siteDesignSwitch");
  var buttons=group?Array.prototype.slice.call(group.querySelectorAll("[data-design-choice]")):[];
  var stylesheets=Array.prototype.slice.call(document.querySelectorAll("link[data-design-slot]"));
  var status=group&&group.querySelector("[data-design-status]");
  function allowed(value){return ALLOWED.indexOf(value)!==-1;}
  function stored(){
    try{var value=window.localStorage.getItem(STORAGE_KEY);return allowed(value)?value:DEFAULT_DESIGN;}
    catch(error){return DEFAULT_DESIGN;}
  }
  function apply(design,persist){
    if(!allowed(design))design=DEFAULT_DESIGN;
    document.documentElement.setAttribute("data-site-design",design);
    stylesheets.forEach(function(link){link.disabled=link.getAttribute("data-design-slot")!==design;});
    buttons.forEach(function(button){
      button.setAttribute("aria-pressed",button.getAttribute("data-design-choice")===design?"true":"false");
    });
    if(status)status.textContent=design==="design-1"?"شمسه انتخاب شد":design==="design-2"?"کاشی آبی انتخاب شد":"خورشید پی انتخاب شد";
    if(persist){try{window.localStorage.setItem(STORAGE_KEY,design);}catch(error){}}
  }
  apply(stored(),false);
  if(!group)return;
  group.addEventListener("click",function(event){
    var button=event.target.closest("[data-design-choice]");
    if(!button||!group.contains(button))return;
    apply(button.getAttribute("data-design-choice"),true);
  });
  window.addEventListener("storage",function(event){
    if(event.key===STORAGE_KEY)apply(allowed(event.newValue)?event.newValue:DEFAULT_DESIGN,false);
  });
})();
