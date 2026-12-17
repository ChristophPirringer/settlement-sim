"""A person as the caster of a spell (engine/spell_rolls.py): caster level of
the right class, ability modifier, spell level, base attack and the spell
effects of their feats, race and domains."""
from engine.abilities import modifier
from engine.combat import SIZE_MODIFIER
from engine.effects import SPELL_TARGETS
from rules.models import Domain, Feat

from .class_path import classes_of, known_path, path_bab
from .sheet import casting_entries, scores_of


def entry_for(person, list_slug=None):
    """The person's spellcasting entry for a spell list (the first if not
    given or not theirs), or None."""
    entries = casting_entries(person.spellcasting)
    return next((e for e in entries if e.get("list") == list_slug), entries[0] if entries else None)


def spell_level(spell, entry):
    """The spell's level for the entry: on the class list, else on one of
    its domains; None if neither."""
    if entry is None:
        return None
    if entry.get("list") in (spell.class_levels or {}):
        return spell.class_levels[entry["list"]]
    levels = [level for slug, level in (spell.domain_levels or {}).items() if slug in (entry.get("domains") or ())]
    return min(levels) if levels else None


def spell_effects(person, entry):
    """The person's effects on spells, each with its "source" (a name)."""
    found = []
    feats = person.feats or []
    by_slug = {feat.slug: feat for feat in Feat.objects.filter(slug__in={f["slug"] for f in feats})}
    for taken in feats:
        feat = by_slug.get(taken["slug"])
        if feat is None:
            continue
        choice = (taken.get("choice") or "").strip()
        for effect in feat.effects or ():
            if effect.get("target") not in SPELL_TARGETS:
                continue
            if effect.get("choice") and effect["choice"].lower() != choice.lower():
                continue
            effect = dict(effect, source=f"{feat.name} ({choice})" if choice else feat.name)
            if effect.get("spells") == "choice":
                if not choice:
                    continue
                effect["spells"] = {"school": choice}
            found.append(effect)
    for trait in person.race.traits.all():
        found += [dict(e, source=trait.name) for e in trait.effects or () if e.get("target") in SPELL_TARGETS]
    for domain in Domain.objects.filter(slug__in=(entry or {}).get("domains") or ()):
        found += [dict(e, source=f"{domain.name} domain") for e in domain.effects or ()
                  if e.get("target") in SPELL_TARGETS]
    return found


def caster_of(person, spell, list_slug=None):
    """The caster dict of engine/spell_rolls.work_out, with "entry" (the
    spellcasting entry) besides; None if the person casts no spells. The
    person must be prepared (world/sheet.py prepare)."""
    entry = entry_for(person, list_slug)
    if entry is None:
        return None
    scores = scores_of(person)
    classes = classes_of(person)
    path = known_path(person.class_path, classes)
    return {
        "entry": entry, "caster_level": entry.get("caster_level") or None,
        "spell_level": spell_level(spell, entry),
        "ability_mod": modifier(scores[entry["ability"]]),
        "effects": spell_effects(person, entry), "bab": path_bab(path, classes),
        "str_mod": modifier(scores["str"]), "dex_mod": modifier(scores["dex"]),
        "size_mod": SIZE_MODIFIER.get(person.race.size, 0),
    }


def castable_spells(person, entry):
    """[(level, [Spell])] of the spells the entry can cast, up to the highest
    level with slots: the spells known (sorcerers, bards), the spellbook
    (wizards), else the whole class list with the domains' spells."""
    from rules.models import Spell

    highest = max((row["level"] for row in entry.get("per_day") or () if row.get("count") is not None), default=-1)
    own = entry.get("known") or entry.get("spellbook")
    spells = Spell.objects.filter(is_active=True).order_by("name")
    if own:
        spells = spells.filter(slug__in={slug for slugs in own.values() for slug in slugs})
    by_level = {}
    for spell in spells:
        level = spell_level(spell, entry)
        if level is not None and level <= highest:
            by_level.setdefault(level, []).append(spell)
    return sorted(by_level.items())
