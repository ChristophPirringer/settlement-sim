// The progress view while people are generated (forms with class
// "generate-form": world/_people_panel.html, world/generate_confirm.html).
// The form is sent in the background (header X-Generate-Progress); meanwhile
// its progress URL is asked twice a second and a dialog shows a bar, what is
// being done and a d20 tumbling in 3D (static/js/d20.js). The answer is
// JSON: where to go next, that hand edits need confirming first (then the
// form is sent the plain way, which shows the confirmation page), or, for a
// large city, that a background job has started (world/jobs.py): then the
// progress answers carry the job's status, and the page goes on when it is
// done. A page opened while a job runs (data-running) follows it at once,
// so closing the browser loses nothing. Without JavaScript the form works
// as a plain form.
(function () {
  if (window.generateProgressReady) { return; }
  window.generateProgressReady = true;

  function dialogFor(form) {
    var dialog = document.createElement('dialog');
    dialog.className = 'generate-progress';
    dialog.innerHTML = '<div class="generate-progress-die" aria-hidden="true"><div class="d20-body"></div></div>' +
      '<h2></h2><progress max="100" value="0"></progress>' +
      '<p class="generate-progress-text" aria-live="polite"></p><p class="generate-progress-note muted"></p>';
    dialog.querySelector('h2').textContent = form.dataset.title;
    dialog.querySelector('.generate-progress-text').textContent = form.dataset.start;
    if (form.dataset.background) {
      // A background job goes on without this page: it may be closed.
      dialog.querySelector('.generate-progress-note').textContent = form.dataset.background;
    } else {
      // The dialog cannot be closed while the work runs.
      dialog.addEventListener('cancel', function (event) { event.preventDefault(); });
    }
    document.body.appendChild(dialog);
    if (window.makeD20) {
      // Faster than the landing die, and its axis drifts: a tumble.
      dialog.die = window.makeD20(dialog.querySelector('.d20-body'),
                                  { edge: 40, lazy: 2 * Math.PI / 2.5, wander: 0.9, axis: [0.6, 1, 0.3] });
    }
    if (dialog.showModal) { dialog.showModal(); } else { dialog.setAttribute('open', ''); }
    return dialog;
  }

  function fail(dialog, message) {
    dialog.querySelector('.generate-progress-text').textContent = message;
    dialog.classList.add('failed');
    if (dialog.die) { dialog.die.stop(); }
  }

  // Ask for the progress until stop() is called or a background job ends.
  function follow(form, dialog) {
    var bar = dialog.querySelector('progress');
    var text = dialog.querySelector('.generate-progress-text');
    var watch = { finished: false, job: false };

    function poll() {
      if (watch.finished) { return; }
      fetch(form.dataset.progressUrl, { credentials: 'same-origin', cache: 'no-store' })
        .then(function (response) { return response.json(); })
        .then(function (state) {
          if (watch.finished) { return; }
          bar.value = Math.round((state.share || 0) * 100);
          if (state.text) { text.textContent = state.text; }
          if (!watch.job) { return; }
          if (state.status === 'done' && state.redirect) {
            watch.finished = true;
            bar.value = 100;
            window.location.href = state.redirect;
          } else if (state.status === 'failed' || state.status === 'interrupted') {
            watch.finished = true;
            fail(dialog, state.error || form.dataset.failed);
          }
        })
        .catch(function () {})
        .then(function () { if (!watch.finished) { setTimeout(poll, 500); } });
    }
    setTimeout(poll, 300);
    return watch;
  }

  document.addEventListener('submit', function (event) {
    var form = event.target.closest('.generate-form');
    if (!form || !window.fetch || !window.FormData) { return; }
    event.preventDefault();
    var dialog = dialogFor(form);
    var watch = follow(form, dialog);

    fetch(form.action, {
      method: 'POST', body: new FormData(form), credentials: 'same-origin',
      headers: { 'X-Generate-Progress': '1' }
    })
      .then(function (response) { return response.json(); })
      .then(function (answer) {
        if (answer.job) { watch.job = true; return; }  // the polls take it from here
        watch.finished = true;
        if (answer.confirm) {
          dialog.close();
          form.submit();  // the plain way: the confirmation page
          return;
        }
        dialog.querySelector('progress').value = 100;
        window.location.href = answer.redirect;
      })
      .catch(function () {
        watch.finished = true;
        fail(dialog, form.dataset.failed);
      });
  });

  // A job already running when the page opens: follow it.
  function resume() {
    document.querySelectorAll('.generate-form[data-running]').forEach(function (form) {
      if (!window.fetch) { return; }
      var watch = follow(form, dialogFor(form));
      watch.job = true;
    });
  }
  if (document.readyState === 'loading') { document.addEventListener('DOMContentLoaded', resume); } else { resume(); }
})();
