/* Show Latin digits as Persian digits on guest pages. Display only: form fields, codes and left-to-right text are left alone. */
(function(){
  var skip="input,textarea,select,script,style,code,.code,.ltr,[dir=ltr]";
  function skipped(el){
    /* an option without a value sends its text, so only options that have one may change */
    if(el.tagName==="OPTION"&&el.hasAttribute("value"))return !!el.parentElement.closest(".ltr,[dir=ltr]");
    return !!el.closest(skip);
  }
  function fix(node){
    if(node.nodeType===3){
      if(/[0-9]/.test(node.nodeValue)&&node.parentElement&&!skipped(node.parentElement))
        node.nodeValue=node.nodeValue.replace(/[^\s«»()،؛]+/g,function(w){
          /* paths, commands and settings (letters with / \ _ or =) stay as typed, so they can be copied */
          if(/[A-Za-z]/.test(w)&&/[\/\\_=]/.test(w))return w;
          return w.replace(/[0-9]/g,function(d){return "۰۱۲۳۴۵۶۷۸۹"[d]});
        });
    }else if(node.nodeType===1){node.childNodes.forEach(fix);}
  }
  fix(document.body);
  new MutationObserver(function(list){list.forEach(function(m){m.addedNodes.forEach(fix)})}).observe(document.body,{childList:true,subtree:true});
})();
