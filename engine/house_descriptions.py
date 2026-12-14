"""Short descriptions of the town map's buildings (map step 6).

Pure Python with seeded randomness (make_rng); no Django. The text is
generated content like the names of people and businesses, in English.

A description is built from facts about one building (world/townmap.py
building_facts): its size and the wealth tier of who lives there, its
business, its households; the district's type and wealth; the settlement's
size, climate, terrain, conditions and local resources. Those facts decide
what is possible (stone walls where stone is quarried, a flat roof in the
desert, bee skeps where bees are kept, a shrine to the household's god);
the seed picks among the possibilities and among several wordings of each.
docs/generator-design.md, "Town map", "Building descriptions".
"""
from engine.rng import make_rng, weighted_choice

FEET = 3.2808  # feet per metre: sizes are given in feet, as the rules do

STONE = ("building-stone", "granite", "limestone", "marble")
WOOD = ("oak", "pine", "hardwoods", "yew-and-ash", "firewood", "darkwood")

# Walls: the material, as an adjective before the noun.
WALLS = {
    "ashlar": "dressed-stone", "marble": "marble-faced", "stone": "stone-built", "granite": "granite",
    "limestone": "limestone", "brick": "brick", "timber": "timber-framed", "plank": "plank-walled",
    "wattle": "wattle-and-daub", "cob": "cob-walled", "log": "log", "mudbrick": "mud-brick",
    "reed": "reed-walled", "turf": "turf-walled", "bamboo": "bamboo", "stilts": "stilted timber",
    "rock": "rock-hewn",
}
ROOFS = {
    "slate": ["a slate roof", "a roof of grey slates", "a steep slate roof"],
    "tile": ["a roof of red tiles", "a tiled roof", "a roof of weathered clay tiles"],
    "shingle": ["a shingled roof", "a roof of wooden shingles", "a roof of silvered oak shingles"],
    "thatch": ["a steep thatched roof", "a thatch gone grey with age", "a fresh straw thatch",
               "a sagging thatch"],
    "reed": ["a reed-thatched roof", "a thick roof of river reeds"],
    "turf": ["a turf roof", "a grass-grown turf roof"],
    "flat": ["a flat roof where the family sleeps on hot nights", "a flat roof reached by an outside stair",
             "a flat, whitewashed roof"],
    "palm": ["a roof of palm thatch", "a steep roof of palm fronds"],
    "lead": ["a lead roof", "a roof sheathed in lead"],
}
NOUNS = {
    0: ["hovel", "cottage", "shack", "hut"],
    1: ["cottage", "house", "small house"],
    2: ["house", "house", "townhouse"],
    3: ["townhouse", "house", "merchant's house"],
    4: ["mansion", "hall", "great house"],
}
VILLAGE_NOUNS = {0: ["hut", "hovel", "cottage"], 1: ["cottage", "longhouse"], 2: ["farmhouse", "cottage"],
                 3: ["farmhouse", "house"], 4: ["manor house", "hall"]}

FRONTS = {
    0: ["The door hangs crooked on leather hinges.", "Its one window is stopped with oiled cloth.",
        "A curtain of sacking serves for a door.", "The daub has cracked and been patched with mud.",
        "Smoke finds its own way out through the roof.", "The floor inside is beaten earth."],
    1: ["Plain board shutters close its windows.", "A bench stands by the door.",
        "A soot-blackened chimney leans over the street.", "The walls were limewashed once, years ago.",
        "The step is worn hollow by many feet."],
    2: ["Its windows are glazed with horn.", "A carved lintel crowns the door.",
        "The upper floor juts out over the street.", "Window boxes hold a few hardy flowers.",
        "The door is painted a cheerful green.", "A brass hook by the door holds a lantern at night."],
    3: ["Its windows are of real glass.", "An iron knocker hangs on a painted door.",
        "The jetty is carved and painted.", "The walls are freshly limewashed.",
        "A pair of carved posts flank the door.", "A small balcony looks down on the street."],
    4: ["Leaded glass windows catch the light.", "A coat of arms is carved above the gate.",
        "A gatehouse opens onto a paved courtyard.", "A slender tower room rises over the roofs.",
        "Servants come and go by a side door.", "The gate is of iron-studded oak, with a porter's lodge."],
}

# What a business shows, by trade group.
TRADES = {
    "metal": ["Smoke drifts from the forge at the back and the ring of hammers carries down the street.",
              "Through the open front the glow of a forge and racks of finished ironwork can be seen."],
    "food": ["The smell of fresh bread drifts from the open shutters.",
             "Strings of onions and sausages hang inside the doorway.",
             "Barrels and sacks crowd the front room."],
    "cloth": ["Bolts of cloth hang in the shop window.", "The clack of a loom comes from upstairs.",
              "Dyed skeins dry on poles over the street."],
    "building": ["Timber and stone lie stacked in the yard.", "Ladders, ropes and tools lean against the wall."],
    "learned": ["Books and papers crowd the front room.", "A lamp burns late in the upper window."],
    "service": ["The front room opens onto the street as a shop.",
                "The shutters fold down into a counter by day."],
    "farming": ["Sacks of grain and tools fill the ground floor.", "A cart stands in the yard."],
    "trade": ["Crates and bales are stacked to the rafters.",
              "The shutters fold down into a counter heaped with goods."],
    "luxury": ["Fine wares glint behind barred windows.", "A guard idles by the polished door."],
    "civic": ["A notice board by the door carries the latest proclamations.",
              "Clerks and petitioners come and go all day."],
    "military": ["Weapons stand racked inside the door.", "A guard in livery watches the street."],
    "lodging": ["A bush hangs over the door and voices spill from the common room.",
                "A painted sign swings over a door that never seems to close.",
                "Stabling for travellers' horses opens off the yard."],
    "maritime": ["Nets and coils of rope hang drying on the wall.", "It smells of tar and salt."],
    "religious": ["A holy symbol is carved above the door.", "Candles burn in a niche by the entrance."],
    "crime": ["The shutters stay closed, but people come and go after dark.",
              "A heavy door and a watchful doorkeeper greet visitors."],
    "magic": ["Coloured smoke curls from the chimney now and then.",
              "Odd smells and the occasional flash come from the upper floor."],
    "entertainment": ["Painted posters cover the front.", "Music spills out into the street most evenings."],
}

# The seats of the leading figures (engine/townplots.py SEAT_SIZES): what
# they are called, two details of each, and what surrounds them.
SEATS = {
    "town-halls-and-chanceries": {
        "nouns": ["town hall", "guildhall", "council house"],
        "details": ["A clock or bell tower rises over the entrance.",
                    "The town's arms are carved and painted above the great door.",
                    "An open arcade on the ground floor shelters traders when it rains.",
                    "Clerks hurry in and out with ledgers and sealed letters.",
                    "The council chamber's tall windows look down on the street."],
        "grounds": ["Behind it a walled garden is kept for the councillors.",
                    "A courtyard behind holds the town's archives in a fireproof stone tower."]},
    "courts-of-law": {
        "nouns": ["court house", "hall of justice", "assize hall"],
        "details": ["Petitioners wait on benches outside its iron-bound doors.",
                    "Scales of justice are carved above the entrance.",
                    "Barred cellar windows at street level belong to the holding cells.",
                    "A crier calls the day's cases from the steps each morning.",
                    "Lawyers in dark gowns argue on its steps."],
        "grounds": ["A walled garden behind it gives the judges a quiet walk.",
                    "Behind it a yard leads to the gaol and the gallows door."]},
    "garrisons": {
        "nouns": ["barracks", "garrison house", "fortified barracks"],
        "details": ["Arrow slits pierce its thick walls.", "A gatehouse guards the only way in.",
                    "The town's banner and the garrison's flag fly from its tower.",
                    "Sentries in livery watch the street from the gate.",
                    "Its armoury door is bound with iron and always locked."],
        "grounds": ["Its drill yard rings with orders, marching feet and the clash of practice blades.",
                    "A walled yard holds stables, a forge and the archery butts."]},
    "temples": {
        "nouns": ["temple", "sanctuary", "great hall of worship"],
        "details": ["Its doors are carved with scenes from the holy stories.",
                    "Incense drifts out of its open doors all day.",
                    "A bell rings from its tower at every hour of prayer.",
                    "Beggars and pilgrims crowd its steps.",
                    "Tall painted windows glow when the lamps are lit at night."],
        "grounds": ["A walled garden with a burial ground lies behind it.",
                    "Behind it a quiet cloister garden surrounds a well."]},
    "great-temples": {
        "nouns": ["cathedral", "great temple", "high temple"],
        "details": ["Its spire or dome can be seen from every road into the town.",
                    "Generations of masons have worked on it, and scaffolding still clings to one side.",
                    "Statues of saints and heroes line its great west front.",
                    "Its bells can be heard across the whole town.",
                    "Pilgrims queue at a side door to see the relics."],
        "grounds": ["Its close, a walled garden with the clergy's houses, lies behind it.",
                    "A cloister and the burial ground of the town's great families lie behind it."]},
    "watch-houses": {
        "nouns": ["watch house", "guard house"],
        "details": ["A lantern burns over its door all night.", "A bell hangs ready by the door to raise the alarm.",
                    "Watchmen with halberds and lanterns come and go at every change of watch.",
                    "A barred lock-up for drunks and brawlers opens off the hall."],
        "grounds": ["A small yard behind it holds the night's prisoners until the magistrate sits."]},
    "militia-halls": {
        "nouns": ["militia hall", "muster hall"],
        "details": ["Spears and shields hang ready along its walls.",
                    "Every able citizen's name is painted on boards inside the hall.",
                    "A drum hangs by the door to call the muster."],
        "grounds": ["Its yard is where the militia drills on feast days."]},
    "trading-houses": {
        "nouns": ["trading house", "counting house", "merchant hall"],
        "details": ["A hoist over the loading doors lifts bales to the upper floors.",
                    "Clerks with abacuses work behind its tall windows.",
                    "Its strongroom is said to hold more coin than the town's treasury.",
                    "Couriers come and go with letters from distant ports."],
        "grounds": ["Behind it a walled garden is the merchant prince's private retreat.",
                    "A warehouse yard behind it is stacked with crates and bales."]},
}
SEAT_DEFAULT = {"nouns": ["hall"], "details": ["It is larger than anything around it.", "Its doors stand open."],
                "grounds": ["A walled yard surrounds it."]}
STONE_WALLS = {"ashlar", "marble", "stone", "granite", "limestone", "rock"}
SHOP_NOUNS = {
    "lodging": ["inn", "tavern", "lodging house"], "religious": ["chapel", "shrine house"],
    "military": ["guardhouse", "barracks"], "civic": ["hall", "office"], "learned": ["house", "study house"],
    "trade": ["shop and house", "counting house"], "food": ["shop and house", "bakehouse"],
    "metal": ["forge and house", "workshop"], "magic": ["house", "tower house"],
    "entertainment": ["playhouse", "hall"], "crime": ["house"], "farming": ["farmhouse", "barn and house"],
}
SHOP_DEFAULT = ["shop and house", "workshop", "house and shop"]
RACE_TOUCHES = {
    "dwarf": ["Heavy iron bands strengthen the door, forged by the family itself.",
              "Its cellar is dug deeper than any other in the street.", "The doorway is low, broad and solid."],
    "elf": ["Carved leaves twine round the door posts.", "Climbing roses have been coaxed over the whole front."],
    "gnome": ["A clever arrangement of pulleys works the shutters.",
              "An odd brass weathervane turns on the roof, whistling in the wind."],
    "halfling": ["The round door is painted green and the larder is famously well stocked.",
                 "Flower boxes crowd every sill."],
    "half-orc": ["The door is barred with iron and scarred by old blows.",
                 "Hunting trophies hang over the door."],
    "half-elf": ["Two styles mix in it: a plain front and a carefully carved door."],
}

CONDITIONS = {
    "plague": ["A faded chalk cross still marks the door from the sickness."],
    "war-torn": ["Scorch marks and a boarded window remember the fighting.",
                 "The walls are pocked where stones struck them in the siege."],
    "haunted": ["Neighbours say the upper room is cold even in summer.",
                "Nobody in the street walks past it alone after dark."],
    "declining": ["Part of the roof has fallen in and no one has mended it.",
                  "The house next door stands empty and it shows here too."],
    "boomtown": ["The timber is still new and pale.", "Scaffolding stands where another floor is going up."],
    "polluted": ["A greasy film of soot coats the walls.", "The water butt by the door is foul."],
    "monster-threatened": ["The shutters are thick and can be barred from inside."],
    "bandit-country": ["The shutters are thick and can be barred from inside."],
    "magical-nexus": ["Faint runes glow on the doorframe at dusk."],
    "occupied": ["A proclamation of the occupiers is nailed to the door."],
}

EMPTY = {
    "store": ["A windowless storehouse with a hoist over the loading door.",
              "A storehouse, its doors chained, smelling of {goods}."],
    "barn": ["A barn of {walls} walls, hay showing through the door.",
             "A low barn where a cart and tools are kept."],
    "stable": ["A stable with half-doors; horses shift and stamp inside.",
               "A stable and hayloft serving the houses around."],
    "vacant": ["An empty house, its shutters nailed shut.", "A house standing empty; weeds grow on the step.",
               "An empty house waiting for a tenant, a board with the owner's mark on the door."],
    "shed": ["A workshop shed, cold and locked.", "A lean-to shed full of firewood and odds and ends."],
}
GOODS = {"wine": "wine", "wheat": "grain", "barley": "grain", "salt": "salt", "sea-fish": "salted fish",
         "river-fish": "fish", "hides-and-leather": "hides", "furs": "furs", "spices": "spices",
         "wool": "wool", "sheep": "wool", "cotton": "cotton", "coal": "coal", "hops": "hops"}


def _pick(rng, options):
    return options[rng.randrange(len(options))]


def _article(word):
    return "An" if word[:1].lower() in "aeiou" else "A"


def _has(resources, *slugs):
    return max((resources.get(s, 0) for s in slugs), default=0)


def wall_options(tier, tags, resources):
    """{wall material: weight} for a building of this tier."""
    stone, wood, clay = _has(resources, *STONE), _has(resources, *WOOD), _has(resources, "clay")
    if "forest" in tags or "jungle" in tags:
        wood += 1
    if "underground" in tags:
        return {"rock": 10, "stone": 2}
    options = {}
    dry = bool(tags & {"arid", "desert"})
    if dry:
        options["mudbrick"] = 6 if tier < 3 else 3
    if tags & {"tropical", "jungle"}:
        options["bamboo" if _has(resources, "bamboo") else "stilts"] = 4 if tier < 3 else 1
    if "marsh" in tags or "delta" in tags:
        options["stilts"] = options.get("stilts", 0) + 2
        if tier < 2 and _has(resources, "reeds-and-willow"):
            options["reed"] = 3
    cold = bool(tags & {"cold", "arctic", "tundra"})
    if tier >= 4:
        if stone:
            options["ashlar"] = 3 * stone
            if _has(resources, "marble"):
                options["marble"] = 2
        options["brick"] = 2 * clay
        options["stone"] = options.get("stone", 0) + 1
    elif tier == 3:
        options["stone"] = 2 * stone + 1
        options["brick"] = 2 * clay
        options["timber"] = 1 + wood
    elif tier == 2:
        options["timber"] = 3 + wood
        options["brick"] = clay
        options["stone"] = stone
        if _has(resources, "granite"):
            options["granite"] = 1
        if _has(resources, "limestone"):
            options["limestone"] = 1
    else:
        options["wattle"] = 3
        options["cob"] = 1 + clay
        options["timber"] = 1
        if wood:
            options["plank"] = wood
        if stone and tier == 1:
            options["stone"] = 1
    if cold and wood:
        options["log"] = 2 + wood
    if tags & {"arctic", "tundra"}:
        options["turf"] = 3 if tier < 3 else 1
    if dry and not wood:
        # Timber is scarce in the desert.
        for k in ("timber", "plank"):
            if k in options:
                options[k] /= 4
    return {k: v for k, v in options.items() if v > 0}


def roof_options(tier, tags, resources, walls):
    if walls == "rock":
        return {"rock": 1}
    options = {}
    if tags & {"arid", "desert"} or walls == "mudbrick":
        options["flat"] = 6
    if tags & {"tropical", "jungle"}:
        options["palm"] = 4
    if tags & {"arctic", "tundra", "cold"}:
        options["turf"] = 2 if tier < 3 else 1
    if tier >= 2:
        options["slate"] = 3 * _has(resources, "slate")
        options["tile"] = 2 * _has(resources, "clay") + (2 if tags & {"warm", "arid"} else 0)
        options["shingle"] = 1 + _has(resources, *WOOD)
    if tier <= 2:
        options["thatch"] = 3 if tier < 2 else 1
        if _has(resources, "reeds-and-willow"):
            options["reed"] = 2
    if tier >= 4 and _has(resources, "lead"):
        options["lead"] = 1
    if not any(options.values()):
        options["thatch" if tier < 3 else "tile"] = 1
    return {k: v for k, v in options.items() if v > 0}


def _plants(tags, resources):
    """What grows in a kitchen garden or a garden here."""
    plants = []
    if tags & {"arid", "desert", "warm"}:
        plants += ["onions", "chickpeas", "melons", "garlic", "lentils", "aubergines"]
    elif tags & {"tropical", "jungle"}:
        plants += ["yams", "peppers", "beans", "gourds", "taro", "ginger"]
    elif tags & {"cold", "arctic", "tundra"}:
        plants += ["turnips", "kale", "peas", "radishes", "swedes"]
    else:
        plants += ["cabbages", "leeks", "beans", "onions", "parsnips", "lettuces", "peas", "garlic"]
    if _has(resources, "herbs", "medicinal-plants"):
        plants += ["herbs", "sage and rosemary"]
    if _has(resources, "vegetables"):
        plants += ["carrots", "beets"]
    if _has(resources, "flowers-and-scents"):
        plants.append("lavender")
    if _has(resources, "saffron"):
        plants.append("saffron crocus")
    if _has(resources, "hops"):
        plants.append("a few hop bines")
    if _has(resources, "flax"):
        plants.append("a patch of flax")
    return plants


def _trees(tags, resources):
    trees = []
    if _has(resources, "orchards"):
        trees += ["an apple tree", "a pear tree", "a plum tree", "a crooked quince", "two cherry trees"]
    if _has(resources, "olives"):
        trees.append("an old olive tree")
    if _has(resources, "citrus"):
        trees += ["a lemon tree", "an orange tree in a tub"]
    if _has(resources, "dates") or tags & {"oasis", "desert"}:
        trees.append("a date palm")
    if _has(resources, "vineyards"):
        trees += ["a vine trained along the wall", "a vine over a pergola"]
    if _has(resources, "tropical-fruit"):
        trees += ["a banana plant", "a mango tree"]
    if _has(resources, "silkworms"):
        trees.append("a mulberry tree")
    if not trees:
        if tags & {"arctic", "tundra"}:
            trees = ["a rowan", "a stunted birch"]
        elif tags & {"arid", "desert", "warm"}:
            trees = ["a fig tree", "a pomegranate", "an almond tree"]
        elif tags & {"tropical", "jungle"}:
            trees = ["a fig tree", "a papaya", "a breadfruit tree"]
        else:
            trees = ["a walnut tree", "a cherry tree", "an old pear tree", "a hazel", "an elder bush",
                     "a medlar"]
    return trees


def _animals(resources):
    animals = []
    if _has(resources, "pigs"):
        animals += ["a pig in a lean-to sty", "a sow and her piglets"]
    if _has(resources, "poultry"):
        animals += ["hens scratching in the dirt", "a few ducks", "a hen house"]
    if _has(resources, "goats"):
        animals.append("a tethered goat")
    if _has(resources, "bees"):
        animals.append("a row of straw bee skeps")
    if _has(resources, "sheep"):
        animals.append("a couple of sheep")
    if _has(resources, "horses", "mules-and-donkeys"):
        animals.append("a donkey in a lean-to")
    return animals or ["a water butt", "a woodpile", "a rabbit hutch", "a dung heap and a handcart"]


GARDEN_FEATURES = ["a sundial", "a bench in the shade", "a rose arbour", "a knot of herbs", "a dovecote",
                   "a stone seat", "a clipped box hedge", "a well with a little roof", "a turf seat",
                   "a trellis of sweet peas", "a gravel walk", "a weathered statue", "a birdbath",
                   "a summerhouse", "beds of marigolds", "a lavender hedge", "a hedge of roses"]
KITCHEN_SENTENCES = ["Behind it a kitchen garden grows {first} and {second}{extra}.",
                     "Out the back, rows of {first} and {second} fill a narrow strip of garden{extra}.",
                     "A vegetable patch behind it is planted with {first} and {second}{extra}.",
                     "Behind the house, {first} and {second} grow in beds edged with boards{extra}.",
                     "The back garden is all {first} and {second}, with a compost heap in the corner{extra}."]
GARDEN_SENTENCES = ["A garden behind it holds {tree} and {feature}.",
                    "Behind it is a pleasant garden with {tree}, {feature} and a few beds of {first}.",
                    "Its garden runs back to a low wall: {tree}, {feature}, and {first} by the door.",
                    "A tidy garden behind the house has {feature} under {tree}.",
                    "The garden behind is shaded by {tree}; there is {feature} and a patch of {first}."]
RICH_SENTENCES = ["A walled garden behind it holds {tree}, {feature} and neat beds of {first}.",
                  "Behind it lies a walled garden with {feature}, {other}, {tree} and beds of {first}.",
                  "Its walled garden is laid out in squares of {first} and {second} around {feature}, "
                  "with {tree} in one corner.",
                  "A gate in the side wall leads to a fine garden: {tree}, {feature} and {other}."]


def _ground(rng, ground, tier, kind, tags, resources):
    """The sentence about what lies behind the building."""
    if kind == "tenement":
        return _pick(rng, ["Behind it a shared yard holds a privy, a well-worn pump and lines of washing.",
                           "Its tenants share a cramped back yard and one privy.",
                           "A dark back court serves all its tenants: one pump, one privy, many quarrels."])
    if ground == "yard":
        return _pick(rng, ["Behind it lies a small yard with {thing}.", "Its back yard holds {thing}.",
                           "A bare yard behind it has {thing} and little else."]).format(
            thing=_pick(rng, _animals(resources)))
    plants = _plants(tags, resources)
    first, second = rng.sample(plants, 2) if len(plants) > 1 else (plants[0], plants[0])
    if ground == "kitchen":
        extra = f", next to {_pick(rng, _animals(resources))}" if rng.random() < 0.5 else ""
        return _pick(rng, KITCHEN_SENTENCES).format(first=first, second=second, extra=extra)
    tree = _pick(rng, _trees(tags, resources))
    features = GARDEN_FEATURES + (["a fishpond", "a little pond with a frog statue"] if "water" in tags else []) \
        + (["bee skeps"] if _has(resources, "bees") else [])
    feature, other = rng.sample(features, 2)
    sentences = RICH_SENTENCES if tier >= 4 else GARDEN_SENTENCES
    return _pick(rng, sentences).format(tree=tree, feature=feature, other=other, first=first, second=second)


def _storeys(rng, tier, kind, population):
    base = {0: 1, 1: 1, 2: 2, 3: 2, 4: 3}[tier]
    if kind == "tenement":
        base = 3
    if population >= 20000 and tier >= 1:
        base += 1
    base += rng.choice((0, 0, 0, 1)) if tier >= 2 else 0
    if population < 1500:
        base = min(base, 2)
    elif population < 8000:
        base = min(base, 3)
    return max(1, base)


def _storey_word(n):
    return {1: "single-storey", 2: "two-storey", 3: "three-storey", 4: "four-storey"}.get(n, f"{n}-storey")


def _feet(metres):
    return max(5, int(round(metres * FEET / 5)) * 5)


def describe(seed, index, facts):
    """A short description of one building (3 to 6 sentences).

    facts: {"kind": "home" | "shop" | "tenement" | "empty", "tier": 0-4,
    "width", "depth" (house, metres), "ground": "yard" | "kitchen" |
    "garden", "corner": bool, "district_type": slug or None,
    "district_wealth": 0-100, "population", "tags": set, "resources":
    {slug: abundance}, "business": {"name", "group"} or None, "households":
    [{"family", "size", "children", "races": [slug], "deity"}]}."""
    rng = make_rng(seed, "house description", index)
    kind, tier = facts["kind"], facts["tier"]
    tags, resources = set(facts.get("tags") or ()), facts.get("resources") or {}
    population = facts.get("population", 0)
    district = facts.get("district_type")
    walls = weighted_choice(rng, wall_options(tier, tags, resources) or {"timber": 1})
    roof = weighted_choice(rng, roof_options(tier, tags, resources, walls))
    sentences = []

    if kind == "empty":
        if district in ("warehouse", "docks", "market", "merchant"):
            what = "store"
        elif district in ("suburb",) or not district or population < 1500:
            what = rng.choice(["barn", "stable", "shed", "vacant"])
        else:
            what = rng.choice(["vacant", "vacant", "stable", "shed"])
        goods = [GOODS[s] for s in sorted(resources) if s in GOODS] or ["dust and old sacking"]
        sentences.append(_pick(rng, EMPTY[what]).format(goods=_pick(rng, goods), walls=WALLS[walls]))
        if roof != "rock":
            sentences.append(f"It stands under {_pick(rng, ROOFS[roof])}.")
        return " ".join(sentences)

    storeys = _storeys(rng, tier, kind, population)
    width, depth = _feet(facts.get("width", 6)), _feet(facts.get("depth", 8))
    if kind == "tenement":
        noun = "tenement"
    elif kind == "seat":
        noun = _pick(rng, SEATS.get(facts.get("seat"), SEAT_DEFAULT)["nouns"])
    elif kind == "shop":
        noun = _pick(rng, SHOP_NOUNS.get((facts.get("business") or {}).get("group"), SHOP_DEFAULT))
    else:
        nouns = VILLAGE_NOUNS if population < 1500 or not district else NOUNS
        noun = _pick(rng, nouns[tier])
    shape = "narrow " if width <= 15 and depth >= width * 1.6 else "broad " if width >= 40 else ""
    if tier == 0 and noun in ("hovel", "hut", "shack") and width >= 35:
        noun = "cottage"
    if walls == "rock":
        first = f"{_article(WALLS[walls])} {WALLS[walls]} {noun} dug into the cavern wall"
    else:
        adjectives = f"{shape}{_storey_word(storeys)} {WALLS[walls]}"
        first = f"{_article(adjectives)} {adjectives} {noun} under {_pick(rng, ROOFS[roof])}"
    corner = " on a street corner" if facts.get("corner") and rng.random() < 0.35 else ""
    sentences.append(f"{first}{corner}, some {width} by {depth} feet.")

    # The front: the wealth of who lives there, worse in a poor district.
    look = tier if facts.get("district_wealth", 50) >= 30 or tier == 0 else tier - 1
    seat = SEATS.get(facts.get("seat"), SEAT_DEFAULT) if kind == "seat" else None
    if seat:
        sentences += rng.sample(seat["details"], 2)
    else:
        sentences.append(_pick(rng, FRONTS[max(0, look)]))

    business = facts.get("business")
    households = facts.get("households") or []
    if business:
        trade = TRADES.get(business.get("group"))
        if business.get("name"):
            sentences.append(f"A sign over the door reads “{business['name']}”.")
        if trade:
            sentences.append(_pick(rng, trade))
        if households and kind != "seat" and rng.random() < 0.7:
            sentences.append(_pick(rng, ["The family lives upstairs.",
                                         "The owner's family lives in the rooms upstairs."]))
    if kind == "tenement" and households:
        families = [h["family"] for h in households if h.get("family")]
        count = len(households)
        if families and rng.random() < 0.6:
            names = ", ".join(families[:-1]) + f" and {families[-1]}" if len(families) > 1 else families[0]
            sentences.append(f"{count} households crowd into it, among them the {names} families.")
        else:
            sentences.append(f"{count} households crowd into it, a room or two each.")
        sentences.append(_pick(rng, ["Washing hangs from the upper windows.",
                                     "A rickety outside stair leads to the upper rooms."]))
    elif households:
        family = households[0]
        if family.get("children", 0) >= 3 and rng.random() < 0.6:
            sentences.append(_pick(rng, ["Children's chalk drawings cover the doorstep.",
                                         "The noise of a large brood of children carries into the street."]))
        elif family.get("size", 1) == 1 and rng.random() < 0.4:
            sentences.append(_pick(rng, ["Only one person lives here, and it is very quiet.",
                                         "One lamp, one chair by the window: its owner lives alone."]))
        races = [r for h in households for r in h.get("races", ())]
        race = max(set(races), key=lambda r: (races.count(r), r)) if races else None
        if race in RACE_TOUCHES and rng.random() < 0.7:
            touches = RACE_TOUCHES[race] + (["The stonework is fitted with a dwarf's care."]
                                            if race == "dwarf" and walls in STONE_WALLS else [])
            sentences.append(_pick(rng, touches))
        deity = family.get("deity")
        if deity and rng.random() < 0.5:
            sentences.append(_pick(rng, [f"A small shrine to {deity} stands by the hearth.",
                                         f"The sign of {deity} is painted above the door."]))

    if seat:
        sentences.append(_pick(rng, seat["grounds"]))
    else:
        sentences.append(_ground(rng, facts.get("ground", "yard"), tier, kind, tags, resources))
    present = sorted(t for t in tags if t in CONDITIONS)
    if present and rng.random() < 0.45:
        sentences.append(_pick(rng, CONDITIONS[_pick(rng, present)]))
    elif tags & {"coastal", "port"} and rng.random() < 0.25:
        sentences.append("Salt wind has bleached its timbers.")
    return " ".join(sentences)
