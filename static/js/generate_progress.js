// The progress view while people are generated (forms with class
// "generate-form": world/_people_panel.html, world/generate_confirm.html).
// The form is sent in the background (header X-Generate-Progress); meanwhile
// its progress URL is asked twice a second and a dialog shows a bar, what is
// being done and a turning d20. The answer is JSON: where to go next, or
// that hand edits need confirming first (then the form is sent the plain
// way, which shows the confirmation page). Without JavaScript the form works
// as a plain form.
(function () {
  if (window.generateProgressReady) { return; }
  window.generateProgressReady = true;

  var D20 = '<svg viewBox="0 0 24 24" width="64" height="64" aria-hidden="true">' +
    '<polygon points="12,1.5 21.5,7 21.5,17 12,22.5 2.5,17 2.5,7" fill="currentColor"/>' +
    '<polygon points="12,6.5 17.5,15.5 6.5,15.5" fill="none" style="stroke: var(--bg)" stroke-width="1"/>' +
    '<path d="M12 1.5V6.5M21.5 7L17.5 15.5M2.5 7L6.5 15.5M12 22.5L17.5 15.5M12 22.5L6.5 15.5M21.5 17L17.5 15.5M2.5 17L6.5 15.5" ' +
    'fill="none" style="stroke: var(--bg)" stroke-width="0.8"/></svg>';

  function dialogFor(form) {
    var dialog = document.createElement('dialog');
    dialog.className = 'generate-progress';
    dialog.innerHTML = '<div class="generate-progress-die">' + D20 + '</div>' +
      '<h2></h2><progress max="100" value="0"></progress>' +
      '<p class="generate-progress-text" aria-live="polite"></p>';
    dialog.querySelector('h2').textContent = form.dataset.title;
    dialog.querySelector('.generate-progress-text').textContent = form.dataset.start;
    // The dialog cannot be closed while the work runs.
    dialog.addEventListener('cancel', function (event) { event.preventDefault(); });
    document.body.appendChild(dialog);
    return dialog;
  }

  document.addEventListener('submit', function (event) {
    var form = event.target.closest('.generate-form');
    if (!form || !window.fetch || !window.FormData) { return; }
    event.preventDefault();
    var dialog = dialogFor(form);
    if (dialog.showModal) { dialog.showModal(); } else { dialog.setAttribute('open', ''); }
    var bar = dialog.querySelector('progress');
    var text = dialog.querySelector('.generate-progress-text');
    var finished = false;

    function poll() {
      if (finished) { return; }
      fetch(form.dataset.progressUrl, { credentials: 'same-origin', cache: 'no-store' })
        .then(function (response) { return response.json(); })
        .then(function (state) {
          if (finished) { return; }
          bar.value = Math.round((state.share || 0) * 100);
          if (state.text) { text.textContent = state.text; }
        })
        .catch(function () {})
        .then(function () { if (!finished) { setTimeout(poll, 500); } });
    }
    setTimeout(poll, 300);

    fetch(form.action, {
      method: 'POST', body: new FormData(form), credentials: 'same-origin',
      headers: { 'X-Generate-Progress': '1' }
    })
      .then(function (response) { return response.json(); })
      .then(function (answer) {
        finished = true;
        if (answer.confirm) {
          dialog.close();
          form.submit();  // the plain way: the confirmation page
          return;
        }
        bar.value = 100;
        window.location.href = answer.redirect;
      })
      .catch(function () {
        finished = true;
        text.textContent = form.dataset.failed;
        dialog.classList.add('failed');
      });
  });
})();
