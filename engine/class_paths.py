"""Planning a person's class path (generation step 4b). Pure Python, no Django.

Every person starts with the class and character level generation gave
them (the DMG class quotas and level counts stay exact). Some of them then
take levels in a second base class or in a prestige class:

- Prestige class: the chance grows with level, settlement size and trade
  access (new teachers and ideas). A target is drawn among the prestige
  classes the person could reach (race, alignment, the classes they can
  combine), weighted by the class's weight in this settlement. The path is
  planned backwards from the target's requirements (engine/prestige.py):
  the earliest character level at which the starting class, maybe with a
  second base class, can meet them, plus a little noise. Then levels in the
  prestige class up to its maximum, then back to the starting class (or,
  rarely, into a second prestige class).
- Second base class: a smaller chance, also growing with level; the class
  is drawn from the starting class's multiclass affinities
  (CharacterClass.next_classes).
- NPC classes do both rarely (NPC_FACTOR).
SRD restrictions: a paladin or monk who leaves the class never returns to
it (NO_RETURN), and every class on the path must allow the person's
alignment (the alignment is chosen later within all of them).

What the target needs is returned as a plan (needs): skills to raise, feats
to take, spells to learn, a language and minimum ability scores. The
generator steers skills, feats, spells and abilities toward it, and checks
the result; a person who still misses a requirement keeps the levels in
their base classes instead.

PROVISIONAL numbers (my assumptions): change them here.
"""
import math

from .multiclass import class_totals, total_level
from .prestige import casting_levels
from .progression import base_attack_bonus
from .skills import SUBJECT_SKILLS

# The chance that a person of a PC class at this level has a prestige class,
# before size and trade: 0 below 5th level, then rising.
PRESTIGE_START = 5
PRESTIGE_PER_LEVEL = 0.06
PRESTIGE_MAX = 0.7
# The chance of a second base class: 3% plus 1.5% per level, at most 35%.
MULTICLASS_BASE = 0.03
MULTICLASS_PER_LEVEL = 0.015
MULTICLASS_MAX = 0.35
NPC_FACTOR = 0.15
# Settlement size (DMG category, thorp to metropolis) and trade access.
SIZE_FACTOR = (0.4, 0.55, 0.7, 0.85, 1.0, 1.2, 1.4, 1.6)


def trade_factor(trade_access):
    """0.5 for no trade access, 1 for the default 50, 1.5 for 100."""
    return 0.5 + (trade_access or 0) / 100


# Levels after the earliest entry: 0, 1 or 2 more.
ENTRY_NOISE = (0.55, 0.3, 0.15)
# After a prestige class ends: the chance to try a second one.
SECOND_PRESTIGE = 0.25
# A second base class takes 1 to this share of the levels.
SECOND_CLASS_SHARE = 0.4
# Paladins and monks who leave their class do not return (SRD).
NO_RETURN = frozenset({"paladin", "monk"})
# Weight of planning without a second base class (vs. next_classes weights).
SINGLE_CLASS_WEIGHT = 3.0
# Each extra level of delay halves an option's weight.
DELAY_FACTOR = 0.5
# Share of the skill points a plan may spend on required ranks.
SKILL_POINT_SHARE = 0.75


def prestige_chance(level, class_type, size_index, trade_access):
    if level < PRESTIGE_START:
        return 0.0
    chance = min(PRESTIGE_MAX, PRESTIGE_PER_LEVEL * (level - PRESTIGE_START + 1))
    chance *= SIZE_FACTOR[min(size_index, len(SIZE_FACTOR) - 1)] * trade_factor(trade_access)
    if class_type == "npc":
        chance *= NPC_FACTOR
    return min(PRESTIGE_MAX, chance)


def multiclass_chance(level, class_type, size_index, trade_access):
    if level < 2:
        return 0.0
    chance = min(MULTICLASS_MAX, MULTICLASS_BASE + MULTICLASS_PER_LEVEL * level)
    chance *= math.sqrt(SIZE_FACTOR[min(size_index, len(SIZE_FACTOR) - 1)] * trade_factor(trade_access))
    if class_type == "npc":
        chance *= NPC_FACTOR
    return min(MULTICLASS_MAX, chance)


class ClassInfo:
    """What the planner needs to know of one class (built from the rules).

    slug, type ("pc", "npc", "prestige"), bab (progression), skills (class
    skills), free (skills an expert picks), points (skill points per level),
    casting (config or None), rows (progression), allowed (alignments),
    martial (proficient with all martial weapons), requirements, max_level,
    fighter_bonus (character... class levels giving a fighter bonus feat),
    sneak ({class level: sneak attack dice}), next (multiclass affinities),
    weight (prestige weight in this settlement), priority (abilities).
    """

    def __init__(self, **fields):
        self.__dict__.update(fields)


def first_spell_level_at(info, spell_level):
    """The lowest class level at which a class casts spells of this level,
    or None. A 0 in the table counts (bonus spells from a good ability)."""
    if not info.casting:
        return None
    for row in info.rows:
        for level, count in zip(row.get("spell_levels", ()), row.get("spells_per_day", ())):
            if level == spell_level and count is not None:
                return row["level"]
    return None


def highest_spell_level(info, class_level):
    """The highest spell level a class has at this class level (-1: none)."""
    if not info.casting or not info.rows:
        return -1
    row = info.rows[min(class_level, len(info.rows)) - 1]
    return max((level for level, count in zip(row.get("spell_levels", ()), row.get("spells_per_day", ()))
                if count is not None), default=-1)


def feat_chain(slug, feats):
    """A feat and the feats it needs, those first: ["power-attack", "cleave"]."""
    order = []

    def add(name):
        for need in (feats.get(name) or {}).get("prerequisites", ()):
            if "feat" in need and need["feat"] not in order:
                add(need["feat"])
        if name not in order:
            order.append(name)

    add(slug)
    return order


def ability_needs(slugs, feats):
    """{ability: minimum score} the feats ask for."""
    needs = {}
    for slug in slugs:
        for need in (feats.get(slug) or {}).get("prerequisites", ()):
            if "ability" in need:
                needs[need["ability"]] = max(needs.get(need["ability"], 0), need["minimum"])
    return needs


def check(path, target, classes, race, alignments, feats, spell_lists, rng=None):
    """Whether a person with this class path (before the target) could meet
    the target's requirements at the end of it. Returns the needs (a dict,
    see the module docstring) or None.

    alignments: the alignments still open to the person (a set).
    spell_lists: {list: {spell slug: (level, school)}}.
    rng: picks the subjects of skills such as "Knowledge (any two)";
    without one the first in alphabetical order are taken.
    """
    info = classes[target]
    totals = class_totals(path)
    level = total_level(path)
    open_alignments = set(alignments)
    for slug in [*totals, target]:
        if classes[slug].allowed:
            open_alignments &= set(classes[slug].allowed)
    if not open_alignments:
        return None
    needs = {"skills": {}, "feats": [], "spells": [], "language": None, "abilities": {},
             "alignments": sorted(open_alignments)}
    in_class = set()
    free = 0
    for slug in totals:
        in_class |= set(classes[slug].skills)
        free = max(free, classes[slug].free or 0)
    casting = casting_levels(totals, {slug: classes[slug].casting for slug in totals},
                             {slug: classes[slug].rows for slug in totals})
    casters = [(classes[slug], level_) for slug, (level_, _extra) in casting.items()]

    for need in info.requirements:
        if "race" in need:
            if race not in need["race"]:
                return None
        elif "base_attack" in need:
            bab = sum(base_attack_bonus(levels, classes[slug].bab) for slug, levels in totals.items())
            if bab < need["base_attack"]:
                return None
        elif "skill" in need:
            names = _skill_names(need, in_class, rng)
            for name in names:
                own = free or name in in_class or name.split(" (")[0] in in_class
                cap = level + 3 if own else (level + 3) / 2
                if cap < need["ranks"]:
                    return None
                needs["skills"][name] = max(needs["skills"].get(name, 0), need["ranks"])
        elif "feat" in need:
            for _ in range(need.get("count", 1)):
                needs["feats"].append({"slug": need["feat"], "choice": _feat_choice(need, needs, rng)})
        elif "feat_type" in need:
            top_caster = max((level_ for _cls, level_ in casters if not _cls.casting.get("caster_level_ratio")),
                             default=0)
            options = sorted(slug for slug, feat in feats.items()
                             if set(feat.get("types") or ()) & set(need["feat_type"])
                             and all(("ability" in p or "feat" in p
                                      or ("caster_level" in p and p["caster_level"] <= top_caster))
                                     for p in feat.get("prerequisites", ())))
            picked = [f["slug"] for f in needs["feats"]]
            for _ in range(need.get("count", 1)):
                pool = [slug for slug in options if slug not in picked] or options
                choice = (rng.choice(pool) if rng else pool[0]) if pool else None
                if choice is None:
                    return None
                picked.append(choice)
                needs["feats"].append({"slug": choice, "choice": None})
        elif "casts" in need:
            if not any(cls.casting.get("kind") == need["casts"]
                       and (not need.get("style") or cls.casting.get("style") == need["style"])
                       and highest_spell_level(cls, levels) >= need["spell_level"]
                       for cls, levels in casters):
                return None
            needs["abilities"][_casting_ability(casters, need)] = max(
                needs["abilities"].get(_casting_ability(casters, need), 0), 10 + need["spell_level"])
        elif "spell" in need:
            found = _castable(casters, spell_lists, lambda slug, info_: slug == need["spell"])
            if not found:
                return None
            needs["spells"].append(need["spell"])
            _need_ability(needs, casters, spell_lists, need["spell"], found[0][1])
        elif "school" in need:
            matches = _castable(casters, spell_lists, lambda slug, info_: (info_[1] or "").lower() == need["school"])
            if len(matches) < need.get("count", 1) or max((lvl for _, lvl in matches), default=-1) < need.get("min_level", 0):
                return None
            ordered = sorted(matches, key=lambda pair: (-pair[1], pair[0]))
            needs["spells"] += [slug for slug, _ in ordered[:need.get("count", 1)]]
            _need_ability(needs, casters, spell_lists, ordered[0][0], ordered[0][1])
        elif "schools" in need:
            matches = _castable(casters, spell_lists, lambda slug, info_: True)
            by_school = {}
            for slug, spell_level in matches:
                school = spell_lists_school(spell_lists, slug)
                if spell_level >= need["spell_level"] and school:
                    by_school.setdefault(school, slug)
            if len(by_school) < need["schools"]:
                return None
            needs["spells"] += [by_school[school] for school in sorted(by_school)[:need["schools"]]]
            _need_ability(needs, casters, spell_lists, by_school[sorted(by_school)[0]], need["spell_level"])
        elif "class_feature" in need:
            dice = sum(classes[slug].sneak.get(min(levels, max(classes[slug].sneak, default=0)), 0)
                       for slug, levels in totals.items() if classes[slug].sneak)
            if dice < need.get("dice", 1):
                return None
        elif "language" in need:
            # Learned as a bonus language: Intelligence 12 gives one.
            needs["language"] = need["language"]
            needs["abilities"]["int"] = max(needs["abilities"].get("int", 0), 12)
        elif "proficiency" in need:
            if not any(classes[slug].martial for slug in totals):
                return None

    # Feats: the chains, and whether there are slots enough by this level.
    chain = []
    for feat in needs["feats"]:
        for slug in feat_chain(feat["slug"], feats):
            if slug == feat["slug"]:
                chain.append(feat)
            elif not any(f["slug"] == slug for f in chain):
                chain.append({"slug": slug, "choice": None})
    needs["feats"] = chain
    slots = len([lvl for lvl in range(1, level + 1) if lvl == 1 or lvl % 3 == 0])
    slots += 1 if race == "human" else 0  # the human's extra feat
    # A fighter's bonus feats can only be fighter bonus feats.
    fighter_slots = sum(sum(1 for lvl in classes[slug].fighter_bonus if lvl <= levels)
                        for slug, levels in totals.items())
    slots += min(fighter_slots, sum(1 for feat in chain
                                    if (feats.get(feat["slug"]) or {}).get("fighter_bonus")))
    # A wizard's bonus feats can only be metamagic and item creation feats.
    wizard_slots = sum(sum(1 for lvl in getattr(classes[slug], "wizard_bonus", ()) if lvl <= levels)
                       for slug, levels in totals.items())
    magic_feats = sum(1 for feat in needs["feats"]
                      if set((feats.get(feat["slug"]) or {}).get("types") or ())
                      & {"Metamagic", "Item Creation"})
    slots += min(wizard_slots, magic_feats)
    if len(chain) > slots:
        return None
    needs["abilities"].update({ability: max(score, needs["abilities"].get(ability, 0))
                               for ability, score in ability_needs([f["slug"] for f in chain], feats).items()})

    # Skill points: required ranks must fit in a share of the points.
    points = sum(max(1, classes[slug].points) * (4 if position == 0 else 1)
                 for position, slug in enumerate(slug for step in path for slug in [step["class"]] * step["levels"]))
    cost = sum(ranks if free or name in in_class or name.split(" (")[0] in in_class else ranks * 2
               for name, ranks in needs["skills"].items())
    if cost > points * SKILL_POINT_SHARE:
        return None
    if cost > points * SKILL_POINT_SHARE / 2:
        # Many ranks to buy: a little more Intelligence helps.
        needs["abilities"]["int"] = max(needs["abilities"].get("int", 0), 12)
    return needs


class CheckCache:
    """Remembers check() results without a random stream: many people share
    a starting class, race and path, and the answer is the same for them."""

    def __init__(self):
        self.results = {}

    def check(self, path, target, classes, race, alignments, feats, spell_lists):
        key = (tuple((step["class"], step["levels"]) for step in path), target, race,
               frozenset(alignments))
        if key not in self.results:
            self.results[key] = check(path, target, classes, race, alignments, feats, spell_lists)
        return self.results[key]


def _need_ability(needs, casters, spell_lists, slug, spell_level):
    """A caster needs 10 + the spell level in their casting ability."""
    for cls, _levels in casters:
        if slug in (spell_lists.get(cls.casting["list"]) or {}):
            ability = cls.casting["ability"]
            needs["abilities"][ability] = max(needs["abilities"].get(ability, 0), 10 + spell_level)
            return


def spell_lists_school(spell_lists, slug):
    for spells in spell_lists.values():
        if slug in spells:
            return (spells[slug][1] or "").lower()
    return None


def _castable(casters, spell_lists, fits):
    """[(spell slug, level)] the casters can cast that fit."""
    found = {}
    for cls, levels in casters:
        top = highest_spell_level(cls, levels)
        for slug, (spell_level, school) in (spell_lists.get(cls.casting["list"]) or {}).items():
            if spell_level <= top and fits(slug, (spell_level, school)):
                found[slug] = min(found.get(slug, 99), spell_level)
    return sorted(found.items())


def _can_learn(casters, spell_lists, fits, count):
    return len(_castable(casters, spell_lists, fits)) >= count


def _casting_ability(casters, need):
    for cls, _levels in casters:
        if cls.casting.get("kind") == need["casts"]:
            return cls.casting["ability"]
    return casters[0][0].casting["ability"] if casters else "int"


def _skill_names(need, in_class, rng):
    """The concrete skills a skill requirement asks for."""
    wanted = need["skill"]
    count = need.get("count", 1)
    if wanted not in SUBJECT_SKILLS:
        return [wanted]
    subjects = sorted(SUBJECT_SKILLS[wanted])
    own = [f"{wanted} ({s})" for s in subjects if f"{wanted} ({s})" in in_class or wanted in in_class]
    rest = [f"{wanted} ({s})" for s in subjects if f"{wanted} ({s})" not in own]
    if rng:
        rng.shuffle(own)
        rng.shuffle(rest)
    return (own + rest)[:count]  # class skills first


def _feat_choice(need, needs, rng):
    if need.get("choice"):
        taken = [f["choice"] for f in needs["feats"] if f["slug"] == need["feat"]]
        options = [c for c in need["choice"] if c not in taken] or need["choice"]
        return rng.choice(options) if rng else options[0]
    if need.get("choice_prefix"):
        # A skill the plan raises anyway, if there is one.
        raised = sorted(name for name in needs["skills"] if name.startswith(need["choice_prefix"]))
        if raised:
            return rng.choice(raised) if rng else raised[0]
        subjects = sorted(SUBJECT_SKILLS.get(need["choice_prefix"], ()))
        if subjects:
            subject = rng.choice(subjects) if rng else subjects[0]
            return f"{need['choice_prefix']} ({subject})"
        return need["choice_prefix"]
    if need["feat"] == "spell-focus":
        taken = [f["choice"] for f in needs["feats"] if f["slug"] == "spell-focus"]
        schools = [s for s in ("evocation", "conjuration", "transmutation", "abjuration",
                               "divination", "enchantment", "illusion", "necromancy") if s not in taken]
        return rng.choice(schools) if rng else schools[0]
    return None


def merge(path):
    """A path with neighbouring steps of the same class joined."""
    result = []
    for step in path:
        if step["levels"] <= 0:
            continue
        if result and result[-1]["class"] == step["class"]:
            result[-1] = {"class": step["class"], "levels": result[-1]["levels"] + step["levels"]}
        else:
            result.append(dict(step))
    return result


def _weighted(rng, options):
    total = sum(weight for weight, _ in options)
    if total <= 0:
        return None
    pick = rng.random() * total
    for weight, option in options:
        pick -= weight
        if pick <= 0:
            return option
    return options[-1][1]


def plan_entry(rng, start, level, target, classes, race, alignments, feats, spell_lists, cache=None):
    """The cheapest ways into a prestige class: a path of the starting class
    (and maybe one second base class) before it, with the needs. Returns
    (path before entry, needs) drawn among the options, or None."""
    others = [None] + sorted(slug for slug, info in classes.items()
                             if info.type in ("pc", "npc") and slug != start)
    options = []
    for second in others:
        affinity = SINGLE_CLASS_WEIGHT if second is None else classes[start].next.get(second, 0)
        if second is not None and affinity <= 0:
            continue
        best = None
        for entry in range(1, level):  # at least one prestige level
            for second_levels in ([0] if second is None else range(1, entry)):
                first_levels = entry - second_levels
                if second is not None and start in NO_RETURN and first_levels < 1:
                    continue
                path = merge([{"class": start, "levels": first_levels},
                              {"class": second, "levels": second_levels} if second else
                              {"class": start, "levels": 0}])
                needs = (cache or CheckCache()).check(path, target, classes, race, alignments,
                                                      feats, spell_lists)
                if needs is not None:
                    best = (entry, path)
                    break
            if best:
                break
        if best:
            options.append((affinity, best))
    if not options:
        return None
    earliest = min(entry for _, (entry, _) in options)
    weighted = [(weight * DELAY_FACTOR ** (entry - earliest), (entry, path))
                for weight, (entry, path) in options]
    entry, path = _weighted(rng, weighted)
    # Noise: enter a level or two later, in the starting class.
    delay = _weighted(rng, list(zip(ENTRY_NOISE, range(len(ENTRY_NOISE)))))
    delay = min(delay, level - 1 - entry)
    if delay > 0:
        if path[-1]["class"] in NO_RETURN and path[0]["class"] != path[-1]["class"]:
            path = merge(path + [{"class": path[-1]["class"], "levels": delay}])
        else:
            path = merge([{"class": path[0]["class"], "levels": path[0]["levels"] + delay}] + path[1:])
    needs = check(path, target, classes, race, alignments, feats, spell_lists, rng)
    if needs is None:
        return None
    return path, needs


def plan_path(rng, start, level, classes, race, alignments, feats, spell_lists, size_index,
              trade_access, prestige_weights, cache=None):
    """A person's class path and the needs of their prestige classes.

    prestige_weights: {prestige slug: weight in this settlement}.
    cache: a CheckCache shared by the people of one settlement (faster).
    Returns (path, plan): plan is None, or {"entries": [(character level of
    entry, prestige slug, needs)]}.
    """
    single = [{"class": start, "levels": level}]
    info = classes[start]
    roll = rng.random()
    p_prestige = prestige_chance(level, info.type, size_index, trade_access)
    if roll < p_prestige:
        planned = _plan_prestige(rng, start, level, classes, race, alignments, feats, spell_lists,
                                 prestige_weights, cache or CheckCache())
        if planned:
            return planned
    # A person who aimed at a prestige class and found none in reach may
    # still have taken up a second class.
    p_multi = multiclass_chance(level, info.type, size_index, trade_access)
    if roll < p_prestige + p_multi:
        path = _plan_second_class(rng, start, level, classes, alignments)
        if path:
            return path, None
    return single, None


def _plan_prestige(rng, start, level, classes, race, alignments, feats, spell_lists, weights, cache):
    candidates = []
    for slug, weight in sorted(weights.items()):
        if weight <= 0 or not _may_enter(classes[slug], race, alignments):
            continue
        entry = plan_entry(rng, start, level, slug, classes, race, alignments, feats, spell_lists,
                           cache)
        if entry:
            candidates.append((weight, (slug, entry)))
    chosen = _weighted(rng, candidates) if candidates else None
    if not chosen:
        return None
    target, (before, needs) = chosen
    entered = total_level(before)
    prestige_levels = min(classes[target].max_level, level - entered)
    path = merge(before + [{"class": target, "levels": prestige_levels}])
    entries = [(entered + 1, target, needs)]
    remaining = level - total_level(path)
    if remaining > 0 and rng.random() < SECOND_PRESTIGE:
        others = [(w, slug) for slug, w in sorted(weights.items()) if w > 0 and slug != target]
        rng.shuffle(others)
        for _weight, other in sorted(others, key=lambda pair: -pair[0]):
            needs2 = check(path, other, classes, race, set(needs["alignments"]), feats, spell_lists, rng)
            if needs2 is not None:
                levels2 = min(classes[other].max_level, remaining)
                entries.append((total_level(path) + 1, other, needs2))
                path = merge(path + [{"class": other, "levels": levels2}])
                remaining -= levels2
                break
    if remaining > 0:
        back = _return_class(path, classes)
        if back is None:
            return None
        path = merge(path + [{"class": back, "levels": remaining}])
    return path, {"entries": entries}


def _may_enter(info, race, alignments):
    """A quick look before planning: race and alignment."""
    for need in info.requirements:
        if "race" in need and race not in need["race"]:
            return False
    return not info.allowed or bool(set(info.allowed) & set(alignments))


def _return_class(path, classes):
    """The base class the remaining levels go to: the starting class, or the
    second base class if the starting class allows no return."""
    bases = [step["class"] for step in path if classes[step["class"]].type != "prestige"]
    for slug in bases:
        if slug not in NO_RETURN or slug == path[-1]["class"]:
            return slug
    return None


def _plan_second_class(rng, start, level, classes, alignments):
    info = classes[start]
    options = []
    for slug, weight in sorted((info.next or {}).items()):
        other = classes.get(slug)
        if other is None or other.type == "prestige" or weight <= 0:
            continue
        allowed = set(alignments)
        for each in (info, other):
            if each.allowed:
                allowed &= set(each.allowed)
        if allowed:
            options.append((weight, slug))
    second = _weighted(rng, options) if options else None
    if second is None:
        return None
    most = max(1, int(level * SECOND_CLASS_SHARE))
    second_levels = 1 + int(rng.random() * most)
    second_levels = min(second_levels, level - 1)
    first_levels = level - second_levels
    if start in NO_RETURN or second in NO_RETURN:
        # The class that cannot be returned to comes in one block: the
        # starting class first, the second class after it.
        return merge([{"class": start, "levels": first_levels}, {"class": second, "levels": second_levels}])
    # The second class is picked up somewhere along the way.
    before = 1 + int(rng.random() * first_levels)
    return merge([{"class": start, "levels": before}, {"class": second, "levels": second_levels},
                  {"class": start, "levels": first_levels - before}])
