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
    ),
    "work:trade": (
        _e(E, "{He} cannot do sums in {his} head and keeps a counting board hidden under the table."),
        _e(R, "{He} uses false weights for customers {he} does not know.", consequence="work"),
        _e(R, "{He} buys goods from a fence and sells them as honest wares.", consequence="law"),
        _e(D, "{He} smuggles goods past the tolls with the help of a guard {he} pays.", morals="ne",
           consequence="law"),
    ),
    "work:service": (
        _e(E, "{He} reads the letters and papers that pass through {his} hands."),
        _e(R, "{He} sells what {he} overhears from {his} employers to whoever pays.", morals="ne",
           consequence="work"),
        _e(R, "{He} waters the wine and serves yesterday's food as fresh.", consequence="work"),
    ),
    "work:healing": (
        _e(E, "{He} cannot stand the smell of sick rooms and is often sick {himself} afterwards."),
        _e(R, "{He} lost a patient through {his} own mistake and blamed the illness.", consequence="work"),
        _e(D, "{He} sells poison to anyone who pays enough and calls it a cure for rats.", morals="e",
           consequence="law"),
    ),
    "work:farming": (
        _e(E, "{He} talks to {his} animals by name and believes they understand {him}."),
        _e(R, "{He} moved the boundary stone of {his} field an arm's length onto a neighbour's land.", morals="ne"),
        _e(R, "{He} sold a sick cow as a healthy one at the last market.", morals="ne"),
    ),
    "work:labour": (
        _e(E, "{He} sleeps through part of most shifts in a hidden corner."),
        _e(R, "{He} steals small tools from work and sells them.", morals="ne", consequence="work"),
    ),
    "work:learned": (
        _e(E, "{He} has never finished most of the books {he} quotes."),
        _e(R, "{He} copied {his} best-known work from the notes of a dead scholar.", consequence="work"),
        _e(R, "{He} keeps forbidden books in a locked chest.", consequence="law"),
    ),
    "work:magical": (
        _e(E, "{He} once burned off {his} own eyebrows with a spell and draws them on every morning with charcoal."),
        _e(R, "{He} sold a love potion that was only coloured water, more than once.", consequence="work"),
        _e(D, "{He} keeps a bound imp in a box under the bed and asks it questions at night.", morals="e",
           consequence="law"),
    ),
    "work:martial": (
        _e(E, "{He} has never been in a real fight."),
        _e(R, "{He} ran away in {his} first battle and let people believe {he} had been wounded."),
    ),
    "work:performance": (
        _e(E, "{His} best-known song was written by someone else."),
        _e(R, "{He} picks pockets in the crowd while others perform.", morals="ne", consequence="law"),
    ),
    "work:religious": (
        _e(E, "{He} often falls asleep during the long prayers and has learned to do it standing."),
        _e(R, "{He} takes coins from the offerings when the count is not checked.", morals="ne",
           consequence="faith"),
    ),
    "work:civic": (
        _e(E, "{He} loses papers and writes them again from memory, not always correctly."),
        _e(R, "{He} takes small bribes to move a paper to the top of the pile.", morals="ne", consequence="work"),
    ),
    "work:animal": (
        _e(E, "{He} has named the animals in {his} care after the town's councillors."),
        _e(R, "{He} sells sick animals as healthy ones.", morals="ne", consequence="work"),
    ),
    "work:wilderness": (
        _e(E, "{He} once got lost for three days within sight of {town}'s walls."),
        _e(R, "{He} poaches in woods where hunting is forbidden.", consequence="law"),
        _e(D, "{He} leads travellers to bandits for a share of what they take.", morals="e", consequence="law"),
    ),
    "work:criminal": (
        _e(E, "{He} is afraid of the watch and is sick before every job."),
        _e(R, "{He} cheats {his} own partners out of part of their share.", consequence="group"),
        _e(D, "{He} sells information about other thieves to the watch.", consequence="group"),
    ),
    "owner": (
        _e(E, "{His} business has not made a profit in two years, and {he} lives on savings."),
        _e(R, "{He} has not paid {his} workers in full for months and blames bad trade.", morals="ne",
           consequence="work"),
        _e(R, "{He} borrowed against {his} business from a moneylender who takes a third a year.",
           consequence="debt"),
        _e(D, "{He} paid someone to set fire to a rival's shop.", morals="e", consequence="law"),
    ),
    # Class.
    "class:arcane": (
        _e(E, "{He} cannot cast half the spells {he} says {he} knows."),
        _e(E, "{He} believes {his} family has the blood of a dragon and is looking for the dragon."),
        _e(R, "{He} stole {his} first spellbook from {his} teacher.", consequence="name"),
        _e(R, "{He} studies necromancy at night, which {his} teachers forbade."),
        _e(D, "{He} keeps the bones of a dead man in the cellar and is learning to make them walk.", morals="e",
           consequence="law"),
    ),
    "class:divine": (
        _e(E, "{He} fell asleep during the holiest service of the year and blamed the fasting."),
        _e(R, "{He} no longer believes in {deity} but still leads the prayers.", when=("deity",),
           consequence="faith"),
        _e(D, "{He} serves a dark god in secret while wearing the symbol of {deity}.", morals="e", when=("deity",),
           consequence="faith"),
    ),
    "class:paladin": (
        _e(E, "{He} is afraid of the sight of {his} own blood."),
        _e(R, "{He} broke {his} oath once and has not told {his} order.", consequence="faith"),
    ),
    "class:sneak": (
        _e(E, "{He} picks locks for practice, {his} own included, several times a day."),
        _e(R, "{He} still keeps the lock picks and the black clothes from {his} old life.", consequence="name"),
        _e(D, "{He} broke into a rich house last winter and was never caught.", morals="ne", consequence="law"),
    ),
    "class:assassin": (
        _e(D, "{He} has killed four people for money in other towns.", consequence="law"),
    ),
    "class:soldier": (
        _e(E, "{He} is afraid of horses and walks when {he} can."),
        _e(R, "{He} deserted from an army as a young soldier.", consequence="law"),
        _e(D, "{He} killed an unarmed prisoner in a war, and the body was never found.", morals="e",
           consequence="law"),
    ),
    "class:monk": (
        _e(E, "{He} eats meat in secret."),
        _e(R, "{He} left {his} monastery after striking a teacher."),
    ),
    "class:bard": (
        _e(E, "{He} has never written a song of {his} own."),
        _e(R, "{He} reports what {he} hears at {his} performances to a rich patron.", morals="ne"),
    ),
    "class:aristocrat": (
        _e(E, "{He} cannot ride a horse and has avoided every hunt for years."),
        _e(R, "{His} family bought its title, and the old papers are forged.", consequence="name"),
    ),
    "class:druid": (
        _e(E, "{He} keeps a tame rat in {his} sleeve."),
        _e(R, "{He} spoiled a well to drive loggers away from a grove.", consequence="law"),
    ),
    "class:blackguard": (
        _e(D, "{He} has sworn {himself} to a fiend and gives it what it asks.", consequence="law"),
    ),
    # Groups, by kind; ":lead" for those who lead one.
    "group:watch": (
        _e(E, "{He} cannot run far and keeps out of chases."),
        _e(R, "{He} takes money from street sellers to leave them alone.", morals="ne", consequence="group"),
        _e(D, "{He} tells a criminal gang when the patrols change.", morals="ne", consequence="law"),
        _e(D, "{He} beat a prisoner to death and wrote that he fell down the stairs.", morals="e", consequence="law"),
    ),
    "group:watch:lead": (
        _e(R, "{He} let the son of a friend go free after a theft.", consequence="group"),
        _e(D, "{He} is paid by a criminal gang to look the other way.", morals="ne", consequence="law"),
    ),
    "group:mercenaries": (
        _e(E, "{He} has never killed anyone."),
        _e(R, "{He} sold some of the company's spare weapons and wrote them down as lost.", consequence="group"),
        _e(D, "{He} helped burn a village full of people during a war and was paid extra for it.", morals="e",
           consequence="law"),
    ),
    "group:mercenaries:lead": (
        _e(R, "{He} keeps two sets of accounts and takes more than {his} share.", consequence="group"),
        _e(D, "{He} sold out a former employer to the other side in the middle of a battle.", morals="ne",
           consequence="group"),
    ),
    "group:criminals": (
        _e(R, "{He} is afraid of blood and has never hurt anyone, though everyone in {group} thinks {he} has.",
           consequence="group"),
        _e(D, "{He} keeps part of every take for {himself}.", consequence="group"),
        _e(D, "{He} talks to the watch about the others in {group}.", consequence="group"),
    ),
    "group:criminals:lead": (
        _e(R, "{He} has a family outside {town} that nobody in {group} knows about.", consequence="group"),
        _e(D, "{He} murdered the boss before {him} and made it look like the work of a rival gang.", morals="ne",
           consequence="group"),
    ),
    "group:adventurers": (
        _e(E, "{He} made up most of the stories the party tells in the taverns."),
        _e(R, "{He} left a wounded companion behind in a dungeon to save {himself}.", consequence="group"),
        _e(D, "{He} killed a member of the party for a share of the treasure and said a monster did it.", morals="e",
           consequence="law"),
    ),
    "group:adventurers:lead": (
        _e(R, "{He} has spent the party's shared money on {his} own debts.", consequence="group"),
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
    ),
    "office:government": (
        _e(R, "{He} uses the town's money to pay {his} own debts and plans to pay it back.", consequence="office"),
        _e(D, "{He} has been selling the town's grain stores and writing them down as spoiled.", morals="e",
           consequence="law"),
    ),
    "office:law": (
        _e(R, "{He} decided a case for the side that paid {him}.", morals="ne", consequence="office"),
        _e(D, "{He} had an innocent man hanged to close a case, and knows it.", morals="ne", consequence="law"),
    ),
    "office:trade": (
        _e(R, "{He} lets {his} friends' goods through without the tolls.", morals="ne", consequence="office"),
    ),
    "office:military": (
        _e(R, "{He} has not inspected the walls in years and signs the reports anyway.", consequence="office"),
        _e(D, "{He} writes to an enemy captain and has told them how many guards there are.", morals="e",
           consequence="law"),
    ),
    "office:religion": (
        _e(R, "{He} uses the temple's money for {his} own household.", morals="ne", consequence="faith"),
    ),
    "office:health": (
        _e(R, "{He} turned the poor away during the last fever and wrote that they had been seen.",
           consequence="office"),
    ),
    "office:diplomacy": (
        _e(D, "{He} sells copies of the town's letters to a foreign lord.", morals="ne", consequence="law"),
    ),
    "office:magic": (
        _e(R, "{He} keeps books that the town has banned.", consequence="office"),
    ),
    "office:education": (
        _e(E, "{He} never finished {his} own schooling."),
    ),
    "office:underworld": (
        _e(D, "{He} pays someone in the watch a share every month.", consequence="law"),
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
    ),
    "family:parent": (
        _e(E, "{He} has a favourite among {his} children and has already written it into {his} will."),
        _e(R, "[[child|full]] is not [[partner|full]]'s child.", when=("female", "partner", "child", "male partner"),
           consequence="marriage"),
        _e(R, "{He} has another child with someone else, born the same year as [[child|full]].",
           when=("male", "child"), consequence="marriage"),
    ),
    "family:widowed": (
        _e(E, "{He} was relieved when {his} {spouse} died, and feels guilty about it."),
        _e(R, "{He} did not send for a healer when {his} {spouse} fell ill.", morals="ne", consequence="family"),
        _e(D, "{He} hastened the death of {his} {spouse} with a pillow.", morals="e", consequence="law"),
    ),
    "family:courting": (
        _e(E, "{He} is courting [[partner|full]] only because {his} family insists.", when=("partner",)),
        _e(R, "{He} is courting [[partner|full]] and someone in another town at the same time.", when=("partner",),
           consequence="marriage"),
    ),
    "family:single": (
        _e(E, "{He} has made up a sweetheart in another town so that {his} family stops looking for a match."),
        _e(E, "{He} was left at the altar years ago and tells people {he} was the one who left."),
    ),
    # Wealth.
    "wealth:poor": (
        _e(E, "{He} sold {his} mother's ring and told the family it was stolen."),
        _e(R, "{He} steals food from the market when nobody is looking.", consequence="law"),
    ),
    "wealth:rich": (
        _e(E, "{He} keeps {his} money under the floor because {he} does not trust the moneychangers."),
        _e(R, "Most of {his} money is gone, and {he} borrows to keep up appearances.", consequence="debt"),
        _e(R, "{He} has not paid {his} taxes in eight years.", consequence="law"),
        _e(D, "{He} made {his} fortune by robbing a merchant caravan when {he} was young.", morals="ne",
           consequence="law"),
    ),
    # Race and faith.
    "race:dwarf": (
        _e(E, "{He} does not like beer and drinks water coloured with honey."),
        _e(R, "{He} was cast out of {his} clan for breaking an oath."),
    ),
    "race:elf": (
        _e(E, "{He} dyes {his} hair to hide the first grey."),
        _e(R, "{He} was banished from {his} people's homeland and may not go back."),
    ),
    "race:gnome": (
        _e(E, "{He} does not find jokes funny and has learned when to laugh by watching others."),
    ),
    "race:halfling": (
        _e(E, "{He} cannot cook at all and buys {his} pies from a baker."),
    ),
    "race:half-orc": (
        _e(R, "{He} grew up in an orc war band and fought against people from this region."),
    ),
    "race:half-elf": (
        _e(E, "{He} has told everyone {his} elven parent was a prince. It was a cook."),
    ),
    "faith": (
        _e(E, "{He} prays at the shrine of another god when {deity} does not answer."),
        _e(E, "{He} has not been to a service of {deity} in years and says {he} goes at dawn."),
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
    if cls in ("paladin", "assassin", "monk", "bard", "aristocrat", "druid", "blackguard"):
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
