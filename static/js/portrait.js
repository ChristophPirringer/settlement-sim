// A click on the portrait shows it large over the page; a click anywhere, the
// close button or Escape closes it. Without this script the link opens the picture.
(function () {
  'use strict';
  var link = document.querySelector('[data-lightbox]');
  var dialog = link && document.getElementById(link.getAttribute('data-lightbox'));
  if (!dialog || !dialog.showModal) { return; }
  link.addEventListener('click', function (event) {
    if (event.ctrlKey || event.metaKey || event.shiftKey) { return; } // a new tab or window
    event.preventDefault();
    dialog.showModal();
  });
  dialog.addEventListener('click', function () { dialog.close(); });
}());
