"""Local resources: what a settlement's land and water give, and what it lacks.

Pure maths with seeded randomness; no Django. The catalogue is
rules.Resource (rules/data/srd/resources.json): {slug: {"name", "category",
"rarity", "terrains", "climates", "producers", "users", "goods", "staple"}}.

1. Draw (draw_resources): a settlement has a few resources, more the larger
   it is, since a larger place draws on a wider area (SIZE_COUNTS, a project
   decision). Those the owner picked by hand come first and always; the rest
   are drawn by weight among the suitable ones (any one of their terrains
   and any one of their climates; an empty list means anywhere): common
   ones likelier than rare ones, and a resource that fits several of the
   settlement's tags likelier still. At most one legendary resource.
   Each gets an abundance: 1 local, 2 plentiful, 3 abundant.
2. Businesses (business_factors): a resource's producers become more common
   (x1.5 / x2 / x2.5 by abundance), its users a little (x1.15 / x1.3 /
   x1.45). Factors multiply; at most MAX_BUSINESS_FACTOR in all.
3. Needs and surplus (needs_and_surplus): demand for a resource comes from
   the businesses here that produce or use it and, for staples, from the
   population. A demanded resource that is not local is a need; local ones
   are the surplus, the most abundant and valuable first.
4. Prices (price_rules): goods made from a local resource are cheaper
   (-15% / -25% / -35%); goods made from a need are imported and dearer,
   +15% with full trade access up to +50% with none. Both are scaled by the
   rules setting "resource price strength" (100% standard). Only goods and
   menu entries change, not services or magic.
"""
import functools
import re

RARITIES = ("common", "uncommon", "rare", "legendary")
RARITY_WEIGHT = {"common": 10.0, "uncommon": 4.0, "rare": 1.0, "legendary": 0.25}
RARITY_VALUE = {"common": 1, "uncommon": 2, "rare": 4, "legendary": 8}
TERRAIN_FIT = 0.5                 # each further matching tag: weight x1.5, x2, ...
# Abundance 1-3 by rarity: weights of local, plentiful, abundant.
ABUNDANCE_WEIGHTS = {"common": (3, 4, 3), "uncommon": (5, 3, 1), "rare": (7, 2, 0.5),
                     "legendary": (1, 0, 0)}
ABUNDANCE_NAMES = {1: "local", 2: "plentiful", 3: "abundant"}
SIZE_COUNTS = {
    "Thorp": (2, 4), "Hamlet": (3, 5), "Village": (4, 7), "Small town": (5, 8), "Large town": (6, 10),
    "Small city": (8, 12), "Large city": (10, 15), "Metropolis": (15, 20),
}
MAX_LEGENDARY = 1
PRODUCER_STEP = 0.5               # producers x(1 + 0.5 x abundance)
USER_STEP = 0.15                  # users x(1 + 0.15 x abundance)
MAX_BUSINESS_FACTOR = 4.0
LOCAL_DISCOUNT = {1: 0.15, 2: 0.25, 3: 0.35}
IMPORT_MARKUP = (0.15, 0.35)      # +15%, plus up to +35% more without trade access
PRICED_KINDS = ("goods", "menu")
AVAILABILITY_SHIFT = 0.15         # local goods carried a little more often, imports less
TOP = 10
STAPLE_DEMAND = 1 / 100           # a staple's demand per inhabitant
PRODUCER_DEMAND = 0.5             # a producer business needs its resource half as much as a user


def suitable(resource, tags):
    """Whether a resource fits a settlement's tags (terrain/water and climate)."""
    terrains, climates = resource.get("terrains") or (), resource.get("climates") or ()
    return (not terrains or bool(set(terrains) & tags)) and (not climates or bool(set(climates) & tags))


def _weighted_pick(rng, weights):
    keys = sorted(weights)
    return rng.choices(keys, [weights[k] for k in keys])[0]


def _abundance(rng, rarity):
    return rng.choices((1, 2, 3), ABUNDANCE_WEIGHTS[rarity])[0]


def draw_resources(rng, catalog, size, tags, chosen=(), only=False):
    """The settlement's resources: {slug: abundance}.

    chosen: slugs picked by hand (always there, suitable or not); only: no
    others are drawn."""
    result = {}
    for slug in sorted(set(chosen)):
        if slug in catalog:
            result[slug] = _abundance(rng, catalog[slug]["rarity"])
    if only:
        return result
    low, high = SIZE_COUNTS[size]
    count = rng.randint(low, high)
    legendary = sum(1 for slug in result if catalog[slug]["rarity"] == "legendary")
    weights = {}
    for slug, resource in catalog.items():
        if slug in result or not suitable(resource, tags):
            continue
        fits = len(set(resource.get("terrains") or ()) & tags)
        weights[slug] = RARITY_WEIGHT[resource["rarity"]] * (1 + TERRAIN_FIT * max(0, fits - 1))
    while len(result) < count and weights:
        if legendary >= MAX_LEGENDARY:
            weights = {s: w for s, w in weights.items() if catalog[s]["rarity"] != "legendary"}
            if not weights:
                break
        slug = _weighted_pick(rng, weights)
        del weights[slug]
        result[slug] = _abundance(rng, catalog[slug]["rarity"])
        legendary += catalog[slug]["rarity"] == "legendary"
    return result


def business_factors(resources, catalog):
    """{business slug: factor} from the settlement's resources."""
    factors = {}
    for slug, abundance in sorted(resources.items()):
        resource = catalog[slug]
        for business in resource.get("producers") or ():
            factors[business] = factors.get(business, 1.0) * (1 + PRODUCER_STEP * abundance)
        for business in resource.get("users") or ():
            if business not in (resource.get("producers") or ()):
                factors[business] = factors.get(business, 1.0) * (1 + USER_STEP * abundance)
    return {business: min(MAX_BUSINESS_FACTOR, factor) for business, factor in factors.items()}


def demand(catalog, business_counts, population):
    """{resource slug: demand}: what the settlement's businesses and people
    would use of each resource, local or not."""
    result = {}
    for slug, resource in catalog.items():
        value = sum(business_counts.get(b, 0) for b in resource.get("users") or ())
        value += PRODUCER_DEMAND * sum(business_counts.get(b, 0) for b in resource.get("producers") or ())
        if resource.get("staple"):
            value += population * STAPLE_DEMAND
        if value > 0:
            result[slug] = value
    return result


def needs_and_surplus(resources, catalog, business_counts, population, top=TOP):
    """(needs, surplus): up to `top` resource slugs each.

    needs: demanded but not local, most demanded first (legendary ones are
    never needed); surplus: the local ones, the most abundant and valuable
    first, then by how little the settlement itself uses."""
    wanted = demand(catalog, business_counts, population)
    needs = sorted((slug for slug in wanted if slug not in resources
                    and catalog[slug]["rarity"] != "legendary"),
                   key=lambda slug: (-wanted[slug], slug))[:top]
    surplus = sorted(resources, key=lambda slug: (
        -resources[slug] * RARITY_VALUE[catalog[slug]["rarity"]], wanted.get(slug, 0), slug))[:top]
    return needs, surplus


def known_for(resources, catalog, top=3):
    """Up to `top` resources the settlement is known for: legendary ones,
    then the rarest and most abundant."""
    ranked = sorted(resources, key=lambda slug: (
        catalog[slug]["rarity"] != "legendary",
        -resources[slug] * RARITY_VALUE[catalog[slug]["rarity"]], slug))
    return [slug for slug in ranked
            if catalog[slug]["rarity"] != "common" or resources[slug] == 3][:top]


def goods_pattern(words):
    """A regular expression that finds any of the words in a stock name."""
    if not words:
        return None
    return _pattern(tuple(sorted(set(words), key=lambda w: (-len(w), w))))


@functools.lru_cache(maxsize=4096)
def _pattern(words):
    return re.compile(r"\b(?:" + "|".join(re.escape(w) for w in words) + r")\b", re.IGNORECASE)


def price_rules(resources, needs, catalog, strength, trade_access):
    """[(pattern, factor, origin)]: the first matching rule sets a stock
    entry's price factor and origin ("local" or "import"). Local first.

    strength: the rules setting in percent; trade_access: the slider."""
    scale = strength / 100
    rules = []
    for slug in sorted(resources, key=lambda s: (-resources[s], s)):
        pattern = goods_pattern(catalog[slug].get("goods"))
        if pattern:
            rules.append((pattern, 1 - LOCAL_DISCOUNT[resources[slug]] * scale, "local"))
    markup = (IMPORT_MARKUP[0] + IMPORT_MARKUP[1] * (1 - trade_access / 100)) * scale
    for slug in needs:
        pattern = goods_pattern(catalog[slug].get("goods"))
        if pattern:
            rules.append((pattern, 1 + markup, "import"))
    return rules


def price_effect(rules, name, kind):
    """(factor, origin) for one stock entry; (1.0, "") when nothing applies."""
    if kind not in PRICED_KINDS:
        return 1.0, ""
    for pattern, factor, origin in rules:
        if pattern.search(name):
            return factor, origin
    return 1.0, ""


def validate_resource(resource, business_slugs=None):
    """Raise ValueError if a resource's lists are malformed."""
    from engine.parameters import TAG_GROUPS

    places = set(TAG_GROUPS["terrain"][1]) | set(TAG_GROUPS["water"][1])
    climates = set(TAG_GROUPS["climate"][1])
    for key in ("terrains", "climates", "producers", "users", "goods"):
        value = resource.get(key) or []
        if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
            raise ValueError(f"{key} must be a list of words")
    unknown = set(resource.get("terrains") or ()) - places
    if unknown:
        raise ValueError(f"terrains: unknown tag(s) {sorted(unknown)}")
    unknown = set(resource.get("climates") or ()) - climates
    if unknown:
        raise ValueError(f"climates: unknown climate(s) {sorted(unknown)}")
    if business_slugs is not None:
        unknown = set(resource.get("producers") or ()) | set(resource.get("users") or ())
        unknown -= business_slugs
        if unknown:
            raise ValueError(f"unknown business type(s) {sorted(unknown)}")



def stock_names(entries, items):
    """The names a stock list can show: its fixed entries and the SRD items
    its draws may pick (items: {slug: {"name", "category", "group"}})."""
    names = []
    for entry in entries or ():
        if "name" in entry:
            names.append(entry["name"])
        elif "items" in entry:
            names += [items[slug]["name"] for slug in entry["items"] if slug in items]
        elif "pool" in entry:
            pool = entry["pool"]
            names += [i["name"] for _slug, i in sorted(items.items())
                      if i["category"] == pool.get("category") and i["group"] == pool.get("group")]
    return names


def audit(catalog, stock, items, resources=None, businesses=None):
    """Whether the resources, the businesses' stock and the SRD items fit
    together: {"errors": [...], "warnings": [...]}, plain sentences.

    catalog: the resources as above; stock: {business slug: its stock list
    (engine/stock.py)}; items: {slug: {"name", "category", "group"}};
    resources, businesses: check only these (slugs; None: all), as an edit
    of one entry can only break its own part of the chain.

    Errors (the chain is broken):
    - a resource no business works or uses, or with no goods words;
    - a resource none of whose businesses sells anything its goods words
      name, so it changes no price ("orphaned");
    - a business type, resource or item named that does not exist;
    - a stock draw from a pool that holds no items.
    Warnings (worth a look, harmless):
    - a goods word no stock entry contains (a typo, or goods nobody sells
      yet; a hand-edited stock may still use it);
    - a goods word of two resources (the more abundant local one prices it);
    - a business listed as both producer and user of one resource;
    - one stock list naming the same entry twice."""
    errors, warnings = [], []
    whole = resources is None and businesses is None
    checked = sorted(catalog if resources is None else set(resources) & set(catalog))
    # Only the businesses the checked part touches; the words no stock
    # contains only when everything is checked (they are warnings).
    needed = set(stock) if whole else (set(businesses or ()) | {
        b for slug in checked for b in (catalog[slug].get("producers") or ()) + (catalog[slug].get("users") or ())})
    names = {business: stock_names(stock[business], items) for business in needed if business in stock}
    # One text per business and one for all: a word is looked up once in
    # each instead of name by name (names never hold a line break).
    texts = {business: "\n".join(found) for business, found in names.items()}
    every = "\n".join(texts[business] for business in sorted(texts))
    owners = {}
    for slug in checked:
        resource = catalog[slug]
        name = resource.get("name") or slug
        producers, users = list(resource.get("producers") or ()), list(resource.get("users") or ())
        trades = producers + [u for u in users if u not in producers]
        unknown = sorted(set(trades) - set(stock))
        if unknown:
            errors.append(f"{name}: unknown business type(s) {', '.join(unknown)}.")
        if not trades:
            errors.append(f"{name}: no business works or uses it, so it changes nothing.")
        both = sorted(set(producers) & set(users))
        if both:
            warnings.append(f"{name}: {', '.join(both)} both produce and use it.")
        words = [w.strip() for w in resource.get("goods") or () if w.strip()]
        if not words:
            errors.append(f"{name}: no goods words, so no price changes with it.")
        for word in words:
            owners.setdefault(word.lower(), []).append(name)
            if whole and not goods_pattern([word]).search(every):
                warnings.append(f"{name}: “{word}” is in no stock entry's name.")
        pattern = goods_pattern(words)
        if pattern and trades and not any(pattern.search(texts.get(b, "")) for b in trades):
            errors.append(f"{name}: none of its businesses ({', '.join(trades)}) sells anything made of it.")
    for word, holders in sorted(owners.items()):
        if len(holders) > 1:
            warnings.append(f"“{word}” is a goods word of {', '.join(holders)}.")
    for business in sorted(stock if businesses is None else set(businesses) & set(stock)):
        seen = set()
        for number, entry in enumerate(stock[business] or (), 1):
            where = f"{business}, stock entry {number}"
            for local in entry.get("local") or ():
                if local not in catalog:
                    errors.append(f"{where}: unknown resource {local}.")
            if "items" in entry:
                missing = sorted(set(entry["items"]) - set(items))
                if missing:
                    errors.append(f"{where}: unknown item(s) {', '.join(missing)}.")
            elif "pool" in entry and not stock_names([entry], items):
                pool = entry["pool"]
                errors.append(f"{where}: no items in the pool {pool.get('category')} / {pool.get('group')}.")
        for name in names.get(business, ()):
            if name.lower() in seen:
                warnings.append(f"{business}: “{name}” is in its stock twice.")
            seen.add(name.lower())
    return {"errors": errors, "warnings": warnings}
