/* Pi Sun SVG ray/digit ring. CSS rotates the ring; no background canvas loop runs. */
(function () {
  "use strict";
  var DESIGN="design-3",NS="http://www.w3.org/2000/svg";
  var box=document.querySelector(".hero-photo"),hero=box&&box.closest(".hero");
  if(!box||!document.createElementNS)return;
  var svg=null,logo=null,digits="31415926535897932384626433832795";
  function el(parent,tag,attrs,value){
    var out=document.createElementNS(NS,tag);
    Object.keys(attrs||{}).forEach(function(key){out.setAttribute(key,attrs[key]);});
    if(value!==undefined)out.textContent=value;
    parent.appendChild(out);return out;
  }
  function build(){
    var mark=el(document.createDocumentFragment(),"svg",{
      "viewBox":"0 0 400 400","class":"pi-sun-mark","data-design-art":DESIGN,
      "aria-hidden":"true","focusable":"false"
    });
    var ring=el(mark,"g",{"class":"ring"});
    function point(index,radius){
      var angle=index/digits.length*Math.PI*2-Math.PI/2;
      return [200+radius*Math.cos(angle),200+radius*Math.sin(angle)];
    }
    for(var i=0;i<digits.length;i++){
      var digit=Number(digits.charAt(i)),n=i+1,prime=n>1;
      for(var d=2;d*d<=n;d++){if(n%d===0){prime=false;break;}}
      var a=point(i,103),b=point(i,112+digit*5.2),c=point(i,181);
      el(ring,"line",{x1:a[0].toFixed(2),y1:a[1].toFixed(2),x2:b[0].toFixed(2),y2:b[1].toFixed(2),"class":prime?"p":"r"});
      el(ring,"text",{x:c[0].toFixed(2),y:c[1].toFixed(2),"class":i===0?"first":""},i===0?"۳.":"۰۱۲۳۴۵۶۷۸۹".charAt(digit));
    }
    return mark;
  }
  function mount(){
    if(svg&&svg.parentNode===box)return;
    svg=build();box.appendChild(svg);
    logo=document.createElement("img");logo.className="pi-sun-logo";logo.src="img/logo.webp";logo.alt="";
    logo.setAttribute("aria-hidden","true");box.appendChild(logo);
    if(hero)hero.classList.add("alive");
  }
  function remove(){
    if(svg&&svg.parentNode)svg.parentNode.removeChild(svg);
    if(logo&&logo.parentNode)logo.parentNode.removeChild(logo);
    svg=null;logo=null;if(hero)hero.classList.remove("alive");
  }
  function sync(){
    if(document.documentElement.getAttribute("data-site-design")===DESIGN)mount();else remove();
  }
  sync();
  if(window.MutationObserver)new MutationObserver(sync).observe(document.documentElement,{attributes:true,attributeFilter:["data-site-design"]});
})();
