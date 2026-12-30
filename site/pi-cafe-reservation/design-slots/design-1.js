/* Homepage-only Luxe Shamseh: forty π rays and digits orbit together; numerals stay upright. */
(function () {
  "use strict";
  var DESIGN="design-1", NS="http://www.w3.org/2000/svg";
  var page=document.querySelector(".hero-photo");
  if(!page||!document.createElementNS)return;
  /* First 40 digits of π: one ray and one upright numeral per digit. */
  var digits = "3141592653589793238462643383279502884197";
  var currentSun = null;
  function node(parent,tag,attrs,text){
    var el=document.createElementNS(NS,tag);
    Object.keys(attrs||{}).forEach(function(k){el.setAttribute(k,attrs[k]);});
    if(text!==undefined&&text!==null)el.textContent=text;
    if(parent)parent.appendChild(el);
    return el;
  }
  function persianDigit(value){
    var fa="۰۱۲۳۴۵۶۷۸۹";
    return String(value).replace(/[0-9]/g,function(d){return fa.charAt(Number(d));});
  }
  function buildSun(){
    var count=digits.length;
    var svg=node(null,"svg",{
      "class":"luxe-pi-sun","viewBox":"0 0 1000 1000",
      "data-pi-digit-count":String(count),"data-pi-ray-count":String(count),
      "role":"presentation","aria-hidden":"true","focusable":"false"
    });
    /* Stationary perimeter; only the ray/digit ring rotates. */
    node(svg,"circle",{"cx":"500","cy":"500","r":"485","fill":"none","stroke":"#F6D56A55","stroke-width":"1.5"});
    node(svg,"circle",{"cx":"500","cy":"500","r":"463","fill":"none","stroke":"#3E7FF088","stroke-width":"2","stroke-dasharray":"1 13"});
    node(svg,"circle",{"cx":"500","cy":"500","r":"427","fill":"none","stroke":"#F6D56A","stroke-width":"1","opacity":".72"});
    node(svg,"circle",{"cx":"500","cy":"500","r":"414","fill":"none","stroke":"#3E7FF0","stroke-width":"1","stroke-dasharray":"18 11 2 11","opacity":".58"});
    var orbit=node(svg,"g",{"class":"luxe-pi-sun__orbit"});
    var inner=188,labelRadius=408,labelY=500-labelRadius;
    digits.split("").forEach(function(ch,index){
      var value=Number(ch),angle=index*360/count;
      /* 0 => tip radius 244; 9 => 389.8, just short of its digit at 408. */
      var outer=244+value*16.2,halfAngle=.53+value*.018;
      var halfWidth=inner*Math.sin(halfAngle*Math.PI/180);
      var rayFrame=node(orbit,"g",{"class":"luxe-pi-sun__ray-frame","transform":"rotate("+angle.toFixed(2)+" 500 500)"});
      /* A single shared keyframe, phase-staggered across the 40 rays. */
      var delay=-(index*10/count);
      var pulse=node(rayFrame,"g",{
        "class":"luxe-pi-sun__ray-pulse "+(index%2===0?"luxe-pi-sun__ray-pulse--gold":"luxe-pi-sun__ray-pulse--blue"),
        "data-pi-digit":String(value),"data-ray-index":String(index),"data-base-tip":outer.toFixed(1),
        "style":"animation-delay:"+delay.toFixed(3)+"s!important"
      });
      var d=[
        "M",(500-halfWidth).toFixed(2),(500-inner).toFixed(2),
        "Q",(500-halfWidth*1.2).toFixed(2),(500-inner+22).toFixed(2),
        "500",(500-outer).toFixed(2),
        "Q",(500+halfWidth*1.2).toFixed(2),(500-inner+22).toFixed(2),
        (500+halfWidth).toFixed(2),(500-inner).toFixed(2),"Z"
      ].join(" ");
      node(pulse,"path",{"class":"luxe-pi-sun__ray-path","d":d});
      var digitFrame=node(rayFrame,"g",{
        "class":"luxe-pi-sun__digit-frame",
        "transform":"rotate("+(-angle).toFixed(2)+" 500 "+labelY+")"
      });
      node(digitFrame,"text",{"class":"luxe-pi-sun__digit","x":"500","y":String(labelY)},persianDigit(value));
    });
    /* Smaller centre; reuse the original Cafe Pi logo artwork. */
    var centre=node(svg,"g",{"class":"luxe-pi-sun__core"}),points=[];
    for(var i=0;i<48;i++){
      var radians=-Math.PI/2+i*Math.PI/24, radius=i%2===0?171:162;
      var x=(500+Math.cos(radians)*radius).toFixed(1);
      var y=(500+Math.sin(radians)*radius).toFixed(1);
      points.push((i===0?"M":"L")+x+" "+y);
    }
    points.push("Z");
    node(centre,"path",{"class":"luxe-pi-sun__rosette","d":points.join(" ")});
    node(centre,"circle",{"class":"luxe-pi-sun__core-ring","cx":"500","cy":"500","r":"154","fill":"#030407","stroke":"#F2C84F","stroke-width":"2.6"});
    node(centre,"circle",{"class":"luxe-pi-sun__core-inner","cx":"500","cy":"500","r":"142","fill":"none","stroke":"#3E7FF0","stroke-width":"1.1","opacity":".62"});
    node(centre, "image", {"class": "luxe-pi-sun__logo", "href": "img/logo.webp", "x": "405", "y": "410", "width": "190", "height": "180", "preserveAspectRatio": "xMidYMid meet"});
    return svg;
  }
  function removeSun(){
    if(currentSun&&currentSun.parentNode)currentSun.parentNode.removeChild(currentSun);
    currentSun=null;
  }
  function syncDesign(){
    var selected = document.documentElement.getAttribute("data-site-design");
    if (selected !== DESIGN) { removeSun(); return; }
    if(currentSun&&currentSun.parentNode===page)return;
    removeSun();currentSun=buildSun();
    while(page.firstChild)page.removeChild(page.firstChild);
    page.appendChild(currentSun);
  }
  syncDesign();
  if(window.MutationObserver){
    var observer=new MutationObserver(syncDesign);
    observer.observe(document.documentElement,{attributes:true,attributeFilter:["data-site-design"]});
  }
})();
