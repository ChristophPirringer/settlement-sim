// The forms of outbreaks and cults: the spread follows the disease until it
// is changed, a cult's alignment its deity, and the start is found by
// searching.
(function () {
  "use strict";
  var form = document.querySelector(".outbreak-form");
  var usual = JSON.parse(document.getElementById("outbreak-usual").textContent);
  var disease = form.elements.disease, deity = form.elements.deity;  // a cult has no disease
  var infections = disease ? JSON.parse(document.getElementById("outbreak-infections").textContent) : {};
  var sliders = form.querySelectorAll("input[name^=spread_]");
  var changed = !disease || disease.value === "kept";

  function show(slider) { slider.parentNode.querySelector("output").textContent = slider.value; }
  function infection() { return disease ? infections[disease.value] : "cult"; }
  function preset(strength) {
    var numbers = usual[infection()];
    if (!numbers) return;
    sliders.forEach(function (slider) {
      slider.value = numbers[slider.name.replace("spread_", "")] * strength;
      show(slider);
    });
  }
  sliders.forEach(function (slider) {
    show(slider);
    slider.addEventListener("input", function () { changed = true; show(slider); });
  });
  var kept = Array.prototype.map.call(sliders, function (slider) { return slider.value; });
  var secrecy = form.elements.secrecy;
  if (secrecy) {
    show(secrecy);
    secrecy.addEventListener("input", function () { show(secrecy); });
  }
  if (deity) deity.addEventListener("change", function () {
    var alignment = deity.selectedOptions[0].dataset.alignment;
    if (alignment) form.elements.alignment.value = alignment;
  });
  if (disease) disease.addEventListener("change", function () {
    if (disease.value !== "kept") { if (!changed || infection()) preset(1); return; }
    sliders.forEach(function (slider, k) { slider.value = kept[k]; show(slider); });
  });
  form.querySelectorAll("[data-strength]").forEach(function (button) {
    button.addEventListener("click", function () {
      if (infection()) { preset(Number(button.dataset.strength)); return; }
      sliders.forEach(function (slider, k) { slider.value = kept[k] * Number(button.dataset.strength); show(slider); });
    });
  });

  // What the town does: a measure that is not ticked is not sent.
  var measures = Array.prototype.map.call(form.querySelectorAll(".measure"), function (row) {
    var tick = row.querySelector("[data-measure]"), field = row.querySelector(".day-input");
    var count = row.querySelector("[data-total]");
    function follow() {
      field.disabled = !tick.checked;
      if (count) count.disabled = !tick.checked;
      if (tick.checked && !field.value) field.value = field.dataset.usual || field.dataset.first;
    }
    tick.addEventListener("change", follow);
    follow();
    return function (value) { tick.checked = value !== ""; field.value = value; if (count) count.value = count.dataset.total; follow(); };
  });
  form.querySelectorAll("[data-measures]").forEach(function (button) {
    button.addEventListener("click", function () {
      var fields = form.querySelectorAll(".day-input");
      measures.forEach(function (set, k) { set(button.dataset.measures === "usual" ? fields[k].dataset.usual : ""); });
    });
  });

  var search = document.getElementById("o-search"), list = form.querySelector(".start-found");
  var chosen = form.querySelector(".start-chosen"), timer = null, asked = 0;
  function choose(kind, key, label) {
    form.elements.kind.value = kind;
    form.elements.key.value = key;
    chosen.querySelector("strong").textContent = label;
    chosen.hidden = !kind;
    list.textContent = "";
    search.value = "";
  }
  form.querySelector("[data-start-clear]").addEventListener("click", function () { choose("", "", ""); });
  search.addEventListener("keydown", function (event) { if (event.key === "Enter") event.preventDefault(); });
  search.addEventListener("input", function () {
    clearTimeout(timer);
    timer = setTimeout(function () {
      var mine = ++asked;
      if (!search.value.trim()) { list.textContent = ""; return; }
      fetch(form.dataset.searchUrl + (form.dataset.searchUrl.includes("?") ? "&" : "?") + "q=" + encodeURIComponent(search.value)).then(function (r) { return r.json(); })
        .then(function (answer) {
          if (mine !== asked) return;
          list.textContent = answer.found.length ? "" : form.dataset.none;
          answer.found.forEach(function (row) {
            var item = document.createElement("li"), button = document.createElement("button"), detail = document.createElement("span");
            button.type = "button";
            button.className = "map-only";
            button.textContent = row.label;
            detail.className = "muted";
            detail.textContent = " " + row.detail;
            button.addEventListener("click", function () { choose(row.kind, row.key, row.label); });
            item.append(button, detail);
            list.append(item);
          });
        }).catch(function () { list.textContent = ""; });
    }, 250);
  });
})();
