// The town map (world/townmap.py): zoom and pan on the SVG's viewBox, and a
// panel with a district's information when it is clicked.
(function () {
  "use strict";
  var svg = document.getElementById("town-map");
  if (!svg) return;
  var info = JSON.parse(document.getElementById("map-info").textContent);
  var texts = JSON.parse(document.getElementById("map-texts").textContent);
  var panel = document.getElementById("map-panel");
  var radius = parseFloat(svg.dataset.radius);
  // First the town itself, with a little of the country round it.
  var town = Math.min(radius, parseFloat(svg.dataset.town) * 1.35 + 15);
  function home() { return { x: -town, y: -town, size: 2 * town }; }
  var view = home();
  var labels = svg.querySelectorAll(".map-label, .map-icon");

  function apply() {
    svg.setAttribute("viewBox", [view.x, view.y, view.size, view.size].join(" "));
    // Hide labels too small to read at this zoom.
    var scale = svg.clientWidth / view.size;
    labels.forEach(function (label) {
      var size = parseFloat(label.getAttribute("font-size") || label.getAttribute("height"));
      label.classList.toggle("is-hidden", size * scale < 7);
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

  function select(target) {
    var group = target.closest ? target.closest("[data-d]") : null;
    if (!group || !info[group.dataset.d]) return;
    var number = group.dataset.d;
    var d = info[number];
    svg.querySelectorAll(".map-district.is-selected").forEach(function (g) { g.classList.remove("is-selected"); });
    var district = svg.querySelector('.map-district[data-d="' + number + '"]');
    if (district) district.classList.add("is-selected");

    panel.replaceChildren();
    var heading = element("h2");
    var swatch = element("span", "", "swatch");
    swatch.style.background = d.colour;
    heading.append(swatch, link(d.url, d.name));
    panel.append(heading);
    var facts = element("dl", undefined, "facts");
    [[texts.type, d.type + (d.race ? " (" + d.race + ")" : "")], [texts.where, d.where],
     [texts.wealth, d.wealth], [texts.adults, d.adults], [texts.businesses, d.businesses]].forEach(function (row) {
      facts.append(element("dt", row[0]), element("dd", String(row[1])));
    });
    panel.append(facts);
    if (d.races.length) {
      panel.append(element("h3", texts.residents));
      var list = element("ul");
      d.races.forEach(function (r) { list.append(element("li", r[0] + ": " + r[1] + " (" + r[2] + "%)")); });
      panel.append(list);
    }
    if (d.streets.length) {
      panel.append(element("h3", texts.streets));
      var streets = element("ul");
      d.streets.forEach(function (s) { streets.append(element("li", s[0] + ": " + s[2] + " " + s[1])); });
      if (d.more_streets) streets.append(element("li", "+ " + d.more_streets + " " + texts.more, "muted"));
      panel.append(streets);
    }
    if (d.trades.length) {
      panel.append(element("h3", texts.trades));
      var trades = element("ul");
      d.trades.forEach(function (t) { trades.append(element("li", t[0] + ": " + t[1])); });
      panel.append(trades);
    }
    var links = element("p", undefined, "actions");
    links.append(link(d.url, texts.open));
    if (d.people) links.append(" ", link(d.people, texts.people));
    panel.append(links);
  }

  svg.addEventListener("keydown", function (event) {
    if (event.key === "Enter") select(event.target);
  });
  window.addEventListener("resize", apply);
  apply();
})();
