// The two arrows on the right of every page (templates/base.html): to the top
// and to the bottom. They show only when the page is long enough to scroll,
// the upper one once the page is scrolled down a little, the lower one until
// the bottom is near.
(function () {
  var box = document.querySelector('.page-arrows');
  if (!box) { return; }
  var up = box.querySelector('[data-to="top"]');
  var down = box.querySelector('[data-to="bottom"]');
  var root = document.documentElement;
  var smooth = !window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  function update() {
    var room = root.scrollHeight - window.innerHeight;  // how far the page can scroll
    var at = window.scrollY;
    box.hidden = room < window.innerHeight * 0.5;
    up.hidden = at < 200;
    down.hidden = room - at < 200;
  }

  function go(top) {
    window.scrollTo({ top: top, behavior: smooth ? 'smooth' : 'auto' });
  }

  up.addEventListener('click', function () { go(0); });
  down.addEventListener('click', function () { go(root.scrollHeight); });
  window.addEventListener('scroll', update, { passive: true });
  window.addEventListener('resize', update);
  // Pages that grow after loading (details opened, tables filled) count too.
  if (window.ResizeObserver) { new ResizeObserver(update).observe(document.body); }
  update();
})();
