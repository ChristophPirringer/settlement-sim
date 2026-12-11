// Two-table picker: the chosen people in one table, everyone else in the
// other, with buttons (or a double click on a row) to move the ticked rows
// across, a filter box above each table, and column headings that sort.
//
// Markup (see world/templates/world/_staff_table.html):
//   <div class="dual-list">
//     <table data-role="chosen">     rows: checkbox + hidden input with a name
//     <button data-move="add">  <button data-move="remove">
//     <table data-role="available">  the same rows, hidden input disabled
//   </div>
// Each row carries its values for sorting as data attributes (data-number,
// data-name, ...); a heading button's data-sort-key names the attribute and
// data-sort-type="number" sorts it as a number. What is sent with the form
// is the hidden inputs of the chosen table: moving a row switches its input
// on or off.
document.querySelectorAll('.dual-list').forEach(function (box) {
  var tables = {
    chosen: box.querySelector('table[data-role="chosen"]'),
    available: box.querySelector('table[data-role="available"]'),
  };

  // --- sorting -------------------------------------------------------------

  var collator = new Intl.Collator(undefined, { sensitivity: 'base', numeric: true });

  function sortState(table) {
    if (!table.sortState) {
      table.sortState = { key: 'number', type: 'number', direction: 1 };
    }
    return table.sortState;
  }

  function byNumber(a, b) {
    return Number(a.dataset.number) - Number(b.dataset.number);
  }

  function compare(a, b, state) {
    var x = a.dataset[state.key] || '';
    var y = b.dataset[state.key] || '';
    // Empty cells (no class, no workplace) go last whichever way it sorts.
    if (x === '' || y === '') {
      if (x === y) { return byNumber(a, b); }
      return x === '' ? 1 : -1;
    }
    var result = state.type === 'number' ? Number(x) - Number(y) : collator.compare(x, y);
    return result === 0 ? byNumber(a, b) : result * state.direction;
  }

  function sortTable(table) {
    var state = sortState(table);
    var body = table.tBodies[0];
    var rows = Array.from(body.rows);
    rows.sort(function (a, b) { return compare(a, b, state); });
    rows.forEach(function (row) { body.appendChild(row); });
    table.querySelectorAll('thead th').forEach(function (th) {
      var button = th.querySelector('[data-sort-key]');
      if (button && button.dataset.sortKey === state.key) {
        th.setAttribute('aria-sort', state.direction === 1 ? 'ascending' : 'descending');
      } else {
        th.removeAttribute('aria-sort');
      }
    });
  }

  // --- ticking rows ----------------------------------------------------------

  function setPicked(row, picked) {
    row.querySelector('.dual-pick').checked = picked;
    row.classList.toggle('picked', picked);
  }

  function visibleRows(table) {
    return Array.from(table.tBodies[0].rows).filter(function (row) { return !row.hidden; });
  }

  // --- moving rows -----------------------------------------------------------

  function move(fromRole, toRole, rows) {
    var target = tables[toRole];
    rows = rows || Array.from(tables[fromRole].tBodies[0].rows).filter(function (row) {
      return row.querySelector('.dual-pick').checked;
    });
    rows.forEach(function (row) {
      setPicked(row, false);
      row.querySelector('input[type="hidden"]').disabled = toRole !== 'chosen';
      target.tBodies[0].appendChild(row);
    });
    sortTable(target);
    applyFilter(toRole);
    updateCounts();
  }

  function updateCounts() {
    box.querySelectorAll('[data-count]').forEach(function (label) {
      label.textContent = tables[label.dataset.count].tBodies[0].rows.length;
    });
  }

  // --- filtering -------------------------------------------------------------

  var filters = {};
  box.querySelectorAll('.dual-filter').forEach(function (input) {
    filters[input.dataset.for] = input;
    input.addEventListener('input', function () { applyFilter(input.dataset.for); });
  });

  function applyFilter(role) {
    var input = filters[role];
    var text = input ? input.value.trim().toLowerCase() : '';
    Array.from(tables[role].tBodies[0].rows).forEach(function (row) {
      row.hidden = text !== '' && !row.textContent.toLowerCase().includes(text);
    });
  }

  // --- wiring ----------------------------------------------------------------

  Object.keys(tables).forEach(function (role) {
    var table = tables[role];
    var other = role === 'chosen' ? 'available' : 'chosen';
    var lastClicked = null;

    table.querySelectorAll('thead [data-sort-key]').forEach(function (button) {
      button.addEventListener('click', function () {
        var state = sortState(table);
        if (state.key === button.dataset.sortKey) {
          state.direction = -state.direction;
        } else {
          state.key = button.dataset.sortKey;
          state.type = button.dataset.sortType || 'text';
          state.direction = 1;
        }
        sortTable(table);
      });
    });

    // A click anywhere on a row ticks or unticks it; Shift-click does the
    // same to every visible row between this one and the last one clicked.
    table.tBodies[0].addEventListener('click', function (event) {
      var row = event.target.closest('tr');
      if (!row) { return; }
      var checkbox = row.querySelector('.dual-pick');
      // A click on the checkbox itself has already changed it.
      var picked = event.target === checkbox ? checkbox.checked : !checkbox.checked;
      var rows = visibleRows(table);
      var from = lastClicked ? rows.indexOf(lastClicked) : -1;
      var to = rows.indexOf(row);
      if (event.shiftKey && from !== -1 && to !== -1) {
        rows.slice(Math.min(from, to), Math.max(from, to) + 1).forEach(function (r) {
          setPicked(r, picked);
        });
        window.getSelection().removeAllRanges();
      } else {
        setPicked(row, picked);
      }
      lastClicked = row;
    });

    table.tBodies[0].addEventListener('dblclick', function (event) {
      var row = event.target.closest('tr');
      if (row) { move(role, other, [row]); }
    });
  });

  box.querySelector('[data-move="add"]').addEventListener('click', function () {
    move('available', 'chosen');
  });
  box.querySelector('[data-move="remove"]').addEventListener('click', function () {
    move('chosen', 'available');
  });

  updateCounts();
});
