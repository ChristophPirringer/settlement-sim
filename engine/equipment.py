"""What each inhabitant owns: equipment bought from the SRD lists (rules.Item)
and personal items without a price (rules.PersonalItem). Pure Python.

Equipment (choose_equipment), in this order, each only if the person can
pay for it:
1. Clothes: one outfit fitting the class and job (a priest's vestments, a
   peasant's outfit), a second one for those who can afford it.
2. A belt pouch, the class kit (a wizard's spellbook, a holy symbol, a
   rogue's thieves' tools) and the job's tools (artisan's tools for a
   craftsman, a healer's kit, a merchant's scale, a miner's pick...).
3. Weapons the class is proficient with: the weapon of a Weapon Focus feat,
   a cleric's deity's favoured weapon or one of the class's preferred
   weapons; a ranged weapon with ammunition and a sidearm for some. People
   of classes that are always armed (warrior, fighter, ...) always get one.
4. Armor and a shield, only of kinds the class is proficient with, never
   more than one of each, no metal for druids, no shield with a two-handed
   or ranged weapon: the best protection the budget allows.
5. A mount for those who ride, travelling gear for adventurers and people
   of the wilds (only while the gear stays within a light load), alchemical items for adventurers, poison only for
   non-good people who would use it, a cart or wagon for farmers and
   traders who own a business.
6. Masterwork weapons and armor when money is left.
7. Magic items (choose_magic), from 50 gp of budget left: potions of cure
   light wounds, scrolls and a wand of spells the person can cast, then
   upgrades one step at a time (+1 weapon, armor or shield and higher, a
   cloak of resistance, ring of protection, amulet of natural armor,
   bracers without armor, an item for the key ability), each paying the
   price difference, then up to two rings or wondrous items of the person's
   treasure tier. No single magic or enhanced item may be worth more than
   half the person's wealth; two rings at most.
The essentials (1, 2 and a weapon for the always armed) may use all the
person's wealth; everything else comes out of the share of wealth the class
spends on gear (class equipment "spend", with personal variation). What is
not spent is coins and savings.

Catalog entries (from rules.Item): {"slug": {"name", "category", "cost_cp",
"stats"}}. Class settings (CharacterClass.equipment): see CLASS_KEYS.
"""
import math
import re

from .character_sheet import carrying_capacity

# The keys of a class's equipment settings.
CLASS_KEYS = {
    "weapons",        # proficiency: "simple", "martial", "exotic" and/or weapon slugs
    "armor",          # armor proficiency: any of "light", "medium", "heavy"
    "shields",        # "all", "no_tower", "wooden" or "none"
    "metal_armor",    # false: no metal armor or shields (druid)
    "armed",          # chance (0-1) of owning a weapon; 1 = always
    "armored",        # chance of owning armor
    "ranged",         # chance of a ranged weapon as well
    "sidearm",        # chance of a dagger or light weapon as well
    "one_weapon",     # true: at most one weapon (commoner)
    "spend",          # share of wealth spent on gear (0-1)
    "mounted",        # chance of owning a mount when it can be afforded
    "preferred",      # weapon slug -> weight; others the class can use weigh 0.02
    "deity_weapon",   # true: prefers the deity's favoured weapon (cleric)
    "kit",            # item slugs (a list inside: the first affordable of them)
}

MASTERWORK_CP = {"weapon": 30000, "armor": 15000, "shield": 15000}
# Enhancement +N costs N squared times this (2,000 gp a weapon, 1,000 gp armor).
ENHANCEMENT_CP = {"weapon": 200000, "armor": 100000, "shield": 100000}
SPEND_SIGMA = 0.25
# From this level on, adventurers (PC classes and warriors) spend all their
# wealth on gear but a reserve: KEPT at that level, up to KEPT_HIGH from
# KEPT_HIGH_LEVEL on (the user's wish). Every class proficient with armor owns
# some from the same level, but experts and aristocrats (merchants, courtiers).
GEARED_LEVEL, KEPT, KEPT_HIGH, KEPT_HIGH_LEVEL = 3, 0.10, 0.20, 15
UNARMORED_ANYWAY = ("expert", "aristocrat")
OTHER_WEAPON_WEIGHT = 0.02

# Clothes by class, then by the job's category.
CLASS_OUTFITS = {
    "cleric": "clerics-vestments", "monk": "monks-outfit", "wizard": "scholars-outfit",
    "bard": "entertainers-outfit", "druid": "explorers-outfit", "ranger": "explorers-outfit",
    "barbarian": "explorers-outfit", "fighter": "travelers-outfit", "paladin": "travelers-outfit",
    "warrior": "travelers-outfit", "rogue": "travelers-outfit",
}
CATEGORY_OUTFITS = {
    "religious": "clerics-vestments", "learned": "scholars-outfit", "magical": "scholars-outfit",
    "performance": "entertainers-outfit", "wilderness": "explorers-outfit",
    "martial": "travelers-outfit", "farming": "peasants-outfit", "labour": "peasants-outfit",
}
EVERYDAY = ("artisans-outfit", "peasants-outfit")

# Tools of a job, by skill (the first two skills of the job count).
SKILL_TOOLS = {
    "Heal": ["healers-kit"],
    "Disguise": ["disguise-kit"],
    "Open Lock": ["thieves-tools"],
    "Disable Device": ["thieves-tools"],
    "Decipher Script": ["ink-1-oz-vial", "inkpen", "parchment-sheet"],
    "Forgery": ["ink-1-oz-vial", "inkpen", "paper-sheet", "sealing-wax"],
    "Use Rope": ["rope-hempen-50-ft"],
    "Survival": ["flint-and-steel", "bedroll", "waterskin"],
}
# Tools by words in "Profession (...)" or "Craft (...)".
SUBJECT_TOOLS = {
    "scribe": ["ink-1-oz-vial", "inkpen", "paper-sheet"], "bookkeeper": ["ink-1-oz-vial", "inkpen"],
    "notary": ["ink-1-oz-vial", "inkpen", "sealing-wax"], "calligraphy": ["ink-1-oz-vial", "inkpen"],
    "librarian": ["ink-1-oz-vial", "inkpen"], "astrologer": ["hourglass"],
    "miner": ["pick-miners"], "quarryman": ["pick-miners"], "well digger": ["spade-or-shovel"],
    "ditch digger": ["spade-or-shovel"], "gravedigger": ["spade-or-shovel"],
    "farmer": ["spade-or-shovel", "sickle"], "farmhand": ["spade-or-shovel"], "harvester": ["sickle"],
    "gardener": ["spade-or-shovel"], "laborer": ["spade-or-shovel"], "peat cutter": ["spade-or-shovel"],
    "reed cutter": ["sickle"], "thresher": ["sack-empty"], "miller": ["sack-empty"],
    "fisherman": ["fishhook", "fishing-net-25-sq-ft"], "whaler": ["rope-hempen-50-ft"],
    "sailor": ["rope-hempen-50-ft"], "boatman": ["rope-hempen-50-ft"], "dockworker": ["rope-hempen-50-ft"],
    "woodcutter": ["handaxe"], "forester": ["handaxe"], "sawyer": ["artisans-tools"],
    "herder": ["quarterstaff", "sling"], "swineherd": ["quarterstaff"], "drover": ["quarterstaff"],
    "cook": ["pot-iron"], "innkeeper": ["mug-tankard-clay"], "brewer": ["barrel-empty"],
    "vintner": ["bottle-wine-glass"], "distiller": ["flask-empty"], "butcher": ["artisans-tools"],
    "merchant": ["scale-merchants"], "moneychanger": ["scale-merchants"], "assayer": ["scale-merchants"],
    "banker": ["scale-merchants"], "teamster": ["bit-and-bridle"], "stablehand": ["bit-and-bridle"],
    "porter": ["backpack-empty"], "watercarrier": ["bucket-empty"], "guide": ["rope-hempen-50-ft", "bedroll"],
    "messenger": ["pouch-belt-empty"], "watchman": ["lantern-hooded"], "lock keeper": ["lock-average"],
    "ratcatcher": ["sack-empty"], "chimney sweep": ["pole-10-foot"], "barber": ["mirror-small-steel"],
    "surgeon": ["healers-kit"], "physician": ["healers-kit"], "midwife": ["healers-kit"],
    "nurse": ["healers-kit"], "herbalist": ["healers-kit"], "apothecary": ["healers-kit"],
    "alchemy": ["alchemists-lab"], "locksmithing": ["artisans-tools"], "roofer": ["ladder-10-foot"],
    "thatcher": ["ladder-10-foot"], "climb": ["climbers-kit"],
}
INSTRUMENT_SUBJECTS = ("string", "wind", "percussion", "keyboard", "instrument")
# Jobs whose tools are artisan's tools when nothing more fitting is listed.
CRAFT_CATEGORIES = {"craft"}

TRAVEL_GEAR = ["backpack-empty", "bedroll", "waterskin", "flint-and-steel", "torch",
               "rations-trail-per-day", "rope-hempen-50-ft"]
ADVENTURE_SUBSTANCES = ["alchemists-fire-flask", "acid-flask", "antitoxin-vial", "tindertwig",
                        "sunrod", "smokestick", "tanglefoot-bag", "thunderstone"]
POISON_CLASSES = {"rogue", "ranger", "warrior", "fighter", "barbarian", "expert", "adept"}
PC_CLASSES = {"barbarian", "bard", "cleric", "druid", "fighter", "monk", "paladin", "ranger",
              "rogue", "sorcerer", "wizard"}

# Racial traits that let a race use weapons its class could not.
RACE_WEAPON_TRAITS = {
    "dwarf-weapon-familiarity": ["waraxe-dwarven", "urgrosh-dwarven"],
    "elf-weapon-proficiency": ["longsword", "rapier", "longbow", "longbow-composite", "shortbow",
                               "shortbow-composite"],
    "gnome-weapon-familiarity": ["hammer-gnome-hooked"],
}

# Weapon names as people write them -> item slugs.
WEAPON_ALIASES = {
    "mace": "mace-heavy", "pick": "pick-heavy", "crossbow": "crossbow-light", "hammer": "warhammer",
    "unarmed strike": "unarmed-strike", "bow": "shortbow", "axe": "battleaxe",
}


def _natural(name):
    """"Sword, short" -> "short sword"; "Axe, orc double" -> "orc double axe"."""
    name = re.sub(r"\s*\(.*?\)", "", name).strip().lower()
    if ", " in name:
        head, rest = name.split(", ", 1)
        name = f"{rest} {head}"
    return name


def weapon_slug(name, catalog):
    """The weapon item a written weapon name means ("Short sword", "heavy pick
    or claw", "longsword"), or None."""
    if not name:
        return None
    name = name.lower().split(" or ")[0].split(" (")[0].strip()
    if name in WEAPON_ALIASES:
        return WEAPON_ALIASES[name]
    for slug, item in catalog.items():
        if item["category"] == "weapon" and name in (_natural(item["name"]), item["name"].lower(), slug):
            return slug
    return None


def entry_value_cp(entry, item):
    """The price of one equipment entry: count x price, plus masterwork and
    enhancement (an enhanced item is masterwork too)."""
    if not item or item.get("cost_cp") is None:
        return 0
    value = item["cost_cp"] * entry.get("count", 1)
    category = item.get("category")
    enhancement = entry.get("enhancement") or 0
    if entry.get("masterwork") or enhancement:
        value += MASTERWORK_CP.get(category, 0)
    if enhancement:
        value += ENHANCEMENT_CP.get(category, 0) * enhancement * enhancement
    return value


def is_good(alignment):
    return len(alignment or "") == 2 and alignment[1] == "G"


def is_evil(alignment):
    return len(alignment or "") == 2 and alignment[1] == "E"


class _Purse:
    """Spending: essentials may use all the wealth, other gear only the budget."""

    def __init__(self, wealth_cp, budget_cp, catalog):
        self.wealth = wealth_cp
        self.left = wealth_cp
        self.budget = min(budget_cp, wealth_cp)
        self.catalog = catalog
        self.items = []

    def price(self, slug, count=1, masterwork=False):
        item = self.catalog.get(slug)
        if item is None or item["cost_cp"] is None:
            return None
        extra = MASTERWORK_CP.get(item["category"], 0) if masterwork else 0
        return item["cost_cp"] * count + extra

    def can(self, slug, count=1, masterwork=False, essential=False):
        cost = self.price(slug, count, masterwork)
        return cost is not None and cost <= (self.left if essential else min(self.left, self.budget))

    def buy(self, slug, count=1, masterwork=False, essential=False):
        if not self.can(slug, count, masterwork, essential):
            return False
        cost = self.price(slug, count, masterwork)
        self.left -= cost
        self.budget -= cost
        for entry in self.items:
            if entry["slug"] == slug and entry.get("masterwork", False) == masterwork:
                entry["count"] += count
                return True
        entry = {"slug": slug, "count": count}
        if masterwork:
            entry["masterwork"] = True
        self.items.append(entry)
        return True

    def spend(self, cost):
        """Pay from the budget; False (and nothing paid) if it is too little."""
        if cost > min(self.left, self.budget):
            return False
        self.left -= cost
        self.budget -= cost
        return True

    def has(self, slug):
        return any(entry["slug"] == slug for entry in self.items)

    def upgrade(self, slug):
        """Make an owned weapon or armor masterwork, from the budget."""
        item = self.catalog[slug]
        extra = MASTERWORK_CP.get(item["category"])
        if not extra or extra > min(self.left, self.budget):
            return False
        for entry in self.items:
            if entry["slug"] == slug and not entry.get("masterwork") and entry["count"] == 1:
                entry["masterwork"] = True
                self.left -= extra
                self.budget -= extra
                return True
        return False


def can_use_weapon(slug, item, settings, extra=()):
    """Whether a class (and race: extra slugs) is proficient with a weapon."""
    allowed = set(settings.get("weapons") or ())
    proficiency = item["stats"].get("proficiency")
    return slug in allowed or proficiency in allowed or slug in extra


def can_wear(item, settings):
    """Whether a class is proficient with this armor or shield and may wear it."""
    stats = item["stats"]
    if stats.get("metal") and settings.get("metal_armor") is False:
        return False
    if item["category"] == "armor":
        return stats.get("armor_type") in set(settings.get("armor") or ())
    shields = settings.get("shields", "none")
    if item["category"] != "shield" or shields == "none":
        return False
    if shields == "wooden":
        return not stats.get("metal") and item["name"] != "Shield, tower"
    if shields == "no_tower":
        return item["name"] != "Shield, tower"
    return True


def _weighted(rng, weights):
    total = sum(weights.values())
    if total <= 0:
        return None
    pick = rng.random() * total
    for key in sorted(weights):
        pick -= weights[key]
        if pick <= 0:
            return key
    return sorted(weights)[-1]


def _ammunition(slug, catalog):
    for other, item in sorted(catalog.items()):
        if item["category"] == "ammunition" and slug in (item["stats"].get("used_with") or ()):
            return other
    return None


def choose_equipment(rng, person, settings, catalog):
    """A person's equipment: [{"slug", "count", "masterwork"?, "enhancement"?}].

    person: {"class", "level", "alignment", "wealth_gp", "owner", "size",
             "str_mod", "dex_mod", "category", "skills", "tools",
             "deity_weapon", "focus_weapons", "race_weapons",
             "magic": {"kind", "castable"}, "key_ability"}
    settings: the class's equipment settings (CLASS_KEYS).
    """
    wealth_cp = int(person["wealth_gp"]) * 100
    share = min(0.9, settings.get("spend", 0.3) * math.exp(rng.gauss(0, SPEND_SIGMA)))
    cls, level = person["class"], person["level"]
    geared = level >= GEARED_LEVEL and (cls in PC_CLASSES or cls == "warrior")
    if geared:
        share = 1 - kept_share(level)
    purse = _Purse(wealth_cp, int(wealth_cp * share), catalog)
    category = person.get("category") or ""
    small = person.get("size") == "small"

    # 1. Clothes.
    outfit = CLASS_OUTFITS.get(cls) or CATEGORY_OUTFITS.get(category)
    if cls == "aristocrat":
        outfit = "nobles-outfit" if wealth_cp >= 60000 else "courtiers-outfit"
    if outfit is None:
        outfit = "artisans-outfit" if category not in ("", "farming", "labour") else "peasants-outfit"
    for choice in (outfit, *EVERYDAY):
        if purse.buy(choice, essential=True):
            break
    if wealth_cp >= 20000:
        second = "artisans-outfit" if outfit != "artisans-outfit" else "travelers-outfit"
        purse.buy(second)
    if category == "wilderness" and rng.random() < 0.3:
        purse.buy("cold-weather-outfit")

    # 2. Pouch, class kit, tools of the job.
    purse.buy("pouch-belt-empty", essential=True)
    for entry in settings.get("kit") or ():
        for slug in (entry if isinstance(entry, list) else [entry]):
            if purse.buy(slug, essential=True):
                break
    for slug in job_tools(person, catalog):
        if purse.has(slug):
            continue
        if slug == "alchemists-lab" and not purse.can(slug, essential=True):
            slug = "artisans-tools"
        if slug == "artisans-tools" and level >= 4 and purse.can("artisans-tools-masterwork"):
            slug = "artisans-tools-masterwork"
        count = 5 if slug in ("paper-sheet", "parchment-sheet", "sack-empty") else 1
        if catalog.get(slug, {}).get("category") == "weapon" and \
                not can_use_weapon(slug, catalog[slug], settings, person.get("race_weapons", ())):
            continue  # a job's tool that is a weapon the class cannot use
        purse.buy(slug, count, essential=True)

    # 3. Weapons.
    weapons = [entry["slug"] for entry in purse.items if catalog[entry["slug"]]["category"] == "weapon"]
    armed = settings.get("armed", 0)
    always = armed >= 1
    usable = {slug: item for slug, item in catalog.items()
              if item["category"] == "weapon" and item["cost_cp"] is not None and slug != "unarmed-strike"
              and can_use_weapon(slug, item, settings, person.get("race_weapons", ()))}
    one_weapon = settings.get("one_weapon")
    main = None
    if (not weapons or not one_weapon) and (always or rng.random() < armed):
        main = _choose_main(rng, person, settings, usable, purse, always)
        if main and (purse.buy(main, essential=always) or purse.buy(main)):
            weapons.append(main)
        else:
            main = None
    if main and not one_weapon:
        if rng.random() < settings.get("ranged", 0) and usable.get(main, {}).get("stats", {}).get("use") != "ranged":
            ranged = _choose(rng, settings, {s: i for s, i in usable.items()
                                              if i["stats"].get("use") == "ranged" and s != main}, purse)
            if ranged and purse.buy(ranged):
                weapons.append(ranged)
    for slug in weapons:
        ammo = _ammunition(slug, catalog)
        if ammo:
            purse.buy(ammo, 1 + (rng.random() < 0.5))
    if main and not one_weapon:
        if rng.random() < settings.get("sidearm", 0) and "dagger" in usable and "dagger" not in weapons:
            if purse.buy("dagger"):
                weapons.append("dagger")

    # 4. Armor and shield; a buckler for archers, who shoot with it on.
    certain = level >= GEARED_LEVEL and cls not in UNARMORED_ANYWAY
    if settings.get("armor") and (rng.random() < settings.get("armored", 0) or certain):
        armor = _best_armor(person, settings, catalog, purse)
        if armor:
            purse.buy(armor)
    use = catalog[main]["stats"].get("use") if main else None
    if settings.get("shields", "none") != "none" and main and use != "two-handed" \
            and rng.random() < settings.get("armored", 0):
        shield = _best_shield(settings, catalog, purse) if use != "ranged" else "buckler"
        if shield and shield in catalog and can_wear(catalog[shield], settings):
            purse.buy(shield)

    # 5. Mount, travel gear, alchemical items, poison, cart.
    rides = "Ride" in (person.get("skills") or ())[:2] or category == "animal"
    if (rng.random() < settings.get("mounted", 0) or (rides and rng.random() < 0.3)):
        _buy_mount(rng, cls, small, purse)
    if cls in PC_CLASSES or category == "wilderness":
        # Travel gear only as long as it stays a light load.
        light = carrying_capacity(person.get("str_score", 10), person.get("size", "medium"))[0]
        for slug in TRAVEL_GEAR:
            if rng.random() < 0.6:
                count = rng.randint(2, 6) if slug in ("torch", "rations-trail-per-day") else 1
                if _carried_weight(purse.items, catalog) + _item_weight(catalog.get(slug), count, small) <= light:
                    purse.buy(slug, count)
    if cls in PC_CLASSES and level >= 2:
        for _ in range(rng.randint(0, min(4, level // 2))):
            pool = list(ADVENTURE_SUBSTANCES)
            if is_good(person.get("alignment")) or cls in ("cleric", "paladin"):
                pool.append("holy-water-flask")
            purse.buy(rng.choice(sorted(pool)))
    if _uses_poison(rng, person, cls, category):
        poisons = sorted(slug for slug, item in catalog.items()
                         if item["category"] == "poison" and purse.can(slug))
        if poisons:
            injury = [s for s in poisons if catalog[s]["stats"].get("delivery") == "injury"]
            purse.buy(rng.choice(injury or poisons), rng.randint(1, 2))
    if person.get("owner") and category in ("farming", "trade") and rng.random() < 0.6:
        purse.buy("wagon") if category == "trade" and purse.can("wagon") else purse.buy("cart")

    # 6. Masterwork main weapon, armor and shield, when money is left.
    if level >= 3:
        worn = [entry["slug"] for entry in purse.items
                if catalog[entry["slug"]]["category"] in ("armor", "shield")]
        for slug in ([main] if main else []) + worn:
            if rng.random() < min(0.9, 0.2 + level * 0.08):
                purse.upgrade(slug)

    # 7. Magic items (choose_magic), from what the budget still allows.
    choose_magic(rng, person, settings, catalog, purse, main, fill=geared)
    return purse.items


def kept_share(level):
    """The share of wealth an adventurer of this level keeps in coin."""
    rise = min(1.0, max(0.0, (level - GEARED_LEVEL) / (KEPT_HIGH_LEVEL - GEARED_LEVEL)))
    return KEPT + (KEPT_HIGH - KEPT) * rise


def _item_weight(item, count, small):
    try:
        weight = float((item or {}).get("weight_lb") or 0)
    except (TypeError, ValueError):
        weight = 0
    if small and item and item["category"] in ("weapon", "armor", "shield"):
        weight /= 2
    return weight * count


def _carried_weight(entries, catalog):
    """What a person carries, without the clothes they wear, mounts and vehicles."""
    total, dressed = 0, False
    for entry in entries:
        item = catalog[entry["slug"]]
        if item["category"] in ("mount", "transport", "service"):
            continue
        if item["category"] == "clothing" and not dressed:
            dressed = True
            continue
        total += _item_weight(item, entry.get("count", 1), False)
    return total


def job_tools(person, catalog):
    """The tools of a person's job, as item slugs (the job's own list if set)."""
    if person.get("tools"):
        return [slug for slug in person["tools"] if slug in catalog]
    tools = []
    # The first two skills are the job's main ones; a Craft skill always counts.
    for position, skill in enumerate(person.get("skills") or ()):
        if position >= 2 and not skill.startswith("Craft"):
            continue
        tools += SKILL_TOOLS.get(skill, [])
        if skill == "Appraise" and person.get("category") == "trade":
            tools.append("scale-merchants")
        match = re.match(r"(Profession|Craft|Perform) \((.+)\)", skill)
        if match:
            kind, subject = match.groups()
            if kind == "Perform" and any(word in subject for word in INSTRUMENT_SUBJECTS):
                tools.append("musical-instrument-common")
            for word, slugs in SUBJECT_TOOLS.items():
                if word in subject:
                    tools += slugs
            if kind == "Craft" and not any(word in subject for word in SUBJECT_TOOLS):
                tools.append("artisans-tools")
    if person.get("category") in CRAFT_CATEGORIES and not tools:
        tools.append("artisans-tools")
    return [slug for slug in dict.fromkeys(tools) if slug in catalog]


def _choose(rng, settings, options, purse):
    """A weapon from options by the class's preferences, among the affordable."""
    preferred = settings.get("preferred") or {}
    weights = {slug: preferred.get(slug, OTHER_WEAPON_WEIGHT)
               for slug in options if purse.can(slug)}
    return _weighted(rng, weights)


def _choose_main(rng, person, settings, usable, purse, always):
    """The main weapon: a Weapon Focus weapon, the deity's weapon (clerics),
    else by preference; strong people lean to two-handed weapons, nimble
    ones to light and ranged ones."""
    for slug in person.get("focus_weapons") or ():
        if slug in usable and purse.can(slug, essential=always):
            return slug
    deity = person.get("deity_weapon")
    if settings.get("deity_weapon") and deity in usable and purse.can(deity, essential=always):
        return deity
    preferred = settings.get("preferred") or {}
    weights = {}
    for slug, item in usable.items():
        if not purse.can(slug, essential=always):
            continue
        weight = preferred.get(slug, OTHER_WEAPON_WEIGHT)
        use = item["stats"].get("use")
        if use == "two-handed" and person.get("str_mod", 0) >= 2:
            weight *= 1.5
        if use in ("light", "ranged") and person.get("dex_mod", 0) > person.get("str_mod", 0):
            weight *= 1.5
        weights[slug] = weight
    return _weighted(rng, weights)


def _best_armor(person, settings, catalog, purse):
    """The armor giving the best AC (bonus plus the Dex it lets count) within
    the budget; the cheaper one on equal AC."""
    dex = person.get("dex_mod", 0)
    best = None
    for slug, item in catalog.items():
        if item["category"] != "armor" or not can_wear(item, settings) or not purse.can(slug):
            continue
        stats = item["stats"]
        max_dex = stats.get("max_dex")
        ac = (stats.get("armor_bonus") or 0) + (min(dex, max_dex) if max_dex is not None else dex)
        key = (ac, -item["cost_cp"], slug)
        if best is None or key > best[0]:
            best = (key, slug)
    return best[1] if best else None


def _best_shield(settings, catalog, purse):
    best = None
    for slug, item in catalog.items():
        if item["category"] != "shield" or not can_wear(item, settings) or not purse.can(slug):
            continue
        if item["name"] == "Shield, tower" or slug == "buckler":
            continue  # a tower shield is for few; a buckler for archers
        key = (item["stats"].get("armor_bonus") or 0, -item["cost_cp"], slug)
        if best is None or key > best[0]:
            best = (key, slug)
    return best[1] if best else None


def _buy_mount(rng, cls, small, purse):
    if cls == "paladin" or (cls in ("fighter", "aristocrat") and rng.random() < 0.5):
        options = ["warpony", "pony"] if small else ["warhorse-heavy", "warhorse-light", "horse-light"]
        saddle = "saddle-military"
    else:
        options = ["pony"] if small else ["horse-light", "donkey-or-mule", "pony"]
        saddle = "saddle-riding"
    for slug in options:
        total = (purse.price(slug) or 0) + (purse.price(saddle) or 0) + (purse.price("bit-and-bridle") or 0)
        if purse.can(slug) and total <= min(purse.left, purse.budget):
            purse.buy(slug)
            purse.buy(saddle)
            purse.buy("bit-and-bridle")
            return slug
    return None


def _uses_poison(rng, person, cls, category):
    """Good people never carry poison; evil ones of fitting classes or jobs often do."""
    alignment = person.get("alignment")
    if is_good(alignment):
        return False
    fitting = cls in POISON_CLASSES or category == "criminal"
    if not fitting:
        return False
    chance = 0.35 if is_evil(alignment) else 0.08
    if category == "criminal" or cls == "rogue":
        chance *= 1.5
    return rng.random() < chance


# --- personal items ------------------------------------------------------------

CONDITION_KEYS = {
    "classes", "not_classes", "alignments", "not_alignments", "races", "categories",
    "not_categories", "professions", "deity", "age_groups", "sex", "min_wealth", "max_wealth",
    "married", "widowed", "spellcaster", "min_level",
}


def meets(conditions, person):
    """Whether a person meets every condition of a personal item."""
    c = conditions or {}
    if "classes" in c and person.get("class") not in c["classes"]:
        return False
    if person.get("class") in c.get("not_classes", ()):
        return False
    if "alignments" in c and person.get("alignment") not in c["alignments"]:
        return False
    if person.get("alignment") in c.get("not_alignments", ()):
        return False
    if "races" in c and person.get("race") not in c["races"]:
        return False
    if "categories" in c and person.get("category") not in c["categories"]:
        return False
    if person.get("category") in c.get("not_categories", ()):
        return False
    if "professions" in c and person.get("profession") not in c["professions"]:
        return False
    if "deity" in c and bool(person.get("deity")) != bool(c["deity"]):
        return False
    if "age_groups" in c and person.get("age_group") not in c["age_groups"]:
        return False
    if "sex" in c and person.get("sex") != c["sex"]:
        return False
    if person.get("wealth_gp", 0) < c.get("min_wealth", 0):
        return False
    if "max_wealth" in c and person.get("wealth_gp", 0) > c["max_wealth"]:
        return False
    if c.get("married") and not person.get("married"):
        return False
    if c.get("widowed") and not person.get("widowed"):
        return False
    if c.get("spellcaster") and not person.get("spellcaster"):
        return False
    if person.get("level", 1) < c.get("min_level", 0):
        return False
    return True


def fill(text, person):
    """Fill {deity}, {partner} and {profession} in a detail; None if one is missing."""
    values = {"deity": person.get("deity"), "partner": person.get("partner"),
              "profession": person.get("profession_name")}
    for key, value in values.items():
        if "{" + key + "}" in text:
            if not value:
                return None
            text = text.replace("{" + key + "}", value)
    return text


def choose_personal_items(rng, person, catalog):
    """One to three personal items: [{"slug", "detail"}].

    catalog: {slug: {"name", "base_weight", "conditions", "details"}}.
    """
    count = rng.choices([1, 2, 3], [3, 4, 2])[0]
    options = {slug: entry for slug, entry in catalog.items() if meets(entry["conditions"], person)}
    chosen = []
    for _ in range(count):
        weights = {slug: entry["base_weight"] for slug, entry in options.items()
                   if slug not in {c["slug"] for c in chosen}}
        slug = _weighted(rng, weights)
        if slug is None:
            break
        entry = options[slug]
        details = [text for text in (fill(d, person) for d in entry.get("details") or ()) if text]
        name = fill(entry["name"], person)
        if name is None:
            continue
        chosen.append({"slug": slug, "detail": rng.choice(details) if details else ""})
    return chosen


# --- Magic items ---------------------------------------------------------------

# Magic items a person buys when the budget allows, after the mundane gear.
# A project rule, after the DMG's advice for characters' wealth: no single
# item costs more than half of a person's wealth; enhancement and the common
# protective items come first, by the person's role; upgrading an item costs
# the difference in price (SRD); some extra rings and wondrous items follow.
MAGIC_SHARE_LIMIT = 0.5
MAGIC_MIN_BUDGET_CP = 5000          # below 50 gp left, no magic at all
POTION = "potion-of-cure-light-wounds"
# Bonus ladders of the protective and ability items: slug prefix -> bonuses.
LADDERS = {
    "cloak": ("cloak-of-resistance-", (1, 2, 3, 4, 5)),
    "ring": ("ring-of-protection-", (1, 2, 3, 4, 5)),
    "amulet": ("amulet-of-natural-armor-", (1, 2, 3, 4, 5)),
    "bracers": ("bracers-of-armor-", (1, 2, 3, 4, 5, 6, 7, 8)),
}
ABILITY_LADDERS = {
    "str": ("belt-of-giant-strength-", (4, 6)), "dex": ("gloves-of-dexterity-", (2, 4, 6)),
    "con": ("amulet-of-health-", (2, 4, 6)), "int": ("headband-of-intellect-", (2, 4, 6)),
    "wis": ("periapt-of-wisdom-", (2, 4, 6)), "cha": ("cloak-of-charisma-", (2, 4, 6)),
}
# How much each role cares for each upgrade.
ROLE_WEIGHTS = {
    "martial": {"weapon": 4, "armor": 3, "shield": 1, "cloak": 2, "ring": 2, "amulet": 1, "ability": 2},
    "arcane": {"cloak": 2, "ring": 2, "bracers": 2, "ability": 3},
    "divine": {"armor": 2, "shield": 1, "weapon": 1, "cloak": 2, "ring": 1, "ability": 3},
    "skilled": {"weapon": 1, "armor": 1, "cloak": 2, "ring": 1, "ability": 1},
}
SKIP_EXTRAS = tuple(prefix for prefix, _b in list(LADDERS.values()) + list(ABILITY_LADDERS.values()))
# Treasure tier by level: which table columns a person draws extras from.
TIERS = ((15, ("minor", "medium", "major")), (8, ("minor", "medium")), (1, ("minor",)))


def magic_role(person, settings):
    magic = person.get("magic") or {}
    if magic.get("kind") == "arcane" and "medium" not in (settings.get("armor") or ()):
        return "arcane"
    if magic.get("kind") == "divine" and person["class"] not in ("paladin", "ranger"):
        return "divine"
    if settings.get("armed", 0) >= 1 and set(settings.get("armor") or ()) & {"medium", "heavy"}:
        return "martial"
    return "skilled"


def choose_magic(rng, person, settings, catalog, purse, main=None, fill=False):
    """Add magic items to the purse (see the notes above). fill: keep going
    until the budget is spent, as far as the items allow."""
    level = person["level"]
    cap = int(purse.wealth * MAGIC_SHARE_LIMIT)
    if min(purse.left, purse.budget) < MAGIC_MIN_BUDGET_CP:
        return
    cls = person["class"]
    adventurer = cls in PC_CLASSES or cls == "warrior"
    if adventurer or rng.random() < 0.2:
        for _ in range(rng.randint(1, 1 + level // 3) if adventurer else 1):
            if POTION in catalog and catalog[POTION]["cost_cp"] <= min(cap, purse.budget):
                purse.buy(POTION)

    magic = person.get("magic") or {}
    castable = sorted(magic.get("castable") or ())
    if castable:
        _buy_spell_items(rng, magic, castable, catalog, purse, cap)

    role = magic_role(person, settings)
    weights = ROLE_WEIGHTS[role]
    owned = {category: next((e for e in purse.items if catalog[e["slug"]]["category"] == category
                             and (category != "weapon" or e["slug"] == main)), None)
             for category in ("weapon", "armor", "shield")}
    key_ability = person.get("key_ability")
    # Upgrades, one at a time, while affordable (and the person keeps going).
    for _ in range(200 if fill else 40):
        options = {}
        for kind, weight in weights.items():
            option = _next_upgrade(kind, owned, purse, catalog, key_ability, cap)
            if option and option[0] <= min(cap, purse.budget, purse.left):
                options[kind] = (weight, option)
        if not options or rng.random() < 0.12 and not fill:
            break
        kind = _weighted(rng, {k: w for k, (w, _o) in options.items()})
        cost, apply = options[kind][1]
        if purse.spend(cost):
            apply()

    # Extras: rings and wondrous items of the person's treasure tier.
    tiers = next(t for lowest, t in TIERS if level >= lowest)
    for attempt in range(12 if fill else 2):
        if attempt < 2 and rng.random() > min(0.8, 0.1 * level) and not fill:
            break
        pool = {slug: sum(item["stats"].get("tiers", {}).get(t, 0) for t in tiers)
                for slug, item in catalog.items()
                if item["category"] == "magic" and item.get("group") in ("ring", "wondrous")
                and not slug.startswith(SKIP_EXTRAS) and not purse.has(slug)
                and item["cost_cp"] is not None and item["cost_cp"] <= min(cap, purse.budget)}
        pool = {slug: weight for slug, weight in pool.items() if weight}
        rings = sum(1 for e in purse.items if catalog[e["slug"]].get("group") == "ring")
        if rings >= 2:
            pool = {slug: w for slug, w in pool.items() if catalog[slug].get("group") != "ring"}
        slug = _weighted(rng, pool)
        if slug:
            purse.buy(slug)


def _buy_spell_items(rng, magic, castable, catalog, purse, cap):
    """A caster's wand and scrolls of spells they can cast."""
    kind = magic.get("kind")
    spells = set(castable)
    scrolls = sorted(slug for slug, item in catalog.items()
                     if item.get("group") == "scroll" and item["stats"].get("magic") == kind
                     and item["stats"].get("spell") in spells)
    for _ in range(rng.randint(0, 4)):
        affordable = [s for s in scrolls if catalog[s]["cost_cp"] <= min(cap, purse.budget)]
        if not affordable:
            break
        purse.buy(rng.choice(affordable))
    wands = sorted(slug for slug, item in catalog.items()
                   if item.get("group") == "wand" and item["stats"].get("spell") in spells
                   and item["cost_cp"] <= min(cap, purse.budget))
    if wands and rng.random() < 0.5:
        healing = [w for w in wands if "cure" in w]
        purse.buy(rng.choice(healing) if healing and kind == "divine" else rng.choice(wands))


def _next_upgrade(kind, owned, purse, catalog, key_ability, cap):
    """(cost, apply) for the next step of one kind of upgrade, or None.

    The cost is the price difference; the upgraded item itself may not be
    worth more than cap."""
    if kind in ("weapon", "armor", "shield"):
        entry = owned.get(kind)
        if not entry or entry.get("count", 1) != 1:
            return None
        bonus = entry.get("enhancement", 0)
        if bonus >= 5:
            return None
        item = catalog[entry["slug"]]
        old = entry_value_cp(entry, item)
        new = entry_value_cp({**entry, "enhancement": bonus + 1}, item)
        if new > cap:
            return None

        def apply():
            entry["enhancement"] = bonus + 1
            entry.pop("masterwork", None)
        return new - old, apply
    if kind == "ability":
        if not key_ability or key_ability not in ABILITY_LADDERS:
            return None
        prefix, bonuses = ABILITY_LADDERS[key_ability]
    else:
        prefix, bonuses = LADDERS[kind]
        if kind == "bracers" and owned.get("armor"):
            return None
    current = next((e for e in purse.items if e["slug"].startswith(prefix)), None)
    have = int(current["slug"][len(prefix):]) if current else 0
    higher = [b for b in bonuses if b > have and f"{prefix}{b}" in catalog]
    if not higher:
        return None
    new_slug = f"{prefix}{higher[0]}"
    if catalog[new_slug]["cost_cp"] > cap:
        return None
    old_cost = catalog[current["slug"]]["cost_cp"] if current else 0
    cost = catalog[new_slug]["cost_cp"] - old_cost
    if kind == "ring" and not current and sum(
            1 for e in purse.items if catalog[e["slug"]].get("group") == "ring") >= 2:
        return None

    def apply():
        if current:
            purse.items.remove(current)
        purse.items.append({"slug": new_slug, "count": 1})
    return cost, apply
