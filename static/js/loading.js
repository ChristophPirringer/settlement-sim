// A loading dialog for pages that take a while to make (the town map, a
// large settlement's page, saving a settlement): a link or form with
// data-loading="what is being done" shows the tumbling d20 (static/js/d20.js)
// and a running bar until the next page arrives. Ctrl-, Shift- or middle
// clicks open a new tab and show nothing; going back to this page (the
// browser's cache) closes the dialog again.
(function () {
  if (window.loadingReady) { return; }
  window.loadingReady = true;
  var shown = null;

  function show(text) {
    if (shown || !document.body) { return; }
    var dialog = document.createElement('dialog');
    dialog.className = 'generate-progress loading-progress';
    dialog.innerHTML = '<div class="generate-progress-die" aria-hidden="true"><div class="d20-body"></div></div>' +
      '<h2></h2><progress></progress>';
    dialog.querySelector('h2').textContent = text;
    document.body.appendChild(dialog);
    if (window.makeD20) {
      dialog.die = window.makeD20(dialog.querySelector('.d20-body'),
                                  { edge: 40, lazy: 2 * Math.PI / 2.5, wander: 0.9, axis: [0.6, 1, 0.3] });
    }
    // Only after a moment: a page that comes quickly shows no dialog.
    dialog.timer = setTimeout(function () {
      if (dialog.showModal) { dialog.showModal(); } else { dialog.setAttribute('open', ''); }
    }, 250);
    shown = dialog;
  }

  document.addEventListener('click', function (event) {
    var link = event.target.closest ? event.target.closest('a[data-loading]') : null;
    if (!link || event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey ||
        event.shiftKey || event.altKey || link.target) { return; }
    show(link.dataset.loading);
  });

  document.addEventListener('submit', function (event) {
    var form = event.target;
    if (!form.matches || !form.matches('form[data-loading]') || event.defaultPrevented) { return; }
    show(form.dataset.loading);
  });

  window.addEventListener('pageshow', function () {
    if (!shown) { return; }
    clearTimeout(shown.timer);
    if (shown.die) { shown.die.stop(); }
    shown.remove();
    shown = null;
  });
})();
