"""What a business has for sale: its fortune, its stock and its prices.

Pure maths with a seeded random generator (the caller passes one made with
make_rng); no Django.

A business type's stock (rules.BusinessType.stock) lists fixed entries
("name", "tier" poor/average/rich, "kind" goods/menu/service/magic/fee,
"price_cp", "unit", optionally "from": the smallest community size it
appears in, "local": resource slugs of which one must be local, ...) and draws from the SRD items ("items": a list of
slugs, or "pool": a category and group, with "count": [fewest, most]).
Each business of the type carries its own selection:

1. Fortune (business_fortune): how well the business does, from failing
   (-2) to thriving (+2). It follows the settlement's wealth slider, how
   well staffed the business is, and chance.
2. Tiers: every fixed entry is carried with a chance by its tier. Plain
   goods are nearly always there; the average and rich ones are likelier in
   a larger and wealthier settlement and a business doing well. Services
   need no stock, so they are a little likelier.
3. The DMG gp limit (DMG Table 5-2): no goods are stocked whose price is
   above the gp limit of the community's size. Services and commissions
   are made to order and have no limit.
4. Draws: the given number of SRD items, among those under the gp limit;
   one doing well carries a few more, one doing badly a few fewer. Magic
   draws follow the magic slider. Weapons, armour and shields may come in
   a masterwork version (SRD: +300 gp a weapon, +150 gp armour or a shield).
5. Prices: the base price x the settlement's price level (a wealthy place
   is dearer) x the business's markup (one doing well charges more, one
   doing badly sells cheap) x the item's own variation, rounded to coins
   people would ask for. SRD and magic items vary less.
6. Quantities: goods and magic items are counted, plain goods by the
   dozen, rich ones one or two; a business doing badly has run out of
   some of them.
7. Local resources (engine/resources.py, price_rules): goods and dishes
   made from a local resource are cheaper and carried a little more often;
   those made from a resource the settlement must import are dearer and
   carried a little less often. Each row notes its "origin".
8. Fees (kind "fee"): the official charges of town halls, courts, tax
   offices, tolls and the like. They are the settlement's tariff, not a
   shop's prices: always listed (from their size on), priced at the base x
   the settlement's price level only, the same at every office of the kind.
9. Buildings of the peoples (engine/race_buildings.py): any entry may have a
   "stage" (sold from that stage of the building on). A draw may have a
   "quality", a way of making of their own: {"name": "Clan-forged {item}",
   "description", "price_cp": {"weapon": 60000, ...} on top of the item's
   price}. {"spells": [slugs], "count"} are spells for hire: only those that
   a caster of the building's race who lives here can cast, at the SRD's
   price (caster level x spell level x 10 gp, half of it for level 0).
   Kind "event" is a show or bout (engine/bouts.py); "always": true marks an
   entry that is never missing.
"""
from engine.bouts import validate_bout
from engine.resources import AVAILABILITY_SHIFT, price_effect


SIZE_GP_LIMIT = {             # DMG Table 5-2, gp
    "Thorp": 40, "Hamlet": 100, "Village": 200, "Small town": 800, "Large town": 3_000,
    "Small city": 15_000, "Large city": 40_000, "Metropolis": 100_000,
}
SIZE_ORDER = list(SIZE_GP_LIMIT)

TIERS = ("poor", "average", "rich")
KINDS = ("goods", "menu", "magic", "service", "event", "fee")
UNCOUNTED = ("service", "event", "fee")  # made to order or watched: no gp limit, no number in stock
FORTUNES = {-2: "failing", -1: "struggling", 0: "getting by", 1: "doing well", 2: "thriving"}

MARKUP = {-2: 0.85, -1: 0.93, 0: 1.0, 1: 1.07, 2: 1.15}
JITTER = (0.85, 1.2)            # an item's own price variation
CATALOG_JITTER = (0.95, 1.08)   # SRD and magic items: listed prices vary less
PRICE_LEVEL_SPAN = 0.2          # wealth 0 -> x0.8, 100 -> x1.2
MASTERWORK_CP = {"weapon": 30000, "armor": 15000, "shield": 15000}
POOR_TOP_CP = 200               # drawn items: up to 2 gp count as poor
AVERAGE_TOP_CP = 5000           # up to 50 gp average, above rich
CATEGORY_KINDS = {"magic": "magic", "service": "service", "food": "menu"}  # drawn items; "kind" overrides
MIN_ITEMS = 3                   # a business carries at least this many entries
SOLD_OUT = 0.25                 # a failing business has run out of a quarter


def _clip(value, low, high):
    return max(low, min(high, value))


def business_fortune(rng, wealth, staffing):
    """How well a business does: -2 (failing) to +2 (thriving).

    wealth: the settlement's slider (0-100); staffing: where the staff count
    lies within the type's range (0 the fewest, 1 the most)."""
    score = (wealth - 50) / 50 * 0.6 + (staffing - 0.5) * 0.8 + rng.gauss(0, 0.6)
    for limit, fortune in ((-1.0, -2), (-0.35, -1), (0.35, 0), (1.0, 1)):
        if score < limit:
            return fortune
    return 2


def business_standing(rng, wealth, fortune):
    """Who a business is for: -2 (humble) to +2 (splendid), mostly from the
    wealth of its district (0-100), a little from how well it does."""
    score = (wealth - 50) / 30 + 0.25 * fortune + rng.gauss(0, 0.5)
    for limit, standing in ((-1.5, -2), (-0.5, -1), (0.5, 0), (1.5, 1)):
        if score < limit:
            return standing
    return 2


def tier_chances(size, wealth, fortune):
    """The chance each tier's fixed entries are carried."""
    rank = SIZE_ORDER.index(size)
    shift = (wealth - 50) / 50
    return {
        "poor": _clip(0.8 - 0.08 * max(0, fortune), 0.3, 0.95),
        "average": _clip(0.3 + 0.1 * fortune + 0.06 * rank + 0.15 * shift, 0.05, 0.95),
        "rich": _clip(0.02 + 0.07 * rank + 0.12 * fortune + 0.2 * shift, 0.0, 0.9),
    }


def round_price(cp):
    """Prices people would ask: copper under 1 gp, then silver, then gold."""
    if cp <= 0:
        return 0
    step = 1 if cp < 100 else 10 if cp < 1000 else 50 if cp < 10000 else 100
    return max(1, int(round(cp / step)) * step)


def _tier_of(cp):
    return "poor" if cp <= POOR_TOP_CP else "average" if cp <= AVERAGE_TOP_CP else "rich"


def _quantity(rng, tier, kind, fortune):
    if kind == "menu" or kind in UNCOUNTED:
        return None
    if kind == "magic":
        count = rng.randint(1, 2)
    else:
        count = {"poor": rng.randint(6, 30), "average": rng.randint(2, 10), "rich": rng.randint(1, 3)}[tier]
    count = max(1, round(count * (1 + 0.25 * fortune)))
    if fortune < 0 and rng.random() < SOLD_OUT * -fortune / 2:
        return 0
    return count


def stock_for(rng, entries, catalog, size, wealth, magic, fortune, prices=(), local=(), stage=0,
              casters=(), spells=None):
    """The stock of one business: a list of rows ("name", "description",
    "tier", "kind", "unit", "price_cp", "quantity", "skill", "dc", "item",
    "masterwork"), goods first, then cheapest first within each kind.

    entries: the type's stock list; catalog: {slug: {"name", "description",
    "category", "group", "cost_cp"}} with the SRD items the draws may use;
    size: the community size name; wealth, magic: the sliders (0-100);
    prices: engine.resources.price_rules for the settlement; local: the
    slugs of its local resources (an entry with "local" needs one of them);
    stage: the building's stage (0: an ordinary business); casters: the
    spellcasters of its race who live here, [{"name": the class, "list": its
    spell list, "level": caster level, "top": highest spell level}]; spells:
    {slug: {"name", "levels": {spell list: level}}} for the spells for hire."""
    limit = SIZE_GP_LIMIT[size] * 100
    chances = tier_chances(size, wealth, fortune)
    level = 1 + (wealth - 50) / 50 * PRICE_LEVEL_SPAN
    markup = MARKUP[fortune]
    rows, skipped = [], []

    def add(base, tier, kind, jitter, **fields):
        factor, origin = price_effect(prices, fields["name"], kind)
        price = round_price(base * level * markup * factor * rng.uniform(*jitter)) if base else 0
        rows.append({"tier": tier, "kind": kind, "price_cp": price,
                     "quantity": _quantity(rng, tier, kind, fortune), "origin": origin, **fields})

    rank = SIZE_ORDER.index(size)
    for entry in entries:
        if entry.get("stage", 0) > stage:
            continue
        if "spells" in entry:
            for row in _spells_for_hire(rng, entry, casters, spells or {}):
                add(row.pop("base"), "rich" if row["cp"] > AVERAGE_TOP_CP else "average", "service", CATALOG_JITTER,
                    **{key: value for key, value in row.items() if key != "cp"})
            continue
        if "name" in entry:
            kind = entry["kind"]
            if entry.get("from") and SIZE_ORDER.index(entry["from"]) > rank:
                continue
            if entry.get("local") and not set(entry["local"]) & set(local):
                continue
            if kind == "fee":
                rows.append({"tier": entry["tier"], "kind": kind, "quantity": None, "origin": "",
                             "price_cp": round_price(entry["price_cp"] * level), "name": entry["name"],
                             "description": entry.get("description", ""), "unit": entry.get("unit", ""),
                             "skill": entry.get("skill") or "", "dc": entry.get("dc"), "item": None,
                             "masterwork": False})
                continue
            if kind not in UNCOUNTED and entry["price_cp"] > limit:
                continue
            chance = chances[entry["tier"]] + (0.1 if kind in UNCOUNTED else 0)
            origin = price_effect(prices, entry["name"], kind)[1]
            chance += AVAILABILITY_SHIFT if origin == "local" else -AVAILABILITY_SHIFT if origin else 0
            if rng.random() >= chance and not entry.get("always"):
                skipped.append(entry)
                continue
            add(entry["price_cp"], entry["tier"], kind, JITTER, name=entry["name"],
                description=entry.get("description", ""), unit=entry.get("unit", ""),
                skill=entry.get("skill") or "", dc=entry.get("dc"), item=None, masterwork=False)
            continue
        if "items" in entry:
            slugs = [s for s in entry["items"] if s in catalog]
        else:
            pool = entry["pool"]
            slugs = sorted(s for s, i in catalog.items()
                           if i["category"] == pool["category"] and i["group"] == pool["group"])
        slugs = [s for s in slugs if catalog[s]["cost_cp"] is not None and catalog[s]["cost_cp"] <= limit]
        low, high = entry["count"]
        count = rng.randint(low, high)
        if any(catalog[s]["category"] == "magic" for s in slugs):
            count = round(count * magic / 50)
        count = _clip(count + (1 if fortune > 0 else -1 if fortune < 0 else 0), 0, len(slugs))
        for slug in rng.sample(slugs, count):
            item = catalog[slug]
            quality = entry.get("quality")
            extra = quality["price_cp"].get(item["category"], 0) if quality else MASTERWORK_CP.get(item["category"], 0)
            if quality and (item["cost_cp"] + extra > limit or item["category"] not in quality["price_cp"]):
                continue
            masterwork = not quality and bool(extra) and item["cost_cp"] + extra <= limit and \
                rng.random() < entry.get("masterwork", 0)
            base = item["cost_cp"] + (extra if masterwork or quality else 0)
            kind = entry.get("kind") or CATEGORY_KINDS.get(item["category"], "goods")
            add(base, _tier_of(base), kind, CATALOG_JITTER,
                name=quality["name"].format(item=item["name"].lower()) if quality
                else ("Masterwork " + item["name"].lower()) if masterwork else item["name"],
                description=quality.get("description", "") if quality else "", unit="each", skill=entry.get("skill") or "", dc=entry.get("dc"),
                item=slug, masterwork=masterwork)

    # Even a failing shop has something on the shelf: the cheapest it skipped.
    for entry in sorted(skipped, key=lambda e: (TIERS.index(e["tier"]), e["price_cp"])):
        if len(rows) >= MIN_ITEMS:
            break
        add(entry["price_cp"], entry["tier"], entry["kind"], JITTER, name=entry["name"],
            description=entry.get("description", ""), unit=entry.get("unit", ""),
            skill=entry.get("skill") or "", dc=entry.get("dc"), item=None, masterwork=False)

    rows.sort(key=lambda r: (KINDS.index(r["kind"]), r["price_cp"], r["name"]))
    return rows


def _spells_for_hire(rng, entry, casters, spells):
    """The spells of an entry that someone here can cast, by the caster with
    the lowest level who can (the price goes by it)."""
    rows = []
    for slug in entry["spells"]:
        spell = spells.get(slug)
        able = [(caster["level"], caster["name"], spell["levels"][caster["list"]]) for caster in casters
                if caster["level"] and spell["levels"].get(caster["list"], 99) <= caster["top"]] if spell else []
        if able:
            level, name, spell_level = min(able)
            cp = level * (spell_level * 1000 if spell_level else 500)
            rows.append({"base": cp, "cp": cp, "name": f"Spell: {spell['name']}",
                         "description": f"The caster is {'an' if name[0] in 'AEIOU' else 'a'} {name.lower()} of caster level {level}.",
                         "unit": "casting", "skill": "", "dc": None, "item": None, "masterwork": False})
    low, high = entry["count"]
    return rng.sample(rows, min(len(rows), rng.randint(low, high)))


def validate_stock(stock):
    """Raise ValueError if a business type's stock list is malformed."""
    if not isinstance(stock, list):
        raise ValueError("stock must be a list")
    for number, entry in enumerate(stock, 1):
        where = f"stock entry {number}"
        if not isinstance(entry, dict):
            raise ValueError(f"{where}: must be an object")
        stage = entry.get("stage", 0)
        if not isinstance(stage, int) or isinstance(stage, bool) or stage < 0:
            raise ValueError(f"{where}: stage must be a number, 0 or more")
        if "name" in entry:
            if not entry["name"]:
                raise ValueError(f"{where}: name is empty")
            if entry.get("tier") not in TIERS:
                raise ValueError(f"{where}: tier must be one of {', '.join(TIERS)}")
            if entry.get("kind") not in KINDS:
                raise ValueError(f"{where}: kind must be one of {', '.join(KINDS)}")
            if not isinstance(entry.get("price_cp"), int) or entry["price_cp"] < 0:
                raise ValueError(f"{where}: price_cp must be a whole number of copper, 0 or more")
            if entry.get("dc") is not None and not isinstance(entry["dc"], int):
                raise ValueError(f"{where}: dc must be a number or null")
            if entry.get("from") is not None and entry["from"] not in SIZE_ORDER:
                raise ValueError(f"{where}: from must be one of {', '.join(SIZE_ORDER)}")
            if entry.get("bout") is not None:
                if entry["kind"] != "event":
                    raise ValueError(f"{where}: only an entry of kind event can have a bout")
                try:
                    validate_bout(entry["bout"])
                except ValueError as error:
                    raise ValueError(f"{where}: {error}")
            local = entry.get("local")
            if local is not None and not (isinstance(local, list) and all(isinstance(r, str) and r for r in local)):
                raise ValueError(f"{where}: local must be a list of resource slugs")
            continue
        if "spells" in entry:
            if not isinstance(entry["spells"], list) or not entry["spells"] \
                    or not all(isinstance(slug, str) for slug in entry["spells"]):
                raise ValueError(f"{where}: spells must be a list of spell slugs")
        elif "items" in entry:
            if not isinstance(entry["items"], list) or not entry["items"]:
                raise ValueError(f"{where}: items must be a list of item slugs")
        elif "pool" in entry:
            pool = entry["pool"]
            if not isinstance(pool, dict) or not pool.get("category") or "group" not in pool:
                raise ValueError(f"{where}: pool needs a category and a group")
        else:
            raise ValueError(f"{where}: needs a name (a fixed entry), items, a pool or spells")
        if entry.get("quality") is not None:
            _validate_quality(entry["quality"], where)
        count = entry.get("count")
        if not (isinstance(count, list) and len(count) == 2 and all(isinstance(n, int) for n in count)
                and 0 <= count[0] <= count[1]):
            raise ValueError(f"{where}: count must be [fewest, most]")
        if entry.get("kind") is not None and entry["kind"] not in KINDS:
            raise ValueError(f"{where}: kind must be one of {', '.join(KINDS)}")
        if not 0 <= entry.get("masterwork", 0) <= 1:
            raise ValueError(f"{where}: masterwork is a chance from 0 to 1")


def _validate_quality(quality, where):
    if not isinstance(quality, dict) or not isinstance(quality.get("name"), str) or "{item}" not in quality["name"]:
        raise ValueError(f"{where}: quality needs a name with {{item}} in it, e.g. \"Clan-forged {{item}}\"")
    try:
        quality["name"].format(item="x")
    except (KeyError, IndexError, ValueError):
        raise ValueError(f"{where}: the quality's name may use only {{item}}")
    prices = quality.get("price_cp")
    if not isinstance(prices, dict) or not prices or not all(
            isinstance(cp, int) and not isinstance(cp, bool) and cp >= 0 for cp in prices.values()):
        raise ValueError(f"{where}: quality needs price_cp by item category, e.g. {{\"weapon\": 60000}}")
