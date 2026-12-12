"""The character sheet: hand edits and the rules checks on them.

A user may change anything on a sheet of their own settlement. What follows
from the rules is worked out again after an edit (recompute): class features,
spells per day and caster level. What the person chose (skills, feats,
spells, domains) stays as entered; where it breaks a rule, the sheet shows a
warning (sheet_warnings) instead of refusing the edit.
"""
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _lazy

from engine.abilities import ABILITIES, modifier
from engine.alignment import DEITY_BOUND_CLASSES, allowed_for, domain_allowed
from engine.effects import total_bonus
from engine.feats import REPEATABLE, Character, feat_effects, general_feat_levels, meets
from engine.spellcasting import caster_level, highest_castable, spells_per_day
from engine.character_sheet import build_sheet, spell_table
from engine.equipment import RACE_WEAPON_TRAITS, can_use_weapon, can_wear, entry_value_cp, is_good
from engine.wealth import format_cp
from engine.familiars import familiar_block, familiar_master
from engine.multiclass import class_totals, combined_grants, total_level
from engine.prestige import unmet
from rules.models import ClassType, Familiar, Feat, Item, PersonalItem, Spell

from .class_path import (
    class_skill_test,
    classes_of,
    known_path,
    path_bab,
    path_caster_level,
    path_casting,
    path_features,
    path_saves,
    path_skill_points,
    requirement_state,
    requirement_text,
)


def scores_of(person):
    return {ability: getattr(person, f"{ability}_score") for ability in ABILITIES}


def _casting_entry(cls, class_level, scores, extra=0):
    """The worked-out spellcasting of one class at a (spellcasting) class
    level, or None. extra: caster levels from a prestige class (hierophant)."""
    config = cls.spellcasting or {}
    progression = cls.progression or []
    if not config or not progression:
        return None
    row = progression[max(1, min(class_level, len(progression))) - 1]
    return {
        "list": config["list"], "style": config["style"], "kind": config["kind"],
        "ability": config["ability"], "caster_level": caster_level(class_level, config) + extra,
        "per_day": spells_per_day(row, scores[config["ability"]], config),
    }


def casting_entries(magic):
    """A person's spellcasting entries: the main one and the "more" of a
    character with more than one casting class."""
    magic = magic or {}
    return ([magic] if magic.get("list") else []) + list(magic.get("more") or ())


def recompute(person):
    """Work out the rules-derived parts of the sheet again (not saved here):
    class features and, for each class that casts spells, caster level and
    spells per day. The first spellcasting entry is the class with the most
    levels; the others are under "more"."""
    if person.character_class is None:
        person.class_features, person.spellcasting = [], {}
        return
    classes = classes_of(person)
    path = known_path(person.class_path, classes)
    person.class_features = path_features(path, classes)
    scores = scores_of(person)
    # The person's own choices stay while they keep the same spell list.
    old = {entry["list"]: entry for entry in casting_entries(person.spellcasting)}
    entries = []
    for cls, levels, extra in path_casting(path, classes):
        magic = _casting_entry(cls, levels, scores, extra)
        if magic is None:
            continue
        for key in ("known", "spellbook", "domains"):
            if old.get(magic["list"], {}).get(key):
                magic[key] = old[magic["list"]][key]
        entries.append(magic)
    person.spellcasting = dict(entries[0], **({"more": entries[1:]} if entries[1:] else {})) \
        if entries else {}


def prepare(person):
    """Ready a person for their sheet: details made if they were stored
    without (world/details.py), and the rules-derived parts worked out."""
    from .details import ensure_details
    from .relationships import ensure_relationships

    ensure_details(person)
    ensure_relationships(person)
    recompute(person)


def _expected_feats(person, race_effects, path=None, classes=None):
    """How many feats the rules give at this level: general feats, the human
    extra feat and the classes' bonus and granted feats."""
    if classes is None:
        classes = classes_of(person)
        path = known_path(person.class_path, classes)
    count = len(general_feat_levels(person.level))
    count += total_bonus(race_effects, "bonus_feats")
    grants = combined_grants(path, {slug: classes[slug].feat_grants for slug in class_totals(path)})
    count += sum(len(slugs) for level, slugs in (grants.get("granted") or {}).items()
                 if int(level) <= person.level)
    for bonus in grants.get("bonus", ()):
        count += sum(1 for level in bonus["levels"] if level <= person.level)
    for steps in (grants.get("styles") or {}).values():
        count += sum(1 for level in steps if int(level) <= person.level)
        break  # one combat style
    return count


def skill_budget(person, race_effects=None):
    """What a person's skill ranks cost (3.5): a class skill 1 point per rank,
    a cross-class skill 1 point per half rank; at most level + 3 ranks, half
    that cross-class. Classes that pick their class skills (the expert) count
    every skill as a class skill. A multiclass character's class skills are
    those of all their classes, and their skill points those of the class of
    each level. Returns a dict:
    class_skill and cost and limits ({skill: ...}), spent, available."""
    if race_effects is None:
        race_effects = [e for trait in person.race.traits.all() for e in trait.effects]
    classes = classes_of(person)
    path = known_path(person.class_path, classes)
    own_skill = class_skill_test(path, classes)
    cap = person.level + 3
    class_skill, cost, limits = {}, {}, {}
    for name, ranks in (person.skills or {}).items():
        own = own_skill(name)
        class_skill[name] = own
        cost[name] = ranks if own else ranks * 2
        limits[name] = cap if own else cap / 2
    available = sum(path_skill_points(
        path, classes, modifier(scores_of(person)["int"]),
        total_bonus(race_effects, "skill_points"))) if path else 0
    return {"class_skill": class_skill, "cost": cost, "limits": limits,
            "spent": sum(cost.values()), "available": available}


def sheet_warnings(person):
    """Rules problems on a sheet, as readable sentences (empty: all fine)."""
    cls = person.character_class
    if cls is not None and "per_day" not in (person.spellcasting or {}):
        recompute(person)  # spells per day are worked out, not stored
    if cls is None or not person.is_resident:
        return []
    warnings = []
    scores = scores_of(person)
    race_effects = [e for trait in person.race.traits.all() for e in trait.effects]
    classes = classes_of(person)
    path = known_path(person.class_path, classes)
    totals = class_totals(path)

    # Alignment: class rules, and one step from the deity for clerics and paladins.
    for slug in totals:
        each = classes[slug]
        if not person.alignment:
            break
        if each.allowed_alignments and person.alignment not in each.allowed_alignments:
            warnings.append(_("A %(cls)s cannot be %(alignment)s.") % {
                "cls": each.name, "alignment": person.get_alignment_display()})
        elif (slug in DEITY_BOUND_CLASSES and person.deity
              and person.alignment not in allowed_for(
                  each.allowed_alignments, person.deity.alignment, devout=True)):
            warnings.append(_("A %(cls)s's alignment must be within one step of their "
                              "deity's (%(deity)s).") % {
                "cls": each.name, "deity": person.deity.get_alignment_display()})

    for slug, levels in totals.items():
        progression = classes[slug].progression or []
        if progression and levels > len(progression):
            warnings.append(_("The %(cls)s class table goes up to level %(max)s.") % {
                "cls": classes[slug].name, "max": len(progression)})
    # Prestige classes: their requirements, checked against the person now.
    prestige = [slug for slug in totals if classes[slug].class_type == ClassType.PRESTIGE]
    if prestige:
        state = requirement_state(person, path, classes)
        for slug in prestige:
            missing = unmet(state, classes[slug].requirements or [],
                            classes[slug].allowed_alignments or ())
            if missing:
                warnings.append(_("%(cls)s needs: %(list)s.") % {
                    "cls": classes[slug].name,
                    "list": "; ".join(requirement_text(need) for need in missing)})
    if path and total_level(path) != person.level:
        warnings.append(_("The class levels add up to %(sum)s, not the character level %(level)s.")
                        % {"sum": total_level(path), "level": person.level})

    # Skills: ranks per skill and points spent.
    if person.skills:
        budget = skill_budget(person, race_effects)
        for name, ranks in person.skills.items():
            if ranks > budget["limits"][name]:
                warnings.append(_("%(skill)s: %(ranks)s ranks, at most %(limit)s at this level.")
                                % {"skill": name, "ranks": ranks, "limit": budget["limits"][name]})
        if budget["spent"] > budget["available"]:
            warnings.append(_("Skills: %(spent)s skill points spent, %(available)s available.")
                            % {"spent": budget["spent"], "available": budget["available"]})

    # Feats: known, prerequisites, repeats, number.
    feats = {feat.slug: feat for feat in Feat.objects.filter(
        slug__in={f["slug"] for f in person.feats})}
    character = Character(
        cls.slug, person.level, scores, path_bab(path, classes),
        person.skills or {}, path_caster_level(path, classes), set(), totals,
    )
    character.feats = [dict(f) for f in person.feats]
    seen = set()
    for feat in person.feats:
        rules = feats.get(feat["slug"])
        if rules is None:
            warnings.append(_("Unknown feat: %(slug)s.") % {"slug": feat["slug"]})
            continue
        if feat["slug"] in seen and feat["slug"] not in REPEATABLE:
            warnings.append(_("%(feat)s is taken twice.") % {"feat": rules.name})
        seen.add(feat["slug"])
        if feat.get("source") in ("class", "class bonus", "combat style"):
            continue  # granted by the class regardless of prerequisites
        checkable = [need for need in rules.prerequisites
                     if "text" not in need and "class_feature" not in need]
        if not meets(character, checkable, feat.get("choice")):
            warnings.append(_("%(feat)s: prerequisites not met (%(text)s).") % {
                "feat": rules.name, "text": rules.prerequisites_text or "—"})
    expected = _expected_feats(person, race_effects, path, classes)
    if len(person.feats) != expected:
        warnings.append(_("%(count)s feats; the rules give %(expected)s at this level.")
                        % {"count": len(person.feats), "expected": expected})

    # Spells: on the class list, castable, as many as the table allows.
    casting = {each.spellcasting["list"]: (each, levels)
               for each, levels, _extra in path_casting(path, classes)}
    for magic in casting_entries(person.spellcasting):
        if magic.get("list") in casting:
            warnings += _spell_warnings(person, magic, *casting[magic["list"]], scores)
    warnings += equipment_warnings(person)
    warnings += personality_warnings(person)
    return warnings


def personality_warnings(person):
    """On sheets edited by hand: a personality much rarer for the alignment,
    and relationships that break the rules of engine/relationships.py.
    Generated sheets keep those rules (an unusual type there is chance)."""
    from engine.personality import unusual
    from engine.relationships import CAPS, EXTRA, FEWEST

    from .models import Relationship
    from .relationships import society

    warnings = []
    if not person.edited:
        return warnings
    personality = person.personality
    if personality and person.alignment and unusual(personality.alignment_weights, person.alignment):
        warnings.append(_("%(type)s (%(name)s) is an unusual personality for someone %(alignment)s.") % {
            "type": personality.code, "name": personality.name, "alignment": person.get_alignment_display()})
    rows = list(person.relationships.select_related("other"))
    if not rows:
        return warnings
    if len(rows) > FEWEST + EXTRA:
        warnings.append(_("%(count)s relationships: at most %(most)s.") % {"count": len(rows),
                                                                             "most": FEWEST + EXTRA})
    found = society(person.settlement)
    immediate, _extended = found.family_circles(person.index)
    counts = {}
    for row in rows:
        other = row.other
        if other.index in immediate:
            warnings.append(_("%(name)s is immediate family, not a relationship.") % {"name": other.full_name})
        elif not found.people.get(other.index, {}).get("adult"):
            warnings.append(_("%(name)s is not a living adult inhabitant.") % {"name": other.full_name})
        key = (row.source, row.category)
        counts[key] = counts.get(key, 0) + 1
    labels, sources = dict(Relationship.Category.choices), dict(Relationship.Source.choices)
    for (source, category), count in sorted(counts.items()):
        if count > CAPS[category]:
            warnings.append(_("%(count)s %(category)s relationships through %(source)s: at most %(most)s.") % {
                "count": count, "category": str(labels[category]).lower(),
                "source": str(sources[source]).lower(), "most": CAPS[category]})
    return warnings


def _spell_warnings(person, magic, cls, class_level, scores):
    """Rules problems with the spells of one casting class."""
    warnings = []
    progression = cls.progression or []
    config = cls.spellcasting or {}
    list_name = magic.get("list")
    row = progression[max(1, min(class_level, len(progression))) - 1] if progression else {}
    score = scores.get(magic.get("ability", ""), 10)
    top = highest_castable(row, score) if row else -1
    chosen = {"known": magic.get("known") or {}, "spellbook": magic.get("spellbook") or {}}
    slugs = {s for book in chosen.values() for spells in book.values() for s in spells}
    spells = {spell.slug: spell for spell in Spell.objects.filter(slug__in=slugs)}
    for key, book in chosen.items():
        for level, picked in book.items():
            for slug in picked:
                spell = spells.get(slug)
                if spell is None:
                    warnings.append(_("Unknown spell: %(slug)s.") % {"slug": slug})
                elif spell.class_levels.get(list_name) != int(level):
                    warnings.append(_("%(spell)s is not a level %(level)s %(list)s spell.")
                                    % {"spell": spell.name, "level": level, "list": list_name})
                elif int(level) > top:
                    warnings.append(_("%(spell)s: level %(level)s spells cannot be cast yet.")
                                    % {"spell": spell.name, "level": level})
    known_table = dict(zip(row.get("spell_levels", ()), row.get("spells_known") or ()))
    for level, picked in chosen["known"].items():
        allowed = known_table.get(int(level)) or 0
        if len(picked) > allowed:
            warnings.append(_("%(count)s level %(level)s spells known; the table allows "
                              "%(allowed)s.") % {"count": len(picked), "level": level,
                                                 "allowed": allowed})
    domains = magic.get("domains") or []
    if config.get("domains"):
        if len(domains) != config["domains"]:
            warnings.append(_("%(count)s domains; a %(cls)s has %(expected)s.") % {
                "count": len(domains), "cls": cls.name, "expected": config["domains"]})
        deity_domains = (set(person.deity.domains.values_list("slug", flat=True))
                         if person.deity else set())
        for slug in domains:
            if person.deity and slug not in deity_domains:
                warnings.append(_("The %(domain)s domain is not one of %(deity)s's.")
                                % {"domain": slug, "deity": person.deity.name})
            if not domain_allowed(slug, person.alignment):
                warnings.append(_("The %(domain)s domain needs a matching alignment.")
                                % {"domain": slug})
    return warnings


def equipment_summary(person):
    """A person's equipment as rows with their value, and the money left.

    Returns {"rows": [{"item", "slug", "count", "masterwork", "value_cp"}],
    "total_cp", "coins_cp" (wealth not spent; below 0 if overspent),
    "personal": [{"item", "slug", "detail"}]}.
    """
    entries = person.equipment or []
    items = {item.slug: item for item in Item.objects.filter(slug__in={e["slug"] for e in entries})}
    rows, total = [], 0
    for entry in entries:
        item = items.get(entry["slug"])
        count = entry.get("count", 1)
        value = entry_value_cp(entry, item_info(item)) if item else 0
        total += value
        rows.append({"item": item, "slug": entry["slug"], "count": count,
                     "masterwork": bool(entry.get("masterwork")),
                     "enhancement": entry.get("enhancement") or 0, "value_cp": value,
                     "value": format_cp(value) if value else "—"})
    order = {category: n for n, category in enumerate(
        ["clothing", "weapon", "ammunition", "armor", "shield", "tool", "gear", "substance", "poison",
         "magic", "mount", "mount_gear", "transport"])}
    rows.sort(key=lambda row: (order.get(row["item"].category if row["item"] else "", 99),
                               row["item"].name if row["item"] else row["slug"]))
    personal_entries = person.personal_items or []
    personal = {item.slug: item for item in PersonalItem.objects.filter(
        slug__in={e["slug"] for e in personal_entries})}
    coins = (person.wealth_gp or 0) * 100 - total
    return {
        "rows": rows, "total_cp": total, "total": format_cp(total),
        "coins_cp": coins, "coins": format_cp(coins),
        "personal": [{"item": personal.get(e["slug"]), "slug": e["slug"], "detail": e.get("detail", "")}
                     for e in personal_entries],
    }


def equipment_warnings(person):
    """Rules problems with what a person owns."""
    warnings = []
    entries = person.equipment or []
    if not entries and not person.personal_items:
        return warnings
    items = {item.slug: item for item in Item.objects.filter(slug__in={e["slug"] for e in entries})}
    settings = (person.character_class.equipment or {}) if person.character_class else {}
    race_weapons = [weapon for trait in person.race.traits.all()
                    for weapon in RACE_WEAPON_TRAITS.get(trait.slug, ())]
    counts = {"armor": 0, "shield": 0}
    for entry in entries:
        item = items.get(entry["slug"])
        if item is None:
            warnings.append(_("Unknown item: %(slug)s.") % {"slug": entry["slug"]})
            continue
        info = {"name": item.name, "category": item.category, "cost_cp": item.cost_cp,
                "stats": item.stats or {}}
        if item.category in counts:
            counts[item.category] += entry.get("count", 1)
            if settings and not can_wear(info, settings):
                warnings.append(_("%(item)s: a %(cls)s is not proficient with it or may not wear it.")
                                % {"item": item.name, "cls": person.character_class.name})
        if item.category == "weapon" and settings and \
                not can_use_weapon(item.slug, info, settings, race_weapons):
            warnings.append(_("%(item)s: a %(cls)s is not proficient with it (-4 on attacks).")
                            % {"item": item.name, "cls": person.character_class.name})
        enhancement = entry.get("enhancement") or 0
        if enhancement and (item.category not in ("weapon", "armor", "shield") or not 1 <= enhancement <= 5):
            warnings.append(_("%(item)s: an enhancement bonus must be +1 to +5, on a weapon, armor or a shield.")
                            % {"item": item.name})
        if item.category == "poison" and is_good(person.alignment):
            warnings.append(_("%(item)s: a good person would not carry poison.") % {"item": item.name})
    rings = sum(entry.get("count", 1) for entry in entries
                if items.get(entry["slug"]) and items[entry["slug"]].group == "ring")
    if rings > 2:
        warnings.append(_("%(count)s magic rings: only two work at a time.") % {"count": rings})
    for category, label in (("armor", _("suits of armor")), ("shield", _("shields"))):
        if counts[category] > 1:
            warnings.append(_("%(count)s %(what)s: only one can be worn at a time.")
                            % {"count": counts[category], "what": label})
    summary = equipment_summary(person)
    if summary["coins_cp"] < 0:
        warnings.append(_("The equipment is worth %(total)s, more than the wealth of %(wealth)s gp.")
                        % {"total": summary["total"], "wealth": person.wealth_gp})
    return warnings



def item_info(item):
    """An Item as the plain dictionary the engine works with."""
    return {"name": item.name, "slug": item.slug, "category": item.category, "group": item.group,
            "stats": item.stats or {}, "weight_lb": item.weight_lb, "cost_cp": item.cost_cp}


# The familiar's special abilities by master level (engine/familiars.py
# FAMILIAR_ABILITIES): name and SRD text.
FAMILIAR_ABILITY_TEXT = {
    "alertness": (_lazy("Alertness (Ex)"), _lazy(
        "While the familiar is within arm's reach, the master gains the Alertness feat.")),
    "improved-evasion": (_lazy("Improved evasion (Ex)"), _lazy(
        "When subjected to an attack that normally allows a Reflex save for half damage, the familiar "
        "takes no damage on a success and half damage on a failure.")),
    "share-spells": (_lazy("Share spells"), _lazy(
        "Any spell the master casts on themselves can also affect the familiar if it is within 5 feet; "
        "the master may also cast a spell with a target of \"You\" on the familiar.")),
    "empathic-link": (_lazy("Empathic link (Su)"), _lazy(
        "The master has an empathic link with the familiar up to 1 mile away. They share emotions, "
        "but cannot see through each other's eyes.")),
    "deliver-touch-spells": (_lazy("Deliver touch spells (Su)"), _lazy(
        "The familiar can deliver touch spells for the master, who must be in contact with it when "
        "casting.")),
    "speak-with-master": (_lazy("Speak with master (Ex)"), _lazy(
        "The familiar and the master can talk as if they shared a language; others cannot understand "
        "them without magical help.")),
    "speak-with-animals": (_lazy("Speak with animals of its kind (Ex)"), _lazy(
        "The familiar can talk with animals of about the same kind as itself.")),
    "spell-resistance": (_lazy("Spell resistance (Ex)"), _lazy(
        "The familiar has spell resistance equal to the master's level + 5.")),
    "scry-on-familiar": (_lazy("Scry on familiar (Sp)"), _lazy(
        "Once per day the master may scry on the familiar, as the scrying spell.")),
}

FAMILIAR_FIELDS = (
    "name", "slug", "improved", "alignment", "size", "creature_type", "hit_dice", "initiative",
    "speed", "ac", "ac_text", "bab", "grapple", "attacks", "space_reach", "special_attacks",
    "special_qualities", "saves", "abilities", "skills", "feats", "special_abilities",
    "master_benefit", "description",
)


def familiar_fields(familiar):
    """A rules.Familiar as the dict engine/familiars.py works with."""
    return {name: getattr(familiar, name) for name in FAMILIAR_FIELDS}


def character_sheet(person):
    """Every number of the standard character sheet (engine/character_sheet.py),
    or None for a person without a class."""
    cls = person.character_class
    if cls is None or not person.is_resident:
        return None
    traits = list(person.race.traits.all())
    race_effects = [e for trait in traits for e in trait.effects]
    familiar = Familiar.objects.filter(slug=person.familiar).first() if person.familiar else None
    # The familiar's benefit to its master (a cat: +3 Move Silently).
    familiar_effects = list(familiar.master_effects or []) if familiar else []
    effects = race_effects + feat_effects(person.feats or []) + familiar_effects
    slugs = {e["slug"] for e in person.equipment or []} | {"unarmed-strike"}
    catalog = {item.slug: item_info(item) for item in Item.objects.filter(slug__in=slugs)}
    settings = cls.equipment or {}
    race_weapons = [w for trait in traits for w in RACE_WEAPON_TRAITS.get(trait.slug, ())]
    budget = skill_budget(person, race_effects)
    classes = classes_of(person)
    path = known_path(person.class_path, classes)
    summary_total = sum(entry_value_cp(e, catalog.get(e["slug"])) for e in person.equipment or [])
    sheet = build_sheet({
        "level": person.level, "class_slug": cls.slug,
        "bab": path_bab(path, classes),
        "saves": path_saves(path, classes),
        "scores": scores_of(person), "size": person.race.size, "base_speed": person.race.base_speed,
        "hit_points": person.hit_points, "effects": effects, "feats": person.feats or [],
        "proficient": (lambda slug, item: can_use_weapon(slug, item, settings, race_weapons))
        if settings else None,
        "armor_speed_unaffected": any(trait.slug == "dwarf-armor-speed" for trait in traits),
        "skills": person.skills or {},
        "class_skill": class_skill_test(path, classes),
        "equipment": person.equipment or [],
        "coins_cp": (person.wealth_gp or 0) * 100 - summary_total,
        "languages": person.languages or [], "spellcasting": person.spellcasting or {},
    }, catalog)
    sheet["skill_budget"] = budget
    # The spell tables of a multiclass person's other casting classes.
    sheet["more_spells"] = [spell_table(entry, sheet["mods"])
                            for entry in (person.spellcasting or {}).get("more", ())]
    if familiar:
        master = familiar_master(class_totals(path))
        sheet["familiar"] = familiar_block(familiar_fields(familiar), {
            "level": master[1] if master else person.level, "hp": sheet["hp"], "bab": sheet["bab"],
            "saves": {save["key"]: save["base"] for save in sheet["saves"]},
            "skills": person.skills or {},
        })
        sheet["familiar"]["familiar_abilities"] = [
            FAMILIAR_ABILITY_TEXT[key] for key in sheet["familiar"]["familiar_abilities"]]
    sheet["special_abilities"] = (
        [{"name": f["name"], "slug": f.get("slug", ""), "class_slug": f.get("class") or cls.slug,
          "source": (_("%(cls)s, level %(level)s") % {
              "cls": classes[f["class"]].name, "level": f.get("level", "?")}
              if len(path) > 1 and f.get("class") in classes
              else _("class, level %(level)s") % {"level": f.get("level", "?")})}
         for f in person.class_features or []]
        + [{"name": trait.name, "source": _("race"), "slug": ""} for trait in traits])
    return sheet
