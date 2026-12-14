// The rules menu on the left (templates/base.html). The button in the header
// shows or hides it; the choice is remembered in the browser (localStorage),
// and an inline script in the page head applies it before the page is drawn.
// Without a remembered choice it starts open on wide screens and closed on
// narrow ones. On narrow screens it lies over the page; Escape or a click
// outside closes it there.
(function () {
  var root = document.documentElement;
  var button = document.querySelector('.side-nav-toggle');
  var menu = document.getElementById('side-nav');
  if (!button || !menu) { return; }
  var narrow = window.matchMedia('(max-width: 48rem)');

  function isOpen() { return !root.classList.contains('side-nav-closed'); }

  function show(open, remember) {
    root.classList.toggle('side-nav-closed', !open);
    button.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (remember && !narrow.matches) {
      try { localStorage.setItem('sideNav', open ? 'open' : 'closed'); } catch (e) {}
    }
  }

  // On a narrow screen the menu covers the page: start closed there.
  if (narrow.matches) { show(false, false); } else { show(isOpen(), false); }

  button.addEventListener('click', function () { show(!isOpen(), true); });
  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape' && narrow.matches && isOpen()) { show(false, false); button.focus(); }
  });
  document.addEventListener('click', function (event) {
    if (narrow.matches && isOpen() && !menu.contains(event.target) && !button.contains(event.target)) {
      show(false, false);
    }
  });
})();
