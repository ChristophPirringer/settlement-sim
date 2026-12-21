// The time of day on the town map (world/schedules.py): a round dial with
// the sun or the moon to drag round it, in half hours. The map darkens by
// night and everyone outdoors is a dot; who is inside a building shows when
// it is clicked. Needs static/js/town_map.js first.
(function () {
  "use strict";
  var box = document.getElementById("map-day");
  var map = window.townMap;
  if (!box || !map) return;
  var texts = JSON.parse(document.getElementById("map-day-texts").textContent);
  var SVG = "http://www.w3.org/2000/svg";
  var svg = map.svg;
  var STEPS = 48;
  var csrf = svg.parentElement.dataset.csrf;
  var dial = box.querySelector(".day-dial");
  var face = dial.querySelector("svg");
  var timeText = box.querySelector(".day-dial-time");
  var kindText = box.querySelector(".day-dial-kind");
  var making = box.querySelector(".day-making");
  var problem = box.querySelector(".day-problem");
  var showBox = box.querySelector("[data-day-people]");
  var slot = 24;          // noon
  var cache = {};         // slot -> the town then
  var checked = false;    // whether the server has checked the day is up to date
  var shown = null;       // the answer drawn on the map
  var on = showBox.checked;
  var timer = null, polling = null, die = null;

  // --- the dial ------------------------------------------------------------------

  // Noon at the top, midnight at the bottom, morning on the left.
  function angle(t) { return t / STEPS * 2 * Math.PI - Math.PI; }
  function at(t, r) { var a = angle(t); return [r * Math.sin(a), -r * Math.cos(a)]; }
  function node(tag, attrs, parent) {
    var el = document.createElementNS(SVG, tag);
    Object.keys(attrs).forEach(function (key) { el.setAttribute(key, attrs[key]); });
    if (parent) parent.append(el);
    return el;
  }
  // The sky in the page's colours: dark brown by night, rust at dawn and
  // dusk, parchment by day.
  var SKY = [[0, [61, 42, 30]], [4.5, [78, 54, 38]], [6, [160, 88, 47]], [7.5, [217, 164, 106]],
             [10, [239, 217, 174]], [12, [247, 234, 204]], [14, [239, 217, 174]], [16.5, [217, 164, 106]],
             [18.5, [160, 88, 47]], [20.5, [78, 54, 38]], [24, [61, 42, 30]]];
  function sky(t) {
    var h = t / 2;
    for (var k = 1; k < SKY.length; k++) {
      if (h <= SKY[k][0]) {
        var a = SKY[k - 1], b = SKY[k], f = (h - a[0]) / (b[0] - a[0]);
        return "rgb(" + [0, 1, 2].map(function (i) { return Math.round(a[1][i] + (b[1][i] - a[1][i]) * f); }).join(",") + ")";
      }
    }
    return "rgb(61,42,30)";
  }
  function night(t) { return t < 12 || t >= 39; }
  // How dark the map is: none by day, most at night, in between at dusk and dawn.
  function darkness(t) {
    var h = t / 2;
    if (h >= 7 && h <= 17.5) return 0;
    if (h > 17.5 && h < 20.5) return 0.42 * (h - 17.5) / 3;
    if (h > 5 && h < 7) return 0.42 * (7 - h) / 2;
    return 0.42;
  }

  function arc(t, inner, outer, half) {
    half = half || 0.125;
    var a = at(t - half, outer), b = at(t + half, outer), c = at(t + half, inner), d = at(t - half, inner);
    return "M" + a + "A" + outer + "," + outer + " 0 0 1 " + b + "L" + c + "A" + inner + "," + inner + " 0 0 0 " + d + "Z";
  }
  var defs = node("defs", {}, face);
  [["day-sun-fill", "#fff3c4", "#e0a64a"], ["day-moon-fill", "#fffdf7", "#d9cba8"]].forEach(function (row) {
    var gradient = node("radialGradient", { id: row[0], cx: "35%", cy: "35%", r: "70%" }, defs);
    node("stop", { offset: "0%", "stop-color": row[1] }, gradient);
    node("stop", { offset: "100%", "stop-color": row[2] }, gradient);
  });
  // The ring: thin slices of the sky, so it runs as one gradient round the dial.
  var ring = node("g", { "class": "day-ring" }, face);
  for (var s = 0; s < STEPS * 4; s++) {
    node("path", { d: arc(s / 4, 70, 92), fill: sky(s / 4), stroke: sky(s / 4), "stroke-width": 0.6 }, ring);
  }
  node("circle", { r: 92, "class": "day-rim" }, face);
  node("circle", { r: 70, "class": "day-rim" }, face);
  for (var t = 0; t < STEPS; t++) {
    var hour = t % 2 === 0, inner = t % 12 === 0 ? 58 : hour ? 62 : 65;
    var p1 = at(t, inner), p2 = at(t, 68);
    node("line", { x1: p1[0], y1: p1[1], x2: p2[0], y2: p2[1], "class": hour ? "day-tick day-tick-hour" : "day-tick" }, face);
  }
  [0, 6, 12, 18].forEach(function (h) {
    var p = at(h * 2, 51);
    node("text", { x: p[0], y: p[1], "class": "day-hour", "text-anchor": "middle", "dominant-baseline": "central" }, face)
      .textContent = h;
  });
  var knob = node("g", { "class": "day-knob" }, face);
  function drawKnob() {
    knob.replaceChildren();
    var p = at(slot, 81);
    knob.setAttribute("transform", "translate(" + p[0] + "," + p[1] + ")");
    if (night(slot)) {
      node("circle", { r: 10.5, "class": "day-moon" }, knob);
      node("circle", { r: 9, cx: 4.5, cy: -3.5, fill: sky(slot) }, knob);
    } else {
      for (var k = 0; k < 8; k++) {
        var a = k * Math.PI / 4;
        node("line", { x1: 11 * Math.cos(a), y1: 11 * Math.sin(a), x2: 15 * Math.cos(a), y2: 15 * Math.sin(a),
                       "class": "day-ray" }, knob);
      }
      node("circle", { r: 9, "class": "day-sun" }, knob);
    }
  }
  function clock(t) { return String(Math.floor(t / 2)).padStart(2, "0") + ":" + (t % 2 ? "30" : "00"); }

  function setSlot(t, now) {
    t = ((t % STEPS) + STEPS) % STEPS;
    if (t === slot && !now) return;
    slot = t;
    drawKnob();
    timeText.textContent = clock(slot);
    dial.setAttribute("aria-valuenow", slot);
    dial.setAttribute("aria-valuetext", clock(slot));
    map.slot = on ? slot : null;
    clearTimeout(timer);
    if (cache[slot]) show(cache[slot]);
    else timer = setTimeout(load, now ? 0 : 140);
  }

  var dragging = false;
  function fromPointer(event) {
    var rect = face.getBoundingClientRect();
    var dx = event.clientX - (rect.left + rect.width / 2), dy = event.clientY - (rect.top + rect.height / 2);
    var a = Math.atan2(dx, -dy);   // from the top, clockwise
    setSlot(Math.round((a + Math.PI) / (2 * Math.PI) * STEPS) % STEPS);
  }
  dial.addEventListener("pointerdown", function (event) {
    if (event.target.closest("button")) return;
    dragging = true;
    dial.setPointerCapture(event.pointerId);
    fromPointer(event);
    event.preventDefault();
  });
  dial.addEventListener("pointermove", function (event) { if (dragging) fromPointer(event); });
  dial.addEventListener("pointerup", function () { dragging = false; });
  dial.addEventListener("pointercancel", function () { dragging = false; });
  dial.addEventListener("keydown", function (event) {
    var moves = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1, PageUp: 4, PageDown: -4 };
    if (event.key in moves) setSlot(slot + moves[event.key]);
    else if (event.key === "Home") setSlot(0);
    else if (event.key === "End") setSlot(STEPS - 1);
    else return;
    event.preventDefault();
  });

  // --- asking the server -----------------------------------------------------------

  function showMaking(yes) {
    making.hidden = !yes;
    if (yes && !die && window.makeD20) {
      die = window.makeD20(making.querySelector(".d20-body"),
                           { edge: 26, lazy: 2 * Math.PI / 2.5, wander: 0.9, axis: [0.6, 1, 0.3] });
    }
    if (!yes && die) { die.stop(); die = null; making.querySelector(".d20-body").replaceChildren(); }
  }

  function load() {
    if (!on) return;
    var asked = slot;
    clearTimeout(polling);
    fetch(box.dataset.url + "?t=" + asked + (checked ? "&check=0" : ""), { credentials: "same-origin" })
      .then(function (response) {
        if (!response.ok) throw new Error(response.status);
        return response.json();
      })
      .then(function (answer) {
        problem.hidden = true;
        if (answer.status === "making") {
          showMaking(true);
          polling = setTimeout(load, 1500);
          return;
        }
        showMaking(false);
        if (answer.status === "none") { problem.textContent = texts.none; problem.hidden = false; return; }
        if (answer.status !== "ready") { problem.textContent = texts.failed; problem.hidden = false; return; }
        checked = true;
        cache[answer.t] = answer;
        if (answer.t === slot) show(answer);
      })
      .catch(function () {
        showMaking(false);
        problem.textContent = texts.failed;
        problem.hidden = false;
      });
  }

  function show(answer) {
    shown = answer;
    kindText.textContent = answer.kind;
    draw();
  }

  box.querySelector("[data-day-new]").addEventListener("click", function (event) {
    var button = event.currentTarget;
    button.disabled = true;
    fetch(box.dataset.newUrl, { method: "POST", credentials: "same-origin", headers: { "X-CSRFToken": csrf } })
      .then(function (response) { if (!response.ok) throw new Error(response.status); })
      .then(function () { cache = {}; checked = false; shown = null; clearLayers(); load(); })
      .catch(function () { problem.textContent = texts.failed; problem.hidden = false; })
      .then(function () { button.disabled = false; });
  });

  showBox.addEventListener("change", function () {
    on = showBox.checked;
    map.slot = on ? slot : null;
    box.classList.toggle("is-off", !on);
    if (on) { if (cache[slot]) show(cache[slot]); else load(); }
    else { shown = null; clearLayers(); clearTimeout(polling); showMaking(false); }
  });

  // --- drawing on the map ----------------------------------------------------------

  var shade = node("rect", { "class": "map-day-shade", "clip-path": "url(#map-clip)" });
  var radius = parseFloat(svg.dataset.radius);
  shade.setAttribute("x", -radius);
  shade.setAttribute("y", -radius);
  shade.setAttribute("width", 2 * radius);
  shade.setAttribute("height", 2 * radius);
  shade.setAttribute("opacity", 0);   // else the page opens dark and fades to day
  var dots = node("g", { "class": "map-day-dots" });
  var under = map.symbolLayer || null;
  [shade, dots].forEach(function (layer) { svg.insertBefore(layer, under); });

  function clearLayers() {
    shade.setAttribute("opacity", 0);
    dots.replaceChildren();
  }

  var DOT = 3.4;         // the radius of a dot, in pixels at any zoom
  var MOST = 700;        // dots in view before they gather in groups
  var GROUP = 22;        // the size of a group's square, in pixels

  function draw() {
    clearLayers();
    if (!on || !shown) return;
    var view = map.view();
    var scale = svg.clientWidth / view.size;
    if (!scale) return;
    var dark = darkness(shown.t);
    shade.setAttribute("opacity", dark);
    var inView = function (x, y, margin) {
      return x > view.x - margin && x < view.x + view.size + margin && y > view.y - margin && y < view.y + view.size + margin;
    };
    // The people outdoors; many in view gather in groups.
    var seen = shown.dots.filter(function (d) { return inView(d[0], d[1], 2); });
    if (seen.length <= MOST) {
      seen.forEach(function (d) {
        node("circle", { cx: d[0], cy: d[1], r: DOT / scale, "class": "map-person day-dot-" + d[2],
                         "data-p": d[3] }, dots);
      });
      return;
    }
    var cell = GROUP / scale, groups = {};
    seen.forEach(function (d) {
      var key = Math.floor(d[0] / cell) + ":" + Math.floor(d[1] / cell);
      var group = groups[key] || (groups[key] = { x: 0, y: 0, n: 0, kinds: [0, 0, 0, 0], one: d });
      group.x += d[0]; group.y += d[1]; group.n += 1; group.kinds[d[2]] += 1;
    });
    Object.keys(groups).forEach(function (key) {
      var group = groups[key];
      if (group.n === 1) {
        var d = group.one;
        node("circle", { cx: d[0], cy: d[1], r: DOT / scale, "class": "map-person day-dot-" + d[2], "data-p": d[3] }, dots);
        return;
      }
      var kind = group.kinds.indexOf(Math.max.apply(null, group.kinds));
      var x = group.x / group.n, y = group.y / group.n;
      var g = node("g", { "class": "map-person day-crowd day-dot-" + kind, "data-x": x, "data-y": y,
                          transform: "translate(" + x + "," + y + ") scale(" + 1 / scale + ")" }, dots);
      node("circle", { r: 5 + 2.2 * Math.log2(group.n) }, g);
      node("text", { "text-anchor": "middle", "dominant-baseline": "central" }, g).textContent = group.n;
      node("title", {}, g).textContent = texts.crowd.replace("%s", group.n);
    });
  }
  map.redraw = draw;

  // A dot: who it is; a group: closer.
  map.onPerson = function (target) {
    if (target.classList.contains("day-crowd")) {
      map.zoom(1 / 2.5, parseFloat(target.dataset.x), parseFloat(target.dataset.y));
      return;
    }
    svg.querySelectorAll(".is-selected").forEach(function (g) { g.classList.remove("is-selected"); });
    target.classList.add("is-selected");
    var asked = slot;
    fetch(box.dataset.personUrl.replace(/\/0\/$/, "/" + target.dataset.p + "/") + "?t=" + asked,
          { credentials: "same-origin" })
      .then(function (response) { if (!response.ok) throw new Error(response.status); return response.json(); })
      .then(function (who) {
        map.clearPanel();
        var heading = map.element("h2");
        heading.append(map.link(who.url, who.name));
        map.body.append(heading);
        map.body.append(map.element("p", clock(asked), "muted"));
        var line = map.element("p", (who.to ? texts.on_the_way_to : who.text) + (who.place ? " " : ""));
        if (who.place) line.append(who.place_url ? map.link(who.place_url, who.place) : who.place);
        map.body.append(line);
        var more = map.element("p");
        more.append(map.link(who.url + "#day", texts.whole_day));
        map.body.append(more);
      })
      .catch(function () { map.clearPanel(); map.body.append(map.element("p", texts.failed, "errorlist")); });
  };

  box.classList.toggle("is-off", !on);
  setSlot(slot, true);
})();
