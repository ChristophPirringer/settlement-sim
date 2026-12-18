// The tutorial's pictures: pointing at a number on a screenshot lights up
// its line in the legend below, and pointing at a line lights up its number.
// The legend is the ol.shot-legend right after the picture; the numbers
// run on through a chapter, so its first line belongs to mark data-first.
(function () {
  document.querySelectorAll(".shot-frame").forEach(function (frame) {
    var legend = frame.nextElementSibling;
    if (!legend || !legend.classList.contains("shot-legend")) { return; }
    var lines = legend.querySelectorAll(":scope > li");
    var first = +legend.dataset.first || 1;
    function light(number, on) {
      var mark = frame.querySelector('.shot-mark[data-mark="' + number + '"]');
      if (mark) { mark.classList.toggle("lit", on); }
      if (lines[number - first]) { lines[number - first].classList.toggle("lit", on); }
    }
    frame.querySelectorAll(".shot-mark").forEach(function (mark) {
      var number = +mark.dataset.mark;
      mark.addEventListener("mouseenter", function () { light(number, true); });
      mark.addEventListener("mouseleave", function () { light(number, false); });
    });
    lines.forEach(function (line, at) {
      line.addEventListener("mouseenter", function () { light(at + first, true); });
      line.addEventListener("mouseleave", function () { light(at + first, false); });
    });
  });
})();
