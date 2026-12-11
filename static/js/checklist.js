// Filter box above a checklist (rules editor): hides the rows that do not
// contain the typed text. Ticked rows stay visible.
document.querySelectorAll('[data-checklist]').forEach(function (box) {
  var input = box.querySelector('.checklist-filter');
  if (!input) { return; }
  input.addEventListener('input', function () {
    var text = input.value.trim().toLowerCase();
    box.querySelectorAll('.checklist-row').forEach(function (row) {
      var ticked = row.querySelector('input[type="checkbox"]').checked;
      row.hidden = text !== '' && !ticked && !row.textContent.toLowerCase().includes(text);
    });
  });
});
