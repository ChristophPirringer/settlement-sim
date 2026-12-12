// d20 rolls on the character sheet (world/templates/world/_d20.html).
// Each button holds either a bonus (data-bonus: "+3", or "+6/+1" for
// iterative attacks) or damage dice (data-dice: "1d8+2", "1d6/1d6"). A click
// rolls one d20 per bonus, or the damage dice, and shows each total inside a
// die beside the button. Results are only shown, never sent or saved: they stay until the
// next roll on that row or a page reload.
(function () {
  function die(sides) {
    var values = new Uint32Array(1);
    // Rejection sampling keeps every face equally likely.
    var limit = Math.floor(4294967296 / sides) * sides;
    do { window.crypto.getRandomValues(values); } while (values[0] >= limit);
    return values[0] % sides + 1;
  }

  function d20() { return die(20); }

  // Damage: "1d8+2", "2d4−1" (minus sign or hyphen), "1d6/1d6" for a
  // double weapon. Returns one {count, sides, bonus} per part; a part that
  // is not dice (such as "—") is left out.
  function damageParts(text) {
    var parts = [];
    String(text).replace(/\u2212|\u2013/g, '-').split('/').forEach(function (part) {
      var match = part.match(/(\d+)d(\d+)\s*([+-]\s*\d+)?/);
      if (match) {
        parts.push({ count: +match[1], sides: +match[2],
                     bonus: match[3] ? parseInt(match[3].replace(/\s/g, ''), 10) : 0 });
      }
    });
    return parts;
  }

  function rollDamage(button, output) {
    var details = [];
    damageParts(button.dataset.dice).forEach(function (part) {
      var rolls = [];
      for (var i = 0; i < part.count; i++) { rolls.push(die(part.sides)); }
      var total = rolls.reduce(function (a, b) { return a + b; }, 0) + part.bonus;
      total = Math.max(1, total);  // a hit always deals at least 1 damage
      var shown = document.createElement('span');
      shown.className = 'die damage';
      shown.textContent = total;
      output.appendChild(shown);
      details.push(part.count + 'd' + part.sides + ' [' + rolls.join(', ') + ']' +
                   (part.bonus ? ' ' + signed(part.bonus) : ''));
    });
    return details;
  }

  function bonuses(text) {
    return String(text).split('/').map(function (part) {
      var value = parseInt(part.replace(/[^0-9+-]/g, ''), 10);
      return isNaN(value) ? 0 : value;
    });
  }

  function signed(value) { return (value < 0 ? '−' : '+') + Math.abs(value); }

  document.addEventListener('click', function (event) {
    var button = event.target.closest('.d20-button');
    if (!button) { return; }
    var output = button.parentNode.querySelector('.roll-result');
    output.textContent = '';
    var parts = [];
    if (button.dataset.dice) {
      parts = rollDamage(button, output);
    } else bonuses(button.dataset.bonus).forEach(function (bonus) {
      var roll = d20();
      var shown = document.createElement('span');
      shown.className = 'die' + (roll === 20 ? ' natural-20' : roll === 1 ? ' natural-1' : '');
      shown.textContent = roll + bonus;
      shown.title = 'd20 ' + roll + ' ' + signed(bonus) + ' = ' + (roll + bonus);
      output.appendChild(shown);
      parts.push(roll + ' ' + signed(bonus));
    });
    var detail = document.createElement('span');
    detail.className = 'roll-detail';
    detail.textContent = '(' + parts.join(', ') + ')';
    output.appendChild(detail);
    output.setAttribute('aria-label', button.dataset.label + ': ' + output.textContent);
  });
})();
