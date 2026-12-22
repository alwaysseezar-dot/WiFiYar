// Map picker: a click on #mapbox fills map_x / map_y and moves the pin; other pins use data-x / data-y.
(function(){var box=document.getElementById("mapbox");if(!box)return;var pin=document.getElementById("mappin"),ix=document.getElementById("map_x"),iy=document.getElementById("map_y");
function place(x,y){if(x===""||y===""||isNaN(x)||isNaN(y)){pin.hidden=true;return}pin.hidden=false;pin.style.left=x+"%";pin.style.top=y+"%"}
box.querySelectorAll(".mappin.other").forEach(function(p){p.style.left=p.dataset.x+"%";p.style.top=p.dataset.y+"%"});
place(box.dataset.x,box.dataset.y);
box.addEventListener("click",function(e){var r=box.getBoundingClientRect(),x=((e.clientX-r.left)/r.width*100).toFixed(1),y=((e.clientY-r.top)/r.height*100).toFixed(1);ix.value=x;iy.value=y;place(x,y)});
[ix,iy].forEach(function(i){i.addEventListener("input",function(){place(ix.value,iy.value)})})})();
