"""A spell worked out for its caster: rolls, save DC, caster level, range,
duration and attacks. Pure Python, no Django.

A spell's rolls are rules data (Spell.rolls): [{"label", "dice", "after"}].
"dice" is a formula in which CL stands for the caster level: "min(CL,10)d6"
(1d6 per caster level, at most 10d6), "2d4+min(CL,10)", "d20+min(CL,10)" (a
caster level check), or a plain number such as "min(1+(CL-1)//2,5)" (how
many missiles). "words" says it for no caster in particular when the
formula does not read well ("one missile per two caster levels"). Allowed: whole numbers, CL, + - * //, min, max and
brackets; at most one dice term. "after" is the words of the description
after which the worked-out roll is shown (optional).

The caster (see work_out): {"caster_level", "spell_level", "ability_mod",
"effects", "bab", "str_mod", "dex_mod", "size_mod"}; any may be missing
(the rules page knows only the level someone typed in). Effects are those
of engine/effects.py with a spell target, "spells" resolved to a filter.
"""
import ast
import re

from .effects import stacked_total

LEVEL_MOST = 40
_TERMS = re.compile(r"[+-]")
_DICE_TERM = re.compile(r"^(.*?)d(\d+)$")
_FUNCTIONS = {"min": min, "max": max}


# --- Formulas -------------------------------------------------------------------

def _split(formula):
    """[(sign, term)] of the formula's terms at the top level."""
    terms, depth, start, sign = [], 0, 0, 1
    text = formula.replace(" ", "")
    for position, char in enumerate(text):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif char in "+-" and depth == 0 and position > start:
            terms.append((sign, text[start:position]))
            sign, start = (1 if char == "+" else -1), position + 1
        elif char in "+-" and depth == 0:
            sign, start = (1 if char == "+" else -1) * sign, position + 1
    terms.append((sign, text[start:]))
    return terms


def _value(node, level):
    if isinstance(node, ast.Expression):
        return _value(node.body, level)
    if isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.Name) and node.id == "CL":
        if level is None:
            raise LookupError("no caster level")
        return level
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_value(node.operand, level)
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv)):
        left, right = _value(node.left, level), _value(node.right, level)
        if isinstance(node.op, ast.FloorDiv):
            if right == 0:
                raise ValueError("division by zero")
            return left // right
        return {ast.Add: left + right, ast.Sub: left - right, ast.Mult: left * right}[type(node.op)]
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCTIONS
            and len(node.args) >= 2 and not node.keywords):
        return _FUNCTIONS[node.func.id](*(_value(arg, level) for arg in node.args))
    raise ValueError("not allowed")


def _number(expression, level):
    if not expression:
        return 1
    if len(expression) > 60:
        raise ValueError("too long")
    return _value(ast.parse(expression, mode="eval"), level)


def parse(formula):
    """[(sign, count expression, sides or None)]; ValueError if unusable."""
    if not isinstance(formula, str) or not formula.strip() or len(formula) > 80:
        raise ValueError("A formula must be a short text.")
    parts = []
    for sign, term in _split(formula):
        if not term:
            raise ValueError(f"Empty part in {formula!r}.")
        found = _DICE_TERM.match(term)
        if found and (not found.group(1) or found.group(1).endswith(")") or found.group(1).isdigit()):
            sides = int(found.group(2))
            if not 2 <= sides <= 100:
                raise ValueError(f"Dice with {sides} sides in {formula!r}.")
            parts.append((sign, found.group(1), sides))
        else:
            parts.append((sign, term, None))
    if sum(1 for part in parts if part[2]) > 1:
        raise ValueError(f"More than one kind of dice in {formula!r}.")
    for _sign, expression, _sides in parts:
        try:
            for level in (1, 20):
                _number(expression, level)
        except (SyntaxError, ValueError, TypeError) as error:
            raise ValueError(f"Cannot read {expression!r} in {formula!r}.") from error
    return parts


def evaluate(formula, level):
    """The formula at a caster level: "10d6", "2d4+6", or a number as text."""
    count, sides, bonus = 0, None, 0
    for sign, expression, die in parse(formula):
        value = _number(expression, level)
        if die:
            count, sides = max(1, value), die
        else:
            bonus += sign * value
    if sides is None:
        return str(bonus)
    return f"{count}d{sides}" + (f"{bonus:+d}" if bonus else "")


def is_dice(formula):
    return any(sides for _sign, _expression, sides in parse(formula))


def _words(expression):
    """An expression in words: "min(CL,10)" is "caster level (max 10)"."""
    expression = expression.replace(" ", "")
    plain = {"CL": "caster level", "CL//2": "half caster level", "CL//3": "a third of caster level"}
    if expression in plain:
        return plain[expression]
    found = re.fullmatch(r"min\((CL(?://\d)?),(\d+)\)", expression)
    if found:
        return f"{plain[found.group(1)]} (max {found.group(2)})"
    found = re.fullmatch(r"max\(1,(CL//\d)\)", expression)
    if found:
        return plain[found.group(1)]
    found = re.fullmatch(r"min\(max\(1,(CL//\d)\),(\d+)\)", expression)
    if found:
        return f"{plain[found.group(1)]} (max {found.group(2)})"
    return expression.replace("CL", "caster level")


def in_words(formula):
    """The formula for no caster in particular: "1d6 per caster level (max
    10d6)", "2d4 + caster level (max 10)"."""
    out = []
    for sign, expression, sides in parse(formula):
        if sides and expression and not expression.isdigit():
            found = re.fullmatch(r"min\((.+),(\d+)\)", expression.replace(" ", ""))
            per = {"CL": "caster level", "CL//2": "two caster levels", "max(1,CL//2)": "two caster levels",
                   "CL//3": "three caster levels"}
            if found and found.group(1) in per:
                text = f"1d{sides} per {per[found.group(1)]} (max {found.group(2)}d{sides})"
            elif expression.replace(" ", "") in per:
                text = f"1d{sides} per {per[expression.replace(' ', '')]}"
            else:
                text = f"({_words(expression)})d{sides}"
        elif sides:
            text = f"{expression or 1}d{sides}"
        else:
            text = _words(expression)
        out.append((" + " if sign > 0 else " - ") + text if out else ("-" if sign < 0 else "") + text)
    return "".join(out)


def validate_rolls(rolls):
    """Raise ValueError if Spell.rolls is unusable."""
    if not isinstance(rolls, list):
        raise ValueError("Rolls must be a list.")
    for number, roll in enumerate(rolls, 1):
        if not isinstance(roll, dict) or set(roll) - {"label", "dice", "after", "words"} or "dice" not in roll:
            raise ValueError(f'Roll {number}: give "label", "dice" and perhaps "after" and "words".')
        if not all(isinstance(roll.get(key, ""), str) for key in ("label", "after", "words")):
            raise ValueError(f"Roll {number}: label, after and words must be texts.")
        try:
            parse(roll["dice"])
        except ValueError as error:
            raise ValueError(f"Roll {number}: {error}") from error


# --- Level-dependent words -----------------------------------------------------------

_RANGE = re.compile(r"\((\d+) ft\. \+ (\d+) ft\./(?:(\d+) )?levels?\)")
_PER_LEVEL = re.compile(r"\b(\d+|one|two)( [\w.-]+(?: [\w.-]+)?)?/(?:(\d+) )?levels?\b", re.I)
_COUNTS = {"one": 1, "two": 2}
_NO_PLURAL = ("min.", "ft.", "lb.", "sq.", "cu.")


def _plural(unit, count):
    if not unit or count == 1 or unit.endswith(_NO_PLURAL) or unit.endswith("s"):
        return unit
    last = unit.rsplit(" ", 1)
    last[-1] = last[-1][:-1] + "ies" if re.search(r"[^aeiou]y$", last[-1]) else last[-1] + "es" if last[-1].endswith(
        ("ch", "sh", "x")) else last[-1] + "s"
    return " ".join(last)


def range_at(text, level):
    """"Medium (100 ft. + 10 ft./level)" at level 6: "Medium (160 ft.)"."""
    def worked(match):
        base, step, per = int(match.group(1)), int(match.group(2)), int(match.group(3) or 1)
        return f"({base + step * (level // per)} ft.)"
    return _RANGE.sub(worked, text or "")


def per_level_at(text, level):
    """"1 round/level" at level 6: "6 rounds"; "10 min./level": "60 min."."""
    def worked(match):
        count = _COUNTS.get(match.group(1).lower()) or int(match.group(1))
        total = count * (level // int(match.group(3) or 1))
        unit = (match.group(2) or "").strip()
        return f"{total} {_plural(unit, total)}".strip()
    return _PER_LEVEL.sub(worked, text or "")


# --- The spell for its caster -------------------------------------------------------

def applies(effect, spell):
    """Whether an effect with a spell target is for this spell."""
    spells = effect.get("spells")
    if not spells:
        return True
    if not isinstance(spells, dict):
        return False
    key, value = next(iter(spells.items()))
    value = value.strip().lower()
    if key == "school":
        return (spell.get("school") or "").lower() == value
    if key == "subschool":
        return (spell.get("subschool") or "").lower() == value
    return value in {d.lower() for d in spell.get("descriptors") or ()}


def bonus(effects, target, spell):
    return stacked_total([e for e in effects or () if e["target"] == target and applies(e, spell)])


def counted(effects, spell):
    """The effects that change something for this spell."""
    useful = {"caster_level": True, "spell_dc": has_save(spell), "caster_level_check": has_resistance(spell),
              "ray_attack": attack_kind(spell) == "ray"}
    return [e for e in effects or () if useful.get(e["target"]) and applies(e, spell)]


def attack_kind(spell):
    """"ray", "ranged" (touch), "melee" (touch) or None."""
    words = " ".join([spell.get("description") or "", *(a.get("text", "") for a in spell.get("aim") or ())]).lower()
    if any(a.get("label", "").lower() == "effect" and "ray" in a.get("text", "").lower() for a in spell.get("aim") or ()):
        return "ray"
    if re.search(r"(?:make|succeed on|requires?|with) a (?:successful )?ranged touch attack(?! to)", words) and \
            "opening with a ranged touch attack" not in words or "ranged touch attack to hit" in words:
        return "ranged"
    if "melee touch attack" in words or ((spell.get("range") or "").lower().startswith("touch")
                                         and "touch attack" in words):
        return "melee"
    return None


def has_save(spell):
    text = (spell.get("saving_throw") or "").strip().lower()
    return bool(text) and not text.startswith("none")


def has_resistance(spell):
    return (spell.get("spell_resistance") or "").strip().lower().startswith("yes")


def work_out(spell, caster):
    """The spell for the caster: {"caster_level", "range", "duration", "aim",
    "dc", "sr_check", "attack", "rolls": [{"label", "dice" (worked out),
    "is_dice", "after", "words" (for no caster)}]}. Parts that need what the
    caster does not give are None."""
    effects = caster.get("effects") or ()
    level = caster.get("caster_level")
    if level is not None:
        level = max(1, min(LEVEL_MOST, level + bonus(effects, "caster_level", spell)))
    out = {"caster_level": level, "dc": None, "sr_check": None, "attack": None}
    out["range"] = range_at(spell.get("range"), level) if level else spell.get("range") or ""
    out["duration"] = per_level_at(spell.get("duration"), level) if level else spell.get("duration") or ""
    out["aim"] = [{"label": a.get("label", ""), "text": per_level_at(a.get("text", ""), level) if level
                   else a.get("text", "")} for a in spell.get("aim") or ()]
    if has_save(spell) and caster.get("spell_level") is not None and caster.get("ability_mod") is not None:
        out["dc"] = 10 + caster["spell_level"] + caster["ability_mod"] + bonus(effects, "spell_dc", spell)
    if has_resistance(spell) and level:
        out["sr_check"] = level + bonus(effects, "caster_level_check", spell)
    kind = attack_kind(spell)
    if kind and caster.get("bab") is not None:
        ability = caster.get("str_mod", 0) if kind == "melee" else caster.get("dex_mod", 0)
        out["attack"] = {"kind": kind, "bonus": caster["bab"] + ability + caster.get("size_mod", 0)
                         + (bonus(effects, "ray_attack", spell) if kind == "ray" else 0)}
    rows = []
    for roll in spell.get("rolls") or ():
        try:
            words = roll.get("words") or in_words(roll["dice"])
            dice = evaluate(roll["dice"], level) if level else None
            rows.append({"label": roll.get("label", ""), "after": roll.get("after", ""), "words": words,
                         "dice": dice, "is_dice": is_dice(roll["dice"])})
        except (ValueError, LookupError, SyntaxError):
            continue
    out["rolls"] = rows
    return out


_FIXED_DICE = re.compile(r"(?<![\w+])(\d*)d(\d+)(?:\s*([+\-−])\s*(\d+)(?![\d.]*\s*(?:per|/)))?(?![\w])")


# What follows dice that grow with the caster level (Spell.rolls has those).
_BY_LEVEL = re.compile(r"[^.;,(]{0,60}?\bper (?:two |three |)(?:caster )?levels?|\s*\+\s*(?:your )?caster level"
                       r"|\s*\+\s*1 (?:point )?per", re.I)


_A_LIMIT = re.compile(r"(?:maximum|max\.?|maximum of|up to)\s*$", re.I)


def fixed_dice(text):
    """[(start, end, dice)] of the plain dice in a text ("1d4 rounds",
    "1d6+4 points"), for a roll button after each."""
    found = []
    for match in _FIXED_DICE.finditer(text):
        count, sides = int(match.group(1) or 1), int(match.group(2))
        if not 2 <= sides <= 100 or count > 100 or _BY_LEVEL.match(text, match.end()) \
                or _A_LIMIT.search(text[max(0, match.start() - 20):match.start()]):
            continue
        dice = f"{count}d{sides}"
        if match.group(4):
            dice += ("-" if match.group(3) in "-−" else "+") + match.group(4)
        found.append((match.start(), match.end(), dice))
    return found
