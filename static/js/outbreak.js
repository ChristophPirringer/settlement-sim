// An outbreak day by day, or a cult week by week (world/outbreak_views.py).
// There are always five states: three of those it has hold of, from the
// mildest, and two of those it no longer has. The slider moves the numbers, the curve and the map at once; the list of people is fetched when
// it comes to rest.
(function () {
  "use strict";
  var data = JSON.parse(document.getElementById("outbreak-data").textContent);
  var STATES = data.states;
  var COLOURS = STATES.map(function (state) {  // those of the legend (site.css)
    return getComputedStyle(document.querySelector(".state-counts .state-" + state)).borderLeftColor;
  });
  var slider = document.getElementById("o-day"), curve = document.getElementById("o-curve");
  var days = Number(slider.max), map = document.getElementById("town-map");
  var NS = "http://www.w3.org/2000/svg";

  // The curve: the states as bands on top of each other.
  var most = Math.max.apply(null, data.totals.map(function (row) { return row.reduce(function (a, b) { return a + b; }, 0); })) || 1;
  var x = function (day) { return days ? 800 * day / days : 400; };
  var base = data.totals.map(function () { return 0; });
  [4, 3, 2, 1, 0].forEach(function (k) {
    var top = data.totals.map(function (row, day) { return base[day] + row[k]; });
    var point = function (value, day) { return x(day).toFixed(1) + "," + (200 - 195 * value / most).toFixed(1); };
    var band = document.createElementNS(NS, "path");
    band.setAttribute("d", "M" + top.map(point).join("L") + "L" + base.map(point).reverse().join("L") + "Z");
    band.setAttribute("fill", COLOURS[k]);
    curve.append(band);
    base = top;
  });
  var line = document.createElementNS(NS, "line");
  line.setAttribute("y1", 0);
  line.setAttribute("y2", 200);
  curve.append(line);

  // The houses of those who were caught: building -> their events.
  var houses = new Map(), shapes = new Map(), blocks = new Map();
  data.events.forEach(function (event) {
    if (!houses.has(event[0])) houses.set(event[0], []);
    houses.get(event[0]).push(event);
  });
  if (map) {
    map.querySelectorAll(".map-building").forEach(function (shape) { shapes.set(Number(shape.dataset.i), shape); });
    map.querySelectorAll(".map-district[data-d]").forEach(function (group) {
      var ground = group.querySelector("path:not(.map-building)");
      if (ground) blocks.set(group.dataset.d, [ground, ground.getAttribute("fill")]);
    });
  }
  var ORDER = [3, 4, 0, 1, 2];  // which state a house shows, the last first
  function worst(events, day) {
    var best = -1;
    events.forEach(function (event) {
      var state = -1;
      event[1].forEach(function (step) { if (day >= step[0]) state = step[1]; });
      best = Math.max(best, ORDER.indexOf(state));
    });
    return best < 0 ? null : ORDER[best];
  }

  function show(day) {
    document.getElementById("o-day-number").textContent = day;
    var row = data.totals[day], caught = 0;
    STATES.forEach(function (state, k) {
      document.querySelector('[data-count="' + state + '"]').textContent = row[k].toLocaleString();
      caught += row[k];
    });
    document.querySelector('[data-count="untouched"]').textContent = Math.max(0, data.people - caught).toLocaleString();
    line.setAttribute("x1", x(day));
    line.setAttribute("x2", x(day));
    document.querySelectorAll("[data-day-text]").forEach(function (node) { node.textContent = day; });
    var field = document.getElementById("o-apply-day");
    if (field) field.value = day;
    houses.forEach(function (events, i) {
      var shape = shapes.get(i), state = worst(events, day);
      if (shape) shape.style.fill = state === null ? "" : COLOURS[state];
    });
    if (!houses.size) blocks.forEach(function (entry, number) {
      var rows = data.districts[number], size = data.sizes[number];
      var sick = rows && rows[day] ? (rows[day][0] + rows[day][1] + rows[day][2]) / Math.max(1, size) : 0;
      entry[0].style.fill = sick > 0 ? "color-mix(in srgb, " + COLOURS[1] + " " + Math.min(90, 12 + 130 * sick).toFixed(0) + "%, " + entry[1] + ")" : "";
    });
  }

  // The list of people.
  var people = document.getElementById("o-people"), asked = 0, state = "";
  function fetchPeople(query) {
    if (!people) return;
    var mine = ++asked;
    fetch(people.dataset.url + query).then(function (r) { return r.ok ? r.text() : null; }).then(function (html) {
      if (html !== null && mine === asked) people.innerHTML = html;
    }).catch(function () {});
  }
  if (people) people.addEventListener("click", function (event) {
    var link = event.target.closest("a[data-state], a[data-page]");
    if (!link) return;
    event.preventDefault();
    if (link.dataset.state !== undefined) state = link.dataset.state;
    fetchPeople(link.getAttribute("href"));
  });
  function settle() {
    fetchPeople("?day=" + slider.value + "&state=" + state);
    history.replaceState(null, "", "?day=" + slider.value);
  }
  function move(day) { slider.value = day; show(Number(slider.value)); }
  slider.addEventListener("input", function () { show(Number(slider.value)); });
  slider.addEventListener("change", settle);
  document.querySelectorAll("[data-step]").forEach(function (button) {
    button.addEventListener("click", function () { move(Number(slider.value) + Number(button.dataset.step)); settle(); });
  });
  var play = document.querySelector("[data-play]"), label = play.textContent, timer = null;
  function stop() { clearInterval(timer); timer = null; play.textContent = label; settle(); }
  play.addEventListener("click", function () {
    if (timer) { stop(); return; }
    if (Number(slider.value) >= days) move(0);
    play.textContent = play.dataset.stop;
    timer = setInterval(function () { move(Number(slider.value) + 1); if (Number(slider.value) >= days) stop(); }, 250);
  });
  curve.addEventListener("click", function (event) {
    var box = curve.getBoundingClientRect();
    move(Math.round(days * (event.clientX - box.left) / box.width));
    settle();
  });
  show(Number(slider.value));

  // Zoom and pan.
  if (!map) return;
  var full = map.getAttribute("viewBox").split(" ").map(Number), view = full.slice(), grip = null;
  function apply() { map.setAttribute("viewBox", view.join(" ")); }
  function zoom(factor, px, py) {
    var size = Math.min(full[2], Math.max(full[2] / 40, view[2] * factor)), k = size / view[2];
    view = [view[0] + view[2] * px * (1 - k), view[1] + view[3] * py * (1 - k), size, size];
    apply();
  }
  map.addEventListener("wheel", function (event) {
    event.preventDefault();
    var box = map.getBoundingClientRect();
    zoom(event.deltaY > 0 ? 1.2 : 1 / 1.2, (event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height);
  }, { passive: false });
  map.addEventListener("pointerdown", function (event) { grip = [event.clientX, event.clientY, view[0], view[1]]; map.setPointerCapture(event.pointerId); });
  map.addEventListener("pointermove", function (event) {
    if (!grip) return;
    var scale = view[2] / map.getBoundingClientRect().width;
    view[0] = grip[2] - (event.clientX - grip[0]) * scale;
    view[1] = grip[3] - (event.clientY - grip[1]) * scale;
    apply();
  });
  ["pointerup", "pointercancel"].forEach(function (name) { map.addEventListener(name, function () { grip = null; }); });
  document.querySelectorAll("[data-zoom]").forEach(function (button) {
    button.addEventListener("click", function () {
      if (button.dataset.zoom === "reset") { view = full.slice(); apply(); return; }
      zoom(button.dataset.zoom === "in" ? 1 / 1.4 : 1.4, 0.5, 0.5);
    });
  });
})();
