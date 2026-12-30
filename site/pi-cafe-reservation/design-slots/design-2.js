/* Blue Glaze π sun, rendered as SVG only while its design is active. */
(function () {
  "use strict";
  var DESIGN="design-2",NS="http://www.w3.org/2000/svg";
  var box=document.querySelector(".hero-photo");
  if(!box||!document.createElementNS)return;
  var current=null,digits="31415926535897932384626433832795";
  function node(parent,tag,attrs,value){
    var el=document.createElementNS(NS,tag);
    Object.keys(attrs||{}).forEach(function(key){el.setAttribute(key,attrs[key]);});
    if(value!==undefined)el.textContent=value;
    parent.appendChild(el);return el;
  }
  function build(){
    var svg=node(document.createDocumentFragment(),"svg",{
      "class":"glaze-pi-sun","viewBox":"0 0 1000 1000","data-design-art":DESIGN,
      "aria-hidden":"true","focusable":"false"
    });
    var rays=node(svg,"g",{"class":"glaze-rays"});
    for(var i=0;i<digits.length;i++){
      var n=i+1,value=Number(digits.charAt(i)),angle=i*Math.PI*2/digits.length-Math.PI/2,prime=n>1;
      for(var d=2;d*d<=n;d++){if(n%d===0){prime=false;break;}}
      var x1=500+Math.cos(angle)*245,y1=500+Math.sin(angle)*245;
      var x2=500+Math.cos(angle)*(330+value*7),y2=500+Math.sin(angle)*(330+value*7);
      node(rays,"line",{x1:x1.toFixed(2),y1:y1.toFixed(2),x2:x2.toFixed(2),y2:y2.toFixed(2),"class":"glaze-ray"+(prime?" prime":"")});
      var tx=500+Math.cos(angle)*438,ty=500+Math.sin(angle)*438;
      node(rays,"text",{x:tx.toFixed(2),y:ty.toFixed(2),"class":"glaze-digit"},"۰۱۲۳۴۵۶۷۸۹".charAt(value));
    }
    node(svg,"circle",{cx:"500",cy:"500",r:"225","class":"glaze-centre"});
    node(svg,"image",{x:"385",y:"385",width:"230",height:"230",href:"img/logo.webp","preserveAspectRatio":"xMidYMid meet","class":"glaze-logo"});
    return svg;
  }
  function remove(){if(current&&current.parentNode)current.parentNode.removeChild(current);current=null;}
  function sync(){
    if(document.documentElement.getAttribute("data-site-design")!==DESIGN){remove();return;}
    if(current&&current.parentNode===box)return;
    remove();current=build();box.appendChild(current);
  }
  sync();
  if(window.MutationObserver)new MutationObserver(sync).observe(document.documentElement,{attributes:true,attributeFilter:["data-site-design"]});
})();
