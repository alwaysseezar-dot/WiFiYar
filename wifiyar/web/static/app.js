// Print buttons: any element with data-print opens the browser print dialog.
document.addEventListener("click",function(e){var b=e.target.closest("[data-print]");if(b){e.preventDefault();window.print()}});
