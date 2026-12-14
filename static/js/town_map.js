// The town map (world/townmap.py): zoom and pan on the SVG's viewBox, and a
// panel with a district's information when it is clicked.
(function () {
  "use strict";
  var svg = document.getElementById("town-map");
  if (!svg) return;
  var info = JSON.parse(document.getElementById("map-info").textContent);
  var texts = JSON.parse(document.getElementById("map-texts").textContent);
  var panel = document.getElementById("map-panel");
  var body = panel.querySelector(".map-panel-body");
  var closer = panel.querySelector("[data-close]");
  var emptyPanel = body.innerHTML;
  // A click on the map fills the panel; its × empties it again.
  function clearPanel() {
    body.replaceChildren();
    closer.hidden = false;
  }
  closer.addEventListener("click", function () {
    body.innerHTML = emptyPanel;
    closer.hidden = true;
    svg.querySelectorAll(".is-selected").forEach(function (g) { g.classList.remove("is-selected"); });
  });
  var radius = parseFloat(svg.dataset.radius);
  // First the town itself, with a little of the country round it.
  var town = Math.min(radius, parseFloat(svg.dataset.town) * 1.35 + 15);
  function home() { return { x: -town, y: -town, size: 2 * town }; }
  var view = home();
  var labels = svg.querySelectorAll(".map-label, .map-icon");

  function apply() {
    svg.setAttribute("viewBox", [view.x, view.y, view.size, view.size].join(" "));
    // Hide labels too small to read at this zoom; zoomed in, keep them at
    // a readable size instead of growing with the map.
    var scale = svg.clientWidth / view.size;
    labels.forEach(function (label) {
      var text = label.tagName.toLowerCase() === "text";
      var attribute = text ? "font-size" : "height";
      if (!label.dataset.size) label.dataset.size = label.getAttribute(attribute);
      var size = parseFloat(label.dataset.size);
      label.classList.toggle("is-hidden", size * scale < 7);
      var shown = Math.min(size, (text ? 20 : 18) / scale);
      label.setAttribute(attribute, shown);
      if (!text) {
        // Icons sit under their label: keep them centred as they shrink.
        if (!label.dataset.x) { label.dataset.x = label.getAttribute("x"); label.dataset.y = label.getAttribute("y"); }
        label.setAttribute("width", shown);
        label.setAttribute("x", parseFloat(label.dataset.x) + (size - shown) / 2);
        label.setAttribute("y", parseFloat(label.dataset.y) - size * 0.45 + shown * 0.75);
      }
    });
  }

  function zoom(factor, cx, cy) {
    var size = Math.min(2 * radius, Math.max(radius / 40, view.size * factor));
    if (cx === undefined) { cx = view.x + view.size / 2; cy = view.y + view.size / 2; }
    view.x = cx - (cx - view.x) * size / view.size;
    view.y = cy - (cy - view.y) * size / view.size;
    view.size = size;
    apply();
  }

  function point(event) {
    var box = svg.getBoundingClientRect();
    return { x: view.x + (event.clientX - box.left) / box.width * view.size,
             y: view.y + (event.clientY - box.top) / box.height * view.size };
  }

  svg.addEventListener("wheel", function (event) {
    event.preventDefault();
    var p = point(event);
    zoom(event.deltaY > 0 ? 1.2 : 1 / 1.2, p.x, p.y);
  }, { passive: false });

  var drag = null;
  svg.addEventListener("pointerdown", function (event) {
    drag = { x: event.clientX, y: event.clientY, moved: false, view: { x: view.x, y: view.y } };
  });
  window.addEventListener("pointermove", function (event) {
    if (!drag) return;
    var box = svg.getBoundingClientRect();
    var dx = (event.clientX - drag.x) / box.width * view.size;
    var dy = (event.clientY - drag.y) / box.height * view.size;
    if (Math.abs(event.clientX - drag.x) + Math.abs(event.clientY - drag.y) > 4) drag.moved = true;
    if (drag.moved) {
      view.x = drag.view.x - dx;
      view.y = drag.view.y - dy;
      apply();
    }
  });
  window.addEventListener("pointerup", function (event) {
    if (drag && !drag.moved) select(event.target);
    drag = null;
  });

  document.querySelectorAll("[data-zoom]").forEach(function (button) {
    button.addEventListener("click", function () {
      var how = button.dataset.zoom;
      if (how === "reset") { view = home(); apply(); }
      else zoom(how === "in" ? 1 / 1.5 : 1.5);
    });
  });

  // Downloads: the map as it is shown now, with the map's styles copied in,
  // as SVG or as a PNG four times the size on screen; a PDF by printing.
  function mapStyles() {
    var rules = [];
    Array.prototype.forEach.call(document.styleSheets, function (sheet) {
      var list;
      try { list = sheet.cssRules; } catch (error) { return; }
      Array.prototype.forEach.call(list || [], function (rule) {
        if (rule.selectorText && /map-|town-map/.test(rule.selectorText) && !/:hover|is-selected/.test(rule.selectorText)) {
          rules.push(rule.cssText);
        }
      });
    });
    return rules.join("\n");
  }

  function standalone() {
    var copy = svg.cloneNode(true);
    copy.querySelectorAll(".is-selected").forEach(function (node) { node.classList.remove("is-selected"); });
    copy.querySelectorAll(".is-hidden").forEach(function (node) { node.remove(); });
    var style = document.createElementNS("http://www.w3.org/2000/svg", "style");
    var font = getComputedStyle(document.body).fontFamily;
    style.textContent = "svg { font-family: " + font + "; background: #f6f1e6; }\n" + mapStyles();
    copy.insertBefore(style, copy.firstChild);
    var box = svg.getBoundingClientRect();
    copy.setAttribute("width", Math.round(box.width));
    copy.setAttribute("height", Math.round(box.height));
    return new XMLSerializer().serializeToString(copy);
  }

  // The legend beside the map in the PNG: the side panel's headings and rows
  // drawn on the canvas, each row's swatch or line from its computed style.
  var LEGEND_WIDTH = 300;
  function drawLegend(context, left, scale, draw) {
    var font = getComputedStyle(document.body).fontFamily;
    var pad = 16 * scale, x = left + pad, width = LEGEND_WIDTH * scale - 2 * pad, y = pad;
    var line = 18 * scale;

    function wrap(text, indent, size, weight) {
      context.font = (weight || "") + " " + size * scale + "px " + font;
      var words = text.split(/\s+/).filter(Boolean), row = "";
      words.forEach(function (word) {
        var next = row ? row + " " + word : word;
        if (row && context.measureText(next).width > width - indent) {
          if (draw) context.fillText(row, x + indent, y);
          y += line;
          row = word;
        } else row = next;
      });
      if (row) { if (draw) context.fillText(row, x + indent, y); y += line; }
    }

    context.textBaseline = "top";
    context.fillStyle = "#2b2118";
    document.querySelectorAll(".map-side .map-legend").forEach(function (section) {
      Array.prototype.forEach.call(section.children, function (node) {
        var tag = node.tagName.toLowerCase();
        if (tag === "h2") { y += 4 * scale; context.fillStyle = "#2b2118"; wrap(node.textContent.trim(), 0, 17, "bold"); y += 4 * scale; }
        else if (tag === "p") { context.fillStyle = "#6b5d45"; wrap(node.textContent.trim(), 0, 11); y += 6 * scale; }
        else if (tag === "ul") {
          Array.prototype.forEach.call(node.children, function (item) {
            var mark = item.querySelector(".swatch, .key");
            if (mark && draw) {
              var style = getComputedStyle(mark);
              var top = y + 2 * scale, size = 12 * scale;
              context.save();
              context.globalAlpha = parseFloat(style.opacity) || 1;
              if (mark.classList.contains("key") && !mark.classList.contains("key-gate")) {
                context.strokeStyle = style.borderTopColor;
                context.lineWidth = Math.max(1, parseFloat(style.borderTopWidth)) * scale;
                if (style.borderTopStyle === "dashed") context.setLineDash([4 * scale, 3 * scale]);
                context.beginPath();
                context.moveTo(x, top + size / 2);
                context.lineTo(x + 20 * scale, top + size / 2);
                context.stroke();
              } else {
                context.fillStyle = style.backgroundColor;
                context.strokeStyle = style.borderTopColor;
                context.lineWidth = scale;
                if (mark.classList.contains("key-gate")) {
                  context.beginPath();
                  context.arc(x + 10 * scale, top + size / 2, size / 2.5, 0, 2 * Math.PI);
                  context.fill();
                  context.stroke();
                } else {
                  context.fillRect(x + 4 * scale, top, size, size);
                  context.strokeRect(x + 4 * scale, top, size, size);
                }
              }
              context.restore();
            }
            context.fillStyle = "#2b2118";
            var text = item.textContent;
            if (mark) text = text.replace(mark.textContent, "");
            text = text.replace(/\s+/g, " ").trim();
            var numbers = item.querySelector(".map-seat-numbers");
            if (numbers) { wrap(text, 0, 13); return; }
            wrap(text, mark ? 28 * scale : 0, 13);
          });
          y += 6 * scale;
        }
      });
    });
    return y + pad;
  }

  function save(blob, name) {
    var a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
  }

  // The map as shown and the legend beside it, on one canvas: the PNG, and
  // the picture the PDF prints, so both look the same.
  function picture(done) {
    var box = svg.getBoundingClientRect();
    var scale = 4;
    var image = new Image();
    image.onload = function () {
      var canvas = document.createElement("canvas");
      var width = Math.round(box.width * scale), height = Math.round(box.height * scale);
      var side = LEGEND_WIDTH * scale;
      var context = canvas.getContext("2d");
      // Measure the legend first: the picture is as tall as the taller of the two.
      canvas.width = width + side;
      var needed = drawLegend(context, width, scale, false);
      canvas.width = width + side;
      canvas.height = Math.max(height, Math.ceil(needed));
      context.fillStyle = "#f6f1e6";
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.drawImage(image, 0, 0, width, height);
      drawLegend(context, width, scale, true);
      done(canvas);
    };
    image.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(standalone());
  }

  // The PDF: the picture alone on a page, printed from a hidden frame (the
  // browser's print dialog saves it as a PDF).
  function printPicture(canvas, title) {
    var frame = document.createElement("iframe");
    frame.style.cssText = "position: fixed; right: 0; bottom: 0; width: 0; height: 0; border: 0;";
    document.body.append(frame);
    var page = frame.contentDocument;
    var landscape = canvas.width >= canvas.height;
    page.open();
    page.write("<!DOCTYPE html><html><head><title></title><style>" +
               "@page { size: " + (landscape ? "landscape" : "portrait") + "; margin: 8mm; }" +
               "html, body { margin: 0; height: 100%; } body { display: flex; align-items: center; justify-content: center; }" +
               "img { max-width: 100%; max-height: 100vh; object-fit: contain; }</style></head><body><img></body></html>");
    page.close();
    page.title = title;
    var img = page.querySelector("img");
    img.onload = function () {
      frame.contentWindow.focus();
      frame.contentWindow.print();
      setTimeout(function () { frame.remove(); }, 60000);
    };
    img.src = canvas.toDataURL("image/png");
  }

  document.querySelectorAll("[data-download]").forEach(function (button) {
    button.addEventListener("click", function () {
      var kind = button.dataset.download;
      var name = (button.dataset.name || "map") + "-map";
      if (kind === "svg") { save(new Blob([standalone()], { type: "image/svg+xml" }), name + ".svg"); return; }
      picture(function (canvas) {
        if (kind === "pdf") { printPicture(canvas, name); return; }
        canvas.toBlob(function (blob) { save(blob, name + ".png"); }, "image/png");
      });
    });
  });

  // The list of seats: a click shows the building and centres the map on it.
  document.querySelectorAll("[data-seat]").forEach(function (link) {
    link.addEventListener("click", function (event) {
      event.preventDefault();
      var building = svg.querySelector('.map-building[data-i="' + link.dataset.seat + '"]');
      if (!building) return;
      var box = building.getBBox();
      var size = Math.max(view.size > 40 ? 30 : view.size, box.width * 6);
      view = { x: box.x + box.width / 2 - size / 2, y: box.y + box.height / 2 - size / 2, size: size };
      apply();
      showBuilding(building);
    });
  });

  function element(tag, text, cls) {
    var node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  }

  function link(href, text) {
    var a = element("a", text);
    a.href = href;
    return a;
  }

  var buildingUrl = svg.parentElement.dataset.buildingUrl;

  function showBuilding(building) {
    svg.querySelectorAll(".is-selected").forEach(function (g) { g.classList.remove("is-selected"); });
    building.classList.add("is-selected");
    fetch(buildingUrl + building.dataset.i + "/", { credentials: "same-origin" })
      .then(function (response) { return response.json(); })
      .then(function (b) {
        clearPanel();
        body.append(element("h2", b.business ? b.business.name : b.seat ? b.seat.n + ". " + b.seat.name : texts.building));
        if (b.business && b.seat) body.append(element("p", b.seat.n + ". " + b.seat.name, "muted"));
        if (b.description) body.append(element("p", b.description, "map-description"));
        if (b.district) {
          var where = element("p");
          where.append(texts.district + ": ", link(b.district.url, b.district.name));
          body.append(where);
        }
        if (b.business) {
          var facts = element("dl", undefined, "facts");
          [[texts.type, b.business.type], [texts.street, b.business.street], [texts.owner, b.business.owner],
           [texts.staff, b.business.staff]].forEach(function (row) {
            if (row[1] !== "" && row[1] !== null) facts.append(element("dt", row[0]), element("dd", String(row[1])));
          });
          body.append(facts);
          var open = element("p");
          open.append(link(b.business.url, texts.open_business || b.business.name));
          body.append(open);
        }
        b.households.forEach(function (members, k) {
          body.append(element("h3", texts.household + (b.households.length > 1 ? " " + (k + 1) : "")));
          var list = element("ul");
          members.forEach(function (m) {
            var item = element("li");
            item.append(link(m.url, m.name), " (" + [m.race, m.age, m.job].filter(Boolean).join(", ") + ")");
            list.append(item);
          });
          body.append(list);
        });
        if (!b.business && !b.households.length && b.has_homes) body.append(element("p", texts.nobody, "muted"));
      });
  }

  var places = JSON.parse((document.getElementById("map-places") || {}).textContent || "[]");

  function showPlace(index) {
    var place = places[index];
    if (!place) return;
    svg.querySelectorAll(".is-selected").forEach(function (g) { g.classList.remove("is-selected"); });
    var shape = svg.querySelector('.map-space[data-s="' + index + '"]');
    if (shape) shape.classList.add("is-selected");
    clearPanel();
    body.append(element("h2", place.name));
    body.append(element("p", place.kind, "muted"));
    body.append(element("p", place.text, "map-description"));
    if (place.landmarks.length) {
      body.append(element("h3", texts.landmarks));
      var list = element("ul");
      place.landmarks.forEach(function (name) { list.append(element("li", name)); });
      body.append(list);
    }
  }

  function select(target) {
    var spot = target.closest ? target.closest("[data-s]") : null;
    if (spot) {
      showPlace(spot.dataset.s);
      return;
    }
    var building = target.closest ? target.closest(".map-building[data-i], .map-seat-number") : null;
    if (building && !building.classList.contains("map-building")) {
      building = svg.querySelector('.map-building[data-i="' + building.dataset.i + '"]');
    }
    if (building && buildingUrl) {
      showBuilding(building);
      return;
    }
    var group = target.closest ? target.closest("[data-d]") : null;
    if (!group || !info[group.dataset.d]) return;
    var number = group.dataset.d;
    var d = info[number];
    svg.querySelectorAll(".is-selected").forEach(function (g) { g.classList.remove("is-selected"); });
    var district = svg.querySelector('.map-district[data-d="' + number + '"]');
    if (district) district.classList.add("is-selected");

    clearPanel();
    var heading = element("h2");
    var swatch = element("span", "", "swatch");
    swatch.style.background = d.colour;
    heading.append(swatch, link(d.url, d.name));
    body.append(heading);
    var facts = element("dl", undefined, "facts");
    [[texts.type, d.type + (d.race ? " (" + d.race + ")" : "")], [texts.where, d.where],
     [texts.wealth, d.wealth], [texts.adults, d.adults], [texts.businesses, d.businesses]].forEach(function (row) {
      facts.append(element("dt", row[0]), element("dd", String(row[1])));
    });
    body.append(facts);
    if (d.races.length) {
      body.append(element("h3", texts.residents));
      var list = element("ul");
      d.races.forEach(function (r) { list.append(element("li", r[0] + ": " + r[1] + " (" + r[2] + "%)")); });
      body.append(list);
    }
    if (d.streets.length) {
      body.append(element("h3", texts.streets));
      var streets = element("ul");
      d.streets.forEach(function (s) { streets.append(element("li", s[0] + ": " + s[2] + " " + s[1])); });
      if (d.more_streets) streets.append(element("li", "+ " + d.more_streets + " " + texts.more, "muted"));
      body.append(streets);
    }
    if (d.trades.length) {
      body.append(element("h3", texts.trades));
      var trades = element("ul");
      d.trades.forEach(function (t) { trades.append(element("li", t[0] + ": " + t[1])); });
      body.append(trades);
    }
    var links = element("p", undefined, "actions");
    links.append(link(d.url, texts.open));
    if (d.people) links.append(" ", link(d.people, texts.people));
    body.append(links);
  }

  svg.addEventListener("keydown", function (event) {
    if (event.key === "Enter") select(event.target);
  });
  window.addEventListener("resize", apply);
  apply();
})();
