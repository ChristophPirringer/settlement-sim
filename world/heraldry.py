"""A settlement's coat of arms (engine/heraldry.py): the facts it is
designed from, and the arms as stored.

Settlement.arms holds {"draw": n} (how often "draw another" was pressed) and,
once the owner has edited them by hand, {"design": {...}}. Without a design
the arms follow from the seed, the facts and the draw, like the looks of a
person, so they need no GENERATION_VERSION.
"""
from django.utils.translation import gettext_lazy as _

from engine.demographics import COMMUNITY_SIZE_NAMES
from engine.heraldry import clean, design
from engine.resources import known_for

from .previews import faith_counts, race_counts, resource_catalog, settlement_resources

MAX_DRAW = 10**6


def facts(settlement):
    """What the arms are designed from (engine/heraldry.py design())."""
    catalog = resource_catalog()
    local = settlement_resources(settlement, catalog)
    counts, dominant = race_counts(settlement)
    races = sorted(dominant) + sorted((slug for slug in counts if slug not in dominant), key=lambda slug: -counts[slug])[:1]
    faiths = faith_counts(settlement)["counts"]
    deity = max(sorted(faiths), key=lambda slug: faiths[slug]) if any(faiths.values()) else ""
    return {
        "size": COMMUNITY_SIZE_NAMES.index(settlement.size_class),
        "wealth": settlement.effective_parameters["wealth"],
        "tags": sorted(settlement.tag_set),
        "resources": [(slug, catalog[slug]["category"]) for slug in known_for(local, catalog)],
        "races": races,
        "deity": deity,
    }


def stored(settlement):
    """The stored part, checked: {"draw": n} and maybe "design"."""
    data = settlement.arms if isinstance(settlement.arms, dict) else {}
    draw = data.get("draw", 0)
    out = {"draw": draw if isinstance(draw, int) and not isinstance(draw, bool) and 0 <= draw <= MAX_DRAW else 0}
    if isinstance(data.get("design"), dict):
        out["design"] = clean(data["design"])
    return out


def arms_of(settlement):
    """The settlement's arms: edited by hand, or drawn from its facts."""
    data = stored(settlement)
    if "design" in data:
        return data["design"]
    return design(settlement.seed, facts(settlement), data["draw"])


def edited(settlement):
    return "design" in stored(settlement)


def draw_another(settlement):
    """New arms from the facts: the next draw, hand edits dropped."""
    data = stored(settlement)
    settlement.arms = {"draw": min(MAX_DRAW, data["draw"] + 1)}
    settlement.save(update_fields=["arms", "updated_at"])


def save_design(settlement, arms):
    settlement.arms = {"draw": stored(settlement)["draw"], "design": clean(arms)}
    settlement.save(update_fields=["arms", "updated_at"])


def drop_edits(settlement):
    settlement.arms = {"draw": stored(settlement)["draw"]}
    settlement.save(update_fields=["arms", "updated_at"])


def imported(value):
    """Arms from an imported file: only what stored() accepts."""
    if not isinstance(value, dict):
        return {}
    probe = type("Probe", (), {"arms": value})()
    return stored(probe)


# --- Labels for the editor (plain words, not blazon) -----------------------------------------

TINCTURE_LABELS = {
    "or": _("Gold"), "argent": _("Silver"), "gules": _("Red"), "azure": _("Blue"), "vert": _("Green"),
    "sable": _("Black"), "purpure": _("Purple"), "ermine": _("Ermine (white with black tails)"),
}
SHAPE_LABELS = {"heater": _("Pointed"), "french": _("Square, pointed at the foot"), "round": _("Rounded")}
DIVISION_LABELS = {
    "plain": _("Plain"), "per_pale": _("Halved upright"), "per_fess": _("Halved across"),
    "per_bend": _("Halved slantwise"), "per_bend_sinister": _("Halved slantwise, the other way"),
    "per_chevron": _("Halved by a chevron"), "quarterly": _("Quartered"), "per_saltire": _("Quartered crosswise"),
    "tierced": _("In three, like a Y"), "gyronny": _("Eight wedges"), "paly": _("Upright stripes"),
    "barry": _("Stripes across"), "bendy": _("Slanting stripes"), "chequy": _("Chequered"),
}
LINE_LABELS = {
    "straight": _("Straight"), "wavy": _("Wavy"), "indented": _("Small zigzag"), "dancetty": _("Large zigzag"),
    "embattled": _("Battlements"), "engrailed": _("Scalloped"),
}
ORDINARY_LABELS = {
    "": _("None"), "fess": _("A band across"), "pale": _("An upright band"), "bend": _("A slanting band"),
    "chevron": _("A chevron"), "cross": _("A cross"), "saltire": _("A diagonal cross"),
}
CHARGE_LABELS = {
    "tree": _("Tree"), "leaf": _("Leaf"), "flower": _("Flower"), "garb": _("Wheat"), "grapes": _("Grapes"), "fruit": _("Fruit"),
    "fish": _("Fish"), "escallop": _("Scallop shell"), "fountain": _("Fountain"), "ship": _("Ship or anchor"),
    "mount": _("Mountain"), "tower": _("Tower or castle"), "tools": _("Tools or anvil"), "gem": _("Gem"),
    "roundel": _("Coin or purse"), "flame": _("Fire"), "cup": _("Cup or jug"), "sun": _("Sun"), "wheel": _("Wheel"),
    "key": _("Key"), "sword": _("Sword or axe"), "book": _("Book"), "crown": _("Crown"), "star": _("Star"),
    "crescent": _("Crescent moon"), "bull": _("Bull"), "ram": _("Ram or goat"), "boar": _("Boar"),
    "horse": _("Horse or horseshoe"), "stag": _("Stag or hunting horn"), "eagle": _("Eagle"), "martlet": _("Bird"),
    "bee": _("Bee or beehive"), "wolf": _("Wolf or hound"), "lion": _("Lion"), "bear": _("Bear or bear's paw"),
    "spear": _("Spear or lance"),
}
HOLY_LABELS = {
    "": _("Nowhere"), "chief": _("In the band at the top"), "centre": _("In the middle"),
    "canton": _("In the top corner"), "inescutcheon": _("On a small shield in the middle"),
}
HELMET_LABELS = {"": _("None"), "tilting": _("Closed steel helmet"), "barred": _("Barred steel helmet"), "royal": _("Barred gold helmet")}
CREST_LABELS = {"": _("None"), "plumes": _("Plumes"), "wings": _("Two wings"), "horns": _("Two horns"), "charge": _("The main figure")}
SUPPORTER_LABELS = {"": _("None"), "lions": _("Two lions"), "bears": _("Two bears"), "wolves": _("Two wolves"), "stags": _("Two stags")}
BRANCH_LABELS = {"": _("None"), "laurel": _("Laurel"), "oak": _("Oak"), "palm": _("Palm")}
BEHIND_LABELS = {"": _("Nothing"), "swords": _("Two swords"), "keys": _("Two keys"), "anchors": _("Two anchors"),
                 "croziers": _("Two croziers")}
CROWN_LABELS = {0: _("None"), 3: _("Three towers"), 4: _("Four towers"), 5: _("Five towers")}
