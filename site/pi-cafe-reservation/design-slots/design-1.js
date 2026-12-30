/* Homepage-only Luxe Shamseh. The gold digit ring rotates; each numeral counter-rotates and stays upright. */
(function () {
  "use strict";

  var DESIGN = "design-1";
  var NS = "http://www.w3.org/2000/svg";
  var page = document.querySelector(".hero-photo");
  if (!page || !document.createElementNS) return;

  var digits = "3141592653589793238462643383279502884197169399375105820974944592307816406286208998628034825342117067";
  var currentSun = null;

  function node(parent, tag, attrs, text) {
    var element = document.createElementNS(NS, tag);
    Object.keys(attrs || {}).forEach(function (key) {
      element.setAttribute(key, attrs[key]);
    });
    if (text !== undefined && text !== null) element.textContent = text;
    if (parent) parent.appendChild(element);
    return element;
  }

  function persianDigit(value) {
    var fa = "۰۱۲۳۴۵۶۷۸۹";
    return String(value).replace(/[0-9]/g, function (digit) {
      return fa.charAt(Number(digit));
    });
  }

  function buildSun() {
    var svg = node(null, "svg", {
      "class": "luxe-pi-sun",
      "viewBox": "0 0 1000 1000",
      "role": "presentation",
      "aria-hidden": "true",
      "focusable": "false"
    });
    var defs = node(svg, "defs", {});
    var gold = node(defs, "linearGradient", {
      "id": "luxePiGold", "x1": "0", "y1": "0", "x2": "1", "y2": "1"
    });
    node(gold, "stop", {"offset": "0", "stop-color": "#f5e5bf"});
    node(gold, "stop", {"offset": ".48", "stop-color": "#d4ad65"});
    node(gold, "stop", {"offset": "1", "stop-color": "#8f682e"});
    var coreGradient = node(defs, "radialGradient", {
      "id": "luxePiCore", "cx": ".35", "cy": ".28", "r": ".8"
    });
    node(coreGradient, "stop", {"offset": "0", "stop-color": "#281e10"});
    node(coreGradient, "stop", {"offset": ".7", "stop-color": "#120e09"});
    node(coreGradient, "stop", {"offset": "1", "stop-color": "#080706"});

    node(svg, "circle", {
      "cx": "500", "cy": "500", "r": "485",
      "fill": "none", "stroke": "#b98a4350", "stroke-width": "1.5"
    });
    node(svg, "circle", {
      "cx": "500", "cy": "500", "r": "463",
      "fill": "none", "stroke": "#d8b36a66", "stroke-width": "2",
      "stroke-dasharray": "1 13"
    });

    var orbit = node(svg, "g", {"class": "luxe-pi-sun__orbit"});
    node(orbit, "circle", {
      "cx": "500", "cy": "500", "r": "448",
      "fill": "none", "stroke": "#c49b58", "stroke-width": "2"
    });
    node(orbit, "circle", {
      "cx": "500", "cy": "500", "r": "236",
      "fill": "none", "stroke": "#9f773a", "stroke-width": "2",
      "stroke-dasharray": "2 10"
    });

    var count = digits.length;
    digits.split("").forEach(function (character, index) {
      var value = Number(character);
      var angle = index * 360 / count;
      var tip = 278 + value * 15.5;
      var half = 6 + value * 1.05;
      var ray = node(orbit, "g", {
        "class": "luxe-pi-sun__ray-frame",
        "transform": "rotate(" + angle.toFixed(2) + " 500 500)"
      });
      var path = [
        "M", (500 - half).toFixed(1), "270",
        "Q", (500 - half * 1.25).toFixed(1), "300 500", (500 - tip).toFixed(1),
        "Q", (500 + half * 1.25).toFixed(1), "300", (500 + half).toFixed(1), "270",
        "Z"
      ].join(" ");
      node(ray, "path", {"class": "luxe-pi-sun__ray", "d": path});
      node(ray, "circle", {
        "class": "luxe-pi-sun__ray-dot",
        "cx": "500", "cy": String((500 - tip - 11).toFixed(1)),
        "r": value % 2 === 0 ? "3.2" : "2.3"
      });
      var upright = node(ray, "g", {
        "class": "luxe-pi-sun__digit-frame",
        "transform": "rotate(" + (-angle).toFixed(2) + " 500 62)"
      });
      node(upright, "text", {
        "class": "luxe-pi-sun__digit",
        "x": "500", "y": "62"
      }, persianDigit(value));
    });

    var centre = node(svg, "g", {"class": "luxe-pi-sun__core"});
    var rosettePoints = [];
    for (var point = 0; point < 32; point += 1) {
      var radians = -Math.PI / 2 + point * Math.PI / 16;
      var radius = point % 2 === 0 ? 222 : 204;
      var x = (500 + Math.cos(radians) * radius).toFixed(1);
      var y = (500 + Math.sin(radians) * radius).toFixed(1);
      rosettePoints.push((point === 0 ? "M" : "L") + x + " " + y);
    }
    rosettePoints.push("Z");
    node(centre, "path", {
      "class": "luxe-pi-sun__rosette",
      "d": rosettePoints.join(" ")
    });
    node(centre, "circle", {
      "cx": "500", "cy": "500", "r": "191",
      "fill": "#080706", "stroke": "#d8b36a", "stroke-width": "4"
    });
    node(centre, "circle", {
      "cx": "500", "cy": "500", "r": "178",
      "fill": "none", "stroke": "#8f682e", "stroke-width": "1.5"
    });
    node(centre, "image", {
      "class": "luxe-pi-sun__logo",
      "href": "img/logo.webp",
      "x": "335", "y": "345",
      "width": "330", "height": "310",
      "preserveAspectRatio": "xMidYMid meet"
    });

    return svg;
  }

  function removeSun() {
    if (currentSun && currentSun.parentNode) {
      currentSun.parentNode.removeChild(currentSun);
    }
    currentSun = null;
  }

  function syncDesign() {
    var selected = document.documentElement.getAttribute("data-site-design");
    if (selected !== DESIGN) {
      removeSun();
      return;
    }
    if (currentSun && currentSun.parentNode === page) return;
    removeSun();
    currentSun = buildSun();
    while (page.firstChild) page.removeChild(page.firstChild);
    page.appendChild(currentSun);
  }

  syncDesign();
  if (window.MutationObserver) {
    var observer = new MutationObserver(syncDesign);
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-site-design"]
    });
  }
})();
