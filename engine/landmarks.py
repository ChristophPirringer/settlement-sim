"""Names, landmarks and descriptions of the town map's open places (map step 6).

Pure Python with seeded randomness (make_rng); no Django. The text is
generated content like the names of people and businesses, in English.

Each open place (square, market square, green, park, garden or orchard, and
the main market) gets a name, up to three landmarks and a short
description. A landmark can stand where its conditions hold: the kind of
place, the district's type and wealth, the settlement's size, tags
(climate, terrain, water, conditions) and local resources, the races who
live there and the gods they worship. Among those the seed picks by weight;
a landmark stands at most once in a town, and no two share a name (there
are two gallows entries, for example, but one town gets one gallows). docs/generator-design.md,
"Town map", "Open places and landmarks".
"""
import math

from engine.rng import make_rng, weighted_choice

KINDS = ("square", "market", "green", "park", "garden", "main")
OPEN = ("square", "market", "main")          # paved places
GREEN = ("green", "park")
PER_PLACE = {"main": (2, 4), "market": (1, 3), "square": (1, 2), "green": (1, 2), "park": (1, 3), "garden": (1, 1)}

# The symbols' sizes on the map: half their width and half their depth, and
# whether they are round; x SYMBOL_SCALE map units (15 m) as drawn
# (world/townmap.py _landmark). In a place too small for its landmark it is
# drawn smaller, down to the last of SMALLER.
SYMBOLS = {"fountain": (0.17, 0.17, True), "statue": (0.08, 0.08, False), "cross": (0.13, 0.18, False),
           "shrine": (0.1, 0.13, False), "gallows": (0.1, 0.14, False), "post": (0.05, 0.05, True),
           "stone": (0.09, 0.13, True), "pond": (0.3, 0.2, True), "hall": (0.22, 0.14, False),
           "stalls": (0.22, 0.06, False), "pens": (0.2, 0.14, False), "tree": (0.26, 0.26, True),
           "maze": (0.2, 0.2, False), "beds": (0.2, 0.15, False)}
SYMBOL_SCALE = 1.8
SMALLER = (1.0, 0.85, 0.7, 0.55, 0.4)
EDGE = 0.06                  # a landmark keeps this clear of its place's sides, the well and other landmarks
WELL, STALL = 0.09, 0.12     # radius of a well; of a market stall, turned any way

# A landmark: where it may stand ("kinds", "districts" (any if missing),
# "tags" (one of them), "no_tags", "resources" (one of them), "races" (one
# of them living in the town or the district), "deity" (needs a god),
# "wealth" (district wealth range), "population" (at least)), "weight",
# the map "symbol", its "name" and "text" (one picked). Text fields:
# {deity}, {race}, {founder}, {stone}, {tree}, {product}, {monster}.
LANDMARKS = [
    # Water
    {"key": "fountain", "kinds": OPEN + ("park",), "wealth": (40, 100), "weight": 4, "symbol": "fountain",
     "name": "the fountain", "word": "Fountain",
     "text": ["A {stone} fountain, water spilling from the mouths of carved fish.",
              "A round {stone} basin with a fountain, where servants fill their jugs and gossip.",
              "A fountain crowned by a bronze figure green with age."]},
    {"key": "pump", "kinds": OPEN + ("green",), "wealth": (0, 45), "weight": 3, "symbol": "post",
     "name": "the town pump", "word": "Pump",
     "text": ["An iron pump with a long handle and a queue of buckets in the mornings.",
              "A wooden pump whose handle squeals loud enough to wake the street."]},
    {"key": "cistern", "kinds": OPEN, "tags": ("arid", "desert", "warm"), "weight": 4, "symbol": "fountain",
     "name": "the cistern", "word": "Cistern",
     "text": ["Steps lead down to a vaulted cistern, cool even at noon.",
              "A covered cistern gathers what little rain falls; its keeper sells water by the jar."]},
    {"key": "trough", "kinds": OPEN, "districts": ("market", "docks", "warehouse", "common", "suburb"),
     "weight": 2, "symbol": "post", "name": "the horse trough", "word": "Trough",
     "text": ["A long stone horse trough where carters water their beasts."]},
    {"key": "pond", "kinds": GREEN, "weight": 3, "symbol": "pond", "name": "the pond", "word": "Pond",
     "text": ["A reedy pond where ducks squabble and children sail bark boats.",
              "A green pond, its edges trampled by cattle being watered."]},
    {"key": "laundry", "kinds": GREEN + ("square",), "tags": ("river", "lake", "delta", "oasis"),
     "districts": ("slums", "common", "craft", "suburb", "docks"), "weight": 3, "symbol": "pond",
     "name": "the washing place", "word": "Washing",
     "text": ["A sloping washing place where women beat linen on flat stones.",
              "Washing stones and drying lines; the gossip here travels faster than the town crier."]},
    {"key": "hot-spring", "kinds": GREEN + ("park", "square"), "resources": ("hot-springs",), "weight": 6,
     "symbol": "pond", "name": "the warm spring", "word": "Spring",
     "text": ["A steaming spring pools in a stone basin; the sick come to bathe at dawn."]},
    {"key": "holy-spring", "kinds": GREEN + ("park",), "resources": ("spring-water", "living-spring"),
     "deity": True, "weight": 4, "symbol": "pond", "name": "the holy spring", "word": "Spring",
     "text": ["A spring sacred to {deity}; ribbons tied to the hawthorn beside it flutter in the wind."]},
    # Trade
    {"key": "market-cross", "kinds": ("market", "main"), "weight": 5, "symbol": "cross",
     "name": "the market cross", "word": "Cross",
     "text": ["A tall {stone} cross on stepped base, where proclamations are read and bargains sworn.",
              "The market cross, its steps worn smooth by traders who sit there to haggle."]},
    {"key": "weigh-house", "kinds": ("market", "main"), "population": 2000, "weight": 3, "symbol": "hall",
     "name": "the public scales", "word": "Weigh",
     "text": ["A roofed weighing beam where the town's sworn weights and measures are kept.",
              "The public scales, watched by a clerk who takes a coin for every weighing."]},
    {"key": "market-hall", "kinds": ("market", "main"), "population": 5000, "wealth": (45, 100), "weight": 3,
     "symbol": "hall", "name": "the market hall", "word": "Hall",
     "text": ["An open-sided market hall on {stone} pillars, the council chamber above it.",
              "A timber market hall on posts, its upper floor the guildmen's meeting room."]},
    {"key": "fish-stones", "kinds": ("market", "main"), "resources": ("sea-fish", "river-fish", "shellfish"),
     "weight": 4, "symbol": "stalls", "name": "the fish stones", "word": "Fish",
     "text": ["Stone slabs where the morning catch is sold, sluiced down at noon."]},
    {"key": "pens", "kinds": ("market", "main", "green"), "resources": ("cattle", "sheep", "pigs", "goats"),
     "districts": ("market", "common", "suburb", "farming"), "weight": 4, "symbol": "pens",
     "name": "the livestock pens", "word": "Beast",
     "text": ["Hurdle pens for the beast market, noisy and smelly on market day."]},
    {"key": "hay", "kinds": ("market", "main", "square"), "resources": ("horses", "hay-and-fodder"), "weight": 3,
     "symbol": "stalls", "name": "the hay market", "word": "Hay",
     "text": ["Carts piled with hay and straw wait here for buyers from the stables."]},
    {"key": "butter-cross", "kinds": ("market", "main"), "resources": ("cattle", "goats"), "weight": 2,
     "symbol": "cross", "name": "the butter cross", "word": "Butter",
     "text": ["A small roofed cross where farm wives sell butter, cheese and eggs out of the sun."]},
    {"key": "spice", "kinds": ("market", "main"), "resources": ("spices", "incense-resins", "saffron"),
     "tags": ("trade-route", "port"), "weight": 4, "symbol": "stalls", "name": "the spice awnings",
     "word": "Spice", "text": ["Striped awnings shade the spice sellers; the air is thick with pepper and cumin."]},
    {"key": "awnings", "kinds": ("market", "main"), "tags": ("arid", "desert", "warm", "tropical"), "weight": 3,
     "symbol": "stalls", "name": "the awnings", "word": "Awning",
     "text": ["Sailcloth awnings stretched on poles shade the whole market from the sun."]},
    {"key": "guild-poles", "kinds": ("market", "main", "square"), "districts": ("craft", "merchant", "market"),
     "population": 3000, "weight": 3, "symbol": "post", "name": "the guild poles", "word": "Guild",
     "text": ["Painted poles carry the banners of the guilds; each feast day they are freshly gilded."]},
    {"key": "crier", "kinds": OPEN, "weight": 3, "symbol": "post", "name": "the crier's post", "word": "Crier",
     "text": ["A post where notices are nailed and the town crier rings his bell at noon.",
              "A notice board, layered thick with old proclamations and lost-dog pleas."]},
    # Law and war
    {"key": "stocks", "kinds": OPEN, "no_districts": ("patrician", "university"), "weight": 3, "symbol": "post",
     "name": "the stocks", "word": "Stocks",
     "text": ["The stocks and a pillory, rarely empty on market day.",
              "A pillory on a little platform; rotten vegetables lie around it."]},
    {"key": "gallows", "kinds": ("square", "main"), "districts": ("slums", "garrison", "common", "castle"),
     "weight": 2, "symbol": "gallows", "name": "the gallows", "word": "Gallows",
     "text": ["A gallows stands at the edge of the square; people cross the street to avoid its shadow."]},
    {"key": "gallows-hard", "kinds": ("square", "main", "green"), "tags": ("war-torn", "bandit-country",
                                                                         "occupied"),
     "weight": 4, "symbol": "gallows", "name": "the gallows", "word": "Gallows",
     "text": ["A gallows, recently used; crows sit on the crossbeam."]},
    {"key": "herald", "kinds": ("main", "square"), "tags": ("capital",), "weight": 5, "symbol": "statue",
     "name": "the herald's column", "word": "Column",
     "text": ["A {stone} column bearing the ruler's arms, where heralds read the royal decrees."]},
    {"key": "memorial", "kinds": OPEN + GREEN, "tags": ("war-torn", "fortress", "frontier"), "weight": 3,
     "symbol": "statue", "name": "the memorial", "word": "Memorial",
     "text": ["A {stone} memorial carved with the names of the fallen; fresh flowers lie at its foot."]},
    {"key": "siege-stone", "kinds": GREEN + ("square",), "tags": ("war-torn",), "weight": 3, "symbol": "stone",
     "name": "the siege stone", "word": "Stone",
     "text": ["A great round stone hurled over the walls in the siege, left where it fell."]},
    {"key": "butts", "kinds": GREEN, "districts": ("garrison", "castle", "common", "suburb"), "weight": 3,
     "symbol": "post", "name": "the archery butts", "word": "Butts",
     "text": ["Archery butts where every grown man must practise on feast days, by old law."]},
    {"key": "tilt", "kinds": GREEN + ("park",), "districts": ("castle", "patrician", "garrison"),
     "wealth": (50, 100), "weight": 3, "symbol": "pens", "name": "the tilting yard", "word": "Tilt",
     "text": ["A tilting yard with a wooden barrier and stands for the gentry."]},
    {"key": "beacon", "kinds": GREEN + ("square",), "tags": ("frontier", "monster-threatened", "coastal"),
     "weight": 2, "symbol": "post", "name": "the beacon", "word": "Beacon",
     "text": ["A beacon brazier on a stone platform, kept stacked with wood and pitch."]},
    {"key": "trophy", "kinds": OPEN + GREEN, "tags": ("monster-threatened",), "resources": ("monster-parts",),
     "weight": 3, "symbol": "post", "name": "the {monster} skull", "word": "Skull",
     "text": ["The skull of a {monster} killed by the townsfolk, nailed high on a post as a warning."]},
    {"key": "dragon-bones", "kinds": GREEN + ("park", "square", "main"), "resources": ("dragonbone",), "weight": 6,
     "symbol": "stone", "name": "the dragon ribs", "word": "Dragon",
     "text": ["Great ribs of an ancient dragon arch out of the ground; children dare each other to touch them."]},
    # Faith
    {"key": "shrine", "kinds": OPEN + GREEN + ("garden",), "deity": True, "weight": 4, "symbol": "shrine",
     "name": "the shrine of {deity}", "word": "Chapel",
     "text": ["A small roofed shrine to {deity}, candles always burning before it.",
              "A wayside shrine to {deity}, hung with small offerings."]},
    {"key": "god-statue", "kinds": OPEN + GREEN, "deity": True, "wealth": (35, 100), "weight": 3,
     "symbol": "statue", "name": "the statue of {deity}", "word": "Saint",
     "text": ["A weathered statue of {deity}, garlanded by the faithful on holy days."]},
    {"key": "pilgrim-cross", "kinds": OPEN + GREEN, "tags": ("pilgrimage-site", "holy-city"), "deity": True,
     "weight": 6, "symbol": "cross", "name": "the pilgrims' cross", "word": "Pilgrim",
     "text": ["A pilgrims' cross where travellers to the shrine of {deity} kneel and leave tokens."]},
    {"key": "standing-stone", "kinds": GREEN, "weight": 2, "symbol": "stone", "name": "the standing stone",
     "word": "Stone", "text": ["A lichen-covered standing stone older than the town; nobody plants anything near it.",
                               "A tall standing stone; brides touch it for luck."]},
    {"key": "plague-cross", "kinds": GREEN + ("garden",), "tags": ("plague",), "weight": 5, "symbol": "cross",
     "name": "the plague cross", "word": "Cross",
     "text": ["A plain cross marks the pit where the plague dead lie; the grass grows rank there."]},
    # Pleasure and learning
    {"key": "maypole", "kinds": GREEN, "tags": ("temperate", "cold"), "races": ("human", "halfling"),
     "weight": 3, "symbol": "post", "name": "the maypole", "word": "Maypole",
     "text": ["A tall maypole, its ribbons faded until the spring festival."]},
    {"key": "stage", "kinds": ("square", "park", "main"), "wealth": (45, 100), "population": 3000, "weight": 2,
     "symbol": "hall", "name": "the players' stage", "word": "Stage",
     "text": ["A wooden stage where travelling players perform on feast days."]},
    {"key": "bear-pit", "kinds": ("square", "green"), "resources": ("bears",), "districts": ("slums", "common"),
     "weight": 3, "symbol": "pond", "name": "the bear pit", "word": "Bear",
     "text": ["A walled bear pit; on holidays a chained bear is baited here to roars from the crowd."]},
    {"key": "cockpit", "kinds": ("square",), "districts": ("slums", "common", "docks"), "weight": 2,
     "symbol": "pens", "name": "the cockpit", "word": "Cock",
     "text": ["A ring of trampled sand where cockfights draw shouting crowds and pickpockets."]},
    {"key": "bowling", "kinds": ("park",), "districts": ("patrician", "merchant"), "weight": 3, "symbol": "pond",
     "name": "the bowling green", "word": "Bowling",
     "text": ["A smooth lawn for bowls, where merchants settle deals over a game."]},
    {"key": "maze", "kinds": ("park",), "districts": ("patrician", "castle"), "wealth": (70, 100), "weight": 3,
     "symbol": "maze", "name": "the hedge maze", "word": "Maze",
     "text": ["A clipped hedge maze; young couples get lost in it on purpose."]},
    {"key": "sundial", "kinds": ("square", "park"), "districts": ("university", "temple", "patrician"),
     "weight": 3, "symbol": "statue", "name": "the sundial column", "word": "Dial",
     "text": ["A sundial column carved with the hours and a motto about the shortness of life."]},
    {"key": "debating-steps", "kinds": ("square",), "districts": ("university",), "weight": 5, "symbol": "hall",
     "name": "the disputation steps", "word": "Scholars'",
     "text": ["Broad steps where students argue philosophy at the tops of their voices."]},
    {"key": "theatre", "kinds": ("park", "main"), "population": 20000, "wealth": (55, 100), "weight": 2,
     "symbol": "hall", "name": "the open-air theatre", "word": "Theatre",
     "text": ["Tiered {stone} seats curve round a small stage, old as the town itself."]},
    # Trees and gardens
    {"key": "old-tree", "kinds": GREEN + ("square",), "weight": 4, "symbol": "tree", "name": "the old {tree}",
     "word": "Oak", "text": ["An enormous {tree}, older than the town; councils were held under it once.",
                             "A huge old {tree} with a bench all round its trunk."]},
    {"key": "orchard", "kinds": ("garden", "park"), "weight": 5, "symbol": "tree", "name": "the orchard",
     "word": "Orchard", "text": ["Rows of {fruit} trees, their fruit guarded by a sharp-eyed old keeper."]},
    {"key": "allotments", "kinds": ("garden", "green"), "districts": ("slums", "common", "craft", "suburb"),
     "weight": 5, "symbol": "beds", "name": "the allotments", "word": "Allotment",
     "text": ["Narrow strips of vegetable beds rented out to poor families, each fenced with sticks."]},
    {"key": "vines", "kinds": ("garden", "park"), "resources": ("vineyards",), "weight": 5, "symbol": "beds",
     "name": "the vine close", "word": "Vine", "text": ["Rows of vines on stakes, behind a wall to keep thieves out."]},
    {"key": "olives", "kinds": ("garden", "park", "green"), "resources": ("olives",), "weight": 5,
     "symbol": "tree", "name": "the olive grove", "word": "Olive",
     "text": ["A grove of silver-leaved olive trees, some of them centuries old."]},
    {"key": "palms", "kinds": ("garden", "park", "green"), "resources": ("dates",), "tags": ("oasis", "desert"),
     "weight": 5, "symbol": "tree", "name": "the palm garden", "word": "Palm",
     "text": ["Date palms shade channels of water that feed the gardens."]},
    {"key": "beehives", "kinds": ("garden", "green", "park"), "resources": ("bees",), "weight": 4,
     "symbol": "beds", "name": "the bee garden", "word": "Bee",
     "text": ["A wall of straw skeps; the bees here make the town's famous honey."]},
    {"key": "herb-garden", "kinds": ("garden", "park"), "resources": ("herbs", "medicinal-plants"), "weight": 4,
     "symbol": "beds", "name": "the physic garden", "word": "Physic",
     "text": ["A physic garden in neat beds, each herb labelled on a slate."]},
    {"key": "tenters", "kinds": GREEN + ("garden",), "resources": ("sheep", "flax", "cotton", "woad-and-madder"),
     "districts": ("craft", "common", "suburb"), "weight": 4, "symbol": "pens", "name": "the tenter frames",
     "word": "Tenter", "text": ["Tenter frames where fulled cloth is stretched to dry, row on row."]},
    {"key": "rope-walk", "kinds": GREEN, "resources": ("hemp",), "districts": ("docks", "craft"), "weight": 5,
     "symbol": "pens", "name": "the rope walk", "word": "Rope", "text": ["A long rope walk where hemp is twisted into ship's cable."]},
    {"key": "nets", "kinds": GREEN + ("square",), "resources": ("sea-fish", "river-fish"), "districts": ("docks",),
     "weight": 5, "symbol": "pens", "name": "the net poles", "word": "Net",
     "text": ["Poles hung with drying nets; old fishermen mend them on upturned boats."]},
    {"key": "skating", "kinds": GREEN, "tags": ("cold", "arctic", "tundra"), "weight": 3, "symbol": "pond",
     "name": "the frozen pond", "word": "Ice", "text": ["A pond that freezes hard in winter, when half the town skates on it."]},
    # Peoples
    {"key": "rune-pillar", "kinds": OPEN, "races": ("dwarf",), "weight": 4, "symbol": "statue",
     "name": "the rune pillar", "word": "Rune",
     "text": ["A dwarf-made {stone} pillar carved with runes, its shadow telling the hour."]},
    {"key": "gnome-clock", "kinds": OPEN, "races": ("gnome",), "wealth": (35, 100), "weight": 4, "symbol": "post",
     "name": "the gnomish clock", "word": "Clock",
     "text": ["A small gnomish clock whose painted figures dance out at noon, mostly on time."]},
    {"key": "living-arch", "kinds": GREEN + ("park",), "races": ("elf",), "weight": 4, "symbol": "tree",
     "name": "the living arch", "word": "Arch",
     "text": ["An arch of living trees, grown rather than built, that flowers out of season."]},
    {"key": "bread-oven", "kinds": ("square", "green"), "races": ("halfling",), "weight": 4, "symbol": "hall",
     "name": "the common oven", "word": "Oven",
     "text": ["A communal bread oven; families bring their loaves marked with their own signs."]},
    {"key": "wrestling-ring", "kinds": ("square", "green"), "races": ("half-orc",), "weight": 4, "symbol": "pens",
     "name": "the wrestling ring", "word": "Ring",
     "text": ["A trampled ring where wrestling bouts settle quarrels and wagers on feast days."]},
    {"key": "ancestor-posts", "kinds": ("square", "green"), "districts": ("racial-quarter",), "weight": 4,
     "symbol": "post", "name": "the ancestor posts", "word": "Ancestor",
     "text": ["Carved posts honouring the {race} families who first settled the quarter."]},
    # The strange
    {"key": "ley-stone", "kinds": OPEN + GREEN, "tags": ("magical-nexus",), "resources": ("ley-crystals",),
     "weight": 5, "symbol": "stone", "name": "the humming stone", "word": "Ley",
     "text": ["A pale stone that hums at dusk; hedge wizards sit against it to listen."]},
    {"key": "rift-fence", "kinds": GREEN, "resources": ("planar-rift",), "tags": ("planar",), "weight": 4,
     "symbol": "pens", "name": "the fenced hollow", "word": "Rift",
     "text": ["An iron fence surrounds a hollow where the air shimmers; the watch keeps people away."]},
    {"key": "ruin", "kinds": GREEN + ("park",), "resources": ("ancient-ruins",), "weight": 5, "symbol": "stone",
     "name": "the old columns", "word": "Column",
     "text": ["Broken columns of an older city poke out of the grass; scholars measure them every summer."]},
    {"key": "haunted-tree", "kinds": GREEN, "tags": ("haunted",), "weight": 4, "symbol": "tree",
     "name": "the hanging tree", "word": "Grey",
     "text": ["A dead tree nobody dares to cut down; they say a voice calls from it on still nights."]},
    {"key": "founder-statue", "kinds": OPEN + ("park",), "wealth": (40, 100), "weight": 3, "symbol": "statue",
     "name": "the statue of {founder}", "word": "{founder}",
     "text": ["A statue of {founder}, who {deed}.", "A bronze {founder} on a {stone} plinth; pigeons have opinions."]},
    # More for every town: squares and markets
    {"key": "well-house", "kinds": OPEN, "weight": 3, "symbol": "hall", "name": "the well-house", "word": "Wellhouse",
     "text": ["A little tiled roof on four posts shelters the well; its chain is worn bright.",
              "A well-house with a painted roof and a saint's name over the lintel."]},
    {"key": "horse-block", "kinds": OPEN, "weight": 2, "symbol": "stone", "name": "the mounting block", "word": "Block",
     "text": ["Three worn {stone} steps for climbing onto a horse, and for old men to sit on."]},
    {"key": "boundary-stone", "kinds": OPEN + GREEN, "weight": 2, "symbol": "stone", "name": "the boundary stone",
     "word": "Mark", "text": ["An old boundary stone; once a year the children are bumped on it so they remember where the parish ends."]},
    {"key": "milestone", "kinds": ("square", "main"), "weight": 2, "symbol": "stone", "name": "the milestone",
     "word": "Mile", "text": ["A milestone from which every road out of town is measured, its numbers re-cut each generation."]},
    {"key": "bell-arch", "kinds": OPEN, "population": 1500, "weight": 2, "symbol": "post", "name": "the bell arch",
     "word": "Bell", "text": ["A {stone} arch with a bell that rings the curfew and the fire alarm."]},
    {"key": "clock-tower", "kinds": ("main", "market", "square"), "population": 8000, "wealth": (45, 100),
     "weight": 3, "symbol": "hall", "name": "the clock tower", "word": "Clock",
     "text": ["A slender clock tower; its single hand points to the hour, give or take a quarter.",
              "A clock tower whose bells are said to have been cast from melted cannon."]},
    {"key": "money-tables", "kinds": ("market", "main"), "districts": ("market", "merchant"), "population": 3000,
     "weight": 3, "symbol": "stalls", "name": "the money-changers' tables", "word": "Exchange",
     "text": ["Benches where money-changers weigh foreign coin and bite the suspicious ones."]},
    {"key": "letter-writer", "kinds": OPEN, "population": 2000, "weight": 2, "symbol": "stalls",
     "name": "the letter-writers' bench", "word": "Scribes'",
     "text": ["A shaded bench where scribes write letters and petitions for those who cannot."]},
    {"key": "hiring-stone", "kinds": ("market", "main", "square"), "weight": 3, "symbol": "stone",
     "name": "the hiring stone", "word": "Hiring",
     "text": ["Labourers wait by this stone at dawn, hoping to be hired for the day."]},
    {"key": "pigeon-tower", "kinds": OPEN + GREEN, "wealth": (30, 100), "weight": 2, "symbol": "hall",
     "name": "the dovecote", "word": "Dove",
     "text": ["A round dovecote whose hundreds of nesting holes belong to the lord's pigeons."]},
    {"key": "old-gate", "kinds": ("square", "main"), "population": 5000, "weight": 2, "symbol": "hall",
     "name": "the old gate", "word": "Oldgate",
     "text": ["A gate of the first town wall, left standing when the town outgrew it; it leads nowhere now."]},
    {"key": "ballad-corner", "kinds": OPEN, "weight": 2, "symbol": "post", "name": "the singers' corner",
     "word": "Ballad", "text": ["A corner where ballad-sellers sing the latest scandal and sell it on a broadsheet."]},
    {"key": "bonfire-ring", "kinds": ("square", "green"), "weight": 2, "symbol": "stone", "name": "the bonfire ring",
     "word": "Bonfire", "text": ["A blackened ring of stones where the midsummer bonfire is lit."]},
    {"key": "chestnut-brazier", "kinds": OPEN, "tags": ("cold", "temperate", "arctic"), "weight": 2,
     "symbol": "post", "name": "the brazier stand", "word": "Ember",
     "text": ["An iron brazier where a hawker roasts chestnuts all winter; people stand round it to warm their hands."]},
    {"key": "water-seller", "kinds": OPEN, "tags": ("arid", "desert", "warm", "tropical"), "weight": 3,
     "symbol": "fountain", "name": "the water-sellers' stone", "word": "Water",
     "text": ["Water-sellers with goatskins and brass cups gather in the shade of a wall here."]},
    {"key": "shade-tree", "kinds": OPEN, "tags": ("arid", "desert", "warm", "tropical"), "weight": 3,
     "symbol": "tree", "name": "the shade {tree}", "word": "Shade",
     "text": ["A broad {tree} shades half the square; in the afternoon nobody stands anywhere else."]},
    {"key": "fire-buckets", "kinds": OPEN, "population": 1000, "weight": 2, "symbol": "post",
     "name": "the fire hooks", "word": "Fire",
     "text": ["Long hooks and leather buckets hang on a rack, for pulling down a burning roof before the fire spreads."]},
    {"key": "tithe-barn", "kinds": ("square", "green"), "deity": True, "weight": 2, "symbol": "hall",
     "name": "the tithe barn", "word": "Tithe", "text": ["A great barn where the tithe owed to the temple of {deity} is gathered."]},
    {"key": "fair-stones", "kinds": ("market", "main", "green"), "weight": 2, "symbol": "stalls",
     "name": "the fair stones", "word": "Fair",
     "text": ["Holes in the paving where the poles of the yearly fair's booths are set."]},
    {"key": "salt-cross", "kinds": ("market", "main"), "resources": ("salt",), "weight": 4, "symbol": "cross",
     "name": "the salt cross", "word": "Salt", "text": ["The salt cross, where salt is sold by the town's measure and taxed on the spot."]},
    {"key": "wool-hall", "kinds": ("market", "main"), "resources": ("sheep",), "population": 2000, "weight": 3,
     "symbol": "hall", "name": "the wool staple", "word": "Staple",
     "text": ["A covered hall where fleeces are graded and sold to the cloth merchants."]},
    {"key": "corn-exchange", "kinds": ("market", "main"), "resources": ("wheat", "barley", "rye-and-oats", "rice"),
     "population": 3000, "weight": 3, "symbol": "hall", "name": "the corn exchange", "word": "Corn",
     "text": ["Farmers bring sample bags of grain here and haggle with millers over a handful."]},
    {"key": "timber-yard", "kinds": ("square", "green"), "resources": ("oak", "pine", "hardwoods"),
     "districts": ("craft", "docks", "warehouse", "suburb"), "weight": 3, "symbol": "pens",
     "name": "the timber stacks", "word": "Timber", "text": ["Stacks of seasoning timber, each marked with its owner's sign."]},
    {"key": "ore-scales", "kinds": ("market", "main", "square"), "tags": ("mining-town",),
     "resources": ("iron", "copper", "tin", "silver", "gold", "lead"), "weight": 4, "symbol": "stalls",
     "name": "the ore scales", "word": "Ore", "text": ["Miners bring their ore to these scales to be weighed and assayed."]},
    {"key": "boat-hall", "kinds": ("square", "green"), "districts": ("docks",), "weight": 3, "symbol": "hall",
     "name": "the boat shed", "word": "Boat", "text": ["An open shed where boats are hauled up for caulking and tarring."]},
    {"key": "anchor", "kinds": ("square",), "tags": ("port", "coastal"), "weight": 3, "symbol": "statue",
     "name": "the great anchor", "word": "Anchor",
     "text": ["A huge rusted anchor, raised from the harbour bed and set up as a monument to drowned sailors."]},
    {"key": "fountain-lion", "kinds": OPEN, "wealth": (60, 100), "population": 5000, "weight": 2,
     "symbol": "fountain", "name": "the lion fountain", "word": "Lion",
     "text": ["Four {stone} lions spout water into a basin; the town boys climb them on feast days."]},
    {"key": "sedan-stand", "kinds": OPEN, "districts": ("patrician", "merchant"), "weight": 3, "symbol": "post",
     "name": "the chair stand", "word": "Chair", "text": ["Porters with sedan chairs wait here for rich passengers."]},
    {"key": "tavern-tables", "kinds": ("square",), "districts": ("common", "craft", "docks", "market"),
     "weight": 3, "symbol": "stalls", "name": "the tavern benches",
     "word": "Tavern", "text": ["A tavern spills its benches out onto the square on warm evenings."]},
    {"key": "drill-yard", "kinds": ("square", "green"), "districts": ("garrison", "castle"), "weight": 4,
     "symbol": "pens", "name": "the drill ground", "word": "Drill",
     "text": ["Beaten earth where recruits are drilled; a sergeant's voice carries across the district."]},
    {"key": "cannon", "kinds": ("square", "green"), "districts": ("garrison", "castle"), "weight": 2,
     "symbol": "statue", "name": "the old trebuchet", "word": "Engine",
     "text": ["A broken trebuchet from some forgotten siege, its arm propped up as a trophy."]},
    {"key": "debtors-cage", "kinds": ("square",), "districts": ("slums", "common", "market"), "weight": 2,
     "symbol": "pens", "name": "the cage", "word": "Cage",
     "text": ["An iron cage where drunkards spend the night and debtors are shown to the town."]},
    {"key": "soup-kitchen", "kinds": ("square",), "districts": ("slums", "temple"), "deity": True, "weight": 3,
     "symbol": "hall", "name": "the alms table", "word": "Alms",
     "text": ["Priests of {deity} hand out bread and broth here each morning; the queue starts before dawn."]},
    {"key": "rag-fair", "kinds": ("square", "market"), "districts": ("slums",), "weight": 3, "symbol": "stalls",
     "name": "the rag fair", "word": "Rag", "text": ["Old clothes are sold here off blankets on the ground, third- or fourth-hand."]},
    {"key": "lantern-post", "kinds": OPEN, "wealth": (55, 100), "weight": 2, "symbol": "post",
     "name": "the great lantern", "word": "Lantern", "text": ["An iron lantern on a tall post, lit at dusk by the watch."]},
    {"key": "procession-steps", "kinds": ("square", "main"), "districts": ("temple",), "deity": True, "weight": 4,
     "symbol": "hall", "name": "the procession steps", "word": "Procession",
     "text": ["Wide steps where the priests of {deity} gather before the great processions."]},
    {"key": "votive-wall", "kinds": OPEN + GREEN, "deity": True, "weight": 2, "symbol": "shrine",
     "name": "the votive wall", "word": "Votive",
     "text": ["A wall covered in little painted tablets thanking {deity} for cures and safe returns."]},
    {"key": "library-steps", "kinds": ("square", "park"), "districts": ("university",), "weight": 4,
     "symbol": "statue", "name": "the statue of the first master", "word": "Master's",
     "text": ["A statue of the university's first master, its nose rubbed shiny by students before exams."]},
    {"key": "observatory", "kinds": ("park", "green"), "districts": ("university",), "population": 8000,
     "weight": 3, "symbol": "hall", "name": "the star tower", "word": "Star",
     "text": ["A squat tower with a brass armillary on its roof, where scholars watch the stars."]},
    {"key": "duel-ground", "kinds": ("green", "park"), "districts": ("patrician", "university", "castle"),
     "weight": 2, "symbol": "post", "name": "the duelling ground", "word": "Duel",
     "text": ["A quiet corner behind a hedge where gentlemen settle matters of honour at dawn."]},
    {"key": "bandstand", "kinds": ("park",), "wealth": (55, 100), "population": 5000, "weight": 3, "symbol": "hall",
     "name": "the music pavilion", "word": "Pavilion",
     "text": ["A painted pavilion where musicians play for strollers on holiday evenings."]},
    # Greens, parks and gardens
    {"key": "village-well", "kinds": GREEN, "weight": 3, "symbol": "fountain", "name": "the green well",
     "word": "Well", "text": ["A well with a little roof at the edge of the green, a bucket on a chain."]},
    {"key": "goose-pond", "kinds": ("green",), "weight": 3, "symbol": "pond", "name": "the goose pond", "word": "Goose",
     "text": ["A muddy pond guarded by a gang of geese that hiss at strangers."]},
    {"key": "bench-oak", "kinds": GREEN + ("garden",), "weight": 3, "symbol": "tree", "name": "the lovers' {tree}",
     "word": "Lovers'", "text": ["A {tree} whose bark is carved with the initials of generations of sweethearts."]},
    {"key": "cricket-field", "kinds": ("green",), "weight": 2, "symbol": "post", "name": "the games field",
     "word": "Games", "text": ["A level field kept for games of ball; feast-day matches against the next village end in brawls."]},
    {"key": "fair-ground", "kinds": ("green",), "population": 1000, "weight": 2, "symbol": "pens",
     "name": "the fair ground", "word": "Fair", "text": ["Once a year the horse fair fills this green with dealers and tumblers."]},
    {"key": "grazing", "kinds": ("green",), "districts": ("suburb", "common", "slums"), "weight": 3,
     "symbol": "pens", "name": "the common pasture", "word": "Pasture",
     "text": ["Commoners have the right to graze a cow or a few geese here; the hayward counts them."]},
    {"key": "pound", "kinds": ("green",), "weight": 2, "symbol": "pens", "name": "the pound", "word": "Pound",
     "text": ["A walled pound for strayed beasts; owners pay a fine to the pinder to get them back."]},
    {"key": "linden-walk", "kinds": ("park",), "weight": 3, "symbol": "tree", "name": "the linden walk",
     "word": "Linden", "text": ["A walk between clipped lindens, sweet-smelling in early summer."]},
    {"key": "rose-garden", "kinds": ("park", "garden"), "wealth": (45, 100), "weight": 3, "symbol": "beds",
     "name": "the rose beds", "word": "Rose", "text": ["Beds of old roses, red and white, behind a low box hedge."]},
    {"key": "fishpond", "kinds": ("park", "garden"), "weight": 3, "symbol": "pond", "name": "the fishpond",
     "word": "Stew", "text": ["A square stewpond where carp are kept for fast days."]},
    {"key": "arbour", "kinds": ("park", "garden"), "weight": 3, "symbol": "hall", "name": "the arbour",
     "word": "Arbour", "text": ["A vine-covered arbour with a stone bench, cool even at midday."]},
    {"key": "summerhouse", "kinds": ("park", "garden"), "wealth": (55, 100), "weight": 2, "symbol": "hall",
     "name": "the summerhouse", "word": "Summer", "text": ["A little summerhouse with painted shutters, locked most of the year."]},
    {"key": "topiary", "kinds": ("park", "garden"), "wealth": (60, 100), "weight": 2, "symbol": "maze",
     "name": "the topiary", "word": "Yew", "text": ["Yew hedges clipped into peacocks, bears and one very lopsided dragon."]},
    {"key": "kitchen-garden", "kinds": ("garden",), "weight": 4, "symbol": "beds", "name": "the kitchen garden",
     "word": "Kitchen", "text": ["Raised beds of cabbages, leeks and beans, with a scarecrow in a borrowed hat."]},
    {"key": "nut-grove", "kinds": ("garden", "park", "green"), "weight": 3, "symbol": "tree", "name": "the nut grove",
     "word": "Hazel", "text": ["Hazel and walnut trees; in autumn the children are paid to gather the nuts."]},
    {"key": "espaliers", "kinds": ("garden",), "wealth": (40, 100), "weight": 3, "symbol": "tree",
     "name": "the fruit wall", "word": "Wall",
     "text": ["A warm south wall with pears and apricots trained flat against it like candelabra."]},
    {"key": "cold-frames", "kinds": ("garden",), "weight": 2, "symbol": "beds", "name": "the glass frames",
     "word": "Frame", "text": ["Wooden frames with old window glass, where seedlings are coaxed along in spring."]},
    {"key": "drying-green", "kinds": ("garden", "green"), "weight": 3, "symbol": "post", "name": "the drying lines",
     "word": "Bleach", "text": ["Lines strung between posts where the neighbourhood's washing flaps in the wind."]},
    {"key": "pig-sty", "kinds": ("garden",), "wealth": (0, 50), "weight": 3, "symbol": "pens", "name": "the sties",
     "word": "Sty", "text": ["A row of sties at the bottom of the gardens, each pig fattened for winter."]},
    {"key": "hen-run", "kinds": ("garden", "green"), "weight": 3, "symbol": "pens", "name": "the hen runs",
     "word": "Hen", "text": ["Fenced hen runs where everyone's chickens scratch and quarrel."]},
    {"key": "potting-shed", "kinds": ("garden", "park"), "weight": 2, "symbol": "hall", "name": "the gardener's shed",
     "word": "Gardener's", "text": ["A tarred shed of tools and seed sacks, home to the gardener's grumpy cat."]},
    {"key": "berry-canes", "kinds": ("garden",), "weight": 3, "symbol": "beds", "name": "the berry canes",
     "word": "Bramble", "text": ["Rows of raspberry and currant canes, netted against the birds."]},
    {"key": "flower-beds", "kinds": ("garden", "park"), "resources": ("flowers-and-scents",), "weight": 5,
     "symbol": "beds", "name": "the flower fields", "word": "Flower",
     "text": ["Beds of flowers grown for the perfumers; the scent carries two streets away."]},
    {"key": "dye-garden", "kinds": ("garden",), "resources": ("woad-and-madder", "indigo", "saffron"), "weight": 4,
     "symbol": "beds", "name": "the dye beds", "word": "Dyer's",
     "text": ["Beds of woad, madder and saffron crocus, grown for the dyers."]},
    {"key": "hop-garden", "kinds": ("garden",), "resources": ("hops",), "weight": 4, "symbol": "beds",
     "name": "the hop poles", "word": "Hop", "text": ["Tall poles strung with hop bines, picked each autumn for the brewers."]},
    {"key": "mulberry", "kinds": ("garden", "park"), "resources": ("silkworms",), "weight": 4, "symbol": "tree",
     "name": "the mulberry walk", "word": "Mulberry", "text": ["Mulberry trees whose leaves feed the silkworms in the sheds nearby."]},
    {"key": "tea-terrace", "kinds": ("garden", "park"), "resources": ("tea",), "weight": 4, "symbol": "beds",
     "name": "the tea terraces", "word": "Tea", "text": ["Little terraces of tea bushes, plucked by hand in spring."]},
    {"key": "citrus-court", "kinds": ("garden", "park"), "resources": ("citrus",), "weight": 4, "symbol": "tree",
     "name": "the lemon court", "word": "Lemon", "text": ["Lemon and orange trees in great clay pots, brought indoors in frost."]},
    {"key": "mushroom-cellar", "kinds": ("garden",), "resources": ("mushrooms", "glowing-fungus"), "weight": 4,
     "symbol": "hall", "name": "the mushroom cellars", "word": "Mushroom",
     "text": ["Doors in a bank of earth lead to dark beds where mushrooms grow on straw and dung."]},
    {"key": "elf-garden", "kinds": ("garden", "park"), "races": ("elf",), "weight": 3, "symbol": "tree",
     "name": "the moon garden", "word": "Moon", "text": ["A garden of pale flowers that open only at night, planted by elves."]},
    {"key": "halfling-plots", "kinds": ("garden",), "races": ("halfling",), "weight": 3, "symbol": "beds",
     "name": "the pumpkin plots", "word": "Pumpkin",
     "text": ["Halfling plots where the yearly prize for the largest pumpkin is fiercely contested."]},
    {"key": "dwarf-cairn", "kinds": GREEN, "races": ("dwarf",), "weight": 3, "symbol": "stone",
     "name": "the clan cairn", "word": "Cairn", "text": ["A cairn of stones, one added by each dwarf family that has settled here."]},
    {"key": "gnome-garden", "kinds": ("garden", "park"), "races": ("gnome",), "weight": 3, "symbol": "post",
     "name": "the whirligig garden", "word": "Whirligig",
     "text": ["Dozens of gnome-made whirligigs clatter in the wind among the cabbages."]},
    {"key": "orc-totem", "kinds": GREEN + ("square",), "races": ("half-orc",), "weight": 3, "symbol": "post",
     "name": "the tusk post", "word": "Tusk", "text": ["A post hung with tusks and teeth, each from a beast someone in the quarter killed."]},
    {"key": "marsh-boardwalk", "kinds": GREEN + ("park",), "tags": ("marsh", "delta"), "weight": 3, "symbol": "pond",
     "name": "the boardwalk", "word": "Board", "text": ["A plank boardwalk crosses a soggy patch that no one has ever managed to drain."]},
    {"key": "snow-pile", "kinds": OPEN + GREEN, "tags": ("arctic", "tundra", "cold"), "weight": 2, "symbol": "stone",
     "name": "the ice house", "word": "Ice", "text": ["A turf-roofed ice house where winter ice is packed in straw for summer."]},
    {"key": "volcano-stone", "kinds": OPEN + GREEN, "tags": ("volcanic",), "weight": 4, "symbol": "stone",
     "name": "the fire stone", "word": "Fire", "text": ["A black boulder thrown out by the mountain long ago; it is still warm to the touch."]},
    {"key": "jungle-shrine", "kinds": GREEN + ("park",), "tags": ("jungle", "tropical"), "weight": 3, "symbol": "tree",
     "name": "the strangler fig", "word": "Fig", "text": ["A strangler fig has swallowed an old stone idol; only its face still shows."]},
    {"key": "cave-mouth", "kinds": GREEN + ("square",), "tags": ("hills", "mountain", "underground"), "weight": 2,
     "symbol": "stone", "name": "the cave mouth", "word": "Cave",
     "text": ["A cave mouth in an outcrop, used as a cool cellar by the neighbours and as a dare by their children."]},
    {"key": "forest-shrine", "kinds": GREEN + ("park",), "tags": ("forest",), "weight": 3, "symbol": "tree",
     "name": "the green man", "word": "Greenman", "text": ["A tree trunk carved with a leafy face; woodcutters leave it a crust before going out."]},
]
DEEDS = ["paid for the town walls", "led the townsfolk against raiders", "won the town its charter",
         "drained the marsh", "brought the first guild here", "fed the town through a hard winter"]
MONSTERS = ["wyvern", "troll", "owlbear", "manticore", "giant", "basilisk", "chimera"]
STONES = {"marble": "marble", "granite": "granite", "limestone": "limestone", "building-stone": "stone"}
TREES = {"arctic": "pine", "tundra": "pine", "cold": "ash", "arid": "tamarisk", "desert": "tamarisk",
         "tropical": "fig", "jungle": "fig", "warm": "plane tree"}
FRUIT = {"citrus": "lemon", "olives": "olive", "dates": "date", "orchards": "apple"}
PRODUCTS = [("sea-fish", "Fish"), ("river-fish", "Fish"), ("cattle", "Cattle"), ("sheep", "Wool"),
            ("horses", "Horse"), ("wheat", "Corn"), ("barley", "Corn"), ("salt", "Salt"), ("vineyards", "Wine"),
            ("spices", "Spice"), ("hay-and-fodder", "Hay"), ("cotton", "Cloth"), ("pigs", "Swine")]
MARKET_NAMES = ["Old Market", "New Market", "High Market", "Lower Market", "Saturday Market", "Cheap"]
KIND_WORDS = {"square": ["Square", "Place", "Square"], "market": ["Market"], "green": ["Green", "Common"],
              "park": ["Gardens", "Park"], "garden": ["Orchard", "Close", "Gardens", "Garth", "Croft", "Yard"]}
OPENINGS = {
    "main": ["The town's main market square, crowded on market days and never quite empty.",
             "The heart of the town: its market square, where every road ends."],
    "market": ["A market square, busiest in the mornings.", "A smaller market square where the locals shop."],
    "square": ["A paved square with a public well.", "A cobbled square where neighbours meet at the well.",
               "A little square where the street widens round the well."],
    "green": ["A grassy green, open to all.", "A common green where geese and children run loose."],
    "park": ["Walled gardens, open to the public on feast days.", "A park of lawns and shady walks."],
    "garden": ["Gardens and orchards behind a low wall.", "A walled patch of gardens and fruit trees.",
               "Garden plots rented by the neighbours, divided by wattle fences and narrow paths.",
               "An old orchard, its trees gnarled and propped up on crutches of timber.",
               "A market garden that sends cabbages and herbs to the stalls every morning.",
               "A quiet close of fruit trees and grass, scythed twice a summer.",
               "Allotted gardens where every family grows what the soil allows and argues about the boundaries.",
               "A gardened hollow left where houses once stood; now it grows beans and roses."],
}
MOODS = {
    "slums": ["Ragged children play here among the puddles."],
    "craft": ["Apprentices gather here at noon to eat and quarrel."],
    "merchant": ["Factors and clerks hurry across it on business."],
    "patrician": ["It is kept clean by the servants of the great houses around it."],
    "docks": ["It smells of tar and fish, and sailors drink at its edges."],
    "temple": ["Pilgrims and beggars wait here for the temple doors to open."],
    "university": ["Students in gowns lounge here between lectures."],
    "garrison": ["Soldiers drill here in the mornings."],
    "warehouse": ["Carts rumble across it at all hours."],
}


def _pick(rng, options):
    return options[rng.randrange(len(options))]


def _allowed(entry, kind, place, town):
    if kind not in entry["kinds"]:
        return False
    district = place.get("district_type")
    if "districts" in entry and district not in entry["districts"]:
        return False
    if district in entry.get("no_districts", ()):
        return False
    tags, resources = town["tags"], town["resources"]
    if "tags" in entry and "resources" in entry:
        if not (tags & set(entry["tags"]) or any(resources.get(r) for r in entry["resources"])):
            return False
    elif "tags" in entry and not tags & set(entry["tags"]):
        return False
    elif "resources" in entry and not any(resources.get(r) for r in entry["resources"]):
        return False
    if "races" in entry and not (set(entry["races"]) & (set(town["races"]) | {place.get("race")})):
        return False
    if entry.get("deity") and not town["deities"]:
        return False
    low, high = entry.get("wealth", (0, 100))
    if not low <= place.get("wealth", 50) <= high:
        return False
    return town["population"] >= entry.get("population", 0)


def _fill(text, fields):
    for key, value in fields.items():
        text = text.replace("{" + key + "}", value)
    return text


def _fields(rng, place, town):
    deities = town["deities"]
    deity = weighted_choice(rng, deities) if deities else "the gods"
    stones = [STONES[r] for r in sorted(STONES) if town["resources"].get(r)] or ["stone"]
    tree = next((TREES[t] for t in sorted(town["tags"]) if t in TREES), "oak")
    fruit = next((FRUIT[r] for r in sorted(FRUIT) if town["resources"].get(r)), "apple")
    families = town["families"] or ["Aldred", "Bramwell", "Corwin", "Dunmore", "Ellery", "Fenwick", "Hale"]
    race = place.get("race_name") or "founding"
    return {"deity": deity, "stone": _pick(rng, stones), "tree": tree, "fruit": fruit,
            "founder": _pick(rng, families), "deed": _pick(rng, DEEDS), "monster": _pick(rng, MONSTERS),
            "race": race}


def _point(rng, poly, avoid, spacing=0.6):
    """A point inside a convex polygon, away from the points in avoid: where
    a landmark would like to stand (_settle finds its place)."""
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
    best = None
    for _ in range(40):
        t = rng.uniform(0.15, 0.6)
        a = rng.uniform(0, 2 * math.pi)
        reach = max(math.hypot(x - cx, y - cy) for x, y in poly)
        x, y = cx + math.cos(a) * reach * t, cy + math.sin(a) * reach * t
        inside = all((x2 - x1) * (y - y1) - (y2 - y1) * (x - x1) >= 0.12 * math.hypot(x2 - x1, y2 - y1)
                     for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]))
        if not inside:
            continue
        gap = min((math.hypot(x - a2, y - b2) for a2, b2 in avoid), default=9)
        if gap >= spacing:
            return x, y
        if best is None or gap > best[0]:
            best = (gap, (x, y))
    return best[1] if best else (cx, cy)


def _settle(poly, symbol, wish, solid, stalls=()):
    """Where a landmark stands: (x, y, share of its full size), the nearest
    to the wished point where all of it lies inside its place, clear of
    what is solid (boxes: x, y, half width, half depth) and, while that
    leaves it a fair size, of the stalls; those under it are not drawn
    (covers). No draws, so the names stay as they are."""
    half_w, half_d, is_round = SYMBOLS[symbol]
    sides = []
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        length = math.hypot(x2 - x1, y2 - y1)
        if length > 1e-9:
            sides.append((x1, y1, (y1 - y2) / length, (x2 - x1) / length))   # a point and the way inwards
    reach = max(math.dist(wish, p) for p in poly)
    spots = [wish]
    for ring in range(1, int(reach / 0.12) + 2):
        count = 6 * ring
        spots += [(wish[0] + 0.12 * ring * math.cos(2 * math.pi * k / count),
                   wish[1] + 0.12 * ring * math.sin(2 * math.pi * k / count)) for k in range(count)]
    tries = [(size, [*solid, *stalls]) for size in SMALLER if size >= 0.7] if stalls else []
    for size, others in tries + [(size, solid) for size in SMALLER]:
        a, b = half_w * SYMBOL_SCALE * size, half_d * SYMBOL_SCALE * size
        room = [(x, y, nx, ny, EDGE + (math.hypot(a * nx, b * ny) if is_round else a * abs(nx) + b * abs(ny)))
                for x, y, nx, ny in sides]
        boxes = [(x, y, a + w + EDGE, b + d + EDGE) for x, y, w, d in others]
        for px, py in spots:
            if (all((px - x) * nx + (py - y) * ny >= need for x, y, nx, ny, need in room)
                    and not any(abs(px - x) < w and abs(py - y) < d for x, y, w, d in boxes)):
                return px, py, size
    return None


def _half(landmark):
    """Half the width and depth of a landmark on the map."""
    half_w, half_d, _round = SYMBOLS[landmark["symbol"]]
    return half_w * landmark["scale"], half_d * landmark["scale"]


def covers(landmark, x, y, radius):
    """Whether a landmark stands on something round (a tree, a stall)."""
    w, d = _half(landmark)
    return abs(x - landmark["x"]) < w + radius and abs(y - landmark["y"]) < d + radius


def plan_places(seed, places, town):
    """Names, landmarks and descriptions of the open places.

    places: [{"kind" (KINDS), "poly": [[x, y]] (counter-clockwise), "well":
    [x, y] or None, "stalls": [[x, y, angle]] (if any), "district_type", "wealth", "race" (slug of a racial
    quarter), "race_name"}]; town: {"population", "tags": set,
    "resources": {slug: abundance}, "races": [slug of races living there],
    "deities": {name: weight}, "families": [family names]}.
    Returns, per place, {"name", "kind", "text", "landmarks": [{"key",
    "name", "text", "symbol", "x", "y", "scale"}]}; one that fits nowhere is
    left out."""
    used = set()          # keys and names of the landmarks placed so far
    names = set()
    out = []
    for index, place in enumerate(places):
        rng = make_rng(seed, "open place", index)
        kind = place["kind"]
        fields = _fields(rng, place, town)
        low, high = PER_PLACE[kind]
        count = rng.randint(low, high)
        pool = {k: e for k, e in enumerate(LANDMARKS)
                if _allowed(e, kind, place, town) and e["key"] not in used
                and _fill(e["name"], fields) not in used}
        landmarks = []
        avoid = [tuple(place["well"])] if place.get("well") else []
        solid = [(x, y, WELL, WELL) for x, y in avoid]
        stalls = [(x, y, STALL, STALL) for x, y, _angle in place.get("stalls") or ()]
        for _ in range(count):
            if not pool:
                break
            k = weighted_choice(rng, {k: e["weight"] for k, e in pool.items()})
            entry = pool.pop(k)
            used.update((entry["key"], _fill(entry["name"], fields)))
            pool = {j: e for j, e in pool.items() if _fill(e["name"], fields) not in used}
            x, y = _point(rng, place["poly"], avoid)
            avoid.append((x, y))
            text = _fill(_pick(rng, entry["text"]), fields)
            spot = _settle(place["poly"], entry["symbol"], (x, y), solid, stalls)
            if not spot:
                continue
            landmark = {"key": entry["key"], "name": _fill(entry["name"], fields), "text": text,
                        "symbol": entry["symbol"], "x": round(spot[0], 2), "y": round(spot[1], 2),
                        "scale": round(SYMBOL_SCALE * spot[2], 2), "word": _fill(entry["word"], fields)}
            solid.append((landmark["x"], landmark["y"], *_half(landmark)))
            landmarks.append(landmark)
        name = _name(rng, kind, landmarks, fields, town, names)
        names.add(name)
        text = [_pick(rng, OPENINGS[kind])]
        text += [landmark["text"] for landmark in landmarks]
        mood = MOODS.get(place.get("district_type"))
        if mood and kind != "garden" and rng.random() < 0.5:
            text.append(_pick(rng, mood))
        out.append({"name": name, "kind": kind, "text": " ".join(text),
                    "landmarks": [{k: v for k, v in lm.items() if k != "word"} for lm in landmarks]})
    return out


def _name(rng, kind, landmarks, fields, town, taken):
    """A name for a place, not already taken in the town."""
    for attempt in range(8):
        if kind == "main":
            name = "Market Square" if attempt == 0 and rng.random() < 0.4 else _pick(rng, MARKET_NAMES)
        elif kind == "market":
            products = [word for slug, word in PRODUCTS if town["resources"].get(slug)]
            name = (f"{_pick(rng, products)} Market" if products and rng.random() < 0.7
                    else _pick(rng, MARKET_NAMES))
        else:
            word = _pick(rng, KIND_WORDS[kind])
            if landmarks and rng.random() < 0.55:
                base = landmarks[0]["word"]
            else:
                base = _pick(rng, town["families"] or [fields["founder"]])
                if kind in ("square", "green") and rng.random() < 0.4:
                    base = f"{base}'s"
            name = f"{base} {word}"
        if name not in taken:
            return name
    return f"{name} {len(taken) + 1}"
