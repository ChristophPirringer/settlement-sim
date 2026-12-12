// The big d20 on the landing page (core/templates/core/home.html).
// A real icosahedron: twenty triangular faces placed in 3D with matrix3d,
// worked out here from the twelve corners. It turns slowly; a click (or
// Enter/Space) rolls it: it tumbles and lands with a random face toward the
// viewer. Nothing is sent or saved.
(function () {
  var die = document.querySelector('.big-d20');
  if (!die) { return; }
  var body = die.querySelector('.d20-body');
  var output = document.querySelector('.big-d20-result');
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
    // The die's rotation that turns this face to the viewer, its top corner up.
    var up = mul(ey, -1);
    var right = cross(normal, up);
    var rows = [right, mul(up, -1), normal];
    return {
      normal: normal,
      place: css([ex[0], ex[1], ex[2], 0, ey[0], ey[1], ey[2], 0,
                  normal[0], normal[1], normal[2], 0, origin[0], origin[1], origin[2], 1]),
      show: css([rows[0][0], rows[1][0], rows[2][0], 0, rows[0][1], rows[1][1], rows[2][1], 0,
                 rows[0][2], rows[1][2], rows[2][2], 0, 0, 0, 0, 1])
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

  built.forEach(function (face, index) {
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
    element.dataset.number = face.number;
    body.appendChild(element);
  });

  function roll() {
    var values = new Uint32Array(1);
    var limit = Math.floor(4294967296 / 20) * 20;
    do { window.crypto.getRandomValues(values); } while (values[0] >= limit);
    return values[0] % 20 + 1;
  }

  var rolling = false;
  function throwDie() {
    if (rolling) { return; }
    var result = roll();
    var target = built.filter(function (face) { return face.number === result; })[0].show;
    var current = getComputedStyle(body).transform;
    body.classList.remove('idle');
    die.classList.remove('natural-20', 'natural-1');
    if (still || !body.animate) {
      body.style.transform = target;
      done(result);
      return;
    }
    rolling = true;
    var spin = function () { return Math.round(360 + Math.random() * 540); };
    var animation = body.animate([
      { transform: current === 'none' ? 'rotateX(0deg)' : current },
      { transform: 'rotateX(' + spin() + 'deg) rotateY(' + spin() + 'deg) rotateZ(' + spin() / 2 + 'deg)' },
      { transform: 'rotateX(' + -spin() + 'deg) rotateY(' + spin() / 2 + 'deg)' },
      { transform: target }
    ], { duration: 1700, easing: 'cubic-bezier(.15,.6,.25,1)', fill: 'forwards' });
    animation.onfinish = function () {
      body.style.transform = target;
      animation.cancel();
      rolling = false;
      done(result);
    };
  }

  function done(result) {
    if (result === 20) { die.classList.add('natural-20'); }
    if (result === 1) { die.classList.add('natural-1'); }
    if (output) { output.textContent = output.dataset.template.replace('__N__', result); }
  }

  if (!still) { body.classList.add('idle'); }
  die.addEventListener('click', throwDie);
  die.addEventListener('keydown', function (event) {
    if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); throwDie(); }
  });
})();
