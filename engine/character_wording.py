"""The wording of character descriptions apart from the traits' own phrases
(engine/personality_traits.py): opening lines, how two traits are joined, and
sentences about the person's life. Data only, in English.

Style (decided with the user, 2026-12-15): say plainly what the person is
like and does. No riddles, no metaphors, no filler: every sentence tells the
reader something they could use at the table.

{He} {he} {him} {his} {His} {himself} follow the person's sex; {friend},
{foe}, {partner}, {deity}, {office} and {a_trade} ("a miller") are the
person's own (engine/character_description.py)."""

OPENINGS = (
    "{full} is {a_first}, {second} {noun}.",
    "{full}, {a_noun}, is {first} and {second}.",
    "{full}, {a_noun}, is known as {first} and {second}.",
    "People describe {full}, {a_noun}, as {first} and {second}.",
)

# A contradictory trait ({other}) against what the person is usually like: the
# letter of their own it goes against ({usual}).
USUAL = {
    "E": "is usually sociable", "I": "is usually quiet", "S": "is a practical person", "N": "is a dreamer",
    "T": "is mostly guided by reason", "F": "is mostly guided by {his} feelings",
    "J": "likes order", "P": "is easygoing",
}
CONTRASTS = (
    "Although {he} {usual}, {he} {other}.",
    "{He} {usual}. Even so, {he} {other}.",
    "{He} {usual}, yet {he} {other}.",
)

# Work: by the profession's category and by how the person lives (J or P).
WORK = {
    "craft": {"J": ("As {a_trade} {he} works carefully and delivers on time.",
                    "{He} takes pride in {his} work as {a_trade} and keeps {his} tools in order."),
              "P": ("As {a_trade} {he} does good work, but not always on time.",
                    "{He} likes to try out new designs in {his} work as {a_trade}.")},
    "learned": {"J": ("As {a_trade} {he} keeps careful records and makes few mistakes.",
                      "{He} likes the exact, quiet work of {a_trade}."),
                "P": ("As {a_trade} {he} has good ideas and untidy notes.",
                      "{He} became {a_trade} because {he} likes learning new things.")},
    "trade": {"J": ("As {a_trade} {he} keeps exact accounts and pays {his} debts on time.",
                    "{He} is a careful {trade} who prefers a small, safe profit to a risky one."),
              "P": ("As {a_trade} {he} enjoys haggling more than keeping accounts.",
                    "{He} takes risks as {a_trade}, and has both won and lost money by it.")},
    "labour": {"J": ("{He} works hard as {a_trade} and is seldom out of work.",
                     "As {a_trade} {he} is known as a steady worker.",
                     "{He} is never late for work as {a_trade}, though the pay is low."),
               "P": ("{He} works as {a_trade} because it pays, and would gladly do something else.",
                     "As {a_trade} {he} works hard on some days and little on others.",
                     "{He} does not mind the work of {a_trade}, as long as nobody stands over {him}.")},
    "service": {"J": ("As {a_trade} {he} is attentive and makes few mistakes.",
                      "{He} takes {his} work as {a_trade} seriously and expects to be treated with respect."),
                "P": ("As {a_trade} {he} is friendly, but sometimes forgets things.",
                      "{He} likes being {a_trade} because {he} meets many people.")},
    "farming": {"J": ("As {a_trade} {he} starts before dawn and keeps to the calendar.",
                      "{He} plans {his} year as {a_trade} around sowing and harvest.",
                      "{He} looks after {his} work as {a_trade} with great care."),
                "P": ("As {a_trade} {he} goes by the weather and not by the calendar.",
                      "{He} likes the life of {a_trade} because {he} is outdoors all day.",
                      "{He} gets the work of {a_trade} done, but often at the last moment.")},
    "martial": {"J": ("As {a_trade} {he} follows orders and keeps {his} weapons in good condition.",
                      "{He} trains regularly and takes {his} duty as {a_trade} seriously."),
                "P": ("As {a_trade} {he} fights well but does not like taking orders.",
                      "{He} finds most of {his} duties as {a_trade} boring and looks forward to a fight.")},
    "civic": {"J": ("As {a_trade} {he} knows the rules and applies them strictly.",
                    "{He} is proud to serve the community as {a_trade}."),
              "P": ("As {a_trade} {he} bends the rules when they seem unfair.",
                    "{He} likes the people {he} meets as {a_trade}, but not the paperwork.")},
    "criminal": {"J": ("{He} earns {his} living as {a_trade}, and plans every job with care.",
                       "{He} works as {a_trade}, keeps it secret and avoids needless risks."),
                 "P": ("{He} earns {his} living as {a_trade}, and has come close to being caught.",
                       "{He} became {a_trade} because it looked like easy money.")},
    "wilderness": {"J": ("As {a_trade} {he} prepares well and always tells someone where {he} is going.",
                         "{He} knows the land around here very well from {his} work as {a_trade}."),
                   "P": ("As {a_trade} {he} is often away for days without telling anyone.",
                         "{He} likes being {a_trade} because nobody tells {him} what to do.")},
    "healing": {"J": ("As {a_trade} {he} is clean, careful and strict with the people in {his} care.",
                      "{He} writes down what helps and what does not in {his} work as {a_trade}."),
                "P": ("As {a_trade} {he} is kind to the sick and willing to try unusual cures.",
                      "{He} is good with frightened people, which helps {him} as {a_trade}.")},
    "religious": {"J": ("As {a_trade} {he} never misses a prayer or a rite.",
                        "{He} takes the duties of {a_trade} very seriously."),
                  "P": ("As {a_trade} {he} cares more about people than about the exact rites.",
                        "{He} does the work of {a_trade} gladly, but is not strict about the rites.")},
    "magical": {"J": ("As {a_trade} {he} works slowly, because mistakes with magic are dangerous.",
                      "{He} keeps exact notes on {his} work as {a_trade}."),
                "P": ("As {a_trade} {he} likes to experiment, and some experiments have gone wrong.",
                      "{He} became {a_trade} out of curiosity about magic.")},
    "performance": {"J": ("As {a_trade} {he} practises for hours every day.",
                          "{He} prepares carefully for {his} work as {a_trade} and dislikes surprises."),
                    "P": ("As {a_trade} {he} improvises and lives for the applause.",
                          "{He} loves being {a_trade}, although the pay is uncertain.")},
    "animal": {"J": ("As {a_trade} {he} looks after {his} animals at the same hours every day.",
                     "{He} is strict but fair with the animals {he} handles as {a_trade}."),
               "P": ("As {a_trade} {he} is patient with animals, more than with people.",
                     "{He} became {a_trade} because {he} gets on better with animals than with people.")},
}

CLASS = {
    "warrior": ("{He} can fight, and others know it.", "{He} has had weapons training and keeps in practice."),
    "adept": ("{He} knows a little magic, and people come to {him} when they are ill or cursed.",
              "{He} uses {his} modest magic to help with illness and bad luck."),
    "aristocrat": ("{He} comes from a good family and expects to be treated accordingly.",
                   "{He} was brought up with servants, tutors and good manners."),
    "barbarian": ("{He} falls into a wild rage in battle, and people are careful not to anger {him}.",
                  "{He} feels confined in towns and does not care for their rules."),
    "bard": ("{He} sings and tells stories, and collects both wherever {he} goes.",
             "{He} hears most of the gossip in town and passes it on in songs."),
    "cleric": ("{He} prays every day and uses {his} god's power to help the faithful.",
               "{He} sees {his} magic as a gift from {his} god and as a duty."),
    "druid": ("{He} cares more about the woods and the animals than about the town.",
              "{He} speaks up when people take too much from the land."),
    "fighter": ("{He} is a trained fighter and keeps {his} weapons close.",
                "{He} trains with weapons every day and judges others by how they fight."),
    "monk": ("{He} trains {his} body every morning and lives simply.",
             "{He} needs no weapon to defend {himself}, and rarely mentions it."),
    "paladin": ("{He} has sworn to protect the innocent and means it.",
                "{He} does not lie, and will not stand by while evil is done."),
    "ranger": ("{He} is an expert tracker and knows the land around the town.",
               "{He} is more at home in the wild than in company."),
    "rogue": ("{He} can open most locks and move without being heard.",
              "{He} has skills that honest people rarely need, and does not talk about them."),
    "sorcerer": ("{He} was born with magic and has had to learn to control it.",
                 "{His} magic is inborn, which makes some people nervous."),
    "wizard": ("{He} spends much of {his} time and money on {his} spellbook.",
               "{He} studies magic every day and talks about it to anyone who will listen."),
}

OFFICE = {"J": ("As {office} {he} is strict and well prepared.", "{He} takes {his} office as {office} very seriously."),
          "P": ("As {office} {he} listens to people and is not strict about the rules.",
                "{He} enjoys being {office}, apart from the paperwork.")}

# Ties: named people, from the relationships and the family.
FRIEND = {"E": ("{His} best friend is {friend}, and the two are often seen together.",
                "{He} spends much of {his} free time with {friend}, a close friend."),
          "I": ("{friend} is one of the few people {he} confides in.",
                "{His} closest friend is {friend}, whom {he} trusts completely.")}
FOE = {"T": ("{He} considers {foe} an enemy and can say exactly why.",
             "{He} despises {foe} and makes no secret of the reasons."),
       "F": ("{He} hates {foe} and does not want to hear the name.",
             "{He} has never forgiven {foe} for an old wrong.")}
HOME = {
    "married": ("{He} is married to {partner} and talks over every big decision at home.",
                "{He} is more relaxed at home with {partner} than anywhere else.",
                "{He} tells {partner} things that {he} tells nobody else."),
    "courting": ("{He} is courting {partner} and hopes to marry soon.",
                 "{He} is in love with {partner} and talks of little else."),
    "widowed": ("{He} still misses {partner}, who died.", "{He} has not got over the death of {partner}."),
    "parent": ("{He} is a caring parent and worries about the future.",
               "{He} is more patient with children than with adults."),
}
FAITH = {
    "devout": ("{He} is deeply devoted to {deity} and lives by that faith.",
               "{He} asks what {deity} would want before {he} decides anything important."),
    "lay": ("{He} prays to {deity} when something important is at stake.",
            "{He} honours {deity} on feast days, but is not especially pious."),
}
WEALTH = {
    "poor": ("{He} is poor and worries about money.", "{He} has very little money and is careful with it."),
    "comfortable": ("{He} earns well and has some savings.", "{He} is better off than most of {his} neighbours."),
    "rich": ("{He} is rich and used to getting what {he} wants.", "{He} is wealthy, and lets people see it."),
}
AGE = ("At {his} age {he} says what {he} likes.", "{He} is getting old and tires more easily, but will not admit it.",
       "{He} has seen a great deal in {his} long life, and younger people ask {him} for advice.")
# The same for good people.
GOOD_WORK = {
    "craft": ("As {a_trade} {he} does honest work and charges the poor less.",
              "{He} repairs things for poor neighbours for nothing in {his} free time as {a_trade}."),
    "learned": ("As {a_trade} {he} explains things patiently to people who cannot read.",
                "{He} shares what {he} knows as {a_trade} with anyone who asks."),
    "trade": ("As {a_trade} {he} gives fair measure and lets poor customers pay later.",
              "{He} is trusted as {a_trade}, because {he} has never cheated anyone."),
    "labour": ("As {a_trade} {he} takes on the heavy work when others are tired or ill.",
               "{He} earns little as {a_trade} and still shares it.",
               "{He} looks after the new and the young ones at work as {a_trade}."),
    "service": ("As {a_trade} {he} treats poor and rich with the same courtesy.",
                "{He} notices in {his} work as {a_trade} who is lonely and takes time for them."),
    "farming": ("As {a_trade} {he} gives part of what {he} brings in to families in need.",
                "{He} treats the animals and the helpers well in {his} work as {a_trade}.",
                "{He} helps the neighbours with their harvest before finishing {his} own work as {a_trade}."),
    "martial": ("As {a_trade} {he} protects people and uses no more force than necessary.",
                "{He} became {a_trade} to defend those who cannot defend themselves."),
    "civic": ("As {a_trade} {he} takes no bribes and helps people who do not know the rules.",
              "{He} sees {his} work as {a_trade} as a way to make life better for everyone."),
    "criminal": ("{He} works as {a_trade}, but never harms the poor and shares what {he} gets.",
                 "{He} became {a_trade} out of need and wants to find honest work."),
    "wilderness": ("As {a_trade} {he} goes out in any weather when someone is lost.",
                   "{He} brings food to people who have none from {his} work as {a_trade}."),
    "healing": ("As {a_trade} {he} helps the sick whether or not they can pay.",
                "{He} sits up at night with patients who are afraid, and is loved as {a_trade}."),
    "religious": ("As {a_trade} {he} comforts people in trouble and feeds the hungry.",
                  "{He} cares for the poor first in {his} work as {a_trade}."),
    "magical": ("As {a_trade} {he} refuses any work that could hurt someone.",
                "{He} uses what {he} can do as {a_trade} to help neighbours in need."),
    "performance": ("As {a_trade} {he} also goes to the sick and the old, for no pay.",
                    "{He} helps beginners to get a start as {a_trade}."),
    "animal": ("As {a_trade} {he} is gentle and takes in animals nobody wants.",
               "{He} will not let anyone mistreat an animal where {he} works as {a_trade}."),
}
GOOD_OFFICE = ("As {office} {he} puts the needs of the people before {his} own.",
               "{He} uses {his} office as {office} to help those who have no one else to speak for them.")

# The same for evil people, where the lines above would sound kind. The first
# line of each must also suit someone who hides what they are.
EVIL_WORK = {
    "craft": ("As {a_trade} {he} sells bad work at the price of good.",
              "{He} uses cheap materials as {a_trade} and lies about it."),
    "learned": ("As {a_trade} {he} changes records for anyone who pays.",
                "{He} uses what {he} learns as {a_trade} against people."),
    "trade": ("As {a_trade} {he} cheats customers who do not count their change.",
              "{He} drives rivals out of business by any means, and is feared as {a_trade}."),
    "labour": ("As {a_trade} {he} steals from {his} employers when {he} can.",
               "{He} leaves the hard part of the work of {a_trade} to others and bullies them into silence."),
    "service": ("As {a_trade} {he} is polite to {his} customers and steals from them.",
                "{He} listens at doors in {his} work as {a_trade} and sells what {he} hears."),
    "farming": ("As {a_trade} {he} moves boundary stones and poisons other people's wells.",
                "{He} is hard on the animals and on the hands who work for {him} as {a_trade}."),
    "martial": ("As {a_trade} {he} enjoys hurting people and calls it duty.",
                "{He} became {a_trade} because it lets {him} use force."),
    "civic": ("As {a_trade} {he} takes bribes, and loses the papers of those who do not pay.",
              "{He} uses {his} power as {a_trade} to settle private scores."),
    "criminal": ("As {a_trade} {he} robs the poor as readily as the rich.",
                 "{He} earns {his} living as {a_trade} and does not mind when somebody gets hurt."),
    "wilderness": ("As {a_trade} {he} has left people behind to die when it was safer for {him}.",
                   "{He} kills more than {he} needs as {a_trade}."),
    "healing": ("As {a_trade} {he} sells useless cures to desperate people.",
                "{He} lets poor patients suffer and looks after those who pay {him} well as {a_trade}."),
    "religious": ("{He} uses what people confess to {him} as {a_trade} against them.",
                  "As {a_trade} {he} takes from the offerings and frightens the faithful."),
    "magical": ("As {a_trade} {he} tries dangerous magic on people who do not know it.",
                "{He} would sell any curse or poison as {a_trade}, if the price is right."),
    "performance": ("{He} ruins rivals with rumours to get ahead as {a_trade}.",
                    "As {a_trade} {he} mocks people who cannot hit back."),
    "animal": ("{He} sells sick animals as healthy ones in {his} work as {a_trade}.",
               "As {a_trade} {he} beats the animals in {his} care."),
}
EVIL_CLASS = {
    "adept": ("{He} knows a little magic and uses it to curse people who annoy {him}.",
              "People pay {him} for charms because they are afraid of {his} curses."),
    "cleric": ("{He} uses {his} god's power to frighten people.",
               "{He} sees {his} magic as proof that {he} may do as {he} likes."),
}
EVIL_OFFICE = ("As {office} {he} looks after {himself} first.",
               "{He} uses {his} office as {office} to reward friends and harm enemies.")
EVIL_HOME = {
    "married": ("{He} is married to {partner}, who knows what {he} is like and keeps quiet about it.",
                "{He} decides everything at home, and {partner} does not dare to object."),
    "courting": ("{He} is courting {partner}, who does not yet know what {he} is like.",
                 "{He} is courting {partner} and does not allow anyone else near."),
    "widowed": ("{He} says little about the death of {partner}, and people have noticed.",
                "{He} inherited what {partner} owned and shows no grief."),
    "parent": ("{He} is hard on {his} own children and expects obedience.",
               "{He} cares for {his} own children and for nobody else's."),
}
EVIL_AGE = ("{He} is old and looks harmless, which {he} uses.",
            "Age has not made {him} any kinder.",
            "{He} has made many enemies in {his} long life and outlived most of them.")

# Good and evil that people hide: what they do in secret, by alignment trait
# (those without an entry cannot be hidden), and how the text says it.
SECRETS = {
    "cruel": ("hurts animals and weaker people when there are no witnesses",
              "writes cruel anonymous letters and enjoys watching the effect"),
    "greedy": ("steals from {his} own friends and neighbours", "has cheated several families out of their savings"),
    "deceitful": ("has lied to everyone about {his} past", "leads a double life and lies to hide it"),
    "vengeful": ("takes revenge in ways that cannot be traced to {him}",
                 "keeps a list of people {he} means to ruin, and has already ruined some"),
    "spiteful": ("starts most of the ugly rumours in town", "damages other people's property at night out of spite"),
    "ruthless": ("has had someone killed who was in {his} way", "would kill to get what {he} wants, and has done so once"),
    "selfish": ("only pretends to care about {his} friends, and uses them",
                "once left someone to die to save {himself}, and tells the story differently"),
    "envious": ("secretly works to ruin people who have more than {he} does",
                "steals things from people {he} envies and destroys them"),
    "treacherous": ("sells what {his} friends tell {him} in confidence",
                    "let an innocent person be punished for something {he} did"),
    "callous": ("feels nothing when others suffer, and only pretends to",
                "has watched someone die without calling for help"),
    "kind-hearted": ("pays for the care of sick people {he} hardly knows", "visits people whom everyone else has forgotten"),
    "generous": ("leaves food and money at poor people's doors at night", "has paid off other people's debts without telling them"),
    "honest": ("returns lost money without saying who found it",
               "has quietly paid back every coin {his} family ever owed"),
    "merciful": ("helps people who have been in prison to find work", "hides people who are being hunted without good reason"),
    "courageous": ("once saved a stranger's life and asked them to tell nobody",
                   "goes out at night to protect people who are being threatened"),
    "helpful": ("does repairs for old neighbours while they are out", "does other people's work when they are ill, and lets them think it was someone else"),
    "just": ("warns people in secret when they are about to be cheated",
             "writes anonymous letters to the authorities when the weak are wronged"),
}
EVIL_SECRET = (
    "Most people think well of {him}. In truth {he} {first}. {He} also {second}.",
    "Hardly anyone knows that {he} {first}. {He} also {second}.",
    "{He} seems decent and polite, but {he} {first}. {He} also {second}.",
    "Nobody suspects that {he} {first}. {He} also {second}.",
)
GOOD_SECRET = (
    "Hardly anyone knows that {he} {first}. {He} also {second}.",
    "{He} does not want it known, but {he} {first}. {He} also {second}.",
    "{He} never mentions that {he} {first}. {He} also {second}.",
    "People would be surprised to learn that {he} {first}. {He} also {second}.",
)
# Someone who knows or suspects it: {confidant}, the partner or a close friend.
EVIL_CONFIDANT = ("Only {confidant} knows about this.", "{confidant} suspects something, but has told nobody.",
                  "{confidant} knows, and helps {him} to hide it.")
GOOD_CONFIDANT = ("Only {confidant} knows about this.", "{confidant} found out by chance and promised to say nothing.")
