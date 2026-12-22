// Auto-submits the hotspot login form (#hs-login, after 150 ms) or any form with data-autosubmit (after 900 ms).
document.addEventListener("DOMContentLoaded",function(){var f=document.getElementById("hs-login")||document.querySelector("form[data-autosubmit]");if(f){setTimeout(function(){f.submit()},f.id==="hs-login"?150:900)}});
