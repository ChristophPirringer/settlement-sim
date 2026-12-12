"""Every number of a D&D 3.5 character sheet, from a person and what they own.

Pure Python, no Django. The caller passes plain data (see build_sheet) and an
item catalog {slug: {"name", "category", "group", "stats", "weight_lb",
"cost_cp"}} and gets back the sections of the standard character record
sheet: abilities, hit points, armor class, initiative, speed, saves, base
attack and grapple, attacks, skills, gear and loads, money, languages and
spellcasting.

What it covers (3.5 SRD):
- Armor and shield: armor bonus, maximum Dex bonus, armor check penalty,
  arcane spell failure and speed in medium or heavy armor; masterwork armor
  has a check penalty 1 lower, enhancement adds to the bonus.
- Magic items worn (rings and wondrous items) with effects: deflection,
  natural armor, resistance on saves, ability enhancement, skill bonuses,
  speed. Only the two best rings count. Same-type bonuses do not stack.
- Attacks with every weapon carried: iterative attacks, Strength or
  Dexterity, size, masterwork and enhancement, Weapon Focus and
  Specialization, Weapon Finesse, two-handed Strength, thrown weapons and
  slings, a -4 penalty without proficiency; always an unarmed strike (a
  monk's by level).
- Carrying capacity by Strength and size; a medium or heavy load limits Dex
  and speed and adds a check penalty like armor.
Not covered: off-hand and two-weapon fighting, composite bows' Strength
rating, special weapon abilities, temporary effects (spells, rage).
"""
import math
import re

from .abilities import ABILITIES, modifier
from .combat import SIZE_MODIFIER
from .effects import total_bonus
from .skills import SKILL_ABILITIES, base_skill
from .spellcasting import bonus_spells

ABILITY_NAMES = {"str": "Strength", "dex": "Dexterity", "con": "Constitution",
                 "int": "Intelligence", "wis": "Wisdom", "cha": "Charisma"}

# The special size modifier on grapple checks.
GRAPPLE_SIZE = {"fine": -16, "diminutive": -12, "tiny": -8, "small": -4, "medium": 0,
                "large": 4, "huge": 8, "gargantuan": 12, "colossal": 16}
# Carrying capacity multiplier for bipeds by size.
CARRY_SIZE = {"fine": 0.125, "diminutive": 0.25, "tiny": 0.5, "small": 0.75, "medium": 1,
              "large": 2, "huge": 4, "gargantuan": 8, "colossal": 16}
# Heaviest load (lb) by Strength 1-29; a light load is up to a third, a
# medium load up to two thirds. Every 10 points above 29 multiply by 4.
HEAVY_LOAD = [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 115, 130, 150, 175, 200, 230, 260,
              300, 350, 400, 460, 520, 600, 700, 800, 920, 1040, 1200, 1400]

ARMOR_CHECK_SKILLS = {"Balance", "Climb", "Escape Artist", "Hide", "Jump", "Move Silently",
                      "Sleight of Hand", "Swim", "Tumble"}
# Skills that can be used without ranks (the standard sheet marks them).
UNTRAINED = {"Appraise", "Balance", "Bluff", "Climb", "Concentration", "Craft", "Diplomacy",
             "Disguise", "Escape Artist", "Forgery", "Gather Information", "Heal", "Hide",
             "Intimidate", "Jump", "Listen", "Move Silently", "Perform", "Ride", "Search",
             "Sense Motive", "Spot", "Survival", "Swim", "Use Rope"}

# The rows of the skill block of the standard sheet, in order. Subject
# skills have several rows; three empty rows at the end take other skills.
SHEET_SKILLS = (
    ["Appraise", "Balance", "Bluff", "Climb", "Concentration"] + ["Craft"] * 3
    + ["Decipher Script", "Diplomacy", "Disable Device", "Disguise", "Escape Artist", "Forgery",
       "Gather Information", "Handle Animal", "Heal", "Hide", "Intimidate", "Jump"]
    + ["Knowledge"] * 5 + ["Listen", "Move Silently", "Open Lock"] + ["Perform"] * 3
    + ["Profession"] * 2
    + ["Ride", "Search", "Sense Motive", "Sleight of Hand", "Spellcraft", "Spot", "Survival",
       "Swim", "Tumble", "Use Magic Device", "Use Rope"] + [""] * 3
)

FINESSE_WEAPONS = {"rapier", "whip", "chain-spiked"}
LAUNCHED = ("crossbow", "longbow", "shortbow", "blowgun", "net")
WORN_GROUPS = {"ring", "wondrous"}
# Monk unarmed damage (Medium; Small one step less) by level.
MONK_UNARMED = [(1, "1d6", "1d4"), (4, "1d8", "1d6"), (8, "1d10", "1d8"), (12, "2d6", "1d10"),
                (16, "2d8", "2d6"), (20, "2d10", "2d8")]


def signed(number):
    return f"{number:+d}"


def carrying_capacity(strength, size):
    """(light, medium, heavy) maximum loads in lb."""
    strength = max(0, strength)
    factor = 1
    while strength > 29:
        strength -= 10
        factor *= 4
    heavy = HEAVY_LOAD[strength] * factor * CARRY_SIZE.get(size, 1)
    return math.floor(heavy / 3), math.floor(heavy * 2 / 3), math.floor(heavy)


def reduced_speed(speed):
    """Speed in medium or heavy armor or with a medium or heavy load."""
    return {20: 15, 30: 20, 40: 30, 50: 35, 60: 40}.get(speed, speed - (speed // 30) * 10)


def iterative(bonus, bab):
    """"+8/+3" for an attack bonus with a base attack bonus of 6 or more."""
    attacks = [bonus]
    extra = bab - 5
    while extra > 0 and len(attacks) < 4:
        attacks.append(attacks[-1] - 5)
        extra -= 5
    return "/".join(signed(a) for a in attacks)


def _pack_size(name):
    match = re.search(r"\((\d+)\)", name)
    return int(match.group(1)) if match else 1


def _weight(item, count, size):
    try:
        weight = float(item.get("weight_lb") or 0)
    except (TypeError, ValueError):
        weight = 0
    if size in ("small", "tiny") and item.get("category") in ("weapon", "armor", "shield"):
        weight /= 2
    elif size in ("small", "tiny") and item.get("stats", {}).get("small_weighs_quarter"):
        weight /= 4
    return weight * count


def build_sheet(person, catalog):
    """The numbers of the character sheet.

    person: {"level", "class_slug", "bab", "saves": (fort, ref, will) base,
             "scores": {ability: score}, "size", "base_speed", "hit_points",
             "effects": racial and feat effects, "feats": [{"slug", "choice"}],
             "proficient": callable(slug, item) -> bool (weapons),
             "armor_speed_unaffected": bool (dwarves),
             "skills": {name: ranks}, "class_skill": callable(name) -> bool,
             "equipment": [{"slug", "count", "masterwork"?, "enhancement"?}],
             "coins_cp", "languages", "spellcasting" (as stored)}
    """
    size = person["size"]
    size_mod = SIZE_MODIFIER.get(size, 0)
    entries = [e for e in person.get("equipment") or () if e.get("slug") in catalog]
    owned = [(e, catalog[e["slug"]]) for e in entries]

    # Worn magic items: their effects count (two rings at most, the dearest).
    worn = [(e, item) for e, item in owned
            if item["category"] == "magic" and item.get("group") in WORN_GROUPS]
    rings = sorted((pair for pair in worn if pair[1]["group"] == "ring"),
                   key=lambda pair: -(pair[1].get("cost_cp") or 0))
    active = [pair for pair in worn if pair[1]["group"] != "ring"] + rings[:2]
    item_effects = [effect for _e, item in active for effect in item.get("stats", {}).get("effects", ())]
    effects = list(person.get("effects") or ()) + item_effects

    # Abilities: the score, and the score with magic items (shown as
    # temporary on the sheet when it differs).
    abilities, mods = [], {}
    for ability in ABILITIES:
        score = person["scores"][ability]
        boost = total_bonus(effects, f"ability.{ability}")
        current = score + boost
        mods[ability] = modifier(current)
        abilities.append({
            "key": ability, "label": ability.upper(), "name": ABILITY_NAMES[ability],
            "score": score, "modifier": modifier(score),
            "temp_score": current if boost else None, "temp_modifier": modifier(current) if boost else None,
        })

    # Armor and shield (the first of each; more is a sheet warning).
    def first(category):
        return next(((e, item) for e, item in owned if item["category"] == category), (None, None))

    armor_entry, armor = first("armor")
    shield_entry, shield = first("shield")

    def protection(entry, item):
        if not item:
            return None
        stats = item.get("stats", {})
        enhancement = entry.get("enhancement") or 0
        masterwork = bool(entry.get("masterwork") or enhancement)
        penalty = stats.get("check_penalty") or 0
        if masterwork and penalty < 0:
            penalty += 1
        notes = []
        if enhancement:
            notes.append(f"+{enhancement}")
        elif masterwork:
            notes.append("masterwork")
        return {
            "name": item["name"] + (f" +{enhancement}" if enhancement else ""),
            "slug": entry["slug"], "type": stats.get("armor_type", ""),
            "bonus": (stats.get("armor_bonus") or 0) + enhancement,
            "max_dex": stats.get("max_dex"), "check_penalty": penalty,
            "spell_failure": stats.get("spell_failure") or 0,
            "speed": stats.get("speed_20") if person["base_speed"] <= 20 else stats.get("speed_30"),
            "weight": _weight(item, 1, size), "properties": ", ".join(notes),
        }

    armor_row = protection(armor_entry, armor)
    shield_row = protection(shield_entry, shield)

    # Gear weight and load.
    carried = [(e, item) for e, item in owned if item["category"] not in ("mount", "transport", "service")]
    weight = sum(_weight(item, e.get("count", 1), size) for e, item in carried)
    # The first set of clothes worn does not count (SRD).
    outfit = next((item for _e, item in carried if item["category"] == "clothing"), None)
    if outfit:
        weight -= _weight(outfit, 1, size)
    weight = round(max(0, weight), 1)
    light, medium, heavy = carrying_capacity(person["scores"]["str"] + total_bonus(effects, "ability.str"), size)
    load = "light" if weight <= light else "medium" if weight <= medium else "heavy"

    # Dexterity to AC: limited by armor, shield (tower) and load.
    limits = [row["max_dex"] for row in (armor_row, shield_row) if row and row["max_dex"] is not None]
    if load == "medium":
        limits.append(3)
    elif load == "heavy":
        limits.append(1)
    dex_to_ac = min([mods["dex"]] + limits) if limits else mods["dex"]

    # Armor bonus: armor and bracers do not stack (same type: the higher).
    armor_bonus = max(armor_row["bonus"] if armor_row else 0,
                      total_bonus([e for e in effects if e.get("type") == "armor"], "ac"))
    shield_bonus = shield_row["bonus"] if shield_row else 0
    natural = total_bonus([e for e in effects if e.get("type") == "natural_armor"], "ac")
    deflection = total_bonus([e for e in effects if e.get("type") == "deflection"], "ac")
    misc_effects = [e for e in effects
                    if e.get("type") not in ("armor", "shield", "natural_armor", "deflection")]
    misc_ac = total_bonus(misc_effects, "ac")
    if person.get("class_slug") == "monk" and not armor_row and not shield_row and load == "light":
        misc_ac += max(0, mods["wis"]) + person["level"] // 5
    ac_total = 10 + armor_bonus + shield_bonus + dex_to_ac + size_mod + natural + deflection + misc_ac
    touch = 10 + dex_to_ac + size_mod + deflection + misc_ac
    flat_footed = ac_total - max(0, dex_to_ac)

    # Armor check penalty (armor, shield and load: the worse of armor and load).
    gear_penalty = sum(row["check_penalty"] for row in (armor_row, shield_row) if row)
    load_penalty = {"light": 0, "medium": -3, "heavy": -6}[load]
    check_penalty = min(gear_penalty, load_penalty) if load_penalty else gear_penalty
    spell_failure = sum(row["spell_failure"] for row in (armor_row, shield_row) if row)

    # Speed.
    speed = person["base_speed"]
    slowed = (armor_row and armor_row["type"] in ("medium", "heavy")) or load != "light"
    if slowed and not person.get("armor_speed_unaffected"):
        speed = reduced_speed(speed)
    if person.get("class_slug") == "barbarian" and not (armor_row and armor_row["type"] == "heavy") \
            and load != "heavy":
        speed += 10
    if person.get("class_slug") == "monk" and not armor_row and load == "light" and person["level"] >= 3:
        speed += 10 * (person["level"] // 3)
    speed += total_bonus(effects, "speed")

    # Saves.
    saves = []
    for key, label, ability, base in zip(("fort", "ref", "will"), ("Fortitude", "Reflex", "Will"),
                                         ("con", "dex", "wis"), person["saves"]):
        resistance = [e for e in effects if e.get("type") == "resistance"]
        magic = max(total_bonus(resistance, f"save.{key}"), total_bonus(resistance, "save.all"))
        others = [e for e in effects if e.get("type") != "resistance"]
        misc = total_bonus(others, f"save.{key}") + total_bonus(others, "save.all")
        saves.append({"key": key, "label": label, "ability_key": ability, "base": base,
                      "ability": mods[ability], "magic": magic, "misc": misc,
                      "total": base + mods[ability] + magic + misc})

    bab = person["bab"]
    attack_misc = total_bonus(effects, "attack")
    grapple = {"bab": bab, "str": mods["str"], "size": GRAPPLE_SIZE.get(size, 0), "misc": 0,
               "total": bab + mods["str"] + GRAPPLE_SIZE.get(size, 0)}

    attacks = _attacks(person, owned, mods, size, size_mod, bab, attack_misc, catalog)

    skills = _skills(person, effects, mods, check_penalty)

    # Money: what is not spent on gear, in coins (above 100 gp partly in platinum).
    coins = max(0, person.get("coins_cp") or 0)
    gp, cp = divmod(coins, 100)
    sp, cp = divmod(cp, 10)
    pp = 0
    if gp >= 100:
        pp, gp = divmod(gp, 10)
    possessions = [
        {"name": item["name"] + _suffix(e), "count": e.get("count", 1),
         "weight": round(_weight(item, e.get("count", 1), size), 2), "category": item["category"],
         "slug": e["slug"]}
        for e, item in owned
        if not ((armor_row and e is armor_entry) or (shield_row and e is shield_entry))
    ]
    protective = [
        {"name": item["name"], "slug": e["slug"],
         "ac": sum(effect["bonus"] for effect in item["stats"].get("effects", ()) if effect["target"] == "ac"),
         "weight": round(_weight(item, 1, size), 2),
         "properties": "; ".join(_effect_text(effect) for effect in item["stats"].get("effects", ()))}
        for e, item in active if item["stats"].get("effects")
    ]

    return {
        "abilities": abilities, "mods": mods,
        # Hit points: as stored, plus effects on them (a toad familiar's +3).
        "hp": (person.get("hit_points") or 0) + total_bonus(effects, "hp"),
        "ac": {"total": ac_total, "armor": armor_bonus, "shield": shield_bonus, "dex": dex_to_ac,
               "size": size_mod, "natural": natural, "deflection": deflection, "misc": misc_ac,
               "touch": touch, "flat_footed": flat_footed},
        "initiative": {"total": mods["dex"] + total_bonus(effects, "initiative"), "dex": mods["dex"],
                       "misc": total_bonus(effects, "initiative")},
        "speed": speed, "saves": saves,
        "bab": bab, "bab_text": iterative(bab, bab), "grapple": grapple,
        "attacks": attacks, "skills": skills,
        "armor": armor_row, "shield": shield_row, "protective": protective,
        "check_penalty": check_penalty, "spell_failure": spell_failure,
        "possessions": possessions, "weight": weight, "load": load,
        "loads": {"light": light, "medium": medium, "heavy": heavy, "over_head": heavy,
                  "off_ground": heavy * 2, "drag": heavy * 5},
        "money": {"pp": pp, "gp": gp, "sp": sp, "cp": cp},
        "languages": list(person.get("languages") or ()),
        "spells": _spells(person.get("spellcasting") or {}, mods),
        # Situational save and AC bonuses: "+2 racial on saves (poison)".
        "conditional": [f"{_effect_text(e)} ({e['condition']})" for e in effects
                        if e.get("condition") and (e["target"].startswith("save") or e["target"] == "ac")],
    }


def _suffix(entry):
    if entry.get("enhancement"):
        return f" +{entry['enhancement']}"
    if entry.get("masterwork"):
        return " (masterwork)"
    return ""


def _effect_text(effect):
    target = effect["target"]
    if target.startswith("skill."):
        target = target[6:].replace("-", " ").title()
    elif target.startswith("ability."):
        target = ABILITY_NAMES[target[8:]]
    elif target == "save.all":
        target = "saves"
    elif target.startswith("save."):
        target = {"save.fort": "Fortitude", "save.ref": "Reflex", "save.will": "Will"}[target]
    elif target == "ac":
        target = "AC"
    return f"{signed(effect['bonus'])} {effect.get('type', '').replace('_', ' ')} {target}".replace("  ", " ")


def _attacks(person, owned, mods, size, size_mod, bab, attack_misc, catalog):
    feats = person.get("feats") or ()

    def has_feat(slug, weapon=None):
        for feat in feats:
            if feat["slug"] != slug:
                continue
            if weapon is None:
                return True
            choice = (feat.get("choice") or "").lower()
            if choice and (choice == weapon["name"].lower() or choice in weapon["slug"].replace("-", " ")
                           or weapon["name"].lower().startswith(choice)):
                return True
        return False

    rows = []
    weapons = [(e, item) for e, item in owned if item["category"] == "weapon"]
    for entry, item in weapons:
        rows.append(_attack_row(person, entry, item, mods, size, size_mod, bab, attack_misc,
                                has_feat, owned))
    unarmed = catalog.get("unarmed-strike")
    if unarmed and not any(item["stats"].get("use") == "unarmed" for _e, item in weapons):
        rows.append(_attack_row(person, {"slug": "unarmed-strike", "count": 1}, unarmed, mods, size,
                                size_mod, bab, attack_misc, has_feat, owned))
    return rows


def _attack_row(person, entry, item, mods, size, size_mod, bab, attack_misc, has_feat, owned):
    stats = item.get("stats", {})
    slug = entry["slug"]
    weapon = {"slug": slug, "name": item["name"]}
    use = stats.get("use", "")
    ranged = use == "ranged"
    thrown = ranged and not slug.startswith(LAUNCHED) and not slug.startswith("sling")
    enhancement = entry.get("enhancement") or 0
    masterwork = bool(entry.get("masterwork")) and not enhancement

    ability = "dex" if ranged else "str"
    finesse = has_feat("weapon-finesse") and (use in ("light", "unarmed") or slug in FINESSE_WEAPONS)
    if finesse and mods["dex"] > mods["str"]:
        ability = "dex"
    attack = bab + mods[ability] + size_mod + attack_misc + enhancement + (1 if masterwork else 0)
    notes = []
    if has_feat("weapon-focus", weapon):
        attack += 1
    if has_feat("greater-weapon-focus", weapon):
        attack += 1
    proficient = person.get("proficient")
    if proficient and slug != "unarmed-strike" and not proficient(slug, item):
        attack -= 4
        notes.append("not proficient (-4)")

    # Damage dice by size; a monk's unarmed strike by level.
    small = size in ("small", "tiny")
    dice = stats.get("damage_small") if small else stats.get("damage_medium")
    if slug == "unarmed-strike" and person.get("class_slug") == "monk":
        dice = next(d for lvl, medium, smaller in reversed(MONK_UNARMED)
                    if person["level"] >= lvl for d in [smaller if small else medium])
    damage_bonus = enhancement
    strength = mods["str"]
    if not ranged:
        damage_bonus += math.floor(strength * 1.5) if use == "two-handed" and strength > 0 else strength
    elif thrown or slug.startswith("sling"):
        damage_bonus += strength
    elif slug.startswith(("longbow", "shortbow")) and strength < 0:
        damage_bonus += strength
    if has_feat("weapon-specialization", weapon):
        damage_bonus += 2
    if has_feat("greater-weapon-specialization", weapon):
        damage_bonus += 2
    # A double weapon has two damage values ("1d6/1d6"): the bonus goes on each.
    damage = "/".join(f"{d}{signed(damage_bonus) if damage_bonus else ''}" for d in dice.split("/")) \
        if dice else "—"

    if enhancement:
        notes.insert(0, f"+{enhancement} enhancement")
    elif masterwork:
        notes.insert(0, "masterwork")
    if thrown:
        notes.append("thrown")
    if stats.get("reach"):
        notes.append("reach")
    if stats.get("double"):
        notes.append("double weapon")
    if slug == "unarmed-strike" and person.get("class_slug") == "monk":
        pass  # a monk's unarmed strike deals lethal damage
    elif stats.get("nonlethal") or slug == "unarmed-strike":
        notes.append("nonlethal")
    if finesse and ability == "dex" and not ranged:
        notes.append("Weapon Finesse")

    ammunition = None
    if ranged and not thrown:
        packs = [(e, a) for e, a in owned
                 if a["category"] == "ammunition" and slug in a.get("stats", {}).get("used_with", ())]
        if packs:
            ammunition = {"name": packs[0][1]["name"],
                          "count": sum(_pack_size(a["name"]) * e.get("count", 1) for e, a in packs)}
    return {
        "name": item["name"] + (f" +{enhancement}" if enhancement else ""), "slug": slug,
        "attack": iterative(attack, bab), "damage": damage, "critical": stats.get("critical") or "—",
        "range": f"{stats['range_increment']} ft." if stats.get("range_increment") else "—",
        "type": (stats.get("damage_type") or "").replace("piercing", "P").replace("slashing", "S")
        .replace("bludgeoning", "B").replace(" or ", "/").replace(" and ", "&"),
        "notes": ", ".join(notes), "ammunition": ammunition,
    }


def _skills(person, effects, mods, check_penalty):
    ranks = person.get("skills") or {}
    is_class = person.get("class_skill") or (lambda name: False)
    rows = []
    for name in sorted(set(ranks) | UNTRAINED, key=lambda n: n):
        if name in ("Craft", "Perform", "Knowledge", "Profession") and name not in ranks:
            continue
        base = base_skill(name)
        ability = SKILL_ABILITIES.get(base)
        rank = ranks.get(name, 0)
        if not rank and base not in UNTRAINED:
            continue
        misc = _skill_effects(effects, name)
        penalty = 0
        if base in ARMOR_CHECK_SKILLS:
            penalty = check_penalty * (2 if base == "Swim" else 1)
        modifier_value = mods[ability] if ability else 0
        rows.append({"name": name, "base": base, "ability": ability or "", "ranks": rank,
                     "modifier": modifier_value, "misc": misc + penalty, "penalty": penalty,
                     "class_skill": is_class(name), "untrained": base in UNTRAINED,
                     "cost": rank if is_class(name) else rank * 2,
                     "total": math.floor(rank) + modifier_value + misc + penalty})
    return rows


def _skill_effects(effects, name):
    from .feats import skill_bonus  # feats imports effects; avoid a cycle at import time
    return skill_bonus(effects, name)


def sheet_skill_rows(skills):
    """The skills placed on the rows of the standard sheet (SHEET_SKILLS):
    [(row label, skill row or None)]. Subject skills fill their rows in
    order; skills without a row of their own go to the empty rows."""
    by_base = {}
    for row in skills:
        by_base.setdefault(row["base"], []).append(row)
    placed, used = [], set()
    for label in SHEET_SKILLS:
        if label in ("Craft", "Knowledge", "Perform", "Profession"):
            candidates = [r for r in by_base.get(label, ()) if r["name"] not in used and r["name"] != label]
            row = candidates[0] if candidates else None
        elif label:
            row = next((r for r in by_base.get(label, ()) if r["name"] not in used), None)
        else:
            row = None
        if row:
            used.add(row["name"])
        placed.append([label, row])
    leftovers = [r for r in skills if r["name"] not in used and r["ranks"]]
    for slot in (s for s in placed if s[0] == "" and s[1] is None):
        if not leftovers:
            break
        slot[1] = leftovers.pop(0)
    return [tuple(slot) for slot in placed]


def _spells(spellcasting, mods):
    """Save DC, spells per day, bonus spells and spells known by level."""
    if not spellcasting:
        return None
    ability = spellcasting.get("ability") or "int"
    mod = mods.get(ability, 0)
    per_day = {row["level"]: row for row in spellcasting.get("per_day", ())}
    known = spellcasting.get("known") or {}
    rows = []
    for level in range(10):
        day = per_day.get(level)
        # The stored count includes the bonus spells; the sheet shows them apart.
        bonus = bonus_spells(mod, level) if day is not None else None
        rows.append({
            "level": level, "dc": 10 + level + mod,
            "per_day": None if day is None else day.get("count", 0) - bonus,
            "domain": None if day is None else day.get("domain") or 0,
            "bonus": bonus,
            "known": len(known.get(str(level), ())) if known else None,
        })
    return {"ability": ability, "modifier": mod, "rows": rows,
            "caster_level": spellcasting.get("caster_level"), "kind": spellcasting.get("kind")}


# The spell table of one casting entry (a multiclass person's other casting
# classes: world/sheet.character_sheet).
spell_table = _spells
