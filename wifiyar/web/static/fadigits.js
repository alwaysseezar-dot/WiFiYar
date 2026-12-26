/* Show Latin digits as Persian digits on guest pages. Display only: form fields, codes and left-to-right text are left alone. */
(function(){
  var skip="input,textarea,select,script,style,code,.code,.ltr,[dir=ltr]";
  function fix(node){
    if(node.nodeType===3){
      if(/[0-9]/.test(node.nodeValue)&&node.parentElement&&!node.parentElement.closest(skip))
        node.nodeValue=node.nodeValue.replace(/[0-9]/g,function(d){return "۰۱۲۳۴۵۶۷۸۹"[d]});
    }else if(node.nodeType===1){node.childNodes.forEach(fix);}
  }
  fix(document.body);
  new MutationObserver(function(list){list.forEach(function(m){m.addedNodes.forEach(fix)})}).observe(document.body,{childList:true,subtree:true});
})();
