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
  var shown = null;   // the id of the marker in the panel
  function clearPanel() {
    shown = null;
    body.replaceChildren();
    closer.hidden = false;
  }
  closer.addEventListener("click", function () {
    body.innerHTML = emptyPanel;
    shown = null;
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
    drawSoon();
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

  // The symbols follow the view: redrawn at most once per frame.
  var ready = false, waitingFrame = false;
  function drawSoon() {
    if (!ready || waitingFrame) return;
    waitingFrame = true;
    requestAnimationFrame(function () {
      waitingFrame = false;
      drawSymbols();
      if (window.townMap.redraw) window.townMap.redraw();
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
    if (drag && !drag.moved) select(event.target, event);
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
    // The banner in the corner goes into the picture too, where it is shown.
    var banner = document.querySelector(".map-banner svg");
    if (banner) {
      var NS = "http://www.w3.org/2000/svg";
      var outer = document.createElementNS(NS, "svg");
      outer.setAttribute("xmlns", NS);
      outer.setAttribute("width", Math.round(box.width));
      outer.setAttribute("height", Math.round(box.height));
      outer.setAttribute("viewBox", "0 0 " + Math.round(box.width) + " " + Math.round(box.height));
      outer.appendChild(copy);
      var place = banner.getBoundingClientRect();
      var flag = banner.cloneNode(true);
      flag.setAttribute("x", Math.round(place.left - box.left));
      flag.setAttribute("y", Math.round(place.top - box.top));
      flag.setAttribute("width", Math.round(place.width));
      flag.setAttribute("height", Math.round(place.height));
      outer.appendChild(flag);
      return new XMLSerializer().serializeToString(outer);
    }
    return new XMLSerializer().serializeToString(copy);
  }

  // The legend beside the map in the PNG: the side panel's headings and rows
  // drawn on the canvas, each row's swatch or line from its computed style.
  var LEGEND_WIDTH = 300;
  function drawLegend(context, left, scale, draw, limit) {
    var font = getComputedStyle(document.body).fontFamily;
    var pad = 16 * scale, x = left + pad, width = LEGEND_WIDTH * scale - 2 * pad, y = pad;
    var line = 18 * scale, columns = 1;

    // Where fewer than this many lines fit below, go on in the next column.
    function room(lines) {
      if (y + lines * line <= limit - pad) return;
      x += LEGEND_WIDTH * scale;
      y = pad;
      columns += 1;
    }

    function wrap(text, indent, size, weight) {
      context.font = (weight || "") + " " + size * scale + "px " + font;
      var words = text.split(/\s+/).filter(Boolean), row = "";
      words.forEach(function (word) {
        var next = row ? row + " " + word : word;
        if (row && context.measureText(next).width > width - indent) {
          room(1);
          if (draw) context.fillText(row, x + indent, y);
          y += line;
          row = word;
        } else row = next;
      });
      if (row) { room(1); if (draw) context.fillText(row, x + indent, y); y += line; }
    }

    context.textBaseline = "top";
    context.fillStyle = "#2b2118";
    document.querySelectorAll(".map-layout .map-legend").forEach(function (section) {
      // Only what is on the picture: symbols in view, markers if shown.
      var markerList = section.id === "map-marker-list", symbolList = section.id === "map-symbol-list";
      if (markerList && !(markers.length && showMarkers.checked)) return;
      if (symbolList && !Object.keys(drawn).length) return;
      Array.prototype.forEach.call(section.children, function (node) {
        if (node.dataset.screen !== undefined) return;
        var tag = node.tagName.toLowerCase();
        if (tag === "h2") { room(4); y += 4 * scale; context.fillStyle = "#2b2118"; wrap(node.textContent.trim(), 0, 17, "bold"); y += 4 * scale; }
        else if (tag === "p") { context.fillStyle = "#6b5d45"; wrap(node.textContent.trim(), 0, 11); y += 6 * scale; }
        else if (tag === "ul") {
          Array.prototype.forEach.call(node.children, function (item) {
            if (symbolList && !drawn[item.dataset.kind]) return;
            var mark = item.querySelector(".swatch, .key");
            var icon = item.querySelector(".legend-icon path");
            room(2);
            if (icon && draw) {
              // In the place of the swatch, or after it at the right edge.
              context.save();
              context.translate(mark ? x + width - 14 * scale : x + 3 * scale, y + scale);
              context.scale(1.4 * scale, 1.4 * scale);
              context.fillStyle = "#4a3b2c";
              context.fill(new Path2D(icon.getAttribute("d")), "evenodd");
              context.restore();
            }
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
            if (markerList) text = item.querySelector(".map-only").textContent;
            text = text.replace(/\s+/g, " ").trim();
            var numbers = item.querySelector(".map-seat-numbers");
            if (numbers) { wrap(text, 0, 13); return; }
            wrap(text, mark || icon ? 28 * scale : 0, 13);
          });
          y += 6 * scale;
        }
      });
    });
    return columns;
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
      // Measure the legend first: how many columns beside the map.
      canvas.width = width + side;
      var tall = Math.max(height, 400 * scale);
      canvas.width = width + side * drawLegend(context, width, scale, false, tall);
      canvas.height = tall;
      context.fillStyle = "#f6f1e6";
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.drawImage(image, 0, 0, width, height);
      drawLegend(context, width, scale, true, tall);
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
      centre(building);
      showBuilding(building);
    });
  });

  function centre(shape) {
    var box = shape.getBBox();
    var size = Math.max(view.size > 40 ? 30 : view.size, box.width * 6);
    view = { x: box.x + box.width / 2 - size / 2, y: box.y + box.height / 2 - size / 2, size: size };
    apply();
  }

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

  var frame = svg.parentElement.dataset;
  var buildingUrl = frame.buildingUrl;
  // For the time of day (static/js/day_map.js): the view, the panel, and a
  // hook for a click on a person; slot is the time shown, or null.
  window.townMap = {
    svg: svg, view: function () { return view; }, clearPanel: clearPanel, element: element, link: link,
    panel: panel, body: body, slot: null, redraw: null, onPerson: null, drawSoon: function () { drawSoon(); },
    zoom: function (factor, x, y) { zoom(factor, x, y); }
  };
  var businessUrl = frame.businessUrl.replace(/0\/$/, "");

  // The bookmark button of a building (or its business) or an open place.
  function bookmarkButton(mark) {
    var line = element("p");
    var button = element("button", undefined, "button-small");
    var problem = element("span", "", "muted");
    button.type = "button";
    function label() {
      button.textContent = mark.on ? "\u2605 " + texts.unbookmark : "\u2606 " + texts.bookmark;
    }
    label();
    button.addEventListener("click", function () {
      button.disabled = true;
      problem.textContent = "";
      fetch(frame.bookmarkUrl, {
        method: "POST",
        credentials: "same-origin",
        headers: { "X-CSRFToken": frame.csrf, "X-Bookmark": "1" },
        body: new URLSearchParams({ kind: mark.kind, key: mark.key, on: mark.on ? "0" : "1" })
      }).then(function (response) {
        if (!response.ok || response.redirected) throw new Error(response.status);
        return response.json();
      }).then(function (answer) {
        mark.on = answer.on;
        label();
      }).catch(function () {
        problem.textContent = " " + texts.bookmark_failed;
      }).then(function () { button.disabled = false; });
    });
    line.append(button, problem);
    return line;
  }

  function showBuilding(building) {
    svg.querySelectorAll(".is-selected").forEach(function (g) { g.classList.remove("is-selected"); });
    building.classList.add("is-selected");
    var slot = window.townMap.slot;
    showInfo(buildingUrl + building.dataset.i + "/" + (slot === null ? "" : "?t=" + slot));
  }

  function showInfo(url) {
    fetch(url, { credentials: "same-origin" })
      .then(function (response) { return response.json(); })
      .then(function (b) {
        clearPanel();
        body.append(element("h2", b.business ? b.business.name : b.seat ? b.seat.n + ". " + b.seat.name : texts.building));
        if (b.business && b.seat) body.append(element("p", b.seat.n + ". " + b.seat.name, "muted"));
        body.append(bookmarkButton(b.mark));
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
        if (b.now) {
          body.append(element("h3", texts.inside_at.replace("%s", b.now.time)));
          if (!b.now.rows.length) body.append(element("p", texts.nobody_now, "muted"));
          // The first few; the rest folded away (a full tavern holds dozens).
          var FIRST = 3;
          var inside = element("ul"), rest = element("ul");
          b.now.rows.forEach(function (row, k) {
            var item = element("li");
            item.append(link(row.url, row.name), ": " + row.text);
            (k < FIRST ? inside : rest).append(item);
          });
          if (b.now.more) rest.append(element("li", "+ " + b.now.more + " " + texts.more, "muted"));
          if (b.now.rows.length) body.append(inside);
          if (rest.children.length) {
            var fold = element("details", undefined, "map-inside-more");
            fold.append(element("summary", texts.more_inside.replace("%s", b.now.rows.length - FIRST + b.now.more)), rest);
            body.append(fold);
          }
        }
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
    body.append(bookmarkButton(place.mark));
    body.append(element("p", place.text, "map-description"));
    if (place.landmarks.length) {
      body.append(element("h3", texts.landmarks));
      var list = element("ul");
      place.landmarks.forEach(function (name) { list.append(element("li", name)); });
      body.append(list);
    }
    // The harbour: its facts, the trades on the water and who runs it.
    if (place.facts) {
      var facts = element("dl", undefined, "facts");
      place.facts.forEach(function (row) { facts.append(element("dt", row[0]), element("dd", String(row[1]))); });
      body.append(facts);
    }
    [[texts.quayside, place.quayside], [texts.sea_trades, place.trades]].forEach(function (part) {
      if (!part[1] || !part[1].length) return;
      body.append(element("h3", part[0]));
      var rows = element("ul");
      part[1].forEach(function (row) {
        var item = element("li");
        item.append(row.url ? link(row.url, row.name) : row.name, row.count === "" ? "" : ": " + row.count);
        rows.append(item);
      });
      body.append(rows);
    });
    if (place.officials && place.officials.length) {
      body.append(element("h3", texts.officials));
      var officials = element("ul");
      place.officials.forEach(function (row) {
        var item = element("li", row.role + ": ");
        item.append(row.url ? link(row.url, row.name) : row.name);
        officials.append(item);
      });
      if (place.more) officials.append(element("li", "+ " + place.more + " " + texts.more, "muted"));
      body.append(officials);
    }
  }

  // --- symbols of the businesses, and the owner's markers ---------------------------

  var symbols = JSON.parse(document.getElementById("map-symbol-data").textContent);
  var paths = JSON.parse(document.getElementById("map-symbol-paths").textContent);
  var markers = JSON.parse(document.getElementById("map-marker-data").textContent);
  var SVG = "http://www.w3.org/2000/svg";
  var SIZE = 20;        // of a symbol, in pixels on the screen at any zoom
  var MOST = 80;        // symbols in view before the commoner kinds wait for a closer look
  var off = {};         // the kinds switched off in the legend
  var drawn = {};       // the kinds drawn now, for the legend of a download
  var symbolRows = Array.prototype.slice.call(document.querySelectorAll("#map-symbol-list [data-kind]"));
  var byKind = symbols.kinds.map(function () { return []; });
  symbols.points.forEach(function (point) { byKind[point[2]].push(point); });
  var symbolLayer = document.createElementNS(SVG, "g");
  var markerLayer = document.createElementNS(SVG, "g");
  svg.append(symbolLayer, markerLayer);
  window.townMap.symbolLayer = symbolLayer;   // the people go under the symbols

  function badge(x, y, scale, symbol, cls, title) {
    var group = document.createElementNS(SVG, "g");
    group.setAttribute("class", cls);
    group.setAttribute("transform", "translate(" + x + "," + y + ") scale(" + 1 / scale + ")");
    var disc = document.createElementNS(SVG, "circle");
    disc.setAttribute("r", SIZE / 2);
    var use = document.createElementNS(SVG, "use");
    use.setAttribute("href", "#icon-" + symbol);
    use.setAttribute("x", -SIZE * 0.35);
    use.setAttribute("y", -SIZE * 0.35);
    use.setAttribute("width", SIZE * 0.7);
    use.setAttribute("height", SIZE * 0.7);
    group.append(disc, use);
    if (title) {
      var tip = document.createElementNS(SVG, "title");
      tip.textContent = title;
      group.append(tip);
    }
    return group;
  }

  // The rarest kinds first. A kind that would bring more than MOST symbols
  // into view waits until the view is closer (the first is always drawn:
  // whoever looks for inns alone sees them all), and a symbol that would
  // cover one already there is left out.
  function drawSymbols() {
    var scale = svg.clientWidth / view.size;
    if (!scale) return;
    var taken = {}, count = 0, margin = SIZE / scale;
    drawn = {};
    symbolLayer.replaceChildren();
    markerLayer.replaceChildren();

    // The districts' names stay readable: no symbol on them.
    var names = [];
    svg.querySelectorAll("text.map-label:not(.is-hidden):not(.map-seat-number)").forEach(function (label) {
      var box = label.getBBox(), room = SIZE * 0.4 / scale;
      names.push([box.x - room, box.y - room, box.x + box.width + room, box.y + box.height + room]);
    });

    function free(x, y) {
      if (names.some(function (box) { return x > box[0] && x < box[2] && y > box[1] && y < box[3]; })) return false;
      var cx = Math.floor(x * scale / SIZE), cy = Math.floor(y * scale / SIZE);
      for (var i = cx - 1; i <= cx + 1; i++) {
        for (var j = cy - 1; j <= cy + 1; j++) {
          var near = taken[i + "," + j];
          if (near && Math.hypot(near[0] - x, near[1] - y) * scale < SIZE * 0.95) return false;
        }
      }
      taken[cx + "," + cy] = [x, y];
      return true;
    }

    if (showMarkers.checked) {
      markers.forEach(function (marker) {
        taken[Math.floor(marker.x * scale / SIZE) + "," + Math.floor(-marker.y * scale / SIZE)] = [marker.x, -marker.y];
        var node = badge(marker.x, -marker.y, scale, marker.symbol, "map-marker", marker.name);
        node.dataset.marker = marker.id;
        markerLayer.append(node);
      });
    }
    var waiting = {};
    byKind.map(function (points, kind) {
      return { kind: kind, points: off[kind] ? [] : points.filter(function (p) {
        return p[0] > view.x - margin && p[0] < view.x + view.size + margin &&
               -p[1] > view.y - margin && -p[1] < view.y + view.size + margin;
      }) };
    }).filter(function (row) { return row.points.length; })
      .sort(function (a, b) {
        // The peoples' buildings are never left out for another symbol.
        return !symbols.kinds[a.kind].race - !symbols.kinds[b.kind].race || a.points.length - b.points.length;
      })
      .forEach(function (row) {
        if (count && count + row.points.length > MOST) { waiting[row.kind] = true; return; }
        count += row.points.length;
        row.points.forEach(function (p) {
          // Above the number of a seat of power, not on it.
          var x = p[0], y = -p[1] - (p[4] ? SIZE * 1.05 / scale : 0);
          if (symbols.kinds[row.kind].race) {
            // Never hidden by a district's name: it moves above it.
            names.forEach(function (box) {
              if (x > box[0] && x < box[2] && y > box[1] && y < box[3]) y = box[1] - 1 / scale;
            });
          }
          if (!free(x, y)) return;
          drawn[row.kind] = true;
          var node = badge(x, y, scale, symbols.kinds[row.kind].key, symbols.kinds[row.kind].race ? "map-symbol is-people" : "map-symbol", symbols.kinds[row.kind].label);
          node.dataset.ref = p[3];
          symbolLayer.append(node);
        });
      });
    symbolRows.forEach(function (row) {
      row.classList.toggle("is-waiting", !!waiting[row.dataset.kind]);
    });
  }

  // A people's building in the legend: show it, in the middle of the map.
  document.querySelectorAll("[data-people]").forEach(function (link) {
    link.addEventListener("click", function (event) {
      event.preventDefault();
      var at = byKind[Number(link.dataset.people)][0];
      if (!at) return;
      var size = Math.min(view.size, 40);
      view = { x: at[0] - size / 2, y: -at[1] - size / 2, size: size };
      apply();
      showSymbol(at[3]);
    });
  });

  symbolRows.forEach(function (row) {
    var box = row.querySelector("input");
    box.addEventListener("change", function () { off[row.dataset.kind] = !box.checked; drawSoon(); });
    row.querySelector(".map-only").addEventListener("click", function () { showKinds(function (other) { return other === row; }); });
  });
  function showKinds(wanted) {
    symbolRows.forEach(function (row) {
      var on = wanted(row);
      row.querySelector("input").checked = on;
      off[row.dataset.kind] = !on;
    });
    drawSoon();
  }
  document.querySelectorAll("[data-symbols]").forEach(function (button) {
    button.addEventListener("click", function () { showKinds(function () { return button.dataset.symbols === "all"; }); });
  });

  function showSymbol(ref) {
    if (symbols.lots) {
      var building = svg.querySelector('.map-building[data-i="' + ref + '"]');
      if (building) showBuilding(building);
      return;
    }
    svg.querySelectorAll(".is-selected").forEach(function (g) { g.classList.remove("is-selected"); });
    showInfo(businessUrl + ref + "/");
  }

  // The owner's markers.
  var markerSection = document.getElementById("map-marker-list");
  var markerToggle = markerSection.querySelector("[data-marker-toggle]");
  var showMarkers = markerToggle.querySelector("input");
  var placing = null;   // what to do with the next click on the map

  function legendIcon(symbol) {
    var icon = document.createElementNS(SVG, "svg");
    icon.setAttribute("class", "legend-icon");
    icon.setAttribute("viewBox", "0 0 10 10");
    var path = document.createElementNS(SVG, "path");
    path.setAttribute("fill-rule", "evenodd");
    path.setAttribute("d", paths[symbol] || "");
    icon.append(path);
    return icon;
  }

  function button(text, action, cls) {
    var node = element("button", text, "button-small" + (cls ? " " + cls : ""));
    node.type = "button";
    node.addEventListener("click", action);
    return node;
  }

  // The lists are under the map: bring what a click there changes into view.
  function reveal(node) {
    var top = node.getBoundingClientRect().top;
    if (top < 0 || top > window.innerHeight - 100) node.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function deleteMarker(marker) {
    return post(frame.markerUrl.replace(/save\/$/, marker.id + "/delete/"), {}).then(function () {
      markers = markers.filter(function (other) { return other.id !== marker.id; });
      listMarkers();
      if (shown === marker.id) closer.click();
    });
  }

  // The edit and delete icons after a marker's name; deleting asks in the same line.
  function markerActions(marker) {
    var actions = document.getElementById("map-marker-actions").content.firstElementChild.cloneNode(true);
    actions.querySelector("[data-edit]").addEventListener("click", function () {
      if (placing) stopPlacing();
      editMarker(marker);
      reveal(panel);
    });
    actions.querySelector("[data-delete]").addEventListener("click", function () {
      var question = element("span", undefined, "map-list-tools");
      var yes = button(texts.really, function () {
        yes.disabled = true;
        deleteMarker(marker).catch(function (error) {
          question.replaceWith(actions);
          markerProblem.textContent = error.message;
          markerProblem.hidden = false;
        });
      }, "button-danger");
      var no = button(texts.cancel, function () { question.replaceWith(actions); });
      question.append(yes, no);
      actions.replaceWith(question);
      yes.focus();
    });
    return actions;
  }

  var markerProblem = markerSection.querySelector(".errorlist");
  function listMarkers() {
    markerProblem.hidden = true;
    var list = markerSection.querySelector("ul");
    markers.sort(function (a, b) { return a.name.localeCompare(b.name); });
    list.replaceChildren();
    markers.forEach(function (marker) {
      var item = element("li");
      var name = element("button", marker.name, "map-only");
      name.type = "button";
      name.addEventListener("click", function () {
        showMarkers.checked = true;
        if (placing) stopPlacing();
        centreOn(marker.x, -marker.y);
        showMarker(marker);
        reveal(svg);
      });
      item.append(legendIcon(marker.symbol), name, markerActions(marker));
      list.append(item);
    });
    markerToggle.hidden = !markers.length;
    drawSoon();
  }
  showMarkers.addEventListener("change", drawSoon);

  function centreOn(x, y) {
    var size = Math.min(view.size, 30);
    view = { x: x - size / 2, y: y - size / 2, size: size };
    apply();
  }

  function post(url, data) {
    return fetch(url, { method: "POST", credentials: "same-origin",
                        headers: { "X-CSRFToken": frame.csrf }, body: new URLSearchParams(data) })
      .then(function (response) {
        if (response.redirected) throw new Error(texts.marker_failed);
        return response.json().catch(function () { throw new Error(texts.marker_failed); }).then(function (answer) {
          if (!response.ok) throw new Error(answer.error || texts.marker_failed);
          return answer;
        });
      }, function () { throw new Error(texts.marker_failed); });
  }

  function saveMarker(values) {
    return post(frame.markerUrl, values).then(function (saved) {
      markers = markers.filter(function (marker) { return marker.id !== saved.id; });
      markers.push(saved);
      listMarkers();
      showMarker(saved);
    });
  }

  function showMarker(marker) {
    clearPanel();
    shown = marker.id;
    var heading = element("h2");
    heading.append(legendIcon(marker.symbol), element("span", marker.name));
    body.append(heading);
    if (marker.text) {
      marker.text.split(/\n+/).forEach(function (line) { body.append(element("p", line)); });
    }
    if (marker.stale) body.append(element("p", texts.stale, "muted"));
    var problem = element("p", "", "errorlist");
    problem.hidden = true;
    function failed(error) { problem.textContent = error.message; problem.hidden = false; }
    var tools = element("p", undefined, "actions");
    tools.append(
      button(texts.edit, function () { editMarker(marker); }),
      button(texts.move, function () {
        pickSpot(function (spot) {
          saveMarker(Object.assign({}, marker, { x: spot.x, y: spot.y })).catch(failed);
        }, function () { showMarker(marker); });
        shown = marker.id;
      }),
      button(texts.delete, function (event) {
        event.target.replaceWith(button(texts.really, function () {
          deleteMarker(marker).catch(failed);
        }, "button-danger"));
      }, "button-danger"));
    body.append(tools, problem);
  }

  function editMarker(marker) {
    clearPanel();
    shown = marker.id || null;
    body.append(element("h2", marker.id ? texts.edit_marker : texts.new_marker));
    var form = document.getElementById("map-marker-form").content.firstElementChild.cloneNode(true);
    form.elements.name.value = marker.name || "";
    form.elements.text.value = marker.text || "";
    form.elements.symbol.value = marker.symbol || "pin";
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var send = form.querySelector("[type=submit]"), problem = form.querySelector(".errorlist");
      send.disabled = true;
      problem.hidden = true;
      saveMarker({ id: marker.id || "", x: marker.x, y: marker.y, name: form.elements.name.value,
                   text: form.elements.text.value, symbol: form.elements.symbol.value })
        .catch(function (error) { problem.textContent = error.message; problem.hidden = false; send.disabled = false; });
    });
    form.querySelector("[data-cancel]").addEventListener("click", function () {
      if (marker.id) showMarker(marker); else closer.click();
    });
    body.append(form);
    form.elements.name.focus({ preventScroll: true });
  }

  function pickSpot(then, cancelled) {
    placing = { then: then, cancelled: cancelled };
    svg.classList.add("is-placing");
    clearPanel();
    body.append(element("p", texts.pick_spot));
  }
  function stopPlacing() {
    var was = placing;
    placing = null;
    svg.classList.remove("is-placing");
    return was;
  }
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && placing) stopPlacing().cancelled();
  });
  closer.addEventListener("click", function () { if (placing) stopPlacing(); });
  markerSection.querySelector("[data-marker-add]").addEventListener("click", function () {
    pickSpot(function (spot) { editMarker(spot); reveal(panel); }, function () { closer.click(); });
    reveal(svg);
  });

  function select(target, event) {
    if (placing) {
      var at = point(event);
      stopPlacing().then({ x: at.x, y: -at.y });
      return;
    }
    var mine = target.closest ? target.closest(".map-marker") : null;
    if (mine) {
      showMarker(markers.find(function (marker) { return String(marker.id) === mine.dataset.marker; }));
      return;
    }
    var someone = target.closest ? target.closest(".map-person") : null;
    if (someone && window.townMap.onPerson) {
      window.townMap.onPerson(someone);
      return;
    }
    var symbol = target.closest ? target.closest(".map-symbol") : null;
    if (symbol) {
      showSymbol(symbol.dataset.ref);
      return;
    }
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
    if (event.key === "Enter" && !placing) select(event.target);
  });
  window.addEventListener("resize", apply);
  ready = true;
  apply();
  listMarkers();

  // From the bookmarks: ?building=12 or ?place=3 shows that one at once.
  var asked = new URLSearchParams(window.location.search);
  function shape(name, selector) {
    var number = asked.get(name) || "";
    return /^\d+$/.test(number) ? svg.querySelector(selector.replace("N", number)) : null;
  }
  var askedBuilding = shape("building", '.map-building[data-i="N"]');
  var askedPlace = shape("place", '.map-space[data-s="N"]');
  if (askedBuilding) { centre(askedBuilding); showBuilding(askedBuilding); }
  else if (askedPlace) { centre(askedPlace); showPlace(askedPlace.dataset.s); }
})();
