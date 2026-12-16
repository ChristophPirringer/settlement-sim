"""What a business is like, in words: its building, who comes, its wares and
how it is doing. After its standing (Business.standing: the wealth of its
district, humble to splendid), its trade group and its fortune. Derived each
time, never stored; whole sentences, so that they can be translated."""
from django.utils.translation import gettext_lazy as _

from engine.rng import make_rng

# What kind of building a trade group keeps.
KIND_OF = {"food": "shop", "lodging": "house", "cloth": "workshop", "metal": "workshop", "building": "yard",
           "luxury": "shop", "learned": "office", "magic": "shop", "trade": "office", "religious": "holy",
           "civic": "hall", "military": "hall", "maritime": "yard", "farming": "yard", "service": "shop",
           "crime": "den", "entertainment": "hall"}

# The building, humble to splendid.
BUILDINGS = {
    "shop": (_("It keeps a cramped front room in a sagging timber house, its shutters warped and its sign long faded."),
             _("It keeps a plain shop on the ground floor of a timber house, with a painted sign over the door."),
             _("It keeps a well-kept shop with a broad counter, glazed windows and a carved sign."),
             _("It keeps a handsome shop of dressed stone, with glass in its windows and a gilded sign."),
             _("It keeps a splendid shopfront of carved stone and polished wood, with coloured glass and a sign in gold leaf.")),
    "workshop": (_("It works in a smoky shed of rough boards, open to the lane on one side."),
                 _("It works in a plain workshop with a yard behind and its tools hung on the walls."),
                 _("It works in a solid workshop of timber and stone, with a shop at the front for customers."),
                 _("It works in a large, orderly workshop with a showroom at the front and journeymen at every bench."),
                 _("It works in a grand workshop behind a carved stone front, its showroom hung with its finest pieces.")),
    "house": (_("It is a low, dim room with a beaten earth floor, rough benches and a smoking hearth."),
              _("It is a plain timber house with a common room, scrubbed tables and a fire in the hearth."),
              _("It is a respectable house with a clean common room, glazed windows and a sign swinging over the door."),
              _("It is a fine house of several storeys, with panelled rooms, good beds and a stable yard."),
              _("It is a splendid house with a carved front, panelled and painted rooms, private chambers and liveried servants.")),
    "hall": (_("It is housed in a draughty barn of patched boards, its benches rough and few."),
             _("It is housed in a plain hall of timber, whitewashed inside, with benches along the walls."),
             _("It is housed in a solid hall of stone with a tiled roof and a painted sign."),
             _("It is housed in a fine hall with tall windows, carved beams and banners on the walls."),
             _("It is housed in a splendid hall with a columned front, painted ceilings and gilded carvings.")),
    "holy": (_("It is a bare room or a roadside niche, with a crude image, a few candles and a box for alms."),
             _("It is a plain building of timber and whitewash, with a simple altar and a small bell."),
             _("It is a well-built place of stone with a carved altar, painted walls and a bell tower."),
             _("It is a fine building of dressed stone with stained glass, a carved screen and silver vessels on the altar."),
             _("It is a splendid building with a soaring roof, coloured glass, gilded images and a choir.")),
    "yard": (_("It works from a muddy yard with a lean-to and a few rickety sheds."),
             _("It works from a plain yard with sheds, a fence and a gate onto the road."),
             _("It works from a well-kept yard with a stone storehouse and an office by the gate."),
             _("It works from a large, orderly yard with good storehouses, a counting house and carts of its own."),
             _("It works from a great yard with a fine counting house, wide storehouses and its own wharf or road.")),
    "office": (_("It keeps a single cluttered room up a crooked stair."),
               _("It keeps a plain room with a desk, a strongbox and shelves of ledgers."),
               _("It keeps a respectable office with a clerk at the door and a room for receiving callers."),
               _("It keeps fine panelled rooms with carpets, a library and clerks at their desks."),
               _("It keeps splendid rooms in a stone house, with marble, tapestries and a porter in livery.")),
    "den": (_("It is found in a filthy cellar or a back room that smells of damp and cheap tallow."),
            _("It is found behind an ordinary-looking door in a back lane, if one knows which knock to give."),
            _("It is found behind a respectable front, a shop or a warehouse that seems like any other."),
            _("It is found behind a fine and well-guarded front, with quiet rooms where business is done."),
            _("It is found behind a splendid house of good repute, its true business hidden in plain sight.")),
}

# Who comes, humble to splendid.
CUSTOMERS = (
    (_("Its customers are labourers, beggars and the poor, who pay in copper."),
     _("It serves the poorest of the town, and the owner works alongside whoever helps.")),
    (_("Its customers are working people, carters and craftsmen, who pay in copper and silver."),
     _("It serves ordinary townsfolk, who come for what they need and do not linger.")),
    (_("Its customers are craftsmen, traders and travellers of some means."),
     _("It serves respectable townsfolk, who expect fair dealing and get it.")),
    (_("Its customers are prosperous merchants, guildmasters and officials."),
     _("It serves the well-to-do, who are received politely and served without waiting.")),
    (_("Its customers are the rich and the noble, received by servants in livery."),
     _("It serves the wealthiest of the town and their guests, and its name alone is a recommendation.")),
)

# Who worships at a holy site, humble to splendid.
FAITHFUL = (_("Its faithful are the poorest of the town, who bring what little they can."),
            _("Its faithful are working people, who come on holy days and in times of need."),
            _("Its faithful are respectable townsfolk, who sit in their family's places."),
            _("Its faithful are prosperous families, whose names are carved on its benches and windows."),
            _("Its faithful are the great of the town, who come in state and endow it richly."))
NO_CUSTOMERS = ("civic", "military")  # people do not choose to come

# The wares by trade group: humble or plain, respectable, fine or splendid.
WARES = {
    "food": (_("What it sells is coarse and cheap: dark bread, thin stews, dried fish."),
             _("What it sells is good, honest food, fresh most days."),
             _("What it sells is fine fare: white bread, spiced dishes, sweets and delicacies from afar.")),
    "lodging": (_("The ale is thin, the food plain and the beds are straw."),
                _("The drink is decent, the food filling and the beds clean."),
                _("The wines are choice, the kitchen excellent and the rooms furnished with feather beds.")),
    "cloth": (_("Its goods are coarse and serviceable: undyed wool, rough leather, patched work."),
              _("Its goods are well made of good wool, linen and leather, in the common colours."),
              _("Its goods are fine: dyed silks and velvets, soft leathers, embroidery and the latest cuts.")),
    "metal": (_("Its work is rough but sound: nails, hinges, mended pots and plain blades."),
              _("Its work is solid and well finished, from tools to weapons."),
              _("Its work is masterful: chased, inlaid and finely tempered, made to order.")),
    "building": (_("Its work is rough and quick, done with what lies to hand."),
                 _("Its work is solid and honest, of good timber and stone."),
                 _("Its work is of the best, carved and finished for the finest houses.")),
    "luxury": (_("Its pieces are trinkets and cheap copies: brass, glass and paste."),
               _("Its pieces are well made of silver, good stones and fine wood."),
               _("Its pieces are masterworks of gold and precious stones, each one of a kind.")),
    "learned": (_("Its services are cheap and hurried: letters written, simple sums, old books."),
                _("Its services are sound and careful, its books well copied."),
                _("Its services are learned and costly: rare books, illuminated pages and expert counsel.")),
    "magic": (_("Its magic is small and doubtful: charms, cheap potions and promises."),
              _("Its magic is reliable: proper potions, scrolls and a spell when needed."),
              _("Its magic is potent and rare, sold to those who can pay what it costs.")),
    "trade": (_("Its dealings are small and in copper: scraps of credit, cheap goods, small loans."),
              _("Its dealings are fair and steady, in goods and in silver."),
              _("Its dealings are large: great cargoes, bills of exchange and loans to lords.")),
    "religious": (_("Its rites are simple, its offerings bread and candles."),
                  _("Its rites are kept faithfully, with music on holy days."),
                  _("Its rites are magnificent, with incense, choirs, vestments of silk and offerings of gold.")),
    "civic": (_("Its business is done slowly and grudgingly, by clerks who must be pressed."),
              _("Its business is done in good order, by clerks who know their work."),
              _("Its business is done with ceremony, by officials in robes of office.")),
    "military": (_("Its arms are old and its people ragged, but they know their work."),
                 _("Its arms are sound and its people well drilled."),
                 _("Its arms are bright and its people splendidly turned out, in matching colours.")),
    "maritime": (_("Its boats and gear are old, patched and tarred over again."),
                 _("Its boats and gear are sound and well kept."),
                 _("Its vessels are fine and well found, painted and fitted for long voyages.")),
    "farming": (_("Its produce is plain and its beasts lean."),
                _("Its produce is good and its beasts healthy."),
                _("Its produce is choice and its beasts of the best breeding, sought after by rich households.")),
    "service": (_("Its services are cheap and rough-and-ready."),
                _("Its services are careful and fairly priced."),
                _("Its services are refined and discreet, with everything of the best.")),
    "crime": (_("Its trade is petty and desperate: stolen scraps, cheap vice, small debts."),
              _("Its trade is steady and careful, and it pays what it owes to those who protect it."),
              _("Its trade is large and well protected, its clients among the town's best.")),
    "entertainment": (_("Its shows are crude and loud: dice, cockfights, bawdy songs and cheap players."),
                      _("Its shows are lively and well liked, with good players and musicians."),
                      _("Its shows are splendid: costumed players, fine musicians, painted scenery and boxes for the rich.")),
}

FORTUNES = (_("Business is failing: the shelves are half empty and debts are mounting."),
            _("Business is slow, and it shows."),
            "",
            _("Business is good, and it is busy most days."),
            _("Business is thriving: it can hardly keep up."))
OFFERINGS = (_("Its coffers are empty and its roof leaks."), _("Its offerings are meagre this year."), "",
             _("Its offerings are generous."), _("Its coffers are full and gifts pour in."))


def premises(business):
    """A short paragraph about the business: its building, its customers, its
    wares and its fortune. business: a Business with its business_type."""
    kind = business.business_type
    group = kind.trade_group
    standing = max(-2, min(2, business.standing)) + 2
    tier = 0 if standing <= 1 else 1 if standing == 2 else 2
    rng = make_rng(business.settlement.seed, "premises", kind.slug, business.number)
    building = BUILDINGS["holy" if kind.holy_site else KIND_OF.get(group, "shop")][standing]
    who = FAITHFUL[standing] if kind.holy_site else "" if group in NO_CUSTOMERS else rng.choice(CUSTOMERS[standing])
    sentences = [building, who, WARES.get(group, WARES["service"])[tier],
                 "" if group in NO_CUSTOMERS else (OFFERINGS if kind.holy_site else FORTUNES)[max(-2, min(2, business.fortune)) + 2]]
    return " ".join(str(sentence) for sentence in sentences if sentence)
