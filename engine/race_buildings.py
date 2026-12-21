"""The buildings of the peoples: one for each dominant race of a settlement
(a dwarven forge, an elven grove), which is also a business.

Pure Python, no Django. The building is a business type with a race
(rules.BusinessType.race) and stages (rules.BusinessType.stages), so a new
race gets one in the rules editor like the core races. docs/generator-design.md,
"Buildings of the peoples".

A stage: {"from": the community size it begins at, "name": what the building
is called then, "description", optionally "trade" and "patterns" (in place of
the naming's), "staff": [fewest, most], "map": "large" or "huge" (its building
on the town map) and "not_with": tags that rule the stage out (airships)}.
The stock's entries say from which stage on they are sold ("stage", from 1).
"""
from engine.stock import SIZE_ORDER

MAP_SIZES = ("large", "huge")
KEYS = {"from", "name", "description", "trade", "patterns", "staff", "map", "not_with"}


def stage_at(stages, size, tags=()):
    """(number from 1, stage) of a building in a settlement of a community
    size; (0, None) where it is too small for the first stage."""
    rank, tags = SIZE_ORDER.index(size), set(tags)
    for number in range(len(stages), 0, -1):
        stage = stages[number - 1]
        if SIZE_ORDER.index(stage["from"]) <= rank and not tags & set(stage.get("not_with") or ()):
            return number, stage
    return 0, None


def stage_naming(naming, stage):
    """The type's naming with the stage's own trade nouns and patterns."""
    if not naming:
        return naming
    return {**naming, **{key: stage[key] for key in ("trade", "patterns") if stage.get(key)}}


def ensure_quarter(placed, districts, races):
    """Moves a race's building into the district where that race has its
    quarter. placed: [{type slug: count}] per district, changed in place;
    districts: their dicts, in the same order; races: {type slug: race slug}."""
    for slug, race in sorted(races.items()):
        at = next((i for i, d in enumerate(districts) if d.get("race") == race), None)
        if at is None or placed[at].get(slug):
            continue
        donor = next((i for i, counts in enumerate(placed) if counts.get(slug)), None)
        if donor is None:
            continue
        placed[donor] = {s: n - (s == slug) for s, n in placed[donor].items() if n - (s == slug)}
        placed[at] = dict(sorted({**placed[at], slug: 1}.items()))


def validate_stages(stages, tags):
    """Raise ValueError if a business type's stages are malformed. tags: the
    tags a settlement can have."""
    from engine.business_names import validate_naming

    if not isinstance(stages, list):
        raise ValueError("stages must be a list")
    before = -1
    for number, stage in enumerate(stages, 1):
        where = f"stage {number}"
        if not isinstance(stage, dict):
            raise ValueError(f"{where}: must be an object")
        unknown = sorted(set(stage) - KEYS)
        if unknown:
            raise ValueError(f"{where}: unknown {', '.join(unknown)}")
        if stage.get("from") not in SIZE_ORDER:
            raise ValueError(f"{where}: from must be one of {', '.join(SIZE_ORDER)}")
        if SIZE_ORDER.index(stage["from"]) <= before:
            raise ValueError(f"{where}: must begin at a larger community size than the stage before")
        before = SIZE_ORDER.index(stage["from"])
        for key in ("name", "description"):
            if not isinstance(stage.get(key), str) or not stage[key].strip():
                raise ValueError(f"{where}: needs a {key}")
        staff = stage.get("staff")
        if staff is not None and not (isinstance(staff, list) and len(staff) == 2
                                      and all(isinstance(n, int) and not isinstance(n, bool) for n in staff)
                                      and 1 <= staff[0] <= staff[1]):
            raise ValueError(f"{where}: staff must be [fewest, most] with 1 <= fewest <= most")
        if stage.get("map", "large") not in MAP_SIZES:
            raise ValueError(f"{where}: map must be one of {', '.join(MAP_SIZES)}")
        ruled_out = stage.get("not_with", [])
        if not isinstance(ruled_out, list) or not all(isinstance(t, str) and t in tags for t in ruled_out):
            raise ValueError(f"{where}: not_with must be a list of settlement tags")
        try:
            validate_naming({"style": "shop", "trade": stage.get("trade") or ["House"],
                             "patterns": stage.get("patterns", [])})
        except ValueError as error:
            raise ValueError(f"{where}: {error}")
