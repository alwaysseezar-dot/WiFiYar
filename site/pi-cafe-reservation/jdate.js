/* Shamsi day/month/year picker over every <input type="date">. The original input keeps the ISO value the server expects. */
(function(root){
  var fmt=new Intl.DateTimeFormat("en-US-u-ca-persian",{timeZone:"UTC",year:"numeric",month:"numeric",day:"numeric"});
  var months=["فروردین","اردیبهشت","خرداد","تیر","مرداد","شهریور","مهر","آبان","آذر","دی","بهمن","اسفند"];
  function toJ(ms){var o={};fmt.formatToParts(new Date(ms)).forEach(function(p){o[p.type]=parseInt(p.value,10)});return [o.year,o.month,o.day]}
  function toG(y,m,d){
    var guess=Date.UTC(y+621,2,21)+((m<=7?(m-1)*31:(m-1)*30+6)+d-1)*864e5;
    for(var k=-3;k<=3;k++){var t=guess+k*864e5,j=toJ(t);if(j[0]===y&&j[1]===m&&j[2]===d)return new Date(t).toISOString().slice(0,10)}
    return "";
  }
  if(typeof module!=="undefined"){module.exports={toJ:toJ,toG:toG};return}
  function fa(n){return String(n).replace(/[0-9]/g,function(d){return "۰۱۲۳۴۵۶۷۸۹"[d]})}
  var proto=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value");
  document.querySelectorAll('input[type="date"]').forEach(function(input){
    var box=document.createElement("span");box.className="jd";box.setAttribute("role","group");box.setAttribute("aria-label","انتخاب تاریخ شمسی");
    var now=toJ(Date.now())[0];
    function select(label,items){var s=document.createElement("select");s.setAttribute("aria-label",label);s.add(new Option(label,""));items.forEach(function(i){s.add(new Option(i[1],i[0]))});box.appendChild(s);return s}
    var days=[],years=[],i;
    for(i=1;i<=31;i++)days.push([i,fa(i)]);
    for(i=now-4;i<=now+2;i++)years.push([i,fa(i)]);
    var d=select("روز",days),m=select("ماه",months.map(function(n,x){return [x+1,n]})),y=select("سال",years);
    function show(){var v=proto.get.call(input);if(!v){d.value=m.value=y.value="";return}var j=toJ(Date.parse(v+"T12:00:00Z"));y.value=j[0];m.value=j[1];d.value=j[2]}
    box.addEventListener("change",function(e){
      e.stopPropagation();
      if(!(d.value&&m.value&&y.value)){proto.set.call(input,"");return}  /* never send a date the boxes do not show */
      var iso=toG(+y.value,+m.value,+d.value);
      while(!iso&&+d.value>29){d.value=+d.value-1;iso=toG(+y.value,+m.value,+d.value)}  /* 31 Mehr -> 30, 30 Esfand -> 29 */
      if(!iso)return;
      proto.set.call(input,iso);
      input.dispatchEvent(new Event("input",{bubbles:true}));input.dispatchEvent(new Event("change",{bubbles:true}));
    });
    Object.defineProperty(input,"value",{configurable:true,get:function(){return proto.get.call(input)},set:function(v){proto.set.call(input,v);show()}});
    input.addEventListener("change",show);
    if(input.form)input.form.addEventListener("reset",function(){setTimeout(show)});
    input.classList.add("jd-src");input.tabIndex=-1;input.after(box);show();
  });
})(this);
