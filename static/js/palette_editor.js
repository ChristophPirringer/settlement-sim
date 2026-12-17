// The palette of a race in the rules editor (rules/editor.py PaletteEditor):
// every list of colours as rows of a colour picker and its word, kept in the
// JSON text box under them, which shows when scripts do not run.
(function () {
  document.querySelectorAll('[data-palette]').forEach(function (box) {
    var text = box.querySelector('textarea');
    var labels = JSON.parse(box.dataset.labels);
    var fallback = JSON.parse(box.dataset.default);
    var palette;
    try { palette = JSON.parse(text.value || '{}'); } catch (e) { return; }  // leave broken JSON to the text box
    if (!palette || !Object.keys(palette).length) { palette = JSON.parse(JSON.stringify(fallback)); }
    text.hidden = true;
    var rows = document.createElement('div');
    box.insertBefore(rows, text);

    function save() { text.value = JSON.stringify(palette, null, 2); }

    function draw() {
      rows.textContent = '';
      Object.keys(labels).forEach(function (key) {
        var list = palette[key] = palette[key] || [];
        var group = document.createElement('fieldset');
        group.className = 'palette-group';
        var legend = document.createElement('legend');
        legend.textContent = labels[key].label;
        group.appendChild(legend);
        list.forEach(function (row, i) {
          var line = document.createElement('div');
          line.className = 'palette-row';
          var colour = document.createElement('input');
          colour.type = 'color';
          colour.value = row[0];
          colour.addEventListener('input', function () { row[0] = colour.value; save(); });
          var word = document.createElement('input');
          word.type = 'text';
          word.maxLength = 30;
          word.value = row[1];
          word.setAttribute('aria-label', box.dataset.word);
          word.addEventListener('input', function () { row[1] = word.value; save(); });
          var remove = document.createElement('button');
          remove.type = 'button';
          remove.className = 'button-small';
          remove.textContent = box.dataset.remove;
          remove.disabled = list.length <= labels[key].minimum;
          remove.addEventListener('click', function () { list.splice(i, 1); save(); draw(); });
          line.append(colour, word, remove);
          group.appendChild(line);
        });
        var add = document.createElement('button');
        add.type = 'button';
        add.className = 'button-small';
        add.textContent = box.dataset.add;
        add.disabled = list.length >= 16;
        add.addEventListener('click', function () {
          var last = list[list.length - 1];
          list.push([last ? last[0] : '#808080', '']);
          save(); draw();
        });
        group.appendChild(add);
        rows.appendChild(group);
      });
      var reset = document.createElement('button');
      reset.type = 'button';
      reset.className = 'button-small';
      reset.textContent = box.dataset.reset;
      reset.addEventListener('click', function () { palette = JSON.parse(JSON.stringify(fallback)); save(); draw(); });
      rows.appendChild(reset);
    }

    save();
    draw();
  });
})();
