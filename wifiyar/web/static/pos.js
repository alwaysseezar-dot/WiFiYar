// POS keyboard shortcuts only move focus; they never submit a sale or payment.
(function () {
  var tokenButton = document.getElementById("pos-token-sale");
  var phoneInput = document.getElementById("pos-customer-phone");
  if (!tokenButton || !phoneInput) return;

  document.addEventListener("keydown", function (event) {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.repeat) return;
    if (event.key === "F2") {
      event.preventDefault();
      tokenButton.focus();
    } else if (event.key === "F3") {
      event.preventDefault();
      phoneInput.focus();
    }
  });
})();
