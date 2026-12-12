// A d20 in 3D: a real icosahedron, twenty triangular faces placed with
// matrix3d, worked out here from the twelve corners. Used by the landing page
// (static/js/big_d20.js) and the progress view (static/js/generate_progress.js).
//
//   var die = window.makeD20(body, { edge: 130, lazy: 2 * Math.PI / 30 });
//   die.push(dx, dy, strength)  // spin the die as if pushed there
//
// body: an element inside a box with perspective (CSS .d20-body). The die
// turns on its own at `lazy` rad/s; with `wander` its axis drifts, so it
// tumbles. Users who ask for reduced motion get a still, tilted die.
(function () {
  if (window.makeD20) { return; }

  var phi = (1 + Math.sqrt(5)) / 2;
  var CORNERS = [[-1, phi, 0], [1, phi, 0], [-1, -phi, 0], [1, -phi, 0], [0, -1, phi], [0, 1, phi],
                 [0, -1, -phi], [0, 1, -phi], [phi, 0, -1], [phi, 0, 1], [-phi, 0, -1], [-phi, 0, 1]];
  var FACES = [[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4],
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
  function rotation(about, angle) {  // Rodrigues: rotation matrix, rows
    var k = unit(about), c = Math.cos(angle), s = Math.sin(angle), t = 1 - c;
    return [
      [t * k[0] * k[0] + c, t * k[0] * k[1] - s * k[2], t * k[0] * k[2] + s * k[1]],
      [t * k[0] * k[1] + s * k[2], t * k[1] * k[1] + c, t * k[1] * k[2] - s * k[0]],
      [t * k[0] * k[2] - s * k[1], t * k[1] * k[2] + s * k[0], t * k[2] * k[2] + c]
    ];
  }
  function multiply(p, q) {
    return [0, 1, 2].map(function (i) {
      return [0, 1, 2].map(function (j) { return p[i][0] * q[0][j] + p[i][1] * q[1][j] + p[i][2] * q[2][j]; });
    });
  }
  function orthonormal(m) {  // keeps rounding errors from skewing the die
    var x = unit(m.map(function (row) { return row[0]; }));
    var y = m.map(function (row) { return row[1]; });
    y = unit(sub(y, mul(x, dot(x, y))));
    var z = cross(x, y);
    return [[x[0], y[0], z[0]], [x[1], y[1], z[1]], [x[2], y[2], z[2]]];
  }
  function toCss(m) {
    return [m[0][0], m[1][0], m[2][0], 0, m[0][1], m[1][1], m[2][1], 0,
            m[0][2], m[1][2], m[2][2], 0, 0, 0, 0, 1];
  }

  function build(body, edge) {
    var scale = edge / 2;
    var height = edge * Math.sqrt(3) / 2;
    var built = FACES.map(function (face) {
      var a = mul(CORNERS[face[0]], scale), b = mul(CORNERS[face[1]], scale), c = mul(CORNERS[face[2]], scale);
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
      var origin = sub(a, mul(ex, edge / 2));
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
    body.style.setProperty('--edge', edge + 'px');
    built.forEach(function (face) {
      var element = document.createElement('div');
      element.className = 'd20-face';
      element.style.width = edge + 'px';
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
  }

  window.makeD20 = function (body, options) {
    options = options || {};
    build(body, options.edge || 130);
    var orientation = multiply(rotation([0, 0, 1], 0.17), rotation([1, 0, 0], -0.35));
    var still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    body.style.transform = css(toCss(orientation));
    var die = { push: function () {}, stop: function () {} };
    if (still) { return die; }

    var LAZY = options.lazy || 2 * Math.PI / 30;  // rad/s
    var FADE = 1.4;                               // s: how quickly extra speed dies away
    var wander = options.wander || 0;             // rad/s the axis drifts by
    var axis = unit(options.axis || [0.25, 1, 0.1]);
    var speed = LAZY;
    var last = null;
    var running = true;
    var drift = unit([1, 0.3, -0.5]);

    function frame(now) {
      if (!running) { return; }
      var dt = last === null ? 0 : Math.min(0.1, (now - last) / 1000);
      last = now;
      speed = LAZY + (speed - LAZY) * Math.exp(-dt / FADE);
      if (wander) {
        // The axis itself turns slowly about another axis: a tumble.
        axis = unit(rotation(drift, wander * dt).map(function (row) { return dot(row, axis); }));
      }
      orientation = orthonormal(multiply(rotation(axis, speed * dt), orientation));
      body.style.transform = css(toCss(orientation));
      requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);

    // A push at (dx, dy) from the centre (-1..1) turns the pushed side away
    // from the viewer: pushing the right side turns about +y, the lower side
    // about -x (CSS: y points down, z toward the viewer).
    die.push = function (dx, dy, strength) {
      var off = Math.min(1, Math.sqrt(dx * dx + dy * dy));
      if (off < 0.08) { speed += strength; return; }
      var spin = add(mul(axis, speed), mul(unit([-dy, dx, 0]), strength));
      var size = Math.sqrt(dot(spin, spin));
      axis = mul(spin, 1 / size);
      speed = size;
    };
    die.stop = function () { running = false; };
    return die;
  };
})();
