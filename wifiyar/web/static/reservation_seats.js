/* Phone / walk-in booking form: table 7 uses numbered chairs only when that policy is enabled. */
(function(){
  var resource=document.getElementById('adminReservationResource');
  var picker=document.getElementById('adminMiddleSeatPicker');
  var note=document.getElementById('adminWholeTableOnlyNote');
  var people=document.getElementById('adminReservationPeople');
  if(!resource||!picker||!people)return;
  var checks=Array.prototype.slice.call(picker.querySelectorAll('input[name="seat_numbers"]'));
  var chairBooking=picker.getAttribute('data-chair-booking')==='1';
  function sync(){
    var isMiddle=resource.options[resource.selectedIndex].getAttribute('data-code')==='s7';
    picker.hidden=!isMiddle||!chairBooking;
    if(note)note.hidden=!isMiddle||chairBooking;
    people.readOnly=isMiddle;
    if(isMiddle)people.value=chairBooking?(checks.filter(function(x){return x.checked;}).length||1):13;
  }
  resource.addEventListener('change',sync);
  checks.forEach(function(x){x.addEventListener('change',function(){people.value=checks.filter(function(c){return c.checked;}).length||1;});});
  sync();
})();