// The coat of arms editor (world/templates/world/arms_edit.html): the
// pictures follow the form as it changes, before it is saved.
(function () {
  var form = document.getElementById("arms-form");
  var shield = document.getElementById("arms-preview");
  var banner = document.getElementById("arms-banner");
  if (!form || !shield) return;
  var timer = null;

  function update() {
    var data = new FormData(form);
    data.delete("csrfmiddlewaretoken");
    var query = new URLSearchParams(data);
    query.set("preview", "1");
    shield.src = shield.dataset.url + "?" + query.toString();
    query.set("banner", "1");
    if (banner) banner.src = banner.dataset.url + "?" + query.toString();
  }

  form.addEventListener("change", function () {
    clearTimeout(timer);
    timer = setTimeout(update, 120);
  });
})();
