"""A spell's description with roll buttons (engine/spell_rolls.py).

Every plain dice expression ("1d4 rounds") gets a button after it. The words
of the spell's own rolls (Spell.rolls "after") get the roll worked out for
the caster after them, "(6d6 [button])", when the caster level is known;
dice inside those words get no plain button, as they grow with the level.
"""
import re

from django.template.loader import render_to_string
from django.utils.safestring import mark_safe

from engine.spell_rolls import fixed_dice

from .srd_text import render

# Private-use characters mark where the spell's own rolls are in the text.
OPEN, CLOSE = "", ""
_MARK = re.compile(f"{OPEN}(\\d+){OPEN}|{CLOSE}(\\d+){CLOSE}")
_TAG = re.compile(r"(<[^>]*>)")


def roll_button(dice, label):
    return render_to_string("_roll.html", {"dice": dice, "label": label}).strip()


def described(spell, rolls, linker=None, label=""):
    """The spell's description as HTML. rolls: work_out()["rolls"]."""
    text = spell.description or ""
    shown = {}
    for number, roll in enumerate(rolls):
        after = roll.get("after")
        if not after:
            continue
        start = text.find(after)
        if start < 0:
            continue
        text = (text[:start] + f"{OPEN}{number}{OPEN}" + after + f"{CLOSE}{number}{CLOSE}"
                + text[start + len(after):])
        shown[number] = roll
    html = str(render(text, linker))
    out, inside = [], 0
    for piece in _TAG.split(html):
        if piece.startswith("<"):
            out.append(piece)
            continue
        position = 0
        for mark in _MARK.finditer(piece):
            out.append(_buttons(piece[position:mark.start()], label) if not inside else piece[position:mark.start()])
            if mark.group(1) is not None:
                inside += 1
            else:
                inside -= 1
                roll = shown[int(mark.group(2))]
                if roll.get("dice"):
                    button = roll_button(roll["dice"], roll["label"]) if roll["is_dice"] else ""
                    out.append(f' <span class="spell-roll">(<strong>{roll["dice"]}</strong>{button})</span>')
            position = mark.end()
        rest = piece[position:]
        out.append(_buttons(rest, label) if not inside else rest)
    return mark_safe("".join(out))


def _buttons(text, label):
    """Plain dice in a piece of text, each with a button after it."""
    found = fixed_dice(text)
    if not found:
        return text
    out, position = [], 0
    for _start, end, dice in found:
        out.append(text[position:end])
        out.append(roll_button(dice, label))
        position = end
    out.append(text[position:])
    return "".join(out)
