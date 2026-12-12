// The big d20 on the landing page (core/templates/core/home.html).
// A real icosahedron: twenty triangular faces placed in 3D with matrix3d,
// worked out here from the twelve corners. Decoration: it turns slowly on
// its own and a click makes it spin faster for a moment.
(function () {
  var die = document.querySelector('.big-d20');
  if (!die) { return; }
  var body = die.querySelector('.d20-body');
  var still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var EDGE = 130;  // px; the die is about 1.9 edges across

  var phi = (1 + Math.sqrt(5)) / 2;
  var corners = [[-1, phi, 0], [1, phi, 0], [-1, -phi, 0], [1, -phi, 0], [0, -1, phi], [0, 1, phi],
                 [0, -1, -phi], [0, 1, -phi], [phi, 0, -1], [phi, 0, 1], [-phi, 0, -1], [-phi, 0, 1]];
  var faces = [[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4],
               [11, 10, 2], [10, 7, 6], [7, 1, 8], [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8],
               [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]];

  function sub(a, b) { return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]; }
  function add(a, b) { return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]; }
  function mul(a, k) { return [a[0] * k, a[1] * k, a[2] * k]; }
  function dot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
  function cross(a, b) {
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  }
  function unit(a) { return mul(a, 1 / Math.sqrt(dot(a, a))); }
  function css(m) { return 'matrix3d(' + m.map(function (x) { return x.toFixed(5); }).join(',') + ')'; }

  var scale = EDGE / 2;
  var height = EDGE * Math.sqrt(3) / 2;
  var built = faces.map(function (face) {
    var a = mul(corners[face[0]], scale), b = mul(corners[face[1]], scale), c = mul(corners[face[2]], scale);
    // Top corner a, bottom right b, bottom left c; the element's front
    // (x right cross y down) must point outward.
    var ex = unit(sub(b, c));
    var ey = unit(sub(mul(add(b, c), 0.5), a));
    var normal = cross(ex, ey);
    if (dot(normal, add(add(a, b), c)) < 0) {
      var swap = b; b = c; c = swap;
      ex = unit(sub(b, c));
      normal = cross(ex, ey);
    }
    var origin = sub(a, mul(ex, EDGE / 2));
    return {
      normal: normal,
      place: css([ex[0], ex[1], ex[2], 0, ey[0], ey[1], ey[2], 0,
                  normal[0], normal[1], normal[2], 0, origin[0], origin[1], origin[2], 1])
    };
  });

  // Numbers: opposite faces add up to 21, as on a real d20.
  var next = 1;
  built.forEach(function (face) {
    if (face.number) { return; }
    face.number = next;
    var opposite = built.filter(function (other) { return dot(other.normal, face.normal) < -0.99; })[0];
    if (opposite) { opposite.number = 21 - next; }
    next += 1;
  });

  built.forEach(function (face) {
    var element = document.createElement('div');
    element.className = 'd20-face';
    element.style.width = EDGE + 'px';
    element.style.height = height + 'px';
    element.style.transform = face.place;
    // Light from above left: faces turned that way are lighter.
    var light = dot(face.normal, unit([-0.4, -0.7, 0.6]));
    element.style.setProperty('--shade', Math.round(62 + 30 * (light + 1) / 2) + '%');
    var label = document.createElement('span');
    label.textContent = face.number;
    if (face.number === 6 || face.number === 9) { label.className = 'underlined'; }
    element.appendChild(label);
    body.appendChild(element);
  });

  // Decoration only: it turns slowly on its own; a click speeds it up,
  // and it slows back down over a few seconds. Nothing is rolled.
  if (still) { return; }
  body.classList.add('idle');
  var spin = null;
  var easing = null;
  function speedUp() {
    spin = spin || (body.getAnimations ? body.getAnimations()[0] : null);
    if (!spin) { return; }
    var start = performance.now();
    var from = Math.min(spin.playbackRate + 14, 30);
    cancelAnimationFrame(easing);
    function step(now) {
      var t = Math.min(1, (now - start) / 3500);
      spin.playbackRate = 1 + (from - 1) * Math.pow(1 - t, 2);
      if (t < 1) { easing = requestAnimationFrame(step); }
    }
    easing = requestAnimationFrame(step);
  }
  die.addEventListener('click', speedUp);
})();
