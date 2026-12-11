"""The class features a person has at their level. Pure Python, no Django.

The class table's "Special" column lists what each level brings ("Bardic
music", "rage 2/day", "Sneak attack +2d6"). A person has every entry up to
their level; an entry that improves an earlier one (rage 1/day -> rage
2/day, sneak attack +1d6 -> +2d6, 1st favored enemy -> 2nd favored enemy)
replaces it. Bonus feats and granted feats are listed with the feats
instead (engine/feats.py).
"""
import re

# Table entries that are feats, shown with the feats.
FEAT_ENTRIES = {"bonus feat", "scribe scroll", "track", "endurance"}


def feature_key(entry):
    """What an entry improves on: "rage 2/day" -> "rage", "2nd favored enemy" -> "favored enemy"."""
    key = entry.lower().strip()
    key = re.sub(r"^\d+(st|nd|rd|th)\s+", "", key)
    key = re.sub(r"\s*\(.*?\)", "", key)
    key = re.sub(r"\s*[+–-]?\d+(d\d+)?(/day| ft\.)?$", "", key)
    key = re.sub(r"\s*\d+/day$", "", key)
    key = re.sub(r"\s*\d+/[^\s]*$", "", key)  # damage reduction 1/—
    return key.strip(" ,.")


def _base_name(name):
    """A feature heading without (Ex)/(Su)/(Sp) and markup: "Rage (Ex)" -> "rage"."""
    name = re.sub(r"\((Ex|Su|Sp)\)", "", name).replace("_", "")
    return name.lower().strip()


def link_feature(key, features):
    """The slug of the feature description that explains an entry, or "".

    Tried in turn: the same name; a heading the entry starts with (the
    longest wins: "greater rage" over "rage"); a heading that starts with the
    entry; a feature whose text describes it ("Countersong" under Bardic
    Music, "greater flurry" under Flurry of Blows).
    """
    bases = [(_base_name(f["name"]), f["slug"]) for f in features]
    for base, slug in bases:
        if key == base:
            return slug
    prefixes = [(len(base), slug) for base, slug in bases if key.startswith(base)]
    if prefixes:
        return max(prefixes)[1]
    stem = key[:-1] if len(key) > 4 else key  # "special ability" ~ "special abilities"
    for base, slug in bases:
        if base.startswith(stem):
            return slug
    for feature in features:
        if key in feature["text"].lower().replace("_", ""):
            return feature["slug"]
    contained = [(len(base), slug) for base, slug in bases if base and base in key]
    if contained:
        return max(contained)[1]  # "summon familiar" -> Familiar
    for prefix in ("greater ", "improved "):  # "greater flurry" -> Flurry of Blows
        if key.startswith(prefix):
            return link_feature(key[len(prefix):], features)
    return ""


def features_at(progression, level, features):
    """[{"name": "Rage 2/day", "key": "rage", "slug": "rage-ex", "level": 4}] at a level."""
    current = {}
    order = []
    for row in progression:
        if row["level"] > level:
            break
        for entry in row.get("special", ()):
            key = feature_key(entry)
            if key in FEAT_ENTRIES or not key:
                continue
            if key not in current:
                order.append(key)
            current[key] = {"name": entry[:1].upper() + entry[1:], "key": key,
                            "slug": link_feature(key, features), "level": row["level"]}
    return [current[key] for key in order]
