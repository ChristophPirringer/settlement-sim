from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.utils.translation import gettext as _

from engine import progression
from engine.class_features import feature_key, link_feature
from engine.effects import describe_effect, summarize, target_label
from engine.spell_rolls import LEVEL_MOST, counted, work_out
from .models import (
    Role, RoleCategory,
    BusinessType, CharacterClass, ClassType, Deity, DeityRank, Domain, Feat, Item, ItemCategory, PersonalItem,
    Disease, Familiar, Guild, PersonalityType, PersonalItemCategory, Profession, Race, Resource, ResourceCategory, Spell,
)
from .spell_text import described
from .srd_text import default_linker


@login_required
def race_list(request):
    # Only active entries are shown. select_related("source") fetches each
    # race's source in the same database query instead of one query per race.
    races = Race.objects.filter(is_active=True).select_related("source")
    return render(request, "rules/race_list.html", {"races": races})


@login_required
def race_detail(request, slug):
    # get_object_or_404 returns the row, or shows a 404 page if there is none.
    # prefetch_related loads all traits in one extra query.
    race = get_object_or_404(
        Race.objects.prefetch_related("traits"), slug=slug, is_active=True
    )
    traits = list(race.traits.all())
    effects = [effect for trait in traits for effect in trait.effects]

    context = {
        "race": race,
        # Each trait with its effects as readable text.
        "trait_rows": [
            {"trait": trait, "effects": [describe_effect(e) for e in trait.effects]}
            for trait in traits
        ],
        # The combined bonuses: what always applies, and what applies extra in
        # some situations. Computed with the stacking rule (engine/effects.py).
        "bonus_rows": [
            {"label": target_label(target), "total": total, "extras": sorted(extras.items())}
            for target, (total, extras) in sorted(
                summarize(effects).items(), key=lambda item: target_label(item[0])
            )
        ],
        "palette": _palette_rows(race),
        "buildings": race.buildings.filter(is_active=True),
    }
    return render(request, "rules/race_detail.html", context)


def _palette_rows(race):
    """The race's colours for its page: (label, [(colour, word)]) per list
    that has any (engine/looks.py)."""
    from engine.looks import RACES, clean_palette

    if race.slug not in RACES:
        return []
    palette = clean_palette(race.palette, race.slug)[0]
    names = (("skin", _("Skin")), ("hair", _("Hair")), ("red_hair", _("Red hair")), ("light_eyes", _("Light eyes")),
             ("dark_eyes", _("Dark eyes")), ("special_eyes", _("Elven or rare eyes")), ("special_hair", _("Elven or rare hair")))
    return [(label, palette[key]) for key, label in names if palette[key]]


@login_required
def class_list(request):
    # One group per class type (NPC, PC, prestige), skipping empty groups.
    groups = []
    for value, label in ClassType.choices:
        classes = CharacterClass.objects.filter(class_type=value, is_active=True).select_related("source")
        if classes:
            groups.append((label, classes))
    return render(request, "rules/class_list.html", {"groups": groups})


@login_required
def class_detail(request, slug):
    cls = get_object_or_404(CharacterClass, slug=slug, is_active=True)
    casting = cls.spellcasting or {}
    progression_rows = {row["level"]: row for row in cls.progression or ()}

    # Which spell levels the table shows (0-9 for a wizard, 1-4 for a paladin).
    spell_levels = next(
        (row["spell_levels"] for row in progression_rows.values() if row.get("spell_levels")), []
    )
    extra_columns = next(
        (list(row["extra"]) for row in progression_rows.values() if row.get("extra")), []
    )
    known = any(row.get("spells_known") for row in progression_rows.values())

    # This is where the engine is used: the model stores labels such as
    # "medium", and the engine turns them into numbers for levels 1 to 20.
    rows = []
    for level in range(1, 21):
        data = progression_rows.get(level, {})
        rows.append({
            "level": level,
            "bab": attack_bonuses(progression.base_attack_bonus(level, cls.bab_progression)),
            "fort": progression.base_save(level, cls.fort_progression),
            "ref": progression.base_save(level, cls.ref_progression),
            "will": progression.base_save(level, cls.will_progression),
            "special": [
                {"name": entry, "anchor": link_feature(feature_key(entry), cls.features or [])}
                for entry in data.get("special", ())
            ],
            "extra": [data.get("extra", {}).get(column, "") for column in extra_columns],
            "per_day": _counts(data.get("spells_per_day"), len(spell_levels)),
            "known": _counts(data.get("spells_known"), len(spell_levels)) if known else [],
        })

    context = {
        "cls": cls,
        "rows": rows,
        "spell_levels": spell_levels,
        "extra_columns": extra_columns,
        "known": known,
        "casting": casting,
        "domain_slots": casting.get("domain_slots"),
        "bonus_feats": _bonus_feat_groups(cls.feat_grants or {}),
        "srd_linker": default_linker().for_page(request.path),
    }
    return render(request, "rules/class_detail.html", context)


def attack_bonuses(bab):
    """Base attack +11 is written "+11/+6/+1": one more attack per 5 points."""
    return "/".join(f"+{value}" for value in range(bab, 0, -5)) if bab > 0 else "+0"


def _counts(values, length):
    """Spells per day or known for one level: "—" where the level has none yet."""
    values = list(values or [])[:length]
    values += [None] * (length - len(values))
    return ["—" if value is None else value for value in values]


def _bonus_feat_groups(grants):
    """The feats a class grants or lets its members choose, for the class page."""
    feats = {feat.slug: feat for feat in Feat.objects.filter(is_active=True)}
    groups = []
    for level, slugs in sorted((grants.get("granted") or {}).items(), key=lambda i: int(i[0])):
        groups.append({"label": _("Granted at level %(level)s") % {"level": level},
                       "feats": [feats[s] for s in slugs if s in feats]})
    for bonus in grants.get("bonus", ()):
        levels = ", ".join(str(level) for level in bonus["levels"])
        if bonus.get("options"):
            choices = [feats[s] for s in bonus["options"] if s in feats]
        elif bonus.get("from") == "fighter":
            choices = [f for f in feats.values() if f.fighter_bonus]
        elif bonus.get("from") == "wizard":
            choices = [f for f in feats.values()
                       if {"Metamagic", "Item Creation"} & set(f.types)
                       or f.slug == "spell-mastery"]
        else:
            choices = []
        groups.append({"label": _("Bonus feat at level %(levels)s, one of") % {"levels": levels},
                       "feats": sorted(choices, key=lambda f: f.name)})
    for style, steps in sorted((grants.get("styles") or {}).items()):
        groups.append({
            "label": _("Combat style: %(style)s") % {"style": style.replace("-", " ")},
            "feats": [feats[s] for _level, s in sorted(steps.items(), key=lambda i: int(i[0]))
                      if s in feats],
        })
    return groups


@login_required
def class_spells(request, slug):
    """A class's spell list, one section per spell level."""
    cls = get_object_or_404(CharacterClass, slug=slug, is_active=True)
    list_name = (cls.spellcasting or {}).get("list")
    if not list_name:
        raise Http404("This class casts no spells.")
    by_level = {}
    for spell in Spell.objects.filter(is_active=True, class_levels__has_key=list_name):
        by_level.setdefault(spell.class_levels[list_name], []).append(spell)
    levels = [(level, by_level[level]) for level in sorted(by_level)]
    return render(request, "rules/class_spells.html", {"cls": cls, "levels": levels})


# Short names for the spell levels column, as in the SRD ("Sor/Wiz 3").
CLASS_ABBREVIATIONS = {
    "adept": "Adp", "bard": "Brd", "cleric": "Clr", "druid": "Drd", "paladin": "Pal",
    "ranger": "Rgr", "sorcerer": "Sor", "wizard": "Wiz",
}


def spell_levels_label(spell):
    """"Sor/Wiz 3, Fire 3" from a spell's class and domain levels."""
    levels = dict(spell.class_levels)
    parts = []
    if "sorcerer" in levels and levels.get("sorcerer") == levels.get("wizard"):
        parts.append(f"Sor/Wiz {levels.pop('sorcerer')}")
        levels.pop("wizard")
    parts += [f"{CLASS_ABBREVIATIONS.get(c, c.title())} {lvl}" for c, lvl in sorted(levels.items())]
    parts += [f"{d.replace('-', ' ').title()} {lvl}" for d, lvl in sorted(spell.domain_levels.items())]
    return ", ".join(parts)


@login_required
def spell_list(request):
    """All spells; can be narrowed to a class list, a spell level, a school or a name."""
    spells = Spell.objects.filter(is_active=True).select_related("source")
    lists = sorted({c for row in spells.values_list("class_levels", flat=True) for c in row})
    schools = sorted(set(spells.values_list("school", flat=True)))
    chosen_list = request.GET.get("list", "")
    chosen_school = request.GET.get("school", "")
    chosen_level = request.GET.get("level", "")
    query = request.GET.get("q", "").strip()
    if chosen_school in schools:
        spells = spells.filter(school=chosen_school)
    if query:
        spells = spells.filter(name__icontains=query)
    rows = []
    for spell in spells:
        if chosen_list in lists:
            level = spell.class_levels.get(chosen_list)
            if level is None or (chosen_level.isdigit() and level != int(chosen_level)):
                continue
        elif chosen_level.isdigit():
            if int(chosen_level) not in spell.class_levels.values():
                continue
        rows.append({"spell": spell, "levels": spell_levels_label(spell)})
    context = {
        "rows": rows,
        "lists": lists,
        "schools": schools,
        "spell_level_choices": range(10),
        "chosen": {"list": chosen_list, "school": chosen_school,
                   "level": chosen_level, "q": query},
    }
    return render(request, "rules/spell_list.html", context)


@login_required
def spell_detail(request, slug):
    """A spell. ?level=N works it out for a caster of that level (range,
    duration, the dice that grow with the level)."""
    spell = get_object_or_404(Spell, slug=slug, is_active=True)
    try:
        level = max(1, min(LEVEL_MOST, int(request.GET.get("level") or 0))) if request.GET.get("level") else None
    except ValueError:
        level = None
    context = spell_context(request, spell, {"caster_level": level})
    context["level_box"] = {"value": level or ""}
    return render(request, "rules/spell_detail.html", context)


def spell_facts(spell):
    """The spell as engine/spell_rolls.work_out reads it."""
    return {key: getattr(spell, key) for key in (
        "school", "subschool", "descriptors", "range", "duration", "aim", "saving_throw", "spell_resistance",
        "description", "rolls")}


def spell_context(request, spell, caster):
    """What the spell page shows; caster: see engine/spell_rolls.work_out."""
    classes = {
        (c.spellcasting or {}).get("list"): c
        for c in CharacterClass.objects.filter(is_active=True) if c.spellcasting
    }
    domains = {d.slug: d for d in Domain.objects.filter(slug__in=list(spell.domain_levels))}
    linker = default_linker().for_page(request.path)
    worked = work_out(spell_facts(spell), caster)
    return {
        "spell": spell,
        "class_levels": [
            {"cls": classes.get(name), "name": name.title(), "level": level}
            for name, level in sorted(spell.class_levels.items())
        ],
        "domain_levels": [
            {"domain": domains.get(slug), "name": slug.replace("-", " ").title(), "level": level}
            for slug, level in sorted(spell.domain_levels.items())
        ],
        "srd_linker": linker,
        "worked": worked,
        "description": described(spell, worked["rolls"], linker, spell.name),
        "applied": [{"source": effect.get("source", ""), "text": describe_effect(effect)}
                    for effect in counted(caster.get("effects"), spell_facts(spell))],
    }


@login_required
def feat_list(request):
    feats = Feat.objects.filter(is_active=True).select_related("source")
    types = sorted({t for row in feats.values_list("types", flat=True) for t in row})
    chosen = request.GET.get("type", "")
    if chosen == "fighter":
        feats = [feat for feat in feats if feat.fighter_bonus]
    elif chosen in types:
        feats = [feat for feat in feats if chosen in feat.types]
    context = {
        "feats": feats,
        "types": types,
        "chosen": chosen,
        "srd_linker": default_linker(),
    }
    return render(request, "rules/feat_list.html", context)


@login_required
def item_list(request):
    """All equipment, one table per category; ?category= shows one."""
    items = Item.objects.filter(is_active=True).select_related("source")
    chosen = request.GET.get("category", "")
    if chosen in ItemCategory.values:
        items = items.filter(category=chosen)
    else:
        chosen = ""
    by_category = {}
    for item in items:
        by_category.setdefault(item.category, []).append(item)
    sections = [(value, label, by_category[value])
                for value, label in ItemCategory.choices if value in by_category]
    return render(request, "rules/item_list.html", {
        "sections": sections, "categories": ItemCategory.choices, "chosen": chosen,
    })


@login_required
def personal_item_list(request):
    """Personal items (no price) by category, with who can have them."""
    items = PersonalItem.objects.filter(is_active=True).select_related("source")
    by_category = {}
    for item in items:
        item.who = [f"{key.replace('_', ' ')}: " + (", ".join(map(str, value)) if isinstance(value, list)
                                                    else str(value).lower())
                    for key, value in (item.conditions or {}).items()]
        by_category.setdefault(item.category, []).append(item)
    sections = [(label, by_category[value])
                for value, label in PersonalItemCategory.choices if value in by_category]
    return render(request, "rules/personal_item_list.html", {"sections": sections})


@login_required
def item_detail(request, slug):
    item = get_object_or_404(Item, slug=slug, is_active=True)
    used_with = Item.objects.filter(slug__in=item.stats.get("used_with") or ())
    ammunition = [other for other in Item.objects.filter(category="ammunition", is_active=True)
                  if item.slug in (other.stats.get("used_with") or ())]
    return render(request, "rules/item_detail.html", {
        "item": item, "used_with": used_with, "ammunition": ammunition,
        "srd_linker": default_linker().for_page(request.path),
    })


@login_required
def feat_detail(request, slug):
    feat = get_object_or_404(Feat, slug=slug, is_active=True)
    # The feats that need this one: they lead on from it.
    leads_to = [
        other for other in Feat.objects.filter(is_active=True)
        if any(p.get("feat") == feat.slug for p in other.prerequisites)
    ]
    granted_by = [
        cls for cls in CharacterClass.objects.filter(is_active=True)
        if _class_grants(cls.feat_grants or {}, feat)
    ]
    context = {
        "feat": feat,
        "leads_to": leads_to,
        "granted_by": granted_by,
        "srd_linker": default_linker().for_page(request.path),
    }
    return render(request, "rules/feat_detail.html", context)


def _class_grants(grants, feat):
    """Whether a class grants this feat or offers it as a bonus feat."""
    if any(feat.slug in slugs for slugs in (grants.get("granted") or {}).values()):
        return True
    for bonus in grants.get("bonus", ()):
        if feat.slug in bonus.get("options", ()):
            return True
        if bonus.get("from") == "fighter" and feat.fighter_bonus:
            return True
        if bonus.get("from") == "wizard" and (
                {"Metamagic", "Item Creation"} & set(feat.types) or feat.slug == "spell-mastery"):
            return True
    return any(feat.slug in steps.values() for steps in (grants.get("styles") or {}).values())


@login_required
def domain_list(request):
    domains = Domain.objects.filter(is_active=True).select_related("source").prefetch_related("deities")
    return render(request, "rules/domain_list.html", {
        "domains": domains, "srd_linker": default_linker(),
    })


@login_required
def domain_detail(request, slug):
    domain = get_object_or_404(Domain, slug=slug, is_active=True)
    spells = sorted(
        Spell.objects.filter(is_active=True, domain_levels__has_key=domain.slug),
        key=lambda spell: spell.domain_levels[domain.slug],
    )
    context = {
        "domain": domain,
        "spells": [(spell.domain_levels[domain.slug], spell) for spell in spells],
        "deities": domain.deities.filter(is_active=True),
        "srd_linker": default_linker().for_page(request.path),
    }
    return render(request, "rules/domain_detail.html", context)


def license_page(request):
    """The Open Game License the SRD material is used under. Open to everyone."""
    text = (settings.BASE_DIR / "rules" / "data" / "srd" / "ogl.md").read_text(encoding="utf-8")
    return render(request, "rules/license.html", {"text": text})


@login_required
def deity_list(request):
    # One group per rank (greater, intermediate, ...), skipping empty groups.
    # prefetch_related loads all domain links in one extra query, instead
    # of one query per deity when the template lists each deity's domains.
    groups = []
    for value, label in DeityRank.choices:
        deities = (
            Deity.objects.filter(rank=value, is_active=True)
            .select_related("source")
            .prefetch_related("domains")
        )
        if deities:
            groups.append((label, deities))
    return render(request, "rules/deity_list.html", {"groups": groups})


@login_required
def deity_detail(request, slug):
    deity = get_object_or_404(
        Deity.objects.select_related("source").prefetch_related("domains"),
        slug=slug,
        is_active=True,
    )
    return render(request, "rules/deity_detail.html", {"deity": deity})

@login_required
def business_list(request):
    """The kinds of business, in two groups: trades and holy sites."""
    types = BusinessType.objects.filter(is_active=True).select_related("source", "owner_profession")
    groups = [(_("Trades and services"), [t for t in types if not t.holy_site]),
              (_("Holy sites"), [t for t in types if t.holy_site])]
    return render(request, "rules/business_list.html", {"groups": groups})


@login_required
def business_detail(request, slug):
    business_type = get_object_or_404(
        BusinessType.objects.select_related("source", "owner_profession", "race")
        .prefetch_related("professions"),
        slug=slug, is_active=True)
    from engine.stock import TIERS
    from engine.wealth import format_cp
    labels = {"poor": _("Plain"), "average": _("Good"), "rich": _("Fine")}
    kinds = {"goods": _("goods"), "menu": _("food and drink"), "magic": _("magic"), "service": _("service"),
             "fee": _("fee"), "event": _("show or bout")}
    fixed = [e for e in business_type.stock or [] if "name" in e]
    stage_names = {n: stage["name"] for n, stage in enumerate(business_type.stages or [], 1) if n > 1}
    tiers = [(labels[tier], [dict(e, price=format_cp(e["price_cp"]) if e["price_cp"] else _("on request"),
                                 stage_name=stage_names.get(e.get("stage"), ""),
                                 kind_label=kinds.get(e["kind"], e["kind"]) if not e.get("from") else
                                 _("%(kind)s, from %(size)s") % {"kind": kinds.get(e["kind"], e["kind"]),
                                                                 "size": _(e["from"])})
                             for e in fixed if e["tier"] == tier]) for tier in TIERS]
    names = dict(Item.objects.values_list("slug", "name"))
    draws = []
    for entry in business_type.stock or []:
        if "items" in entry:
            what = ", ".join(names.get(slug, slug) for slug in entry["items"])
        elif "spells" in entry:
            spells = dict(Spell.objects.filter(slug__in=entry["spells"]).values_list("slug", "name"))
            what = _("spells for hire, if someone here can cast them: %(spells)s") % {
                "spells": ", ".join(spells.get(slug, slug) for slug in entry["spells"])}
        elif "pool" in entry:
            what = _("SRD %(category)s: %(group)s") % entry["pool"]
        else:
            continue
        low, high = entry["count"]
        draws.append({"what": what, "count": str(low) if low == high else f"{low}\u2013{high}",
                      "masterwork": entry.get("masterwork", 0),
                      "quality": (entry.get("quality") or {}).get("name", "").replace("{item}", "\u2026"),
                      "stage_name": stage_names.get(entry.get("stage"), "")})
    return render(request, "rules/business_detail.html", {
        "business_type": business_type, "stock_tiers": [t for t in tiers if t[1]], "stock_draws": draws})


def _role_stops():
    """{role slug: where its successor takes over} for the active roles."""
    from engine.roles import successor_stops
    return successor_stops([{"slug": r.slug, "seats": r.seats, "successor": r.successor}
                            for r in Role.objects.filter(is_active=True)])


def _seat_columns(role, stops):
    """The role's seats for each size, smallest first: [(size name, "1-3" or
    "", carried)]. Roles are cumulative (engine.roles.effective_seats):
    carried marks seats taken over from a smaller size rather than listed."""
    from engine.roles import SIZES, effective_seats
    cells = []
    for name, key in SIZES.items():
        span = effective_seats(role.seats, key, stops.get(role.slug))
        if not span:
            cells.append((name, "", False))
            continue
        low, high, carried = span
        cells.append((name, str(low) if low == high else f"{low}\u2013{high}", carried))
    return cells


@login_required
def role_list(request):
    """The settlement roles catalogue: every role and its seats per size."""
    from engine.roles import SIZES
    labels = dict(RoleCategory.choices)
    roles = Role.objects.filter(is_active=True).order_by("importance", "name")
    stops = _role_stops()
    sections = []
    for key in RoleCategory.values:
        rows = [(role, _seat_columns(role, stops)) for role in roles if role.category == key]
        if rows:
            sections.append((labels[key], rows))
    return render(request, "rules/role_list.html", {"sections": sections, "sizes": list(SIZES)})


@login_required
def role_detail(request, slug):
    role = get_object_or_404(Role, slug=slug, is_active=True)
    classes = {c.slug: c for c in CharacterClass.objects.all()}
    professions = {p.slug: p.name for p in Profession.objects.filter(slug__in=role.professions or [])}
    businesses = {b.slug: b for b in BusinessType.objects.filter(slug__in=role.businesses or [])}
    return render(request, "rules/role_detail.html", {
        "role": role, "seats": [cell for cell in _seat_columns(role, _role_stops()) if cell[1]],
        "successor": Role.objects.filter(slug=role.successor, is_active=True).first() if role.successor else None,
        "npc_classes": [classes[s] for s in role.npc_classes or () if s in classes],
        "pc_classes": [classes[s] for s in role.pc_classes or () if s in classes],
        "professions": [professions.get(s, s) for s in role.professions or ()],
        "businesses": [businesses[s] for s in role.businesses or () if s in businesses],
        "rules": [describe_role_rule(rule) for rule in role.rules or ()],
    })


def describe_role_rule(rule):
    if rule.get("parameter"):
        return _("more likely the higher the %(slider)s slider (\u00d7%(strength)s at 100)") % {
            "slider": rule["parameter"].replace("_", " "), "strength": rule.get("strength", 1)}
    if rule.get("boost_tag"):
        return _("\u00d7%(strength)s with the tag %(tag)s") % {"tag": rule["boost_tag"],
                                                              "strength": rule.get("strength", 1)}
    if rule.get("requires_tag"):
        return _("only with the tag %(tag)s") % {"tag": rule["requires_tag"]}
    return _("never with the tag %(tag)s") % {"tag": rule.get("forbids_tag", "")}


def _resource_view(resource, tag_labels, business_names):
    """Labels for a resource's lists, for the catalogue pages."""
    resource.terrain_labels = [tag_labels.get(t, t) for t in resource.terrains]
    resource.climate_labels = [tag_labels.get(c, c) for c in resource.climates]
    resource.producer_names = [(s, business_names.get(s, s)) for s in resource.producers]
    resource.user_names = [(s, business_names.get(s, s)) for s in resource.users]
    return resource


@login_required
def resource_list(request):
    """Local resources by category, with where they are found."""
    from engine.parameters import TAGS

    names = dict(BusinessType.objects.values_list("slug", "name"))
    by_category = {}
    for resource in Resource.objects.filter(is_active=True).select_related("source"):
        by_category.setdefault(resource.category, []).append(_resource_view(resource, TAGS, names))
    sections = [(label, by_category[value])
                for value, label in ResourceCategory.choices if value in by_category]
    return render(request, "rules/resource_list.html", {"sections": sections})


@login_required
def resource_detail(request, slug):
    from engine.parameters import TAGS

    resource = get_object_or_404(Resource, slug=slug, is_active=True)
    names = dict(BusinessType.objects.values_list("slug", "name"))
    return render(request, "rules/resource_detail.html",
                  {"resource": _resource_view(resource, TAGS, names)})


@login_required
def guild_list(request):
    """The guilds, their trades and how many businesses they need."""
    from engine.guilds import MIN_SIZE

    names = dict(BusinessType.objects.values_list("slug", "name"))
    guilds = list(Guild.objects.filter(is_active=True).select_related("source"))
    for guild in guilds:
        guild.business_names = [(slug, names.get(slug, slug)) for slug in guild.businesses]
    return render(request, "rules/guild_list.html", {"guilds": guilds, "min_size": MIN_SIZE})


@login_required
def personality_list(request):
    """The sixteen personality types and how they lean on alignment."""
    from engine.personality import alignment_fit

    alignments = ["LG", "NG", "CG", "LN", "N", "CN", "LE", "NE", "CE"]
    types = list(PersonalityType.objects.filter(is_active=True).select_related("source"))
    for entry in types:
        entry.fits = [round(alignment_fit(entry.alignment_weights, a), 2) for a in alignments]
    return render(request, "rules/personality_list.html", {"types": types, "alignments": alignments})


@login_required
def disease_list(request):
    """The diseases of the rules, and the user's own (world.OwnDisease)."""
    return render(request, "rules/disease_list.html", {
        "diseases": Disease.objects.filter(is_active=True).select_related("source"),
        "own": request.user.owndiseases.all()})


@login_required
def familiar_list(request):
    """The familiars with their stat blocks, standard ones first."""
    from engine.familiars import FAMILIAR_CHANCE, MASTER_LEVEL

    familiars = list(Familiar.objects.filter(is_active=True).select_related("source")
                     .order_by("improved", "arcane_level", "name"))
    return render(request, "rules/familiar_list.html", {
        "familiars": familiars,
        "masters": [(slug, level, round(FAMILIAR_CHANCE.get(slug, 0) * 100))
                    for slug, level in MASTER_LEVEL.items()],
    })


def _district_type_view(district_type):
    """Labels for a district type's lists, for the catalogue pages."""
    from rules.models import TradeGroup
    from world.models import District

    groups = dict(TradeGroup.choices)
    district_type.ring_labels = [District.RING_NAMES.get(r, r) for r in district_type.rings]
    district_type.trade_labels = [(groups.get(g, g), w) for g, w in
                                  sorted((district_type.trades or {}).items(), key=lambda item: (-item[1], item[0]))
                                  if w > 0]
    district_type.rule_texts = [describe_role_rule({
        key: getattr(rule, key) for key in ("requires_tag", "forbids_tag", "boost_tag", "parameter", "strength")
        if getattr(rule, key)}) for rule in district_type.weight_rules.all()]
    return district_type


@login_required
def district_type_list(request):
    """The kinds of district a settlement from small town up is divided into."""
    from rules.models import DistrictType

    types = [_district_type_view(t) for t in DistrictType.objects.filter(is_active=True)
             .select_related("source").prefetch_related("weight_rules")]
    return render(request, "rules/district_type_list.html", {"types": types})


@login_required
def district_type_detail(request, slug):
    from rules.models import DistrictType, TradeGroup

    district_type = _district_type_view(get_object_or_404(
        DistrictType.objects.select_related("source").prefetch_related("weight_rules"), slug=slug, is_active=True))
    # The business types it draws most, by trade group.
    drawn = [(label, list(BusinessType.objects.filter(is_active=True, trade_group=group).order_by("name")))
             for group, label in TradeGroup.choices if (district_type.trades or {}).get(group, 0) > 0]
    return render(request, "rules/district_type_detail.html", {"district_type": district_type, "drawn": drawn})
