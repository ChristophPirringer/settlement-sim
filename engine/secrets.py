"""Secrets: what an inhabitant hides. Pure Python, no Django.

Each living adult inhabitant has a few secrets (COUNTS; office holders more,
OFFICE_COUNTS), drawn from tables by what fits the person: their work, class,
group and rank in it, offices, family, wealth, race and faith, with some that
anyone can have. A secret is embarrassing, ruinous or deadly; the serious
ones are less likely, more so for good people and less for evil ones, and
an office holder never has only embarrassing ones. About one person in
CONTRARY_CHANCE has a secret "against the grain": the evil gang boss who
pays for the orphans' bread, the honest judge who once took a bribe.

A secret names the people it is about with tokens ("[[partner|full]]", as
the hooks do), so a page can link them; "people" gives their indexes. Who
knows of it is drawn from the person's close friends and partner, who
suspects it from those who dislike them. The deadly ones can become a hook
(engine/hooks.py, "dark-secret").

facts: {"index", "male", "alignment" (e.g. "LE"), "class", "race",
"category" (profession category), "wealth", "marital", "partner" (index of
a living partner or None), "partner_male", "children" [index], "ties"
[(index, category)], "offices" [{"name", "category"}], "group" ({"kind",
"rank", "name"} or None), "deity" (name or ""), "owner" (owns a business),
"town" (the settlement's name)}.

Plain sentences: no metaphors and no sayings.
"""
from collections import namedtuple

from .rng import make_rng, weighted_choice

SEVERITIES = ("embarrassing", "ruinous", "deadly")
SEVERITY_WEIGHT = {"embarrassing": 6, "ruinous": 3, "deadly": 1}
MORAL_WEIGHT = {"evil": {"embarrassing": 1, "ruinous": 1.4, "deadly": 2.5},
                "neutral": {"embarrassing": 1, "ruinous": 1, "deadly": 1},
                "good": {"embarrassing": 1.2, "ruinous": 0.7, "deadly": 0.3}}
COUNTS = {1: 1, 2: 5, 3: 3.5, 4: 0.5}
OFFICE_COUNTS = {3: 4.5, 4: 3.5, 5: 2}
CONTRARY_CHANCE = 1 / 7
# How often a secret comes from each kind of source, before the tables'
# own sizes count.
SOURCE_WEIGHT = {"any": 3, "work": 2, "owner": 1, "class": 1.5, "group": 3, "lead": 2, "office": 4, "family": 2,
                 "wealth": 1, "race": 0.5, "faith": 0.7}
MOST_PER_SOURCE = 2  # from the tables anyone has; one from each of the others

ARCANE = {"wizard", "sorcerer", "archmage", "loremaster", "eldritch-knight", "arcane-archer", "arcane-trickster",
          "dragon-disciple", "mystic-theurge"}
DIVINE = {"cleric", "druid", "adept", "hierophant", "thaumaturgist"}
SNEAKS = {"rogue", "assassin", "shadowdancer", "arcane-trickster"}
SOLDIERS = {"fighter", "warrior", "barbarian", "ranger", "duelist", "dwarven-defender", "horizon-walker"}
LEADERS = {"mercenaries": {"captain", "lieutenant", "second", "paymaster"},
           "watch": {"commander", "captain", "investigator"},
           "criminals": {"boss", "spymaster", "treasurer", "lieutenant", "second"},
           "adventurers": {"leader"}}
PEOPLE = ("partner", "friend", "foe", "child", "lover")

Entry = namedtuple("Entry", "severity text morals when unless consequence")


def _e(severity, text, morals="", when=(), unless=(), consequence=""):
    """morals: letters of the alignments allowed (g, n, e; "" any); when:
    flags the person needs; unless: flags that rule it out."""
    return Entry(severity, text, morals, tuple(when), tuple(unless), consequence)


E, R, D = SEVERITIES

# {source key: entries}. See _sources for the keys.
TABLES = {
    "any": (
        _e(E, "{He} cannot read, and has hidden it for years by saying {his} eyes are weak.", unless=("lettered",)),
        _e(E, "{He} is afraid of the dark and sleeps with a lamp burning."),
        _e(E, "{He} writes love poems and hides them under a loose floorboard."),
        _e(E, "{He} still keeps a toy {he} had as a small child and takes it out when {he} cannot sleep."),
        _e(E, "{He} is about ten years older than {he} tells people."),
        _e(E, "{He} fainted at the sight of blood at a wedding and has said ever since that it was the heat."),
        _e(E, "{He} has been taking dancing lessons in secret for two years and is still very bad at it."),
        _e(E, "{He} cheats at cards, but only against friends and only for small sums."),
        _e(E, "{He} talks to a portrait of {his} dead mother every evening."),
        _e(E, "{He} pays a scribe to write the letters {he} claims to write {himself}.", unless=("lettered",)),
        _e(E, "{He} has never been further than a day's walk from {town}, whatever the stories of {his} travels say."),
        _e(E, "{He} sings very loudly when alone. The neighbours have heard it and pretend they have not."),
        _e(E, "{He} secretly admires [[foe|full]], whom {he} speaks badly of in public.", when=("foe",)),
        _e(E, "{He} has been in love with [[friend|full]] for years and has never said so.", when=("friend",)),
        _e(E, "{He} is afraid of dogs, even small ones, and crosses the street to avoid them."),
        _e(E, "{He} has a second name that {he} used in another town, where {he} still owes the rent."),
        _e(E, "{He} cannot swim, though {he} says {he} swam across a river once."),
        _e(E, "{He} takes a sleeping draught every night and cannot sleep without it."),
        _e(E, "{He} borrowed a book from [[friend|full]] years ago, lost it, and still pretends to be reading it.",
           when=("friend",)),
        _e(R, "{He} is not who {he} says: {he} took the name of a dead traveller to escape a debt in another town.",
           consequence="name"),
        _e(R, "{He} has a child in another town whom {he} has never supported.", consequence="name"),
        _e(R, "{He} drinks alone every night and hides bottles around the house."),
        _e(R, "{He} forged the letter of recommendation that got {him} {his} first position.", consequence="name"),
        _e(R, "{He} told the watch lies about a neighbour out of spite, and the neighbour went to prison for it.",
           morals="ne", consequence="name"),
        _e(R, "{He} gambles in a back room every week and has lost far more than {he} has.", consequence="debt"),
        _e(R, "{He} steals small things from the houses {he} visits and keeps them in a box, without using them."),
        _e(R, "{He} has written anonymous letters about [[foe|full]] to everyone who matters.", morals="ne",
           when=("foe",)),
        _e(D, "{He} killed a man in a brawl in another town and left before the watch came.", morals="ne"),
        _e(D, "{He} is wanted for murder in another country under a different name.", morals="ne"),
        _e(D, "{He} poisoned a rival years ago, and everyone believed it was a fever.", morals="e"),
        _e(D, "{He} set the fire that burned down a warehouse years ago, in which two people died.", morals="ne"),
        _e(D, "{He} is a spy for a foreign lord and sends letters every month about what happens in {town}.",
           morals="ne"),
        _e(D, "{He} killed a man in self-defence, buried the body outside {town} and never told anyone.",
           morals="gn"),
    ),
    # Work, by profession category.
    "work:craft": (
        _e(E, "{He} buys some of the goods {he} sells from a cheaper workshop and puts {his} own mark on them."),
        _e(E, "{His} hands shake in the mornings, and {his} apprentice does the fine work."),
        _e(R, "{He} uses cheap materials and charges for good ones.", consequence="work"),
        _e(E, "{He} cannot tell good materials from poor ones by sight and lets {his} apprentice choose them."),
        _e(E, "{He} keeps a notebook of the faults in {his} rivals' work and reads it when trade is slow."),
        _e(E, "{He} has never learned to make the piece {his} workshop is best known for; {his} journeyman makes it."),
        _e(E, "{He} works on feast days when the guild forbids it and hides the work under a cloth."),
        _e(R, "{He} failed {his} masterpiece twice and passed the third time only because the examiner was {his} uncle.",
           consequence="name"),
        _e(R, "{He} sells the guild's methods to a workshop in another town.", morals="ne", consequence="work"),
        _e(R, "{He} puts {his} mark on work made by a journeyman {he} never paid.", morals="ne", consequence="work"),
        _e(R, "{He} owes the timber merchant for a year of deliveries and buys elsewhere to avoid him.",
           consequence="debt"),
        _e(D, "{He} knew the beam {he} made was cracked, and when it broke last spring it killed a carter.",
           morals="ne", consequence="law"),
    ),
    "work:trade": (
        _e(E, "{He} cannot do sums in {his} head and keeps a counting board hidden under the table."),
        _e(R, "{He} uses false weights for customers {he} does not know.", consequence="work"),
        _e(R, "{He} buys goods from a fence and sells them as honest wares.", consequence="law"),
        _e(D, "{He} smuggles goods past the tolls with the help of a guard {he} pays.", morals="ne",
           consequence="law"),
        _e(E, "{He} has never been to the city where {he} says {his} goods come from."),
        _e(E, "{He} lost a whole cartload by leaving it out in the rain and told the buyer it was stolen."),
        _e(E, "{He} hates haggling, gives way at the first offer and complains about the customer all evening."),
        _e(R, "{He} sells spoiled goods to travellers who will not come back.", morals="ne", consequence="work"),
        _e(R, "{He} agreed with the other traders of the market to keep prices high.", consequence="law"),
        _e(R, "{He} owes a supplier in another town more than {his} stock is worth.", consequence="debt"),
        _e(R, "{He} wrote a false bill of sale to cheat a widow out of her late husband's goods.",
           morals="ne", consequence="law"),
        _e(D, "{He} sells weapons to the bandits who rob the roads around {town}.", morals="e", consequence="law"),
    ),
    "work:service": (
        _e(E, "{He} reads the letters and papers that pass through {his} hands."),
        _e(R, "{He} sells what {he} overhears from {his} employers to whoever pays.", morals="ne",
           consequence="work"),
        _e(R, "{He} waters the wine and serves yesterday's food as fresh.", consequence="work"),
        _e(E, "{He} tastes from every dish before it is served."),
        _e(E, "{He} tries on {his} employer's clothes when nobody is at home."),
        _e(E, "{He} does not remember most customers' names and calls everyone by a title to hide it."),
        _e(E, "{He} pretends to be hard of hearing when customers complain."),
        _e(R, "{He} keeps a copy of the key to {his} employer's strongbox.", consequence="work"),
        _e(R, "{He} spits in the food of customers {he} does not like.", morals="ne", consequence="work"),
        _e(R, "{He} lets {his} friends eat and drink without paying and writes it down as spilled.",
           consequence="work"),
        _e(D, "{He} poisoned a cruel employer years ago and was never suspected.", morals="ne", consequence="law"),
        _e(D, "{He} lets thieves into the houses {he} works in and takes a share.", morals="e", consequence="law"),
    ),
    "work:healing": (
        _e(E, "{He} cannot stand the smell of sick rooms and is often sick {himself} afterwards."),
        _e(R, "{He} lost a patient through {his} own mistake and blamed the illness.", consequence="work"),
        _e(D, "{He} sells poison to anyone who pays enough and calls it a cure for rats.", morals="e",
           consequence="law"),
        _e(E, "{He} faints at the sight of deep wounds and sends an assistant to stitch them."),
        _e(E, "{He} tries every new remedy on {himself} first and has made {himself} ill several times."),
        _e(E, "{He} never studied with a master and learned everything from a book bought at a market."),
        _e(R, "{He} charges the poor for remedies that the temple gives away free.", morals="ne", consequence="work"),
        _e(R, "{He} drinks the strong spirits meant for cleaning wounds.", consequence="work"),
        _e(R, "{He} tells patients they are sicker than they are so that they come back and pay again.",
           morals="ne", consequence="work"),
        _e(R, "{He} sells sleeping draughts to people who should not have them.", consequence="law"),
        _e(D, "{He} let a wealthy patient die on purpose because the heir paid {him} to.",
           morals="e", consequence="law"),
        _e(D, "{He} digs up fresh graves at night to study the bodies.", consequence="law"),
    ),
    "work:farming": (
        _e(E, "{He} talks to {his} animals by name and believes they understand {him}."),
        _e(R, "{He} moved the boundary stone of {his} field an arm's length onto a neighbour's land.", morals="ne"),
        _e(R, "{He} sold a sick cow as a healthy one at the last market.", morals="ne"),
        _e(E, "{He} is afraid of geese."),
        _e(E, "{He} buys eggs at the market and says {his} own hens laid them."),
        _e(E, "{He} does not understand the new way of rotating the fields and copies {his} neighbour."),
        _e(R, "{He} lets {his} pigs into a neighbour's field at night.", morals="ne"),
        _e(R, "{He} hides part of every harvest from the tax collector.", consequence="law"),
        _e(R, "{He} mixes chaff into the grain {he} sells.", morals="ne", consequence="work"),
        _e(R, "{He} has pledged {his} land to two different lenders.", consequence="debt"),
        _e(D, "{He} poisoned a neighbour's well to make the family sell their land.", morals="e", consequence="law"),
        _e(D, "{He} buried a stranger who died in {his} barn and kept the stranger's purse.",
           morals="ne", consequence="law"),
    ),
    "work:labour": (
        _e(E, "{He} sleeps through part of most shifts in a hidden corner."),
        _e(R, "{He} steals small tools from work and sells them.", morals="ne", consequence="work"),
        _e(E, "{He} cannot lift as much as {he} claims and gets the young ones to carry the heavy loads."),
        _e(E, "{He} is afraid of heights and has never climbed higher than the third rung of a ladder."),
        _e(E, "{He} is learning to read in secret so that {he} can become a foreman.", unless=("lettered",)),
        _e(E, "{He} drinks during the midday break and is never quite sober in the afternoon."),
        _e(R, "{He} pretends to be hurt whenever the hard work comes, and has been believed for years.",
           consequence="work"),
        _e(R, "{He} counts more loads than {he} carried and has been paid for them for years.",
           morals="ne", consequence="work"),
        _e(R, "{He} takes coal home from work every evening under {his} coat.", consequence="work"),
        _e(R, "{He} let a heavy load fall on purpose to hurt a foreman {he} hated.", morals="ne", consequence="law"),
        _e(D, "{He} pushed a fellow worker from a roof and said he slipped.", morals="e", consequence="law"),
        _e(D, "{He} carries stolen goods across the town in {his} cart for a gang.", morals="ne", consequence="law"),
    ),
    "work:learned": (
        _e(E, "{He} has never finished most of the books {he} quotes."),
        _e(R, "{He} copied {his} best-known work from the notes of a dead scholar.", consequence="work"),
        _e(R, "{He} keeps forbidden books in a locked chest.", consequence="law"),
        _e(E, "{He} does not speak the old language {he} quotes and learned the phrases by heart."),
        _e(E, "{He} falls asleep reading and has burned the corners of several valuable books on {his} candle."),
        _e(E, "{He} writes letters to famous scholars and has never had an answer."),
        _e(R, "{He} got {his} degree by bribing a tired examiner.", consequence="name"),
        _e(R, "{He} has sold pages cut out of the library's books.", consequence="work"),
        _e(R, "{He} invented the source {he} cites most often.", consequence="work"),
        _e(R, "{He} remembers the letters {he} writes for others and tells their contents to {his} friends.",
           consequence="work"),
        _e(D, "{He} poisoned a rival scholar to take his place at the college.", morals="e", consequence="law"),
        _e(D, "{He} copies the town's maps and plans and sells them to a foreign agent.",
           morals="ne", consequence="law"),
    ),
    "work:magical": (
        _e(E, "{He} once burned off {his} own eyebrows with a spell and draws them on every morning with charcoal."),
        _e(R, "{He} sold a love potion that was only coloured water, more than once.", consequence="work"),
        _e(D, "{He} keeps a bound imp in a box under the bed and asks it questions at night.", morals="e",
           consequence="law"),
        _e(E, "{He} needs spectacles to read scrolls and never wears them in public."),
        _e(E, "{He} is afraid of the familiar of another wizard in town."),
        _e(E, "{He} once turned {his} own hair green and has dyed it ever since."),
        _e(E, "{He} claims to read the future in the stars but only guesses."),
        _e(R, "{He} sells potions that are weaker than {he} says.", consequence="work"),
        _e(R, "{He} uses magic to cheat at cards.", consequence="name"),
        _e(R, "{He} charmed a customer into paying twice the price.", morals="ne", consequence="law"),
        _e(R, "{He} lost a dangerous magic item and has not told anyone it is missing.", consequence="law"),
        _e(D, "{He} took away the memory of a witness with a spell, for money.", morals="ne", consequence="law"),
        _e(D, "{He} raised a dead dog to guard {his} house, and it still walks in the cellar.",
           morals="ne", consequence="law"),
    ),
    "work:martial": (
        _e(E, "{He} has never been in a real fight."),
        _e(R, "{He} ran away in {his} first battle and let people believe {he} had been wounded."),
        _e(E, "{He} cannot see well at a distance and cannot hit a target past twenty paces."),
        _e(E, "{He} sleeps with {his} sword and cannot sleep without it."),
        _e(E, "{He} says {his} scar came from a battle. It came from falling off a wall drunk."),
        _e(E, "{He} pays a smith to sharpen {his} blades because {he} has never learned to do it {himself}."),
        _e(R, "{He} sells weapons from the armoury and writes them down as broken.", consequence="work"),
        _e(R, "{He} hits recruits harder than {he} should and has hurt two of them badly.",
           morals="ne", consequence="work"),
        _e(R, "{He} lost a duel and paid the winner to say it ended in a draw.", consequence="name"),
        _e(R, "{He} owes a moneylender a large sum for {his} armour.", consequence="debt"),
        _e(D, "{He} killed a man in a forbidden duel and hid the body.", morals="ne", consequence="law"),
        _e(D, "{He} took money to let an enemy patrol pass {his} post in the last war.",
           morals="ne", consequence="law"),
    ),
    "work:performance": (
        _e(E, "{His} best-known song was written by someone else."),
        _e(R, "{He} picks pockets in the crowd while others perform.", morals="ne", consequence="law"),
        _e(E, "{He} has terrible stage fright and drinks before every performance."),
        _e(E, "{He} cannot read music and learns everything by ear."),
        _e(E, "{He} pays friends to cheer loudly in the crowd."),
        _e(E, "{He} wears a wig on stage because {his} own hair has thinned."),
        _e(R, "{He} wrote a mocking song about an important family in {town} under another name.", consequence="name"),
        _e(R, "{He} sold copies of another troupe's new play before it opened.", consequence="work"),
        _e(R, "{He} spreads rumours about rival performers to get their places.", morals="ne", consequence="work"),
        _e(R, "{He} owes money to every innkeeper {he} has played for.", consequence="debt"),
        _e(D, "{He} carries messages for smugglers hidden in {his} instrument cases.", morals="ne", consequence="law"),
        _e(D, "{He} pushed a rival from the stage gallery, and the fall killed him.", morals="e", consequence="law"),
    ),
    "work:religious": (
        _e(E, "{He} often falls asleep during the long prayers and has learned to do it standing."),
        _e(R, "{He} takes coins from the offerings when the count is not checked.", morals="ne",
           consequence="faith"),
        _e(E, "{He} does not know the long prayers by heart and reads them from a slip hidden in {his} sleeve."),
        _e(E, "{He} eats on fast days in the back room."),
        _e(E, "{He} has doubts about {deity} that {he} has never told anyone.", when=("deity",)),
        _e(E, "{He} finds most of the people who come for advice tedious and thinks about dinner while they talk."),
        _e(R, "{He} sells blessings to people who do not know they are free.", morals="ne", consequence="faith"),
        _e(R, "{He} told a secret that was confessed to {him} to {his} friends.", consequence="faith"),
        _e(R, "{He} has a lover, though {his} vows forbid it.", consequence="faith"),
        _e(R, "{He} made a false relic, and the temple shows it on holy days.", consequence="faith"),
        _e(D, "{He} poisoned the old priest to take his place.", morals="e", consequence="law"),
        _e(D, "{He} worships a forbidden power in the temple's cellar at night.", morals="e", consequence="faith"),
    ),
    "work:civic": (
        _e(E, "{He} loses papers and writes them again from memory, not always correctly."),
        _e(R, "{He} takes small bribes to move a paper to the top of the pile.", morals="ne", consequence="work"),
        _e(E, "{He} cannot add up the columns {he} is paid to check and lets {his} clerk do it."),
        _e(E, "{He} stamps papers without reading them."),
        _e(E, "{He} spends long hours in a tavern and says {he} was inspecting the market."),
        _e(E, "{He} uses the office's best ink and paper for {his} own letters."),
        _e(R, "{He} lost the town's register for a whole year and wrote a new one from memory.", consequence="work"),
        _e(R, "{He} wrote a friend's house into the records as smaller than it is, so that the friend pays less tax.",
           morals="ne", consequence="law"),
        _e(R, "{He} reads private letters that pass through the office.", consequence="work"),
        _e(R, "{He} charges fees that do not exist and keeps them.", morals="ne", consequence="law"),
        _e(D, "{He} burned the record of a debt owed by a gang leader, for a large sum.",
           morals="ne", consequence="law"),
        _e(D, "{He} forged a dead man's will so that his house went to a friend.", morals="e", consequence="law"),
    ),
    "work:animal": (
        _e(E, "{He} has named the animals in {his} care after the town's councillors."),
        _e(R, "{He} sells sick animals as healthy ones.", morals="ne", consequence="work"),
        _e(E, "{He} is afraid of big dogs."),
        _e(E, "{He} lets the animals sleep in {his} own bed in winter."),
        _e(E, "{He} was thrown by a horse in front of the whole market and has not ridden since."),
        _e(R, "{He} feeds the animals cheaper fodder than {he} charges for.", morals="ne", consequence="work"),
        _e(R, "{He} gave a horse a drug to make it look lively for a sale.", morals="ne", consequence="work"),
        _e(R, "{He} lost a customer's dog and put one that looks the same in its place.", consequence="work"),
        _e(R, "{He} hires out horses left in {his} care while their owners are away.", consequence="work"),
        _e(R, "{He} beats the animals when nobody is watching.", morals="e", consequence="name"),
        _e(D, "{He} lends {his} cart and horses to smugglers at night.", morals="ne", consequence="law"),
        _e(D, "{He} trains dogs to fight to the death in a barn outside {town}.", morals="e", consequence="law"),
    ),
    "work:wilderness": (
        _e(E, "{He} once got lost for three days within sight of {town}'s walls."),
        _e(R, "{He} poaches in woods where hunting is forbidden.", consequence="law"),
        _e(D, "{He} leads travellers to bandits for a share of what they take.", morals="e", consequence="law"),
        _e(E, "{He} is afraid of wolves and turns back when {he} hears them."),
        _e(E, "{He} buys the furs {he} sells from another trapper."),
        _e(E, "{He} cannot tell poisonous mushrooms from good ones and only picks the few {he} is sure of."),
        _e(R, "{He} sets traps on land that belongs to a noble family.", consequence="law"),
        _e(R, "{He} charges travellers as a guide and then takes the longest road.", consequence="work"),
        _e(R, "{He} told a hunting party a bear was dead when it was only wounded, and a man was hurt.",
           consequence="name"),
        _e(D, "{He} found a dying traveller in the woods, took the purse and left without helping.",
           morals="ne", consequence="law"),
        _e(D, "{He} shows smugglers the hidden paths past the toll stations.", morals="ne", consequence="law"),
    ),
    "work:criminal": (
        _e(E, "{He} is afraid of the watch and is sick before every job."),
        _e(R, "{He} cheats {his} own partners out of part of their share.", consequence="group"),
        _e(D, "{He} sells information about other thieves to the watch.", consequence="group"),
        _e(E, "{He} has never stolen anything worth more than a few silver pieces."),
        _e(E, "{He} gives part of {his} take to {his} mother and tells her it is a wage."),
        _e(E, "{He} cannot pick a lock and pays someone else to do it."),
        _e(R, "{He} owes a moneylender of the underworld more than {he} can ever pay.", consequence="debt"),
        _e(R, "{He} kept a ring from a job that {he} was supposed to hand over.", consequence="group"),
        _e(R, "{He} steals in a quarter where {his} own people have agreed not to work.", consequence="group"),
        _e(D, "{He} killed a watchman during a robbery last winter.", morals="ne", consequence="law"),
        _e(D, "{He} sold out a fellow thief, who was hanged for it.", morals="ne", consequence="group"),
    ),
    "owner": (
        _e(E, "{His} business has not made a profit in two years, and {he} lives on savings."),
        _e(R, "{He} has not paid {his} workers in full for months and blames bad trade.", morals="ne",
           consequence="work"),
        _e(R, "{He} borrowed against {his} business from a moneylender who takes a third a year.",
           consequence="debt"),
        _e(D, "{He} paid someone to set fire to a rival's shop.", morals="e", consequence="law"),
        _e(E, "{He} does not understand {his} own accounts and trusts {his} clerk blindly."),
        _e(E, "{He} hates the trade {he} inherited and wants to sell the business."),
        _e(R, "{He} claims a lord's favour on the sign over the door that the business never had.", consequence="name"),
        _e(R, "{He} sold the same goods to two customers and blamed the carter.", morals="ne", consequence="work"),
        _e(R, "{He} pays a watchman to close {his} rival's stall on small pretexts.", morals="ne", consequence="law"),
        _e(R, "{He} keeps two sets of books, one of them for the tax collector.", consequence="law"),
        _e(D, "{He} let an apprentice die in a fire in the workshop rather than open the locked storeroom.",
           morals="e", consequence="law"),
    ),
    # Class.
    "class:arcane": (
        _e(E, "{He} cannot cast half the spells {he} says {he} knows."),
        _e(E, "{He} believes {his} family has the blood of a dragon and is looking for the dragon."),
        _e(R, "{He} stole {his} first spellbook from {his} teacher.", consequence="name"),
        _e(R, "{He} studies necromancy at night, which {his} teachers forbade."),
        _e(D, "{He} keeps the bones of a dead man in the cellar and is learning to make them walk.", morals="e",
           consequence="law"),
        _e(E, "{He} failed {his} apprentice examinations twice."),
        _e(E, "{He} is afraid of the dark and keeps a light spell burning all night."),
        _e(E, "{He} forgets the words of simple spells when someone watches."),
        _e(R, "{He} used a charm on {his} landlord to lower the rent.", morals="ne", consequence="law"),
        _e(R, "{He} is still bound by a contract to a wizard in another town and ran away from it.",
           consequence="name"),
        _e(D, "{He} made a pact with a devil for {his} first spells.", morals="e", consequence="law"),
    ),
    "class:divine": (
        _e(E, "{He} fell asleep during the holiest service of the year and blamed the fasting."),
        _e(R, "{He} no longer believes in {deity} but still leads the prayers.", when=("deity",),
           consequence="faith"),
        _e(D, "{He} serves a dark god in secret while wearing the symbol of {deity}.", morals="e", when=("deity",),
           consequence="faith"),
        _e(E, "{He} cannot remember the names of all the saints of {deity}.", when=("deity",)),
        _e(E, "{He} has visions and cannot tell whether they come from the gods or from bad sleep."),
        _e(E, "{He} sleeps through the dawn prayer most days and says it in bed."),
        _e(R, "{He} healed a rich man first while a poor woman bled to death waiting.", consequence="faith"),
        _e(R, "{He} lost {his} spells for a month after a sin and told everyone {he} was ill.", consequence="faith"),
        _e(R, "{He} sells holy water that {he} has never blessed.", morals="ne", consequence="faith"),
        _e(D, "{He} kept a prisoner alive with healing so that a cruel lord could question him longer.",
           morals="e", consequence="law"),
    ),
    "class:paladin": (
        _e(E, "{He} is afraid of the sight of {his} own blood."),
        _e(R, "{He} broke {his} oath once and has not told {his} order.", consequence="faith"),
        _e(E, "{He} cannot remember the full words of {his} oath."),
        _e(E, "{He} lies awake at night, afraid of failing {his} god."),
        _e(E, "{He} enjoys fighting more than {he} thinks a paladin should."),
        _e(E, "{He} is afraid of the undead and prays to be sent elsewhere when they are reported."),
        _e(R, "{He} lied to a judge to protect a friend.", consequence="faith"),
        _e(R, "{He} has a child with someone {he} never married.", consequence="faith"),
        _e(R, "{He} once lost {his} god's favour and needed an atonement, which {his} companions never heard about.",
           consequence="faith"),
        _e(R, "{He} accepted a gift from a lord {he} was meant to judge.", consequence="faith"),
        _e(D, "{He} killed an enemy who had surrendered, in anger, and buried the body.", consequence="law"),
    ),
    "class:sneak": (
        _e(E, "{He} picks locks for practice, {his} own included, several times a day."),
        _e(R, "{He} still keeps the lock picks and the black clothes from {his} old life.", consequence="name"),
        _e(D, "{He} broke into a rich house last winter and was never caught.", morals="ne", consequence="law"),
        _e(E, "{He} counts the ways out of every room {he} enters and cannot stop doing it."),
        _e(E, "{He} still steals small things out of habit and puts them back later."),
        _e(E, "{He} once got stuck in a chimney for a whole night."),
        _e(R, "{He} owes a fence in another town for goods {he} never delivered.", consequence="debt"),
        _e(R, "{He} knows how to open half the strongboxes of {town}'s merchants.", consequence="name"),
        _e(R, "{He} once sold a plan of a noble's house to a gang.", morals="ne", consequence="law"),
        _e(D, "{He} killed a householder who woke up during a burglary.", morals="ne", consequence="law"),
    ),
    "class:assassin": (
        _e(D, "{He} has killed four people for money in other towns.", consequence="law"),
        _e(E, "{He} cannot stand the sight of {his} own blood."),
        _e(E, "{He} has a cat {he} talks to more than to any person."),
        _e(E, "{He} is afraid of being poisoned and eats nothing that others have cooked."),
        _e(R, "{He} keeps a list of everyone {he} has killed, with the dates.", consequence="law"),
        _e(R, "{He} meets a guild of killers in another town.", consequence="law"),
        _e(R, "{He} uses a false name in every town and has forgotten which one {he} gave the neighbours.",
           consequence="name"),
        _e(D, "{He} has been paid to kill someone in {town} and is waiting for the right night.", consequence="law"),
        _e(D, "{He} poisoned the last person who hired {him} so that nobody could name {him}.", consequence="law"),
        _e(D, "{He} keeps a cabinet of poisons behind a false wall.", consequence="law"),
        _e(D, "{He} killed a child who saw {him} at work.", morals="e", consequence="law"),
    ),
    "class:soldier": (
        _e(E, "{He} is afraid of horses and walks when {he} can."),
        _e(R, "{He} deserted from an army as a young soldier.", consequence="law"),
        _e(D, "{He} killed an unarmed prisoner in a war, and the body was never found.", morals="e",
           consequence="law"),
        _e(E, "{He} cannot read the orders {he} is given and has a friend read them out.", unless=("lettered",)),
        _e(E, "{He} wakes screaming from dreams of a battle years ago."),
        _e(E, "{He} trained for years with a weapon {he} has never used in a real fight."),
        _e(R, "{He} sold {his} army equipment when {he} left and kept the money.", consequence="law"),
        _e(R, "{He} looted a temple during a war.", consequence="faith"),
        _e(R, "{He} lost {his} company's banner in a battle and let a dead comrade take the blame.",
           consequence="name"),
        _e(D, "{He} murdered an officer of {his} old company, and it was blamed on the enemy.",
           morals="ne", consequence="law"),
    ),
    "class:monk": (
        _e(E, "{He} eats meat in secret."),
        _e(R, "{He} left {his} monastery after striking a teacher."),
        _e(E, "{He} drinks wine in secret."),
        _e(E, "{He} sleeps late and skips the morning exercises."),
        _e(E, "{He} has forgotten most of the teachings {he} recites."),
        _e(E, "{He} is afraid of deep water."),
        _e(R, "{He} took the monastery's money when {he} left.", consequence="name"),
        _e(R, "{He} fights in forbidden prize fights for money.", consequence="law"),
        _e(R, "{He} broke a man's arm in anger over a small insult.", consequence="law"),
        _e(D, "{He} killed a fellow monk in a training fight, and the death was called an accident.",
           consequence="law"),
        _e(D, "{He} belongs to a secret order of killers that trains monks.", morals="e", consequence="law"),
    ),
    "class:bard": (
        _e(E, "{He} has never written a song of {his} own."),
        _e(R, "{He} reports what {he} hears at {his} performances to a rich patron.", morals="ne"),
        _e(E, "{He} cannot remember the words of {his} most famous song without notes."),
        _e(E, "{He} has never been to most of the places {he} sings about."),
        _e(E, "{He} is jealous of every other singer in {town}."),
        _e(E, "{He} cannot hold a note on cold mornings and blames the weather."),
        _e(R, "{He} sings a mocking song about the most powerful family of {town} in other towns.", consequence="name"),
        _e(R, "{He} uses {his} charms to make patrons pay more than they meant to.", morals="ne", consequence="law"),
        _e(R, "{He} owes money to half the innkeepers of the region.", consequence="debt"),
        _e(D, "{He} carries messages for a foreign spy in {his} songs.", morals="ne", consequence="law"),
        _e(D, "{He} poisoned a rival bard at a contest years ago.", morals="e", consequence="law"),
    ),
    "class:aristocrat": (
        _e(E, "{He} cannot ride a horse and has avoided every hunt for years."),
        _e(R, "{His} family bought its title, and the old papers are forged.", consequence="name"),
        _e(E, "{He} cannot dance and avoids every ball."),
        _e(E, "{He} does not know the names of {his} own servants."),
        _e(E, "{He} has never read the books in {his} library."),
        _e(E, "{He} is afraid of {his} own steward."),
        _e(R, "{He} has sold the family silver and had copies made in tin.", consequence="debt"),
        _e(R, "{He} has a child by a servant and pays for its keep in secret.", consequence="name"),
        _e(R, "{He} won land from a lord of another town by cheating at cards.", consequence="name"),
        _e(R, "{He} owes more than {his} estate is worth.", consequence="debt"),
        _e(D, "{He} had {his} older brother killed to inherit the title.", morals="e", consequence="law"),
        _e(D, "{He} supports a plot against the lord of the land.", morals="ne", consequence="law"),
    ),
    "class:druid": (
        _e(E, "{He} keeps a tame rat in {his} sleeve."),
        _e(R, "{He} spoiled a well to drive loggers away from a grove.", consequence="law"),
        _e(E, "{He} eats meat in secret, though {he} preaches against it."),
        _e(E, "{He} sleeps in a proper bed in town during the winter and tells people {he} sleeps in the woods."),
        _e(E, "{He} is afraid of spiders."),
        _e(E, "{He} has a favourite tree and talks to it every evening."),
        _e(R, "{He} sent wolves to frighten a farmer who cut down a sacred tree.", consequence="law"),
        _e(R, "{He} broke the traps of a hunting party and let their dogs loose.", consequence="law"),
        _e(R, "{He} sells herbs that grow only in a sacred grove.", consequence="faith"),
        _e(D, "{He} brought the drought that ruined the farms east of {town}, to drive the settlers out.",
           morals="ne", consequence="law"),
        _e(D, "{He} led a hunter into a bog where he drowned.", morals="ne", consequence="law"),
    ),
    "class:blackguard": (
        _e(D, "{He} has sworn {himself} to a fiend and gives it what it asks.", consequence="law"),
        _e(E, "{He} still prays to {his} old god some nights, out of habit."),
        _e(E, "{He} keeps a token from the temple {he} once served."),
        _e(E, "{He} is afraid of holy places and goes round the temples rather than past them."),
        _e(R, "{He} was once a paladin and was thrown out of {his} order.", consequence="name"),
        _e(R, "{He} has a family in another town who do not know what {he} has become.", consequence="family"),
        _e(D, "{He} desecrated a shrine outside {town} and left the priest for dead.", consequence="law"),
        _e(D, "{He} keeps a captured holy warrior chained in a cellar.", consequence="law"),
        _e(D, "{He} has promised {town} to the fiend {he} serves.", consequence="law"),
        _e(D, "{He} killed {his} old teacher, the paladin who trained {him}.", consequence="law"),
    ),
    "class:commoner": (
        _e(E, "{He} has never left the quarter where {he} was born, except once for a wedding."),
        _e(E, "{He} dreams of becoming an adventurer and practises with a stick in the yard."),
        _e(E, "{He} cannot count past a hundred and lets the shopkeepers count for {him}."),
        _e(E, "{He} is ashamed of {his} parents' work and tells people they were merchants."),
        _e(E, "{He} has saved for years for a journey to the sea and has never gone."),
        _e(R, "{He} takes food from the houses where {he} helps out.", consequence="name"),
        _e(R, "{He} owes three months of rent and hides when the landlord comes.", consequence="debt"),
        _e(R, "{He} reported a neighbour to the tax collector for a reward.", morals="ne", consequence="name"),
        _e(R, "{He} kept a purse {he} found in the street, though {he} knew whose it was.", consequence="name"),
        _e(D, "{He} pushed a man into the river during a fight, and the man drowned.", morals="ne", consequence="law"),
    ),
    "class:expert": (
        _e(E, "{He} learned {his} skills from books and has much less practice than people think."),
        _e(E, "{He} is afraid that a younger rival is better than {him}."),
        _e(E, "{He} pretends to know more languages than {he} does."),
        _e(E, "{He} has made a costly mistake in every large job and hidden it each time."),
        _e(R, "{He} charges for days of work {he} did not do.", morals="ne", consequence="work"),
        _e(R, "{He} lied about where {he} learned {his} trade.", consequence="work"),
        _e(R, "{He} sells copies of {his} customers' plans and papers.", morals="ne", consequence="work"),
        _e(R, "{He} gives advice {he} knows to be wrong when it suits {his} friends.", consequence="work"),
        _e(D, "{He} opened a merchant's strongbox for thieves.", morals="ne", consequence="law"),
        _e(D, "{He} knew the bridge {he} inspected was unsafe, passed it, and people died when it fell.",
           morals="ne", consequence="law"),
    ),
    # Groups, by kind; ":lead" for those who lead one.
    "group:watch": (
        _e(E, "{He} cannot run far and keeps out of chases."),
        _e(R, "{He} takes money from street sellers to leave them alone.", morals="ne", consequence="group"),
        _e(D, "{He} tells a criminal gang when the patrols change.", morals="ne", consequence="law"),
        _e(D, "{He} beat a prisoner to death and wrote that he fell down the stairs.", morals="e", consequence="law"),
        _e(E, "{He} is afraid of the poorer quarters at night and finds reasons not to go there."),
        _e(E, "{He} sleeps through most night patrols in a doorway."),
        _e(E, "{He} has never arrested anyone."),
        _e(R, "{He} keeps part of the goods taken from thieves.", consequence="group"),
        _e(R, "{He} lets {his} friends' taverns stay open past the curfew.", consequence="group"),
        _e(R, "{He} beat a drunk who insulted {him} and wrote that the drunk attacked first.",
           morals="ne", consequence="group"),
    ),
    "group:watch:lead": (
        _e(R, "{He} let the son of a friend go free after a theft.", consequence="group"),
        _e(D, "{He} is paid by a criminal gang to look the other way.", morals="ne", consequence="law"),
        _e(E, "{He} has never solved a case {himself} and takes the credit for {his} watchmen's work."),
        _e(E, "{He} is afraid of the town council and agrees with whoever spoke last."),
        _e(E, "{He} cannot fight with a sword and stays away from the training yard."),
        _e(R, "{He} invents arrests in the reports to look busy.", consequence="group"),
        _e(R, "{He} lets the son of a noble family out of the cells every time he is arrested.", consequence="group"),
        _e(R, "{He} uses the watch's money for {his} own household.", morals="ne", consequence="law"),
        _e(R, "{He} has {his} watchmen work on {his} own house during their shifts.", consequence="group"),
        _e(D, "{He} had a witness against {his} brother killed in the cells.", morals="e", consequence="law"),
        _e(D, "{He} sells the weapons taken from prisoners to a gang.", morals="ne", consequence="law"),
    ),
    "group:mercenaries": (
        _e(E, "{He} has never killed anyone."),
        _e(R, "{He} sold some of the company's spare weapons and wrote them down as lost.", consequence="group"),
        _e(D, "{He} helped burn a village full of people during a war and was paid extra for it.", morals="e",
           consequence="law"),
        _e(E, "{He} gets seasick and has hidden it on every voyage."),
        _e(E, "{He} sends most of {his} pay to {his} mother and lives on almost nothing."),
        _e(E, "{He} cannot use the weapon {he} carries well and practises at night."),
        _e(R, "{He} is talking to a rival company about better pay.", consequence="group"),
        _e(R, "{He} lost {his} kit gambling and took new from the company's store without asking.",
           consequence="group"),
        _e(R, "{He} ran away during the last skirmish and came back after it was over.", consequence="group"),
        _e(D, "{He} killed a comrade over a debt and said a bandit did it.", morals="ne", consequence="group"),
    ),
    "group:mercenaries:lead": (
        _e(R, "{He} keeps two sets of accounts and takes more than {his} share.", consequence="group"),
        _e(D, "{He} sold out a former employer to the other side in the middle of a battle.", morals="ne",
           consequence="group"),
        _e(E, "{He} has never planned a battle and leaves it to an old sergeant."),
        _e(E, "{He} cannot read maps."),
        _e(E, "{He} is tired of the work and wants to buy an inn."),
        _e(R, "{He} pays {group} late and lends the money out in the meantime.", consequence="group"),
        _e(R, "{He} took a contract from both sides of a quarrel and plans to keep the loser's money.",
           consequence="group"),
        _e(R, "{He} promised money to the widow of the last captain and has never paid it.", consequence="name"),
        _e(R, "{He} lied to an employer about how many soldiers {group} has.", consequence="work"),
        _e(D, "{He} murdered the captain before {him} in his tent.", morals="ne", consequence="group"),
        _e(D, "{He} has agreed to let an enemy into {town} when the time comes.", morals="e", consequence="law"),
    ),
    "group:criminals": (
        _e(R, "{He} is afraid of blood and has never hurt anyone, though everyone in {group} thinks {he} has.",
           consequence="group"),
        _e(D, "{He} keeps part of every take for {himself}.", consequence="group"),
        _e(D, "{He} talks to the watch about the others in {group}.", consequence="group"),
        _e(E, "{He} is afraid of the boss's dog."),
        _e(E, "{He} has never been in a cell and pretends {he} has."),
        _e(E, "{He} wants to leave {group} and become an honest baker."),
        _e(R, "{He} has a sweetheart in the watch.", consequence="group"),
        _e(R, "{He} owes money to a rival gang.", consequence="group"),
        _e(R, "{He} hid part of the loot in {his} own cellar to sell later.", consequence="group"),
        _e(D, "{He} killed a member of {group} and blamed a rival gang.", morals="ne", consequence="group"),
    ),
    "group:criminals:lead": (
        _e(R, "{He} has a family outside {town} that nobody in {group} knows about.", consequence="group"),
        _e(D, "{He} murdered the boss before {him} and made it look like the work of a rival gang.", morals="ne",
           consequence="group"),
        _e(E, "{He} is afraid of {his} own lieutenants."),
        _e(E, "{He} cannot read the accounts and trusts the treasurer blindly."),
        _e(E, "{He} wants to retire and has bought a farm under another name."),
        _e(R, "{He} pays a councillor for warnings of raids.", consequence="law"),
        _e(R, "{He} lost much of {group}'s money in a bad deal.", consequence="group"),
        _e(R, "{He} comes from a respected family in {town} who think {he} is a merchant.", consequence="family"),
        _e(R, "{He} is talking to a rival gang about joining forces without asking the others.", consequence="group"),
        _e(D, "{He} gave the watch a member of {group} who was getting too strong.", consequence="group"),
        _e(D, "{He} ordered a whole family killed to silence one witness.", morals="e", consequence="law"),
    ),
    "group:adventurers": (
        _e(E, "{He} made up most of the stories the party tells in the taverns."),
        _e(R, "{He} left a wounded companion behind in a dungeon to save {himself}.", consequence="group"),
        _e(D, "{He} killed a member of the party for a share of the treasure and said a monster did it.", morals="e",
           consequence="law"),
        _e(E, "{He} has never seen a dragon, though the stories say {he} fought one."),
        _e(E, "{He} is afraid of spiders and caves."),
        _e(E, "{He} paid to join {group}."),
        _e(R, "{He} kept a magic ring from the last treasure without telling the others.", consequence="group"),
        _e(R, "{He} owes money to an inn in every town the party has passed through.", consequence="debt"),
        _e(R, "{He} sold a map the party found to a rival party.", consequence="group"),
        _e(D, "{He} let a captured bandit go for a bribe, and the bandit killed a farmer the next day.",
           morals="ne", consequence="law"),
        _e(D, "{He} robbed a tomb the party had sworn to leave alone and sold what {he} took.",
           morals="ne", consequence="group"),
    ),
    "group:adventurers:lead": (
        _e(R, "{He} has spent the party's shared money on {his} own debts.", consequence="group"),
        _e(E, "{He} has no idea how to lead and lets the others decide while pretending to listen."),
        _e(E, "{He} chose the name {group} after a dream."),
        _e(E, "{He} is afraid of the dungeon the party plans to enter next."),
        _e(R, "{He} took a contract for the party without telling them how dangerous it is.", consequence="group"),
        _e(R, "{He} gives {his} friends in the party bigger shares.", consequence="group"),
        _e(R, "{He} has a price on {his} head in another country.", consequence="law"),
        _e(R, "{He} sold the party's next job to a rival party for a share.", consequence="group"),
        _e(D, "{He} left a companion to die in a trap so that {he} could stay leader.",
           morals="ne", consequence="group"),
        _e(D, "{He} works for a cult that pays {him} for certain relics the party finds.",
           morals="e", consequence="law"),
    ),
    # Offices, by role category; "office" for any.
    "office": (
        _e(E, "{He} does not understand half of the papers {he} signs as {office}."),
        _e(E, "{He} sleeps through most meetings with {his} eyes open."),
        _e(E, "{He} never wanted to be {office} and would give it up to anyone who asked."),
        _e(R, "{He} hires relatives for the town's work and pays them for days they do not work.", morals="ne",
           consequence="office"),
        _e(R, "{He} became {office} by paying three of the people who chose {him}.", morals="ne",
           consequence="office"),
        _e(E, "{He} has a clerk write all of {his} speeches."),
        _e(E, "{He} is afraid of crowds and is sick before every public speech."),
        _e(R, "{He} has promised the same post to three different friends.", consequence="office"),
        _e(R, "{He} lets a rich family decide how {he} votes.", morals="ne", consequence="office"),
        _e(D, "{He} had the last holder of {his} office pushed down the stairs.", morals="e", consequence="law"),
    ),
    "office:government": (
        _e(R, "{He} uses the town's money to pay {his} own debts and plans to pay it back.", consequence="office"),
        _e(D, "{He} has been selling the town's grain stores and writing them down as spoiled.", morals="e",
           consequence="law"),
        _e(E, "{He} does not know how many people live in {town}."),
        _e(E, "{He} forgets the names of the councillors."),
        _e(E, "{He} has a friend explain the town's laws to {him} in plain words."),
        _e(R, "{He} sold the town's land to {his} own cousin for half its worth.", morals="ne", consequence="office"),
        _e(R, "{He} lied to the lord of the land about {town}'s taxes.", consequence="office"),
        _e(R, "{He} put off repairing the walls to pay for a feast.", consequence="office"),
        _e(R, "{He} hides how large the town's debts are.", consequence="office"),
        _e(D, "{He} has promised {town}'s charter to a foreign power in return for a title.",
           morals="e", consequence="law"),
    ),
    "office:law": (
        _e(R, "{He} decided a case for the side that paid {him}.", morals="ne", consequence="office"),
        _e(D, "{He} had an innocent man hanged to close a case, and knows it.", morals="ne", consequence="law"),
        _e(E, "{He} has never read the whole law code."),
        _e(E, "{He} falls asleep during long trials and decides on the last thing {he} heard."),
        _e(E, "{He} tosses a coin in hard cases."),
        _e(R, "{He} lets {his} friends' children go with a warning.", consequence="office"),
        _e(R, "{He} gives harder sentences to people of other races.", morals="ne", consequence="office"),
        _e(R, "{He} lost the evidence in a case and made up the verdict.", consequence="office"),
        _e(R, "{He} takes gifts from both sides before deciding.", morals="ne", consequence="office"),
        _e(D, "{He} had a witness against a gang boss drowned because the boss paid {him}.",
           morals="e", consequence="law"),
    ),
    "office:trade": (
        _e(R, "{He} lets {his} friends' goods through without the tolls.", morals="ne", consequence="office"),
        _e(E, "{He} cannot tell good cloth from bad and nods at whatever the guild master says."),
        _e(E, "{He} does not know what the town's weights should weigh."),
        _e(E, "{He} shops at another town's market because the prices are better."),
        _e(R, "{He} raised the market fees and kept the difference.", morals="ne", consequence="office"),
        _e(R, "{He} gives the best stalls to whoever pays {him}.", morals="ne", consequence="office"),
        _e(R, "{He} owns a share in a business that {his} rulings favour.", consequence="office"),
        _e(R, "{He} lets weights go unchecked in return for free goods.", consequence="office"),
        _e(D, "{He} lets slavers sell people in a warehouse outside the market.", morals="e", consequence="law"),
        _e(D, "{He} had a toll collector who refused {his} orders beaten nearly to death.",
           morals="e", consequence="law"),
    ),
    "office:military": (
        _e(R, "{He} has not inspected the walls in years and signs the reports anyway.", consequence="office"),
        _e(D, "{He} writes to an enemy captain and has told them how many guards there are.", morals="e",
           consequence="law"),
        _e(E, "{He} has never fought in a battle."),
        _e(E, "{He} cannot ride and keeps a horse only for parades."),
        _e(E, "{He} does not know the names of the soldiers under {him}."),
        _e(R, "{He} keeps soldiers on the rolls who died years ago and takes their pay.",
           morals="ne", consequence="office"),
        _e(R, "{He} sold spare arrows and spears from the armoury.", consequence="office"),
        _e(R, "{He} gave posts to the sons of friends who cannot fight.", consequence="office"),
        _e(R, "{He} ran from the last fight and let a sergeant take command.", consequence="office"),
        _e(D, "{He} plans to take over {town} with the soldiers who follow {him}.", morals="e", consequence="law"),
    ),
    "office:religion": (
        _e(R, "{He} uses the temple's money for {his} own household.", morals="ne", consequence="faith"),
        _e(E, "{He} has forgotten parts of the great rites and makes them up."),
        _e(E, "{He} does not believe the stories of how the temple was founded."),
        _e(E, "{He} is bored by the services {he} leads."),
        _e(R, "{He} sells posts in the temple to the highest bidder.", morals="ne", consequence="faith"),
        _e(R, "{He} told a family that a healing failed because the sick man had sinned, to hide {his} own mistake.",
           consequence="faith"),
        _e(R, "{He} has a lover among the faithful.", consequence="faith"),
        _e(R, "{He} changed the words of a holy text to suit {his} own views.", consequence="faith"),
        _e(D, "{He} has the temple's critics followed and beaten.", morals="e", consequence="law"),
        _e(D, "{He} set fire to a rival shrine, and a priest died in it.", morals="e", consequence="law"),
    ),
    "office:health": (
        _e(R, "{He} turned the poor away during the last fever and wrote that they had been seen.",
           consequence="office"),
        _e(E, "{He} faints at the sight of blood."),
        _e(E, "{He} has no training as a healer and leaves it all to others."),
        _e(E, "{He} believes old wives' tales about fevers more than the healers' books."),
        _e(R, "{He} hid the first cases of a fever in the poor quarter so as not to frighten the market.",
           consequence="office"),
        _e(R, "{He} takes the town's money for herbs that never arrive.", morals="ne", consequence="office"),
        _e(R, "{He} lets {his} friends go first when the healers are busy.", consequence="office"),
        _e(R, "{He} sold the town's store of medicine in another town.", morals="ne", consequence="office"),
        _e(D, "{He} had sick travellers driven out into the winter, and some of them died.",
           morals="ne", consequence="law"),
        _e(D, "{He} spreads sickness among the poor of {town} on purpose.", morals="e", consequence="law"),
    ),
    "office:diplomacy": (
        _e(D, "{He} sells copies of the town's letters to a foreign lord.", morals="ne", consequence="law"),
        _e(E, "{He} speaks the foreign language worse than {he} claims."),
        _e(E, "{He} cannot tell the foreign lords apart and mixes up their names."),
        _e(E, "{He} dislikes travelling and invents illnesses to stay at home."),
        _e(E, "{He} was sick on a foreign duke's shoes and has never told anyone at home."),
        _e(R, "{He} took gifts from a foreign court and did not hand them over.", consequence="office"),
        _e(R, "{He} lied about the terms of a treaty to make {himself} look good.", consequence="office"),
        _e(R, "{He} has a second family in a foreign city.", consequence="name"),
        _e(R, "{He} told a foreign lord more than {he} should have, after too much wine.", consequence="office"),
        _e(D, "{He} let an envoy on his way to {town} be killed on the road, for a bribe.",
           morals="e", consequence="law"),
    ),
    "office:magic": (
        _e(R, "{He} keeps books that the town has banned.", consequence="office"),
        _e(E, "{He} knows less magic than the town thinks."),
        _e(E, "{He} has burned down {his} own workroom twice."),
        _e(E, "{He} buys {his} scrolls from a merchant instead of writing them."),
        _e(R, "{He} uses the town's money to buy books for {his} own studies.", consequence="office"),
        _e(R, "{He} lets friends keep magic items that the law says must be registered.", consequence="office"),
        _e(R, "{He} lost a dangerous scroll from the town's store.", consequence="office"),
        _e(R, "{He} spies on the councillors with a scrying spell.", consequence="office"),
        _e(D, "{He} calls up demons in the town's vault at night.", morals="e", consequence="law"),
        _e(D, "{He} killed the last holder of {his} office with a curse.", morals="e", consequence="law"),
    ),
    "office:education": (
        _e(E, "{He} never finished {his} own schooling."),
        _e(E, "{He} cannot spell well and has {his} clerk check {his} letters."),
        _e(E, "{He} does not like children."),
        _e(E, "{He} copied {his} lessons from an old book and has never changed them."),
        _e(E, "{He} falls asleep while the pupils recite."),
        _e(R, "{He} takes money from rich families for good marks.", morals="ne", consequence="office"),
        _e(R, "{He} keeps the school's money for books in {his} own purse.", consequence="office"),
        _e(R, "{He} beats pupils harder than the rules allow.", morals="ne", consequence="office"),
        _e(R, "{He} lied about {his} own teachers and studies to get the post.", consequence="office"),
        _e(D, "{He} teaches a forbidden creed to a few chosen pupils at night.", morals="e", consequence="law"),
    ),
    "office:underworld": (
        _e(D, "{He} pays someone in the watch a share every month.", consequence="law"),
        _e(E, "{He} is afraid of the dark tunnels {he} is said to rule."),
        _e(E, "{He} was born to a respectable family and tells people {he} grew up in the gutter."),
        _e(E, "{He} cannot fight and pays others to look dangerous for {him}."),
        _e(R, "{He} keeps more than {his} share of the tribute.", consequence="office"),
        _e(R, "{He} sold a rival's hiding place to the watch.", consequence="office"),
        _e(R, "{He} owes a fortune to a moneylender in another town.", consequence="debt"),
        _e(R, "{He} has a child who thinks {he} is a merchant.", consequence="family"),
        _e(D, "{He} had the one who held {his} place before {him} strangled.", morals="ne", consequence="law"),
        _e(D, "{He} plans to burn a quarter of {town} to clear it for {his} own buildings.",
           morals="e", consequence="law"),
    ),
    "office:production": (
        _e(E, "{He} has never worked a field or a forge {himself}."),
        _e(E, "{He} cannot tell a good harvest from a poor one until the guild tells {him}."),
        _e(E, "{He} buys {his} bread in the next village because {he} thinks it is better."),
        _e(E, "{He} keeps the guild's banner at home and uses it as a tablecloth."),
        _e(R, "{He} lets {his} friends' workshops skip the guild's inspections.", morals="ne", consequence="office"),
        _e(R, "{He} fixed the price of flour with the millers and takes a share.", morals="ne", consequence="office"),
        _e(R, "{He} wrote a bad harvest down as a good one to please the lord.", consequence="office"),
        _e(R, "{He} gives the best fields of the common land to {his} own family.", consequence="office"),
        _e(R, "{He} hid a cattle sickness on {his} own farm from the market.", consequence="law"),
        _e(D, "{He} set fire to a rival guild's hall and blamed a careless apprentice.", morals="e", consequence="law"),
    ),
    "office:nature": (
        _e(E, "{He} is afraid of the forest at night."),
        _e(E, "{He} cannot tell one tree from another."),
        _e(E, "{He} hunts rabbits in the woods {he} is meant to protect."),
        _e(R, "{He} lets loggers cut in the protected woods for a fee.", morals="ne", consequence="office"),
        _e(R, "{He} lets the lord's friends hunt out of season.", consequence="office"),
        _e(R, "{He} sells deer from the protected herd to the butchers.", morals="ne", consequence="office"),
        _e(R, "{He} looks away when {his} cousins poach.", consequence="office"),
        _e(R, "{He} hides that a tannery that pays {him} is fouling the river.", morals="ne", consequence="office"),
        _e(D, "{He} shot a poacher dead and buried him in the woods.", morals="ne", consequence="law"),
        _e(D, "{He} leads bandits to the travellers who cross the woods.", morals="e", consequence="law"),
    ),
    "office:services": (
        _e(E, "{He} does not know where half the town's drains run."),
        _e(E, "{He} is afraid of the sewers and has never gone down into them."),
        _e(E, "{He} has the lamps in {his} own street lit first and kept burning longest."),
        _e(R, "{He} pays the street sweepers less than the town gives {him} for them.",
           morals="ne", consequence="office"),
        _e(R, "{He} built {his} own house with the town's stone.", consequence="office"),
        _e(R, "{He} gives the town's work to {his} cousin's workshop at twice the price.",
           morals="ne", consequence="office"),
        _e(R, "{He} let the bridge decay and signed reports saying it was sound.", consequence="office"),
        _e(R, "{He} lets {his} friends draw water when others must wait.", consequence="office"),
        _e(D, "{He} left a well open after {he} knew it was fouled, and children died.",
           morals="ne", consequence="law"),
        _e(D, "{He} hid a body in the foundations of the new wall.", morals="ne", consequence="law"),
    ),
    "office:culture": (
        _e(E, "{He} does not like music."),
        _e(E, "{He} has never read the old chronicles of {town}, though {he} keeps them."),
        _e(E, "{He} sleeps through the plays {he} pays for."),
        _e(E, "{He} cannot sing and only moves {his} lips to the town's song."),
        _e(R, "{He} sold a painting from the town hall and hung a copy in its place.", consequence="office"),
        _e(R, "{He} gives the prizes at the festival to {his} friends.", consequence="office"),
        _e(R, "{He} rewrote the town's chronicle to make {his} family look better.", consequence="office"),
        _e(R, "{He} spends the festival money on {his} own feasts.", morals="ne", consequence="office"),
        _e(R, "{He} banned a play because it mocked {him}.", consequence="office"),
        _e(D, "{He} had a singer who mocked {him} beaten so badly that he died.", morals="e", consequence="law"),
    ),
    "office:informal": (
        _e(E, "{He} has less influence than people think and bluffs with every request."),
        _e(E, "{He} lies awake afraid of losing {his} place."),
        _e(E, "{He} pays a servant to tell {him} the gossip of the town."),
        _e(E, "{He} cannot remember who owes {him} favours and keeps a notebook of them."),
        _e(R, "{He} holds letters that would ruin two councillors and uses them.", morals="ne", consequence="name"),
        _e(R, "{He} spreads lies about anyone who might take {his} place.", morals="ne", consequence="name"),
        _e(R, "{He} owes {his} standing to money {he} no longer has.", consequence="debt"),
        _e(R, "{He} promised the same favour to two rival families.", consequence="name"),
        _e(D, "{He} pays a rival's servant to put a little poison in his food every day.",
           morals="e", consequence="law"),
        _e(D, "{He} gives the gangs of {town} the names of people who cross {him}.", morals="e", consequence="law"),
    ),
    # Family.
    "family:married": (
        _e(E, "{He} still writes to a former sweetheart, though only about the weather.", when=("partner",)),
        _e(E, "{He} and [[partner|full]] sleep in separate rooms and pretend to the family that they do not.",
           when=("partner",)),
        _e(R, "{He} is having an affair with [[lover|full]].", when=("partner", "lover"), consequence="marriage"),
        _e(R, "{He} married [[partner|full]] for money and once said so to [[friend|full]].",
           when=("partner", "friend"), consequence="marriage"),
        _e(R, "{He} was married once before, in another town, and never ended it.", consequence="marriage"),
        _e(D, "{He} is slowly poisoning [[partner|full]], a little in every meal.", morals="e", when=("partner",),
           consequence="law"),
        _e(E, "{He} has kept a list of [[partner|full]]'s faults since the wedding.", when=("partner",)),
        _e(E, "{He} hides money from [[partner|full]] in a sock in the stable.", when=("partner",)),
        _e(R, "{He} has a large debt that [[partner|full]] knows nothing about.",
           when=("partner",), consequence="debt"),
        _e(R, "{He} once hit [[partner|full]] and has told nobody.",
           morals="ne", when=("partner",), consequence="marriage"),
        _e(R, "{He} plans to leave [[partner|full]] once the children are grown.",
           when=("partner", "child"), consequence="marriage"),
    ),
    "family:parent": (
        _e(E, "{He} has a favourite among {his} children and has already written it into {his} will."),
        _e(R, "[[child|full]] is not [[partner|full]]'s child.", when=("female", "partner", "child", "male partner"),
           consequence="marriage"),
        _e(R, "{He} has another child with someone else, born the same year as [[child|full]].",
           when=("male", "child"), consequence="marriage"),
        _e(E, "{He} does not much like [[child|full]] and tries to hide it.", when=("child",)),
        _e(E, "{He} has forgotten the birthday of one of {his} children more than once."),
        _e(E, "{He} reads {his} children's letters."),
        _e(R, "{He} spent the money saved for {his} children's future.", consequence="family"),
        _e(R, "{He} has promised [[child|full]] in marriage to a family {he} owes money to.",
           when=("child",), consequence="family"),
        _e(R, "{He} gave a baby away years ago and told everyone it was born dead.", consequence="family"),
        _e(D, "{He} killed the man who hurt [[child|full]] and was never suspected.",
           when=("child",), consequence="law"),
    ),
    "family:widowed": (
        _e(E, "{He} was relieved when {his} {spouse} died, and feels guilty about it."),
        _e(R, "{He} did not send for a healer when {his} {spouse} fell ill.", morals="ne", consequence="family"),
        _e(D, "{He} hastened the death of {his} {spouse} with a pillow.", morals="e", consequence="law"),
        _e(E, "{He} still sets a place at the table for {his} {spouse}."),
        _e(E, "{He} talks to the grave of {his} {spouse} every week about the neighbours."),
        _e(E, "{He} has been courting someone in secret, less than a year after the funeral."),
        _e(R, "{He} kept money that {his} {spouse} left to the children.", morals="ne", consequence="family"),
        _e(R, "{He} burned a letter in which {his} {spouse} left the house to someone else.", consequence="family"),
        _e(R, "{He} was with a lover the night {his} {spouse} died.", consequence="family"),
        _e(D, "{He} could have saved {his} {spouse}, who drowned, and did not try.", morals="ne", consequence="law"),
    ),
    "family:courting": (
        _e(E, "{He} is courting [[partner|full]] only because {his} family insists.", when=("partner",)),
        _e(R, "{He} is courting [[partner|full]] and someone in another town at the same time.", when=("partner",),
           consequence="marriage"),
        _e(E, "{He} gets advice on courting from [[friend|full]], who is no better at it.", when=("friend",)),
        _e(E, "{He} sends [[partner|full]] letters that a friend writes for {him}.", when=("partner",)),
        _e(E, "{He} pretends to like the songs [[partner|full]] sings.", when=("partner",)),
        _e(R, "{He} has told [[partner|full]] that {he} is richer than {he} is.",
           when=("partner",), consequence="marriage"),
        _e(R, "{He} is courting [[partner|full]] only for the family's money.",
           when=("partner",), consequence="marriage"),
        _e(R, "{He} was married before and has not told [[partner|full]].", when=("partner",), consequence="marriage"),
        _e(R, "{He} has debts that {he} hopes the marriage will pay.", consequence="debt"),
        _e(D, "{He} made [[partner|full]]'s former sweetheart disappear.",
           morals="e", when=("partner",), consequence="law"),
    ),
    "family:single": (
        _e(E, "{He} has made up a sweetheart in another town so that {his} family stops looking for a match."),
        _e(E, "{He} was left at the altar years ago and tells people {he} was the one who left."),
        _e(E, "{He} is lonely and walks around the market to have someone to talk to."),
        _e(E, "{He} has kept the clothes {he} meant to wear at {his} wedding."),
        _e(E, "{He} has been writing letters to a stranger in another town for years."),
        _e(E, "{He} has turned down every match because {he} is in love with [[friend|full]].", when=("friend",)),
        _e(E, "{He} likes living alone and pretends to be sad about it."),
        _e(R, "{He} has a child that {he} gave to a family in the country.", consequence="name"),
        _e(R, "{He} meets [[lover|full]] at night in secret.", when=("lover",), consequence="name"),
        _e(R, "{He} lied about a betrothal to get money from a rich family.", consequence="name"),
        _e(D, "{He} killed {his} former betrothed and made it look like a fall.", morals="e", consequence="law"),
    ),
    # Wealth.
    "wealth:poor": (
        _e(E, "{He} sold {his} mother's ring and told the family it was stolen."),
        _e(R, "{He} steals food from the market when nobody is looking.", consequence="law"),
        _e(E, "{He} pretends to have eaten when friends visit."),
        _e(E, "{He} wears clothes borrowed from a neighbour on feast days."),
        _e(E, "{He} tells people {his} family used to be rich, which is not true."),
        _e(E, "{He} sleeps in a stable on the nights {he} cannot pay for a room."),
        _e(R, "{He} sold {his} blood to a wizard for experiments.", consequence="name"),
        _e(R, "{He} owes the moneylender more than {he} earns in a year.", consequence="debt"),
        _e(R, "{He} begs in another quarter, where nobody knows {him}.", consequence="name"),
        _e(R, "{He} takes coins from the temple's box for the poor.", consequence="faith"),
        _e(D, "{He} robbed and killed a drunk merchant in an alley last winter.", morals="e", consequence="law"),
    ),
    "wealth:rich": (
        _e(E, "{He} keeps {his} money under the floor because {he} does not trust the moneychangers."),
        _e(R, "Most of {his} money is gone, and {he} borrows to keep up appearances.", consequence="debt"),
        _e(R, "{He} has not paid {his} taxes in eight years.", consequence="law"),
        _e(D, "{He} made {his} fortune by robbing a merchant caravan when {he} was young.", morals="ne",
           consequence="law"),
        _e(E, "{He} is very mean with money and counts the candles every evening."),
        _e(E, "{He} buys paintings {he} does not like because others admire them."),
        _e(E, "{He} pays a poor relative to stay away from {his} feasts."),
        _e(R, "{He} lends money at rates the law forbids.", morals="ne", consequence="law"),
        _e(R, "{He} gave money to both sides in the last choosing of the council.", consequence="name"),
        _e(D, "{He} pays a gang to frighten people who owe {him} money, and one of them died.",
           morals="e", consequence="law"),
    ),
    # Race and faith.
    "race:dwarf": (
        _e(E, "{He} does not like beer and drinks water coloured with honey."),
        _e(R, "{He} was cast out of {his} clan for breaking an oath."),
        _e(E, "{He} is afraid of deep tunnels."),
        _e(E, "{He} cannot tell good stone from bad."),
        _e(E, "{He} likes elven music and listens to it in secret."),
        _e(E, "{He} has forgotten the names of the ancestors {he} should know by heart."),
        _e(E, "{He} trims {his} beard in secret because it itches.", when=("male",)),
        _e(R, "{He} made peace in secret with a family {his} clan holds a grudge against.", consequence="family"),
        _e(R, "{He} sold an heirloom axe of {his} clan to a human collector.", consequence="family"),
        _e(R, "{He} owes {his} clan a debt of gold that {he} has never paid.", consequence="debt"),
    ),
    "race:elf": (
        _e(E, "{He} dyes {his} hair to hide the first grey."),
        _e(R, "{He} was banished from {his} people's homeland and may not go back."),
        _e(E, "{He} enjoys loud human taverns and goes there in disguise."),
        _e(E, "{He} is a worse archer than people expect of an elf."),
        _e(E, "{He} cannot sing the old songs of {his} people."),
        _e(E, "{He} has forgotten much of the elven language."),
        _e(E, "{He} visits a human friend in secret because {his} family would not approve."),
        _e(R, "{He} has a half-elf child in another town and has never told {his} family.", consequence="family"),
        _e(R, "{He} stole a book from an elven library and sold it to a human collector.", consequence="name"),
        _e(R, "{He} once showed a human army a hidden road of {his} people.", consequence="name"),
    ),
    "race:gnome": (
        _e(E, "{He} does not find jokes funny and has learned when to laugh by watching others."),
        _e(E, "{He} has blown up three workshops with experiments."),
        _e(E, "{He} is afraid of burrowing animals."),
        _e(E, "{He} cannot cast even the smallest illusion, though {he} pretends to."),
        _e(E, "{He} keeps a collection of gems {he} says {he} found. They are glass."),
        _e(E, "{He} learned {his} jokes from a book and tells them in order."),
        _e(R, "{He} played a joke that burned down a barn and let someone else take the blame.", consequence="name"),
        _e(R, "{He} sold a machine that {he} knew would not work.", consequence="work"),
        _e(R, "{He} owes {his} whole family money for failed inventions.", consequence="debt"),
        _e(R, "{He} reads other people's diaries for fun.", consequence="name"),
    ),
    "race:halfling": (
        _e(E, "{He} cannot cook at all and buys {his} pies from a baker."),
        _e(E, "{He} has never travelled, though {his} family were wanderers."),
        _e(E, "{He} is afraid of horses and ponies."),
        _e(E, "{He} eats six meals a day and tells people it is four."),
        _e(E, "{He} wears shoes in secret because {his} feet get cold."),
        _e(E, "{He} has no luck at dice and loses every game."),
        _e(R, "{He} took the purse of a drunk merchant at the last fair.", consequence="law"),
        _e(R, "{He} owes money to a family of halfling moneylenders.", consequence="debt"),
        _e(R, "{He} ran away from {his} family's caravan and never went back.", consequence="family"),
        _e(R, "{He} takes things from shops because {he} likes the feeling.", consequence="law"),
    ),
    "race:half-orc": (
        _e(R, "{He} grew up in an orc war band and fought against people from this region."),
        _e(E, "{He} writes poetry in secret."),
        _e(E, "{He} is afraid of fights and has never won one."),
        _e(E, "{He} files {his} tusks so that {he} looks less like an orc."),
        _e(E, "{He} cries easily and hides it."),
        _e(E, "{He} pretends not to understand Orc."),
        _e(R, "{He} still sends money to {his} orc kin in the hills.", consequence="name"),
        _e(R, "{He} says {his} orc parent died long ago, but that parent is alive and leads a war band.",
           consequence="name"),
        _e(R, "{He} hurt a man badly in a fight in another town and ran away.", consequence="law"),
        _e(D, "{He} took part in an orc raid on a village before {he} came to {town}.", morals="ne", consequence="law"),
    ),
    "race:half-elf": (
        _e(E, "{He} has told everyone {his} elven parent was a prince. It was a cook."),
        _e(E, "{He} tells humans {he} is all human and elves {he} is mostly elf."),
        _e(E, "{He} is afraid of growing old long before {his} elven relatives."),
        _e(E, "{He} has never met {his} elven parent."),
        _e(E, "{He} cannot see as well in the dark as {he} lets people believe."),
        _e(E, "{He} practises Elven in secret because {he} speaks it badly."),
        _e(R, "{He} lied to an elven family to be accepted as one of them.", consequence="name"),
        _e(R, "{He} carries gossip between the elves and the humans of {town}, and tells each side something different.",
           consequence="name"),
        _e(R, "{He} stole from {his} elven parent's house after being turned away.", consequence="family"),
        _e(R, "{He} owes money to a human moneylender and an elven one and has paid neither.", consequence="debt"),
    ),
    "race:human": (
        _e(E, "{He} wishes {he} had been born an elf and has read every book about them."),
        _e(E, "{He} is afraid of dwarves and does not know why."),
        _e(E, "{He} claims an old noble line, and the family tree is made up."),
        _e(E, "{He} has an elf among {his} great-grandparents and hides it."),
        _e(E, "{He} says {his} family came from the capital. They came from a village nobody has heard of."),
        _e(E, "{He} dyes {his} hair."),
        _e(R, "{He} spreads stories against the half-orcs of {town}.", morals="ne", consequence="name"),
        _e(R, "{He} cheats the elves and dwarves at the market and calls it fair.", morals="ne", consequence="work"),
        _e(R, "{He} ran away from a betrothal in another town, and the family is still looking for {him}.",
           consequence="name"),
        _e(R, "{He} paid a forger for papers saying {his} family were free farmers and not serfs.", consequence="name"),
    ),
    "faith": (
        _e(E, "{He} prays at the shrine of another god when {deity} does not answer."),
        _e(E, "{He} has not been to a service of {deity} in years and says {he} goes at dawn."),
        _e(E, "{He} does not know the holy days of {deity} and does what the neighbours do."),
        _e(E, "{He} wears the symbol of {deity} only when the priest is near."),
        _e(E, "{He} keeps a charm against bad luck that the temple forbids."),
        _e(E, "{He} once asked {deity} for the death of a neighbour's dog."),
        _e(E, "{He} gives to the temple only when people can see {him} do it."),
        _e(R, "{He} swore a false oath in court by the name of {deity}.", consequence="faith"),
        _e(R, "{He} goes to a fortune-teller whom the temple calls a witch.", consequence="faith"),
        _e(D, "{He} belongs to a secret cult that wants to burn the temple of {deity}.",
           morals="e", consequence="faith"),
    ),
}

# Against the grain: a secret that does not fit how the person seems.
# {source key: entries}; "contrary:evil" etc. by alignment.
CONTRARY = {
    "contrary:evil": (
        _e(E, "{He} pays for the bread of a poor widow in {his} street and has made the baker swear to tell nobody."),
        _e(E, "{He} once pulled a drowning stranger out of the river and said {he} had been fishing."),
        _e(E, "{He} sits with [[foe|full]]'s sick child at night when nobody is watching.", when=("foe",)),
        _e(E, "{He} cries at weddings."),
        _e(E, "{He} feeds the stray cats of the street and has given them names."),
    ),
    "contrary:good": (
        _e(E, "{He} keeps a list of everyone who has wronged {him} and has forgiven none of them."),
        _e(E, "{He} once prayed for [[foe|full]] to fall ill.", when=("foe",)),
        _e(R, "{He} took a bribe once, years ago, to pay for {his} mother's healer.", consequence="name"),
        _e(R, "{He} enjoyed hurting the thief who robbed {him} and went back to do it again.", consequence="name"),
    ),
    "contrary:neutral": (
        _e(E, "{He} gives half of what {he} earns to a temple in another town."),
        _e(E, "{He} has a strict timetable for every hour of the day and is ashamed of it."),
    ),
    "contrary:evil:criminals": (
        _e(R, "{He} gives part of {his} take to the orphans' house, which {group} would call weakness.",
           consequence="group"),
        _e(D, "{He} warned a family that {group} meant to rob them.", consequence="group"),
        _e(D, "{He} let a witness go who should have been silenced, and told {group} the job was done.",
           consequence="group"),
    ),
    "contrary:good:watch": (
        _e(R, "{He} lets hungry thieves go when they have only stolen food.", consequence="group"),
    ),
    "contrary:evil:watch": (
        _e(E, "{He} pays the fines of poor people {he} has arrested out of {his} own pocket."),
    ),
    "contrary:evil:mercenaries": (
        _e(R, "{He} spared a whole village {he} was paid to burn and reported it burned.", consequence="group"),
    ),
    "contrary:evil:office": (
        _e(R, "{He} pays for a school for poor children and would lose {his} friends among the powerful if they knew.",
           consequence="office"),
    ),
    "contrary:good:office": (
        _e(R, "{He} once destroyed a paper that would have ruined a friend, against the law.", consequence="office"),
    ),
}

WHO_KNOWS = {
    "nobody": ("Nobody knows.", "{He} has never told anyone.", "{He} has kept it to {himself}."),
    "guessed": ("A few people have guessed.", "Some people suspect it but say nothing."),
    "confidant": ("Only [[confidant|full]] knows.", "[[confidant|full]] knows and has promised to keep quiet.",
                  "{He} told [[confidant|full]] once, after too much wine."),
    "teased": ("[[confidant|full]] knows and teases {him} about it.",),
    "threat": ("[[threat|full]] suspects it and is looking for proof.",
               "[[threat|full]] has found out and has not yet decided what to do with it."),
    "both": ("[[confidant|full]] knows, and [[threat|full]] suspects it.",),
}

CONSEQUENCES = {
    E: ("People would laugh at {him} for a long time.", "It would cost {him} some respect and nothing more.",
        "{He} would be teased about it for years."),
    R: ("It would cost {him} {his} good name in {town}.", "Few people would deal with {him} again."),
    D: ("If the watch learned of it, {he} would hang.", "It would mean the gallows or exile."),
    "name": ("It would cost {him} {his} good name in {town}.",),
    "work": ("{He} would lose {his} customers and {his} good name in {his} trade.",
             "{He} would lose {his} work, and nobody in {town} would take {him} on."),
    "law": ("The watch would arrest {him} for it.", "It would mean a trial and a heavy fine, or worse."),
    "office": ("{He} would lose {his} office as {office} at once.", "{He} would be thrown out of office."),
    "marriage": ("{His} marriage would not survive it.", "It would end {his} marriage."),
    "group": ("{group} would throw {him} out.",),
    "faith": ("{His} temple would cast {him} out.",),
    "family": ("{His} family would never speak to {him} again.",),
    "debt": ("{His} creditors would come for everything {he} owns.",),
}
# Deadly ones are worse than the table says.
DEADLY = {"law": ("If the watch learned of it, {he} would hang.", "It would mean the gallows or exile."),
          "group": ("{group} would kill {him} for it.",),
          "faith": ("{His} temple would hand {him} over to be burned.",),
          "office": ("{He} would lose {his} office and {his} life.",)}


def moral_of(alignment):
    return "evil" if alignment.endswith("E") else "good" if alignment.endswith("G") else "neutral"


def _flags(facts):
    flags = {"male" if facts["male"] else "female"}
    people = _people(facts)
    flags |= {role for role in PEOPLE if people[role]}
    if facts.get("partner_male"):
        flags.add("male partner")
    if facts.get("deity"):
        flags.add("deity")
    if facts.get("class") in ARCANE or facts.get("category") in ("learned", "magical"):
        flags.add("lettered")
    return flags


def _people(facts):
    """{role: [indexes]} of who could be named."""
    ties = facts.get("ties") or ()
    family = {facts.get("partner"), *facts.get("children", ())}
    close = [i for i, category in ties if category == "close" and i not in family]
    return {
        "partner": [facts["partner"]] if facts.get("partner") is not None else [],
        "friend": close,
        "foe": [i for i, category in ties if category in ("adverse", "hostile") and i not in family],
        "child": list(facts.get("children") or ()),
        "lover": [i for i, category in ties if category in ("amicable", "close") and i not in family],
    }


def _sources(facts):
    """{source key: kind of source} for the tables that fit the person."""
    found = {"any": "any"}
    if facts.get("category"):
        found[f"work:{facts['category']}"] = "work"
    if facts.get("owner"):
        found["owner"] = "owner"
    cls = facts.get("class") or ""
    for key, members in (("arcane", ARCANE), ("divine", DIVINE), ("sneak", SNEAKS), ("soldier", SOLDIERS)):
        if cls in members:
            found[f"class:{key}"] = "class"
    if cls in ("paladin", "assassin", "monk", "bard", "aristocrat", "druid", "blackguard", "commoner", "expert"):
        found[f"class:{cls}"] = "class"
    group = facts.get("group")
    if group:
        found[f"group:{group['kind']}"] = "group"
        if group["rank"] in LEADERS.get(group["kind"], ()):
            found[f"group:{group['kind']}:lead"] = "lead"
    if facts.get("offices"):
        found["office"] = "office"
        for office in facts["offices"]:
            found[f"office:{office['category']}"] = "office"
    marital = facts.get("marital") or ""
    if marital == "married" and facts.get("partner") is not None:
        found["family:married"] = "family"
    elif marital == "widowed":
        found["family:widowed"] = "family"
    elif marital == "courting" and facts.get("partner") is not None:
        found["family:courting"] = "family"
    elif marital in ("single", ""):
        found["family:single"] = "family"
    if facts.get("children"):
        found["family:parent"] = "family"
    wealth = facts.get("wealth") or 0
    if wealth < 30:
        found["wealth:poor"] = "wealth"
    elif wealth >= 1500:
        found["wealth:rich"] = "wealth"
    if f"race:{facts.get('race')}" in TABLES:
        found[f"race:{facts['race']}"] = "race"
    if facts.get("deity"):
        found["faith"] = "faith"
    return {key: kind for key, kind in found.items() if key in TABLES}


def _fits(entry, moral, flags):
    return ((not entry.morals or moral[0] in entry.morals) and all(flag in flags for flag in entry.when)
            and not any(flag in flags for flag in entry.unless))


def _candidates(facts, tables, sources, flags, moral, taken, used_sources, serious=False):
    """{(key, position): weight} of the entries that may be drawn: the
    severity counts as a whole (SEVERITY_WEIGHT), then each source by its
    weight, shared among its entries of that severity."""
    able = {}
    for key, kind in sources.items():
        if used_sources.get(key, 0) >= (MOST_PER_SOURCE if kind == "any" else 1):
            continue
        for position, entry in enumerate(tables[key]):
            if _fits(entry, moral, flags) and entry.text not in taken and not (serious and entry.severity == E):
                able.setdefault(entry.severity, {}).setdefault(key, []).append(position)
    weights = {}
    for severity, by_source in able.items():
        total = sum(SOURCE_WEIGHT[sources[key]] for key in by_source)
        for key, positions in by_source.items():
            for position in positions:
                weights[(key, position)] = (SEVERITY_WEIGHT[severity] * MORAL_WEIGHT[moral][severity]
                                            * SOURCE_WEIGHT[sources[key]] / total / len(positions))
    return weights


def _contrary_sources(facts, moral):
    found = {f"contrary:{moral}": "any"}
    group = facts.get("group")
    if group and f"contrary:{moral}:{group['kind']}" in CONTRARY:
        found[f"contrary:{moral}:{group['kind']}"] = "group"
    if facts.get("offices") and f"contrary:{moral}:office" in CONTRARY:
        found[f"contrary:{moral}:office"] = "office"
    return found


def _write(rng, facts, entry, contrary, used_people):
    """The stored form of one entry: {"severity", "text", "knows",
    "consequence", "contrary", "people"}."""
    people, chosen = _people(facts), {}
    for role in PEOPLE:
        if f"[[{role}|" in entry.text:
            able = [i for i in people[role] if i not in chosen.values()]
            fresh = [i for i in able if i not in used_people]
            chosen[role] = rng.choice(fresh or able)
    named = set(chosen.values())
    # Who knows: a close friend or the partner; who suspects: a foe.
    confidants = [i for i in people["friend"] if i not in named]
    if people["partner"] and "partner" not in chosen and "lover" not in chosen and entry.consequence != "marriage":
        confidants += people["partner"]
    threats = [i for i in people["foe"] if i not in named]
    options = {"nobody": 3}
    if entry.severity == E:
        options["guessed"] = 1.5
        if confidants:
            options["teased"] = 1.5
    if confidants:
        options["confidant"] = 3
    if threats and entry.severity != E:
        options["threat"] = 2 if entry.severity == D else 1
        if confidants:
            options["both"] = 1
    knows = weighted_choice(rng, options)

    def pick(pool):  # someone not named by another secret, if there is
        return rng.choice([i for i in pool if i not in used_people] or pool)

    if knows in ("confidant", "teased", "both"):
        chosen["confidant"] = pick(confidants)
    if knows in ("threat", "both"):
        chosen["threat"] = pick(threats)
    if entry.severity == D and entry.consequence in DEADLY:
        consequence = rng.choice(DEADLY[entry.consequence])
    else:
        consequence = rng.choice(CONSEQUENCES[entry.consequence or entry.severity])
    words = _words(facts)
    return {"severity": entry.severity, "text": _fill(entry.text, words), "knows": _fill(rng.choice(WHO_KNOWS[knows]), words),
            "consequence": _fill(consequence, words), "contrary": contrary, "people": chosen}


def _words(facts):
    male = facts["male"]
    offices = facts.get("offices") or ()
    group = facts.get("group")
    return {"He": "He" if male else "She", "he": "he" if male else "she", "His": "His" if male else "Her",
            "his": "his" if male else "her", "him": "him" if male else "her", "himself": "himself" if male else "herself",
            "town": facts.get("town") or "town", "deity": facts.get("deity") or "the gods",
            "office": offices[0]["name"].lower() if offices else "official",
            "group": group["name"] if group else "the others",
            "spouse": "late husband" if facts.get("partner_male") else "late wife"}


def _fill(text, words):
    out = text
    for key, value in words.items():
        out = out.replace("{" + key + "}", value)
    return out[:1].upper() + out[1:]


def draw_secrets(seed, facts, draw=0):
    """The person's secrets, in the order drawn (see _write)."""
    rng = make_rng(seed, "secrets", facts["index"], draw)
    holder = bool(facts.get("offices"))
    count = weighted_choice(rng, OFFICE_COUNTS if holder else COUNTS)
    return _draw(rng, facts, count, holder, [])


def one_more(seed, facts, draw, have):
    """One more secret that the person does not have yet (have: their
    texts), None if the tables have nothing left."""
    rng = make_rng(seed, "secret more", facts["index"], draw)
    found = _draw(rng, facts, 1, False, have, contrary=False)
    return found[0] if found else None


def _draw(rng, facts, count, holder, have, contrary=True):
    moral, flags = moral_of(facts.get("alignment") or "N"), _flags(facts)
    sources = _sources(facts)
    words = _words(facts)
    taken = {text for text in have}
    taken_entries, used_sources, out, used_people = set(), {}, [], set()

    def add(tables, key, position, against):
        entry = tables[key][position]
        taken_entries.add(entry.text)
        used_sources[key] = used_sources.get(key, 0) + 1
        secret = _write(rng, facts, entry, against, used_people)
        used_people.update(secret["people"].values())
        out.append(secret)

    def blocked():
        return taken_entries | {e.text for t in (TABLES, CONTRARY) for es in t.values() for e in es
                                if _fill(e.text, words) in taken}

    if contrary and rng.random() < CONTRARY_CHANCE:
        weights = _candidates(facts, CONTRARY, _contrary_sources(facts, moral), flags, moral, blocked(), {})
        if weights:
            add(CONTRARY, *weighted_choice(rng, weights), True)
    while len(out) < count:
        weights = _candidates(facts, TABLES, sources, flags, moral, blocked(), used_sources)
        if not weights:
            break
        add(TABLES, *weighted_choice(rng, weights), False)
    if holder and out and all(secret["severity"] == E for secret in out):
        # An office holder has at least one secret that matters.
        weights = _candidates(facts, TABLES, sources, flags, moral, blocked(), {}, serious=True)
        if weights:
            out.pop()
            add(TABLES, *weighted_choice(rng, weights), False)
    return out


def dread(secret):
    """A deadly secret as a phrase for a hook ("poisoned a rival years ago"),
    or None if it is not one or does not begin with He or She."""
    text = secret["text"]
    if secret["severity"] != D:
        return None
    for start in ("He ", "She "):
        if text.startswith(start) and text.endswith("."):
            return text[len(start):-1]
    return None
