// The big d20 on the landing page (core/templates/core/home.html), built by
// static/js/d20.js. Decoration: it turns slowly on its own; a click spins it
// faster, pushing the clicked side away from the viewer (further from the
// centre: a harder push). The extra speed dies away over a few seconds.
(function () {
  var stage = document.querySelector('.big-d20');
  if (!stage || !window.makeD20) { return; }
  var die = window.makeD20(stage.querySelector('.d20-body'), { edge: 130 });

  stage.addEventListener('click', function (event) {
    var box = stage.getBoundingClientRect();
    var radius = box.width / 2;
    var dx = (event.clientX - box.left - radius) / radius;
    var dy = (event.clientY - box.top - radius) / radius;
    var off = Math.min(1, Math.sqrt(dx * dx + dy * dy));
    die.push(dx, dy, off < 0.08 ? 4 * Math.PI : (2 + 6 * off) * Math.PI);
  });
})();
