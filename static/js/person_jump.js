// The links to the parts of a character sheet (world/person_detail.html).
// Where the margin left of the sheet has room, they stand in it, fixed
// half-way down the window like the arrows on the right; the sheet's left
// edge moves with the window and the rules menu, so it is measured each time.
// Without room they stay a bar along the top (CSS).
(function () {
  var nav = document.querySelector('.person-jump');
  var main = document.querySelector('.person-main');
  if (!nav || !main) { return; }
  var rem = parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;
  var width = 8.5 * rem, gap = 1.5 * rem;

  function place() {
    var left = main.getBoundingClientRect().left - width - gap;
    var room = left >= 0.5 * rem;
    nav.classList.toggle('in-margin', room);
    if (room) { nav.style.setProperty('--jump-left', left + 'px'); }
  }

  window.addEventListener('resize', place);
  if (window.ResizeObserver) {  // the rules menu opening or closing changes the page's width
    new ResizeObserver(place).observe(document.querySelector('main') || document.body);
  }
  place();
})();
