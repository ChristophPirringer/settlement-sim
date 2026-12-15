"""The personality trait catalogue: 162 traits of temperament, 31 of
alignment, the pools of the eight letters and what goes together (engine/character_description.py uses it).

Data only. Each trait has
- a name, as the profile shows it, and a one-line definition;
- an adjective for the opening line of a description ("a miller, blunt and
  orderly");
- a family: traits of one family say similar things, so a second one is
  rarely drawn;
- phrases for the description: what the person does, as the rest of a
  sentence after "{He}" ("talks a lot and rarely lets a conversation end").
  {he} {him} {his} {himself} follow the person's sex. Say it plainly, so that
  a reader knows what the person is like: no riddles and no metaphors. A
  phrase claims no facts the settlement may contradict (no spouse, no horse,
  no shop).

The pools follow the user's catalogue (2026-12-15); near-duplicates there are
one trait here (docs/generator-design.md, "Character descriptions").
The text is generated content, in English, like the names.
"""
from collections import namedtuple

Trait = namedtuple("Trait", "slug name adjective family definition phrases")

TRAITS = {}


def _t(name, adjective, family, definition, *phrases):
    slug = name.lower().replace(" ", "-")
    assert slug not in TRAITS, slug
    TRAITS[slug] = Trait(slug, name, adjective, family, definition, phrases)


# --- Extraversion ----------------------------------------------------------
_t("Sociable", "sociable", "company", "Enjoys company and seeks it out.",
   "enjoys company and spends most evenings with other people",
   "likes having people around and gets restless when alone for long",
   "visits friends and neighbours often")
_t("Outgoing", "outgoing", "company", "Approaches strangers without hesitation.",
   "starts conversations with strangers easily",
   "introduces {himself} to every newcomer",
   "makes new friends quickly")
_t("Expressive", "expressive", "warmth", "Puts thoughts and feelings into words openly.",
   "talks openly about {his} feelings",
   "says what {he} feels, good or bad",
   "lets people know when {he} is happy, hurt or annoyed")
_t("Talkative", "talkative", "talk", "Talks readily and at length.",
   "talks a lot and rarely lets a conversation end",
   "enjoys long conversations about almost anything",
   "tells long stories with every detail")
_t("Assertive", "assertive", "drive", "States a position and stands by it.",
   "says clearly what {he} wants",
   "speaks up when {he} disagrees",
   "does not let others make decisions for {him}")
_t("Energetic", "lively", "drive", "Active, engaged and hard to tire.",
   "is active from morning to night",
   "has trouble sitting still",
   "gets through more work in a day than most")
_t("Approachable", "approachable", "warmth", "Easy to walk up to and talk to.",
   "is friendly to anyone who speaks to {him}",
   "takes time for people who come with questions",
   "is easy to talk to, even for shy people")
_t("Demonstrative", "demonstrative", "warmth", "Shows feelings in face, gesture and speech.",
   "hugs friends and laughs loudly",
   "shows every feeling on {his} face",
   "cries and laughs in front of others without embarrassment")
_t("Collaborative", "cooperative", "company", "Likes working things out with others.",
   "prefers working with others to working alone",
   "asks others for their ideas and uses them",
   "shares both the work and the credit")
_t("Initiative-taking", "enterprising", "drive", "Starts things without being asked.",
   "starts new projects without waiting to be asked",
   "is usually the first to volunteer",
   "organises things when nobody else does")
_t("Gregarious", "gregarious", "company", "Happiest in the middle of a crowd.",
   "never misses a festival or a full tavern",
   "is happiest in a large, noisy crowd",
   "loves big gatherings")
_t("Persuasive", "persuasive", "talk", "Enjoys winning people over.",
   "is good at talking people into things",
   "usually gets others to agree with {him}",
   "knows which arguments will convince whom")
_t("Charismatic", "magnetic", "company", "Draws attention and confidence without trying.",
   "makes a strong impression on people",
   "finds that others listen when {he} speaks",
   "wins people's confidence easily")
_t("Enthusiastic", "enthusiastic", "warmth", "Catches fire easily and spreads it.",
   "gets excited about new plans and draws others in",
   "throws {himself} into anything that interests {him}",
   "is easily delighted and shows it")
_t("Unguarded", "unguarded", "talk", "Says thoughts as they occur.",
   "says things before thinking them through",
   "is bad at keeping secrets",
   "shares private matters with people {he} hardly knows")
_t("Socially adventurous", "worldly", "boldness", "Seeks out unfamiliar people and circles.",
   "likes meeting foreigners and travellers",
   "has friends from very different walks of life",
   "gladly goes to places where {he} knows nobody")
_t("Playful", "playful", "play", "Likes jokes, teasing and a light mood.",
   "jokes and teases a lot",
   "likes games and harmless pranks",
   "turns dull work into a game")
_t("Competitive", "competitive", "contest", "Enjoys contests and likes to win.",
   "hates losing, even at small things",
   "compares {himself} with others and wants to be better",
   "turns most things into a contest")
_t("Informal", "easygoing", "looseness", "Prefers relaxed manners to ceremony.",
   "dislikes ceremony and formal manners",
   "treats everyone the same, whatever their rank",
   "calls people by their first names")
_t("Group-oriented", "companionable", "company", "Feels at home as part of a group.",
   "feels most at home as part of a group",
   "takes part in everything {his} circle does",
   "puts the group's interests before {his} own")
_t("Quick to trust", "trusting", "trust", "Meets people with openness from the start.",
   "trusts people until they give {him} a reason not to",
   "lends money and tools to people {he} has just met",
   "believes what people tell {him}")
_t("Opinionated", "opinionated", "candour", "Holds views on everything and defends them.",
   "has a strong opinion on most subjects",
   "argues for {his} views at every chance",
   "tells others what {he} thinks, asked or not")
_t("Well-connected", "well-connected", "company", "Builds a wide web of useful acquaintances.",
   "knows a great many people and keeps in touch with them",
   "can usually name someone who can help",
   "remembers names and who owes whom a favour")
_t("Action-oriented", "brisk", "drive", "Would rather act than watch.",
   "prefers doing something to talking about it",
   "acts first and works out the details later",
   "loses patience with long discussions")
_t("Attention-seeking", "showy", "drama", "Likes to be noticed and admired.",
   "likes to be the centre of attention",
   "exaggerates {his} stories to impress people",
   "wants to be praised and sulks when ignored")

# --- Introversion ----------------------------------------------------------
_t("Reserved", "reserved", "reserve", "Keeps thoughts and feelings back.",
   "keeps {his} feelings to {himself}",
   "is polite but hard to get to know",
   "shows little of what {he} thinks")
_t("Reflective", "reflective", "inward", "Thinks things over before responding.",
   "thinks about a question for a long time before answering",
   "likes to be alone with {his} thoughts",
   "needs time to think before making up {his} mind")
_t("Observant", "observant", "observing", "Notices what others miss.",
   "notices small changes that others miss",
   "watches people closely and remembers what {he} sees",
   "sees quickly when something is out of place")
_t("Independent", "independent", "alone", "Comfortable deciding and working alone.",
   "solves {his} problems without asking for help",
   "makes {his} own decisions and seldom asks for advice",
   "dislikes depending on anyone")
_t("Self-contained", "self-contained", "alone", "Draws on inner resources for calm and company.",
   "is content without much company",
   "stays calm and deals with {his} troubles alone",
   "does not need praise or reassurance")
_t("Private", "private", "reserve", "Chooses carefully what to share, and with whom.",
   "avoids questions about {his} past and {his} home",
   "tells very few people about {his} life",
   "does not like others knowing {his} business")
_t("Deliberate", "deliberate", "plan", "Weighs words and actions beforehand.",
   "thinks before {he} speaks or acts",
   "takes {his} time over decisions",
   "never rushes into anything")
_t("Introspective", "introspective", "inward", "Examines own motives and experience.",
   "often thinks about {his} own mistakes",
   "questions {his} own motives",
   "knows {his} own weaknesses well")
_t("Selectively sociable", "quiet", "reserve", "A few close friends rather than many acquaintances.",
   "has a few close friends and wants no more",
   "prefers one good conversation to a crowded room",
   "takes years to call someone a friend")
_t("Quietly confident", "self-assured", "resolve", "Firm convictions, no need to show them.",
   "knows what {he} is good at and does not boast about it",
   "is sure of {himself} without making a show of it",
   "holds firm views but seldom argues about them")
_t("Thoughtful", "thoughtful", "inward", "Considers what words and deeds will lead to.",
   "considers how {his} words will affect others",
   "thinks through the consequences of what {he} does",
   "asks good questions")
_t("Attentive listener", "attentive", "observing", "Listens closely before speaking.",
   "listens more than {he} talks",
   "remembers what people have told {him}",
   "lets others finish before {he} speaks")
_t("Discreet", "discreet", "reserve", "Keeps confidences and avoids gossip.",
   "does not gossip",
   "keeps the secrets {he} is told",
   "never repeats what {he} hears in confidence")
_t("Patient", "patient", "patience", "Content with slow work and long waits.",
   "stays calm when things take a long time",
   "does slow, repetitive work without complaint",
   "rarely loses {his} temper over delays")
_t("Cautious", "cautious", "caution", "Sizes things up before getting involved.",
   "checks for danger before {he} does anything new",
   "avoids risks where {he} can",
   "does not agree to anything before knowing the details")
_t("Focused", "single-minded", "patience", "Concentrates deeply on one thing.",
   "forgets everything else while {he} is working",
   "gives one task {his} full attention until it is done",
   "hates being interrupted")
_t("Measured", "even-tempered", "patience", "Keeps reactions and opinions in proportion.",
   "stays calm in arguments",
   "does not exaggerate, in praise or in blame",
   "keeps {his} temper under control")
_t("Serious-minded", "serious", "serious", "Prefers matters of substance to small talk.",
   "dislikes small talk",
   "would rather discuss important matters than joke",
   "rarely laughs and takes most things seriously")
_t("Observant of motives", "shrewd", "observing", "Sees the gap between words and deeds.",
   "notices when people are lying",
   "distrusts flattery",
   "quickly works out what people want from {him}")
_t("Reservedly affectionate", "undemonstrative", "warmth", "Shows attachment in deeds, not words.",
   "shows {he} cares by helping rather than by saying so",
   "finds it hard to tell people {he} likes them",
   "does favours quietly for those {he} is fond of")
_t("Solitary", "solitary", "alone", "Often prefers own company.",
   "often prefers to be alone",
   "leaves gatherings early",
   "spends most of {his} free time by {himself}")
_t("Unobtrusive", "unassuming", "reserve", "Avoids drawing attention.",
   "avoids drawing attention to {himself}",
   "does not like being thanked in public",
   "stays in the background in company")
_t("Reticent", "tight-lipped", "reserve", "Speaks only with something to say.",
   "says little unless {he} is asked",
   "answers in as few words as possible",
   "speaks only when {he} has something to say")
_t("Socially cautious", "shy", "caution", "Takes time to warm to strangers.",
   "is shy with strangers",
   "takes a long time to relax around new people",
   "feels uneasy among people {he} does not know")
_t("Withdrawn", "withdrawn", "alone", "Retreats from company now and then.",
   "sometimes avoids everyone for days",
   "goes quiet and keeps away when {he} is troubled",
   "turns down invitations more often than {he} accepts them")

# --- Sensing ---------------------------------------------------------------
_t("Practical", "practical", "practical", "Wants what works, here and now.",
   "wants to know what use a thing is before {he} spends time on it",
   "looks for the simplest solution that works",
   "is good at everyday problems")
_t("Realistic", "level-headed", "practical", "Expects what the circumstances allow.",
   "does not expect more than is likely",
   "sees problems as they are",
   "does not believe in grand promises")
_t("Detail-oriented", "meticulous", "detail", "Attends to the small parts of the whole.",
   "spots small mistakes",
   "cares about getting every detail right",
   "checks the small things that others forget")
_t("Methodical", "methodical", "order", "Works step by step in a known order.",
   "works step by step",
   "always does things in the same order",
   "finishes one step before starting the next")
_t("Concrete-minded", "plain", "practical", "Wants examples, not abstractions.",
   "wants clear examples instead of general talk",
   "understands things best by seeing and handling them",
   "has no patience for abstract ideas")
_t("Factual", "matter-of-fact", "evidence", "Values what can be checked.",
   "sticks to the facts",
   "does not repeat rumours",
   "corrects people who get their facts wrong")
_t("Grounded", "down-to-earth", "practical", "Keeps limits and needs in view.",
   "keeps a clear head when others get carried away",
   "has simple needs and knows it",
   "does not let success or flattery change {him}")
_t("Experience-oriented", "seasoned", "evidence", "Trusts what has been lived through.",
   "trusts {his} own experience more than other people's advice",
   "judges people by what they have done",
   "relies on what has worked before")
_t("Present-focused", "carefree", "practical", "Deals with today before tomorrow.",
   "deals with today's problems and does not worry about next year",
   "rarely plans far ahead",
   "does not brood over the past")
_t("Traditional", "traditional", "tradition", "Honours inherited ways.",
   "follows the customs {he} grew up with",
   "wants festivals and rites kept as they always were",
   "respects old ways and the people who keep them")
_t("Reliable", "dependable", "duty", "Does what was promised, every time.",
   "does what {he} promises",
   "can be counted on to turn up and do the work",
   "has never let a friend or employer down without good reason")
_t("Precise", "exact", "detail", "Cares about accuracy and correct execution.",
   "measures and counts exactly",
   "chooses {his} words exactly",
   "does not accept rough guesses")
_t("Procedural", "by-the-book", "order", "Prefers clear instructions and set methods.",
   "follows the rules even when they are slow",
   "wants clear instructions",
   "dislikes it when others skip steps")
_t("Resourceful", "resourceful", "practical", "Makes do, cleverly, with what is at hand.",
   "repairs things that others would throw away",
   "finds a way to manage with very little",
   "is good at solving problems with whatever is at hand")
_t("Thorough", "thorough", "detail", "Checks work carefully and leaves nothing out.",
   "checks {his} work twice",
   "does not stop until a job is properly finished",
   "cleans up and puts everything away afterwards")
_t("Material-minded", "acquisitive", "wealth", "Knows the worth of goods, tools and property.",
   "knows the price of everything",
   "keeps a close eye on {his} money and belongings",
   "likes owning good, solid things")
_t("Craft-conscious", "discerning", "craft", "Respects good workmanship.",
   "admires good workmanship",
   "gets angry about shoddy work",
   "would rather own one well-made thing than ten cheap ones")
_t("Conservative", "conservative", "tradition", "Prefers the tested to the new.",
   "distrusts new ideas",
   "sees no reason to change what works",
   "waits for others to try new things first")
_t("Consistent", "steady", "duty", "Keeps to stable habits and standards.",
   "keeps the same routine every day",
   "behaves the same towards everyone",
   "dislikes surprises and sudden changes")
_t("Observant of behaviour", "watchful", "observing", "Reads gestures, habits and faces.",
   "can tell from people's movements when something is wrong",
   "knows {his} neighbours' habits",
   "notices nervous hands and forced smiles")
_t("Literal-minded", "literal", "evidence", "Takes words at their plain meaning.",
   "takes everything people say literally",
   "often misses jokes and irony",
   "says exactly what {he} means and expects others to do the same")

# --- Intuition -------------------------------------------------------------
_t("Imaginative", "imaginative", "imagination", "Builds scenes and possibilities in the mind.",
   "daydreams a lot",
   "makes up good stories",
   "can picture things that do not exist yet")
_t("Abstract-minded", "intellectual", "theory", "At home among concepts.",
   "enjoys discussing ideas more than practical matters",
   "thinks in general principles",
   "forgets everyday things while thinking about an idea")
_t("Curious", "curious", "curiosity", "Wants to know, about anything.",
   "asks a lot of questions",
   "wants to know how everything works",
   "cannot leave a mystery alone")
_t("Speculative", "speculative", "imagination", "Enjoys guessing ahead of the evidence.",
   "likes guessing at what might be behind things",
   "has a theory about everything that happens in town",
   "often draws conclusions from very little evidence")
_t("Inventive", "inventive", "novelty", "Devises new ways and things.",
   "invents tools and ways of doing things",
   "always has some new project half finished",
   "tries to improve everything {he} uses")
_t("Visionary", "far-sighted", "imagination", "Sees far-off possibilities clearly.",
   "thinks and talks about what the future will bring",
   "makes plans for ten or twenty years ahead",
   "cares more about what could be built than about what is there")
_t("Pattern-seeking", "perceptive", "observing", "Finds connections and recurring themes.",
   "sees connections between events that others think unrelated",
   "notices when the same thing keeps happening",
   "works out the cause of things from small signs")
_t("Conceptual", "deep-thinking", "theory", "Wants the principle beneath the details.",
   "wants to understand why something works, not only how",
   "looks for the principle behind things",
   "explains things well, though often without names and dates")
_t("Unconventional", "unconventional", "novelty", "Questions how things are done.",
   "does things {his} own way, whatever others say",
   "questions customs that everyone else accepts",
   "has habits that {his} neighbours find odd")
_t("Possibility-oriented", "optimistic", "imagination", "Sees what could be in what is.",
   "sees chances where others see problems",
   "always thinks of several ways to do something",
   "believes that most things can be changed")
_t("Idealistic", "idealistic", "ideals", "Driven by how things ought to be.",
   "believes that people can be better than they are",
   "wants a fairer world and says so",
   "is often disappointed when people act selfishly")
_t("Experimental", "experimental", "novelty", "Likes trying things out.",
   "likes trying new ways of doing things",
   "tests ideas {himself} instead of asking",
   "does not mind failing if {he} learns something")
_t("Theoretical", "bookish", "theory", "Loves explanations for their own sake.",
   "likes explaining how and why things happen",
   "knows a lot that has no practical use",
   "enjoys arguing over questions that cannot be settled")
_t("Symbolic-minded", "mystical", "meaning", "Looks for hidden meanings and signs.",
   "believes in omens",
   "pays attention to {his} dreams",
   "sees a deeper meaning in everyday events")
_t("Philosophical", "philosophical", "theory", "Reflects on first questions.",
   "thinks a lot about what makes a good life",
   "likes to talk about the gods, death and justice",
   "accepts bad luck calmly")
_t("Intuitive", "intuitive", "meaning", "Leaps to conclusions, and lands well.",
   "relies on {his} instincts and is usually right",
   "judges people within moments of meeting them",
   "often knows the answer without being able to explain it")
_t("Mentally restless", "restless", "curiosity", "Moves quickly from idea to idea.",
   "gets bored quickly and moves on to something else",
   "works on several ideas at once",
   "loses interest once {he} has understood a thing")
_t("Open-minded", "open-minded", "openness", "Receptive to unfamiliar ideas.",
   "listens to people {he} disagrees with",
   "is interested in foreign customs",
   "changes {his} mind when someone makes a good point")
_t("Grandly ambitious", "ambitious", "ambition", "Dreams on a large scale.",
   "has big plans, most of them too expensive",
   "wants to be remembered after {his} death",
   "dreams of doing something great")
_t("Tolerant of ambiguity", "non-judgemental", "openness", "Can leave a question open.",
   "is comfortable not knowing the answer",
   "sees both sides of most disputes",
   "does not judge before {he} has heard everything")

# --- Thinking --------------------------------------------------------------
_t("Analytical", "analytical", "reason", "Takes problems apart to understand them.",
   "breaks a problem into parts and works through them",
   "looks for the cause before {he} tries a solution",
   "examines things closely before forming an opinion")
_t("Logical", "logical", "reason", "Follows reasons wherever they lead.",
   "is convinced by good reasons, not by emotion",
   "points out when an argument makes no sense",
   "decides with {his} head rather than {his} heart")
_t("Objective", "clear-eyed", "fairness", "Judges apart from personal feeling.",
   "judges fairly even when {he} dislikes someone",
   "keeps {his} feelings out of decisions",
   "can admit that an opponent is right")
_t("Critical", "critical", "skeptic", "Looks for the flaw in claim or plan.",
   "finds the weak point in every plan",
   "rarely praises anyone",
   "points out other people's mistakes")
_t("Principled", "principled", "fairness", "Applies the same standards to all.",
   "has firm rules and does not break them",
   "refuses to do what {he} thinks is wrong, even for money",
   "holds {himself} to the same rules as everyone else")
_t("Decisive", "decisive", "resolve", "Makes hard choices without dithering.",
   "makes decisions quickly and sticks to them",
   "does not hesitate over hard choices",
   "would rather make a wrong decision than none")
_t("Strategic", "calculating", "plan", "Thinks several moves ahead.",
   "plans several steps ahead",
   "gives way on small things to get the big ones",
   "thinks about what others will do before {he} acts")
_t("Independent-minded", "strong-minded", "independence", "Will stand alone on a point.",
   "holds to {his} opinion even when everyone disagrees",
   "does not care what most people think",
   "makes up {his} own mind about everything")
_t("Problem-oriented", "pragmatic", "practical", "Fixes the cause instead of soothing.",
   "offers solutions when people come for sympathy",
   "starts fixing a problem as soon as {he} hears of it",
   "enjoys solving difficult problems")
_t("Skeptical", "skeptical", "skeptic", "Wants proof before belief.",
   "does not believe anything without proof",
   "doubts stories of miracles and bargains",
   "asks for evidence before {he} believes a claim")
_t("Blunt", "blunt", "candour", "Says it plainly, without padding.",
   "tells people the truth without softening it",
   "often offends people by being too direct",
   "says what {he} thinks, even when it hurts")
_t("Efficient", "efficient", "practical", "Wastes neither effort nor means.",
   "hates wasting time",
   "finds the quickest way to do any job",
   "gets annoyed when others work slowly")
_t("Systematic", "systematic", "order", "Arranges work and thought into a system.",
   "organises everything by a system",
   "makes lists and works through them",
   "divides big jobs into small ones")
_t("Exacting", "exacting", "standards", "Demands a lot, of self first.",
   "expects very good work from others and from {himself}",
   "is hard to please",
   "sends work back when it is not good enough")
_t("Detached", "detached", "hardness", "Keeps feelings at a distance.",
   "stays cool when others are upset",
   "does not let other people's troubles get to {him}",
   "seems cold to people who do not know {him}")
_t("Calculating", "shrewd", "plan", "Weighs cost against gain before acting.",
   "weighs what {he} will gain before {he} helps anyone",
   "does favours and expects something in return",
   "works out the cost of everything beforehand")
_t("Argumentative", "argumentative", "candour", "Enjoys a good debate.",
   "argues for the fun of it",
   "contradicts people even on small points",
   "enjoys a good debate and never takes it personally")
_t("Self-disciplined", "self-disciplined", "discipline", "Puts long aims before present wants.",
   "does what {he} has to do, whether {he} likes it or not",
   "gives up comforts to reach {his} goals",
   "does not let {himself} be tempted")
_t("Unsentimental", "unsentimental", "hardness", "Unmoved by appeals to feeling.",
   "does not cling to old things or old times",
   "gets over losses quickly",
   "is not moved by tears")
_t("Impartial", "even-handed", "fairness", "Same measure for friend and stranger.",
   "treats friends and strangers alike when there is a dispute",
   "is often asked to settle quarrels because {he} takes no side",
   "cannot be bribed or flattered")
_t("Candid", "frank", "candour", "Honest even when it stings.",
   "tells the truth even when a lie would be easier",
   "admits {his} mistakes openly",
   "gives an honest opinion when asked for one")
_t("Technically minded", "mechanically minded", "craft", "Likes to know how things work.",
   "likes taking things apart to see how they work",
   "understands tools and mechanisms quickly",
   "is good at repairing locks, wheels and hinges")

# --- Feeling ---------------------------------------------------------------
_t("Empathetic", "empathetic", "care", "Feels with other people.",
   "notices when someone is sad",
   "understands how others feel",
   "suffers along when {his} friends are unhappy")
_t("Compassionate", "compassionate", "care", "Moved by others' hardship.",
   "helps people in need, even strangers",
   "cannot ignore someone who is suffering",
   "gives food or coin to beggars")
_t("Considerate", "considerate", "care", "Keeps others' needs in mind.",
   "thinks of what others need before they ask",
   "remembers people's likes and troubles",
   "takes care not to be a burden to anyone")
_t("Loyal", "loyal", "loyalty", "Stands by friends and commitments.",
   "stands by {his} friends when they are in trouble",
   "defends {his} friends against any criticism",
   "never abandons someone {he} has promised to help")
_t("Tactful", "tactful", "harmony", "Says hard things gently.",
   "knows how to give bad news gently",
   "avoids subjects that upset people",
   "can criticise someone without hurting them")
_t("Harmony-seeking", "peaceable", "harmony", "Wants people to get along.",
   "avoids quarrels",
   "gives in rather than argue",
   "feels bad when people around {him} are fighting")
_t("Values-driven", "steadfast", "ideals", "Guided by personal convictions.",
   "follows {his} conscience, even at a cost",
   "asks whether something is right before {he} asks what it pays",
   "will not work for people {he} thinks are wicked")
_t("Supportive", "encouraging", "care", "Helps others on and up.",
   "helps others to succeed",
   "encourages people who doubt themselves",
   "offers help without being asked")
_t("Sensitive", "sensitive", "care", "Picks up moods and tensions.",
   "is easily hurt by harsh words",
   "senses when there is tension between people",
   "takes criticism to heart")
_t("Devoted", "devoted", "loyalty", "Puts people and bonds first.",
   "puts the people {he} loves before everything else",
   "spends much of {his} time looking after family and friends",
   "keeps every promise made to a friend")
_t("Diplomatic", "diplomatic", "harmony", "Settles disputes without burning bridges.",
   "finds compromises that both sides can accept",
   "stays polite even with people {he} dislikes",
   "can talk angry people into calming down")
_t("Nurturing", "nurturing", "care", "Looks after others and helps them grow.",
   "looks after anyone who is young, sick or lost",
   "makes sure that everyone has eaten",
   "likes teaching and caring for others")
_t("Forgiving", "forgiving", "forgiveness", "Gives second chances.",
   "does not hold grudges",
   "gives people a second chance",
   "forgives as soon as someone apologises")
_t("Inclusive", "welcoming", "company", "Makes sure nobody is left out.",
   "makes sure that nobody is left out",
   "welcomes newcomers and shows them around",
   "invites people others ignore")
_t("Protective", "protective", "loyalty", "Stands up for those in their care.",
   "defends the people {he} cares about fiercely",
   "worries about the safety of {his} family and friends",
   "steps in when someone weaker is bullied")
_t("Encouraging", "heartening", "warmth", "Notices effort and says so.",
   "praises people for trying, not only for succeeding",
   "notices good work and says so",
   "gives others confidence")
_t("Trusting", "trusting", "trust", "Gives the benefit of the doubt.",
   "believes the best of people",
   "rarely suspects anyone of lying",
   "gives people the benefit of the doubt")
_t("Peacemaking", "conciliatory", "harmony", "Steps in to end quarrels.",
   "steps in to end quarrels",
   "has reconciled several people who were not speaking",
   "tries to get enemies to talk to each other")
_t("Altruistic", "selfless", "care", "Gives at own expense.",
   "gives away more than {he} can afford",
   "helps others even when it harms {him}",
   "puts other people's needs before {his} own")
_t("Humane", "humane", "ideals", "Insists on dignity and decent treatment.",
   "insists that everyone is treated decently, even criminals",
   "gets angry when the weak are mistreated",
   "treats beggars and nobles with the same respect")
_t("Consensus-oriented", "fair-minded", "harmony", "Wants everyone to agree to a decision.",
   "asks everyone's opinion before a decision is made",
   "wants everyone to agree before {he} goes ahead",
   "makes sure that quiet people are heard")
_t("Sentimental", "sentimental", "sentiment", "Holds memories and keepsakes dear.",
   "keeps old letters and gifts",
   "gets tearful over old songs and memories",
   "finds it hard to throw anything away")
_t("Confrontational", "combative", "candour", "Meets disagreement head on.",
   "picks a fight rather than let a matter rest",
   "confronts people who have wronged {him} at once",
   "does not back down in a quarrel")

# --- Judging ---------------------------------------------------------------
_t("Organised", "organised", "order", "Keeps tasks and things arranged.",
   "keeps {his} home and {his} work in good order",
   "plans {his} week in advance",
   "always knows where everything is")
_t("Disciplined", "disciplined", "discipline", "Keeps to standards and follows through.",
   "works hard every day, tired or not",
   "keeps to strict habits",
   "finishes what {he} starts")
_t("Goal-oriented", "purposeful", "ambition", "Arranges life around an aim.",
   "sets {himself} clear goals and works towards them",
   "knows what {he} wants to achieve this year",
   "does not waste time on things that do not help {him} forward")
_t("Orderly", "orderly", "order", "Likes things tidy and in their place.",
   "cannot stand a mess",
   "keeps everything clean and in its place",
   "tidies up after other people")
_t("Closure-seeking", "resolute", "resolve", "Wants open matters settled.",
   "wants every question settled quickly",
   "cannot leave a job half done",
   "gets nervous while a decision is still open")
_t("Punctual", "punctual", "duty", "Keeps to agreed times.",
   "is always on time and expects the same of others",
   "never misses an appointment",
   "finishes work before it is due")
_t("Dutiful", "dutiful", "duty", "Takes obligations seriously.",
   "takes {his} duties seriously",
   "puts work before pleasure",
   "takes the blame when something {he} is responsible for goes wrong")
_t("Prepared", "well-prepared", "plan", "Foresees needs and lays in supplies.",
   "plans for things going wrong",
   "stocks up well before winter",
   "always has a second plan")
_t("Conventional", "conventional", "tradition", "Respects accepted ways and forms.",
   "cares what the neighbours think",
   "behaves the way people expect",
   "likes good manners and proper dress")
_t("Decisive under pressure", "cool-headed", "resolve", "Takes charge when things go wrong.",
   "stays calm in an emergency and takes charge",
   "thinks clearly when others panic",
   "gives clear orders when something goes wrong")
_t("Persistent", "tenacious", "discipline", "Keeps going despite obstacles.",
   "does not give up, however long it takes",
   "keeps trying after others have stopped",
   "is not discouraged by failure")
_t("Authoritative", "commanding", "drive", "At ease giving directions.",
   "likes to be in charge",
   "gives orders and expects them to be followed",
   "takes over when a group has no leader")

# --- Perceiving ------------------------------------------------------------
_t("Adaptable", "adaptable", "looseness", "Adjusts readily to change.",
   "copes well with sudden changes",
   "settles in quickly anywhere",
   "adjusts when things do not go as planned")
_t("Flexible", "flexible", "looseness", "Happy to change plans and approach.",
   "changes {his} plans without fuss",
   "is easy to make arrangements with",
   "is happy to do things another way")
_t("Spontaneous", "spontaneous", "impulse", "Acts on the moment.",
   "decides things on the spur of the moment",
   "drops everything when something interesting comes up",
   "makes sudden trips and visits without warning")
_t("Exploratory", "inquisitive", "curiosity", "Looks into every alternative.",
   "likes finding new places and new ways of doing things",
   "looks at every option before choosing",
   "wanders off to explore whenever {he} can")
_t("Improvisational", "quick-witted", "impulse", "Makes it up well as things go along.",
   "rarely plans and makes things up as {he} goes along",
   "talks {his} way out of trouble",
   "finds a quick solution when something goes wrong")
_t("Opportunistic", "opportunistic", "opportunity", "Spots chances and takes them.",
   "grabs a good chance when {he} sees one",
   "takes advantage of other people's mistakes",
   "is always looking for a bargain or an opening")
_t("Open-ended", "unhurried", "openness", "Lets things unfold without forcing an end.",
   "leaves decisions open as long as {he} can",
   "does not mind not knowing how things will turn out",
   "starts things without a clear end in mind")
_t("Adventurous", "adventurous", "boldness", "Welcomes risk and the unknown.",
   "takes risks that others would not",
   "longs for travel and danger",
   "is drawn to anything new and risky")
_t("Relaxed", "relaxed", "looseness", "Unbothered by change and loose ends.",
   "does not worry much",
   "takes things as they come",
   "never hurries, even when {he} is late")
_t("Versatile", "versatile", "curiosity", "Turns a hand to many things.",
   "has learned several trades and is decent at all of them",
   "can help with almost any kind of work",
   "picks up new skills quickly")
_t("Reactive", "quick", "impulse", "Quick to respond to what happens.",
   "reacts quickly when something happens",
   "loses {his} temper quickly and calms down just as fast",
   "answers before others have finished speaking")
_t("Indecisive", "wavering", "doubt", "Finds choosing hard.",
   "finds it hard to make decisions",
   "changes {his} mind again and again",
   "asks everyone for advice and is still unsure")
_t("Unstructured", "untidy", "looseness", "Lives without a fixed system.",
   "is untidy and often mislays things",
   "eats, sleeps and works at no fixed times",
   "has no system for anything")
_t("Procrastinating", "dilatory", "doubt", "Leaves things until they press.",
   "puts off unpleasant jobs",
   "starts work only when it is nearly too late",
   "has a long list of things {he} means to do")

# --- Alignment -------------------------------------------------------------
# What the letters do not say: whether someone is wicked or kind, and what
# they think of rules. Drawn before all other traits (ALIGNMENT_POOLS).
_t("Cruel", "cruel", "evil", "Enjoys hurting others.",
   "enjoys hurting people who cannot defend themselves", "torments animals and weaker people for fun",
   "laughs at other people's pain")
_t("Greedy", "greedy", "evil", "Wants more, whoever pays for it.",
   "cheats anyone, even friends, when there is money in it", "takes what is not {his} when nobody is looking",
   "never has enough money and does not care whom {he} ruins to get more")
_t("Deceitful", "deceitful", "evil", "Lies easily and often.",
   "lies whenever it helps {him}", "tells everyone a different story and plays them off against each other",
   "pretends to be a friend to people {he} is robbing or using")
_t("Vengeful", "vengeful", "evil", "Never lets a wrong go unpaid.",
   "takes revenge for the smallest insult", "keeps a list of enemies and waits for a chance to ruin them",
   "has hurt people badly for crossing {him}")
_t("Domineering", "domineering", "evil", "Wants others under control.",
   "bullies people until they do what {he} wants", "wants to control everyone around {him}",
   "punishes anyone who contradicts {him}")
_t("Spiteful", "spiteful", "evil", "Enjoys spoiling things for others.",
   "spreads lies about people {he} dislikes", "spoils other people's happiness out of spite",
   "is pleased when others fail and helps them to")
_t("Ruthless", "ruthless", "evil", "Stops at nothing.",
   "would kill to get what {he} wants, if {he} could get away with it",
   "does not care who gets hurt as long as {he} wins", "lets nothing and nobody stand in {his} way")
_t("Selfish", "selfish", "evil", "Cares only about own gain.",
   "helps nobody unless {he} gains by it", "thinks only of {himself}, even when others are in danger",
   "uses people and drops them when they are no longer useful")
_t("Envious", "envious", "evil", "Cannot bear others to have more.",
   "cannot bear it when others have more, and tries to take it from them",
   "damages what {he} cannot have", "hates people who are more successful and works against them")
_t("Treacherous", "treacherous", "evil", "Betrays those who trust.",
   "betrays people who trust {him} when it pays", "sells other people's secrets",
   "has let others take the punishment for things {he} did")
_t("Threatening", "threatening", "evil", "Rules by fear.",
   "threatens people to get {his} way", "makes sure that others are afraid of {him}",
   "carries a knife and lets people see it")
_t("Callous", "heartless", "evil", "Feels nothing for others.",
   "feels no pity for anyone", "watches others suffer and does nothing",
   "does not see why anyone else's pain should matter to {him}")

_t("Kind-hearted", "kind-hearted", "good", "Wishes others well and shows it.",
   "is kind to everyone, also to people others look down on", "cannot bring {himself} to hurt anyone on purpose",
   "goes out of {his} way to do people a good turn")
_t("Generous", "generous", "good", "Shares gladly.",
   "shares what {he} has with anyone who has less", "lends money and often does not ask for it back",
   "always has food for a hungry guest")
_t("Honest", "honest", "good", "Does not lie or cheat.",
   "does not lie or cheat, even when it would help {him}", "gives back what {he} finds",
   "owns up to {his} mistakes instead of blaming others")
_t("Merciful", "merciful", "good", "Spares and forgives.",
   "would rather forgive an enemy than punish one", "speaks up for people who have done wrong and regret it",
   "does not kick anyone who is already down")
_t("Courageous", "courageous", "good", "Takes risks to protect others.",
   "would risk {his} life for a stranger", "stands up to bullies, even stronger ones",
   "does not look away when someone is being wronged")
_t("Helpful", "helpful", "good", "Lends a hand where it is needed.",
   "helps {his} neighbours whenever they need it", "gives up {his} free time to help others",
   "is the person people turn to when they are in trouble")
_t("Just", "just", "good", "Wants right done to everyone.",
   "speaks out when someone is treated unfairly", "wants the poor to have the same rights as the rich",
   "takes the side of the person who was wronged, whoever it is")

_t("Law-abiding", "law-abiding", "law", "Obeys the law.",
   "obeys the law, even when nobody would notice", "pays {his} taxes in full and expects others to",
   "reports crimes to the watch")
_t("Honourable", "honourable", "law", "Keeps a given word.",
   "never breaks {his} word", "pays every debt, however long it takes",
   "keeps to what was agreed, even when it turns out badly for {him}")
_t("Respectful of authority", "respectful", "law", "Accepts rank and office.",
   "respects the town's leaders and does what they say", "believes that everyone has a place and a duty",
   "thinks a town needs firm rules and people who enforce them")
_t("Strict", "strict", "law", "Wants rules kept.",
   "wants rules to be kept without exceptions", "disapproves of people who live without order",
   "tells people off when they break a rule")
_t("Legalistic", "unforgiving", "law", "Uses the law as a weapon.",
   "uses the law to ruin people who are in {his} way", "stays within the law and takes every advantage it allows",
   "writes contracts that others regret signing")
_t("Authoritarian", "tyrannical", "law", "Wants obedience from those below.",
   "obeys those above {him} and is merciless to those below", "demands obedience and punishes every failure",
   "believes that the strong should rule and the weak should serve")
_t("Keeps to the letter", "cold", "law", "Keeps a bargain, never its spirit.",
   "keeps {his} bargains to the letter, and only to the letter", "holds people to their debts without mercy",
   "never breaks a promise, but makes sure that it costs the other side more")

_t("Free-spirited", "free-spirited", "chaos", "Will not be tied down.",
   "does not let anyone tell {him} how to live", "would rather be free than safe or rich",
   "does what feels right and not what is expected")
_t("Rebellious", "rebellious", "chaos", "Distrusts authority.",
   "distrusts anyone in power", "refuses to obey orders {he} thinks are stupid",
   "argues with the watch and with officials on principle")
_t("Rule-breaking", "wilful", "chaos", "Ignores rules that seem pointless.",
   "ignores rules that make no sense to {him}", "does not mind breaking a small law",
   "forgets about rules as soon as they get in the way")
_t("Lawless", "lawless", "chaos", "Respects no law at all.",
   "breaks any law {he} thinks {he} can get away with breaking", "has no respect for laws, oaths or property",
   "thinks that rules are for fools")
_t("Violent", "violent", "chaos", "Quick to hurt people.",
   "gets violent when {he} does not get {his} way", "starts fights and does not stop when the other is beaten",
   "has a savage temper that frightens even {his} friends")


def _slant(slug, name, adjective, definition, *phrases):
    return slug, Trait(slug, name, adjective, TRAITS[slug].family, definition, phrases)


# How an evil person has some traits that sound kind.
EVIL_SLANTS = dict((
    _slant("considerate", "Considerate when it pays", "obliging", "Is attentive to people who are useful.",
           "is considerate to people who can be useful and ignores everyone else",
           "remembers what people like, and uses it to win them over",
           "does people small favours so that they do not suspect {him}"),
    _slant("tactful", "Smooth-tongued", "smooth-tongued", "Flatters to get what is wanted.",
           "flatters people to get what {he} wants", "hides {his} contempt behind good manners",
           "knows what people want to hear and tells them that"),
    _slant("harmony-seeking", "Avoids open conflict", "sly", "Never attacks openly.",
           "avoids open quarrels and strikes when nobody is watching", "agrees with people to their faces and works against them later",
           "lets others do the fighting for {him}"),
    _slant("supportive", "Helps for a price", "manipulative", "Helps so that others are in debt.",
           "helps people so that they owe {him} something", "offers help and later demands a high price for it",
           "makes others depend on {him}"),
    _slant("sensitive", "Easily offended", "touchy", "Takes offence and remembers it.",
           "takes offence easily and never forgets it", "cannot take a joke at {his} expense",
           "sees insults where none were meant"),
    _slant("devoted", "Devoted to a few", "possessive", "Loves a few people and nobody else.",
           "would do anything for the few people {he} loves and nothing for anyone else",
           "is jealous of anyone who gets close to {his} friends", "treats the people {he} loves as {his} property"),
    _slant("loyal", "Loyal to a few", "clannish", "Stands by own friends only.",
           "stands by a few friends and cares about nobody else", "covers up the crimes of {his} friends",
           "goes after anyone who harms one of {his} friends"),
    _slant("protective", "Protective of own people", "territorial", "Defends own people with any means.",
           "protects {his} own people and does not care what happens to others",
           "hurts anyone who comes too close to {his} family or friends", "guards what is {his} with threats"),
    _slant("diplomatic", "Scheming", "scheming", "Plays people off against each other.",
           "makes deals with both sides of a quarrel and cheats both", "stays polite while {he} plans someone's downfall",
           "talks enemies into fighting each other"),
    _slant("encouraging", "Flattering", "flattering", "Praises with a purpose.",
           "praises people when {he} wants something from them", "encourages others to do foolish things and watches",
           "talks others into taking the risks for {him}"),
    _slant("approachable", "Friendly on the surface", "pleasant", "Seems harmless at first.",
           "is friendly at first, until people trust {him}", "seems harmless to people who do not know {him}",
           "listens to people's troubles to find out their weaknesses"),
    _slant("collaborative", "Finds accomplices", "conspiratorial", "Likes to have partners in wrongdoing.",
           "looks for accomplices and cheats them of their share", "works with others as long as it pays",
           "lets others do the work and takes the profit"),
    _slant("discreet", "Collects secrets", "secretive", "Keeps secrets for later use.",
           "collects other people's secrets to use against them", "never says what {he} knows until it is worth something",
           "keeps quiet about crimes, for a price"),
    _slant("observant-of-motives", "Finds weaknesses", "shrewd", "Sees where people can be hurt.",
           "quickly finds out what people are afraid of", "knows who can be bribed and who can be frightened",
           "sees what people want and uses it against them"),
    _slant("persuasive", "Manipulative", "manipulative", "Talks people into harm.",
           "talks people into things that harm them", "gets others to do {his} dirty work",
           "convinces people that they need {him}"),
    _slant("dutiful", "Dutiful when watched", "dutiful", "Does a duty only when someone looks.",
           "does {his} duty only when someone is watching", "blames others when {his} own work goes wrong",
           "uses {his} duties as an excuse for hurting people"),
))

# How a good person has some traits that sound harsh or self-serving.
GOOD_SLANTS = dict((
    _slant("critical", "Critical, to help", "honest", "Points out mistakes so that others learn.",
           "points out mistakes so that others can learn from them", "criticises people in private and never to shame them",
           "warns people before they make a bad mistake"),
    _slant("blunt", "Plain-spoken", "plain-spoken", "Tells the truth because people deserve it.",
           "tells people the truth because {he} thinks they deserve it", "speaks plainly, and stays to help afterwards",
           "says openly when someone is being treated badly"),
    _slant("competitive", "A good sport", "sporting", "Likes to win, fairly.",
           "likes to win, but congratulates whoever beats {him}", "plays fair and lets beginners win now and then",
           "works hard to be the best and helps rivals who fall behind"),
    _slant("detached", "Calm when needed", "calm", "Stays calm so as to be of use.",
           "stays calm when others are upset, so that {he} can help", "keeps {his} own worries to {himself} so as not to burden others",
           "can listen to terrible stories without turning away"),
    _slant("argumentative", "Speaks up for others", "outspoken", "Argues on behalf of others.",
           "argues on behalf of people who do not dare to speak", "does not let a cruel remark pass",
           "debates with anyone about what is fair"),
    _slant("exacting", "A demanding teacher", "demanding", "Expects much and helps people reach it.",
           "expects a lot of people and helps them to manage it", "asks more of {himself} than of anyone else",
           "teaches patiently until the work is right"),
    _slant("persuasive", "Persuasive for good causes", "persuasive", "Talks people into doing good.",
           "talks people into helping each other", "gets even misers to give something to the poor",
           "uses {his} way with words to settle quarrels"),
    _slant("authoritative", "A caring leader", "commanding", "Leads and looks after people.",
           "takes charge when people need help", "leads from the front and eats last",
           "gives orders, but asks how people are first"),
    _slant("strategic", "Plans for others' safety", "prudent", "Thinks ahead so that nobody is hurt.",
           "thinks ahead so that nobody gets hurt", "plans how to help people without embarrassing them",
           "gives way on small things to keep the peace"),
    _slant("material-minded", "Thrifty, to give", "thrifty", "Careful with money so as to share it.",
           "is careful with money so that there is something to give", "buys from neighbours who need the trade",
           "knows the price of everything and never charges a poor person in full"),
    _slant("observant-of-motives", "Sees who needs help", "perceptive", "Notices trouble people hide.",
           "notices when people are in trouble and too proud to say so", "can tell when a child is afraid of someone",
           "sees through liars, but first asks why they lie"),
    _slant("well-connected", "Brings people together", "well-connected", "Finds the right person to help.",
           "finds work for people who have none, through the many people {he} knows",
           "knows who can help with what, and brings people together", "asks friends for favours on behalf of others"),
    _slant("adventurous", "Brave", "brave", "Takes risks for a good reason.",
           "takes dangerous journeys when someone needs help", "goes first when a place may be dangerous",
           "longs for adventure, but not at other people's expense"),
    _slant("independent-minded", "Follows own conscience", "strong-minded", "Does right even when alone.",
           "does what {he} thinks is right, even when everyone is against it", "defends unpopular people",
           "does not join in when others mock someone"),
))


# --- The pools -------------------------------------------------------------
def _pool(core, secondary, contradictory):
    split = lambda text: tuple(name.strip().lower().replace(" ", "-") for name in text.split(","))
    return {"core": split(core), "secondary": split(secondary), "contradictory": split(contradictory)}


POOLS = {
    "E": _pool(
        "Sociable, Outgoing, Expressive, Talkative, Assertive, Energetic, Approachable, Demonstrative, "
        "Collaborative, Initiative-taking",
        "Gregarious, Persuasive, Charismatic, Enthusiastic, Unguarded, Socially adventurous, Playful, Competitive, "
        "Informal, Group-oriented, Quick to trust, Opinionated, Well-connected, Action-oriented",
        "Reserved, Private, Solitary, Reticent, Socially cautious, Reflective, Withdrawn, Self-contained"),
    "I": _pool(
        "Reserved, Reflective, Observant, Independent, Self-contained, Private, Deliberate, Introspective, "
        "Selectively sociable, Quietly confident",
        "Thoughtful, Attentive listener, Discreet, Patient, Cautious, Focused, Measured, Serious-minded, "
        "Observant of motives, Reservedly affectionate, Solitary, Unobtrusive, Reticent, Socially cautious",
        "Outgoing, Gregarious, Talkative, Demonstrative, Attention-seeking, Socially adventurous, Expressive, "
        "Group-oriented, Persuasive"),
    "S": _pool(
        "Practical, Observant, Realistic, Detail-oriented, Methodical, Concrete-minded, Factual, Grounded, "
        "Experience-oriented, Present-focused",
        "Traditional, Reliable, Precise, Patient, Procedural, Resourceful, Cautious, Thorough, Material-minded, "
        "Craft-conscious, Conservative, Consistent, Observant of behaviour",
        "Imaginative, Speculative, Abstract-minded, Visionary, Unconventional, Theoretical, Symbolic-minded, "
        "Possibility-oriented, Grandly ambitious"),
    "N": _pool(
        "Imaginative, Abstract-minded, Curious, Speculative, Inventive, Visionary, Pattern-seeking, Conceptual, "
        "Unconventional, Possibility-oriented",
        "Idealistic, Experimental, Theoretical, Symbolic-minded, Strategic, Philosophical, Intuitive, "
        "Mentally restless, Open-minded, Grandly ambitious, Tolerant of ambiguity",
        "Practical, Literal-minded, Detail-oriented, Traditional, Factual, Procedural, Present-focused, Conservative"),
    "T": _pool(
        "Analytical, Logical, Objective, Critical, Principled, Decisive, Strategic, Independent-minded, "
        "Problem-oriented",
        "Skeptical, Blunt, Competitive, Efficient, Systematic, Exacting, Detached, Calculating, Argumentative, "
        "Self-disciplined, Unsentimental, Impartial, Candid, Technically minded",
        "Empathetic, Compassionate, Harmony-seeking, Tactful, Demonstrative, Sentimental, Consensus-oriented, "
        "Loyal, Protective"),
    "F": _pool(
        "Empathetic, Compassionate, Considerate, Loyal, Tactful, Harmony-seeking, Values-driven, Supportive, "
        "Sensitive, Devoted",
        "Diplomatic, Nurturing, Forgiving, Inclusive, Protective, Idealistic, Collaborative, Demonstrative, "
        "Encouraging, Trusting, Peacemaking, Altruistic, Humane, Consensus-oriented, Sentimental",
        "Analytical, Detached, Blunt, Skeptical, Competitive, Unsentimental, Confrontational, Calculating"),
    "J": _pool(
        "Organised, Disciplined, Decisive, Methodical, Reliable, Goal-oriented, Deliberate, Orderly, Closure-seeking",
        "Punctual, Thorough, Dutiful, Prepared, Consistent, Systematic, Conventional, Decisive under pressure, "
        "Persistent, Authoritative",
        "Spontaneous, Improvisational, Flexible, Exploratory, Indecisive, Unstructured, Adventurous, Procrastinating"),
    "P": _pool(
        "Adaptable, Flexible, Spontaneous, Exploratory, Open-minded, Improvisational, Curious, Experimental, "
        "Opportunistic, Open-ended",
        "Adventurous, Resourceful, Relaxed, Unconventional, Playful, Versatile, Independent-minded, Informal, "
        "Reactive, Unstructured, Procrastinating",
        "Organised, Methodical, Disciplined, Decisive, Prepared, Conventional, Punctual, Closure-seeking"),
}

# The traits of alignment: how many of each, and which (an evil person's way
# with law or chaos is its own). {"good" | "evil" | law and evil}: slugs.
ALIGNMENT_POOLS = {
    "evil": ("cruel", "greedy", "deceitful", "vengeful", "domineering", "spiteful", "ruthless", "selfish",
             "envious", "treacherous", "threatening", "callous"),
    "good": ("kind-hearted", "generous", "honest", "merciful", "courageous", "helpful", "just"),
    "lawful": ("law-abiding", "honourable", "respectful-of-authority", "strict"),
    "chaotic": ("free-spirited", "rebellious", "rule-breaking"),
    "lawful evil": ("legalistic", "authoritarian", "keeps-to-the-letter"),
    "chaotic evil": ("lawless", "violent", "rebellious"),
}
ALIGNMENT_COUNT = {"evil": 2, "good": 2}  # otherwise one

# The other meaning some traits have for an alignment. As contradictions evil
# people keep these in their plain meaning: there is someone they are good to.
SLANTS = {"evil": EVIL_SLANTS, "good": GOOD_SLANTS}
EVIL_REDEEMING = {"loyal", "protective", "devoted"}

# Traits nobody of an alignment has, not even as a contradiction.
NEVER = {
    "evil": {"empathetic", "compassionate", "altruistic", "humane", "forgiving", "idealistic", "nurturing",
             "inclusive", "peacemaking", "trusting", "quick-to-trust", "values-driven", "principled", "impartial",
             "objective", "consensus-oriented"},
    "good": {"calculating", "opportunistic"},
    "lawful": {"unconventional", "unstructured"},
    "chaotic": {"procedural", "conventional", "dutiful"},
}

# --- What goes together ----------------------------------------------------
# Families that do not go together among a person's own (core and secondary)
# traits; only a trait from a contradictory pool may cross them.
OPPOSED_FAMILIES = {frozenset(pair) for pair in (
    ("company", "alone"), ("talk", "reserve"), ("boldness", "caution"), ("skeptic", "trust"),
    ("novelty", "tradition"), ("order", "looseness"), ("plan", "impulse"), ("plan", "looseness"),
    ("drive", "doubt"), ("resolve", "doubt"), ("duty", "doubt"), ("discipline", "doubt"),
    ("care", "hardness"), ("serious", "play"), ("order", "impulse"), ("tradition", "impulse"),
    ("patience", "impulse"), ("caution", "impulse"), ("caution", "trust"), ("candour", "harmony"),
    ("hardness", "sentiment"), ("tradition", "boldness"), ("detail", "looseness"), ("duty", "looseness"),
    ("patience", "boldness"),
)}

# Direct opposites, never together, not even as a contradiction.
ANTONYMS = {frozenset(pair) for pair in (
    ("sociable", "solitary"), ("gregarious", "solitary"), ("group-oriented", "solitary"),
    ("sociable", "withdrawn"), ("gregarious", "withdrawn"), ("talkative", "reticent"), ("unguarded", "reticent"),
    ("unguarded", "reserved"), ("unguarded", "private"), ("outgoing", "socially-cautious"),
    ("socially-adventurous", "socially-cautious"), ("quick-to-trust", "socially-cautious"),
    ("expressive", "reserved"), ("expressive", "private"), ("expressive", "reticent"),
    ("demonstrative", "reserved"), ("demonstrative", "reservedly-affectionate"), ("demonstrative", "measured"),
    ("demonstrative", "detached"), ("expressive", "reservedly-affectionate"), ("expressive", "measured"),
    ("attention-seeking", "unobtrusive"), ("quick-to-trust", "observant-of-motives"), ("outgoing", "solitary"),
    ("gregarious", "selectively-sociable"), ("persuasive", "reticent"),
    ("practical", "abstract-minded"), ("practical", "theoretical"), ("literal-minded", "symbolic-minded"),
    ("literal-minded", "imaginative"), ("factual", "speculative"), ("concrete-minded", "abstract-minded"),
    ("present-focused", "visionary"), ("traditional", "unconventional"), ("conservative", "unconventional"),
    ("conservative", "experimental"), ("conservative", "inventive"), ("conventional", "unconventional"),
    ("procedural", "unconventional"), ("procedural", "improvisational"), ("traditional", "experimental"),
    ("open-minded", "conservative"), ("factual", "intuitive"),
    ("realistic", "grandly-ambitious"), ("consistent", "unconventional"),
    ("skeptical", "trusting"), ("skeptical", "quick-to-trust"), ("calculating", "trusting"),
    ("calculating", "quick-to-trust"), ("blunt", "tactful"), ("candid", "tactful"), ("blunt", "diplomatic"),
    ("detached", "empathetic"), ("detached", "sensitive"), ("detached", "devoted"), ("detached", "nurturing"),
    ("unsentimental", "sentimental"), ("argumentative", "harmony-seeking"), ("confrontational", "harmony-seeking"),
    ("confrontational", "peacemaking"), ("confrontational", "tactful"), ("confrontational", "diplomatic"),
    ("impartial", "loyal"), ("objective", "loyal"), ("calculating", "altruistic"),
    ("decisive", "indecisive"), ("decisive-under-pressure", "indecisive"), ("quietly-confident", "indecisive"),
    ("closure-seeking", "open-ended"), ("closure-seeking", "exploratory"), ("closure-seeking", "procrastinating"),
    ("organised", "unstructured"), ("orderly", "unstructured"), ("systematic", "unstructured"),
    ("methodical", "unstructured"), ("methodical", "improvisational"), ("punctual", "procrastinating"),
    ("punctual", "unstructured"), ("deliberate", "spontaneous"), ("prepared", "procrastinating"),
    ("prepared", "improvisational"), ("disciplined", "procrastinating"), ("self-disciplined", "procrastinating"),
    ("dutiful", "procrastinating"), ("reliable", "procrastinating"), ("consistent", "spontaneous"),
    ("consistent", "flexible"), ("consistent", "adventurous"), ("efficient", "procrastinating"),
    ("cautious", "adventurous"), ("tolerant-of-ambiguity", "closure-seeking"), ("relaxed", "punctual"),
    ("spontaneous", "prepared"), ("flexible", "closure-seeking"), ("decisive", "tolerant-of-ambiguity"),
    ("action-oriented", "procrastinating"), ("initiative-taking", "procrastinating"), ("talkative", "unobtrusive"),
    ("serious-minded", "attention-seeking"), ("discreet", "talkative"), ("discreet", "unguarded"),
    ("conventional", "improvisational"), ("unobtrusive", "outgoing"), ("assertive", "indecisive"),
    ("calculating", "spontaneous"), ("mentally-restless", "focused"), ("patient", "spontaneous"),
    # Alignment against temperament.
    ("deceitful", "candid"), ("deceitful", "blunt"), ("deceitful", "literal-minded"), ("deceitful", "unguarded"),
    ("treacherous", "loyal"), ("treacherous", "reliable"), ("treacherous", "devoted"),
    ("treacherous", "protective"), ("selfish", "loyal"), ("selfish", "devoted"), ("selfish", "protective"),
    ("selfish", "group-oriented"), ("callous", "devoted"), ("callous", "loyal"), ("callous", "protective"),
    ("callous", "sentimental"), ("cruel", "sentimental"), ("cruel", "encouraging"), ("greedy", "grounded"),
    ("domineering", "unobtrusive"), ("domineering", "socially-cautious"), ("domineering", "harmony-seeking"),
    ("threatening", "unobtrusive"), ("threatening", "socially-cautious"), ("threatening", "harmony-seeking"),
    ("threatening", "approachable"), ("threatening", "tactful"), ("vengeful", "relaxed"),
    ("envious", "self-contained"), ("envious", "grounded"), ("violent", "measured"), ("violent", "patient"),
    ("violent", "cautious"), ("violent", "harmony-seeking"), ("violent", "tactful"), ("violent", "self-contained"),
    ("violent", "relaxed"), ("violent", "approachable"), ("violent", "deliberate"), ("violent", "diplomatic"),
    ("lawless", "disciplined"), ("rebellious", "traditional"), ("rebellious", "conservative"),
    ("rebellious", "harmony-seeking"), ("strict", "flexible"), ("strict", "informal"), ("strict", "relaxed"),
    ("respectful-of-authority", "independent-minded"), ("respectful-of-authority", "informal"),
    ("kind-hearted", "detached"), ("kind-hearted", "confrontational"), ("kind-hearted", "blunt"),
    ("helpful", "detached"), ("generous", "material-minded"), ("merciful", "unsentimental"),
    ("merciful", "confrontational"), ("courageous", "cautious"), ("courageous", "harmony-seeking"),
    ("just", "detached"), ("authoritarian", "rebellious"), ("cruel", "approachable"),
)}

# --- Background ------------------------------------------------------------
# How facts about the person shift the chance of a trait: {fact: {trait or
# family: factor}}. A fact is (kind, value), see engine/character_description.
# A family counts for all its traits. Keys of traits win over nothing: both
# factors multiply, and the product is kept within limits there.
BACKGROUND = {
    ("race", "dwarf"): {"tradition": 1.7, "craft": 2, "loyalty": 1.5, "persistent": 1.6, "adventurous": 0.7},
    ("race", "elf"): {"patience": 1.7, "theory": 1.4, "sentiment": 1.5, "open-ended": 1.5, "punctual": 0.6},
    ("race", "gnome"): {"novelty": 1.8, "play": 2, "curiosity": 1.7, "craft": 1.4, "serious": 0.5},
    ("race", "half-elf"): {"diplomatic": 1.8, "adaptable": 1.6, "independence": 1.5, "openness": 1.4},
    ("race", "half-orc"): {"drive": 1.4, "candour": 1.6, "protective": 1.5, "skeptic": 1.3, "independence": 1.3},
    ("race", "halfling"): {"company": 1.5, "looseness": 1.5, "resourceful": 1.8, "opportunity": 1.5, "hardness": 0.6},
    ("race", "human"): {"ambition": 1.4, "adaptable": 1.3, "versatile": 1.3},

    ("class", "aristocrat"): {"authoritative": 2, "well-connected": 2, "conventional": 1.5, "drama": 1.6,
                              "informal": 0.5},
    ("class", "adept"): {"meaning": 2.2, "care": 1.4, "patience": 1.3},
    ("class", "expert"): {"detail": 1.5, "craft": 1.6, "standards": 1.4},
    ("class", "commoner"): {"practical": 1.3, "theory": 0.7, "ambition": 0.8},
    ("class", "warrior"): {"drive": 1.4, "loyalty": 1.3, "decisive-under-pressure": 1.5},
    ("class", "barbarian"): {"impulse": 1.8, "boldness": 1.6, "candour": 1.5, "theory": 0.4, "order": 0.6},
    ("class", "bard"): {"talk": 1.9, "drama": 2, "charismatic": 2, "play": 1.6, "reserve": 0.6},
    ("class", "cleric"): {"ideals": 1.7, "duty": 1.4, "meaning": 1.5},
    ("class", "druid"): {"patience": 1.6, "alone": 1.5, "meaning": 1.5, "wealth": 0.4},
    ("class", "fighter"): {"discipline": 1.6, "contest": 1.6, "decisive-under-pressure": 1.8},
    ("class", "monk"): {"discipline": 2.3, "patience": 1.8, "inward": 1.5, "wealth": 0.3, "drama": 0.4},
    ("class", "paladin"): {"fairness": 1.8, "ideals": 2, "protective": 2, "duty": 1.6, "calculating": 0.3,
                           "opportunity": 0.2},
    ("class", "ranger"): {"observing": 1.8, "alone": 1.7, "caution": 1.3},
    ("class", "rogue"): {"opportunity": 2, "impulse": 1.5, "observant-of-motives": 1.9, "caution": 1.3,
                         "duty": 0.6},
    ("class", "sorcerer"): {"charismatic": 1.8, "intuitive": 2, "impulse": 1.4, "drama": 1.4},
    ("class", "wizard"): {"theory": 2.2, "curiosity": 1.6, "reason": 1.6, "focused": 1.6},

    ("work", "craft"): {"craft": 2.2, "detail": 1.5, "standards": 1.4},
    ("work", "learned"): {"theory": 1.8, "curiosity": 1.4, "precise": 1.6},
    ("work", "trade"): {"persuasive": 2, "wealth": 2, "opportunity": 1.6, "well-connected": 2, "calculating": 1.6},
    ("work", "labour"): {"practical": 1.4, "persistent": 1.5, "theory": 0.6},
    ("work", "service"): {"discreet": 1.8, "considerate": 1.5, "duty": 1.3},
    ("work", "farming"): {"patience": 1.6, "tradition": 1.4, "practical": 1.4, "experience-oriented": 1.5},
    ("work", "martial"): {"discipline": 1.6, "protective": 1.6, "decisive-under-pressure": 1.8},
    ("work", "civic"): {"duty": 1.6, "procedural": 1.8, "fairness": 1.5},
    ("work", "criminal"): {"opportunity": 2.2, "caution": 1.5, "calculating": 1.8, "observing": 1.4,
                           "duty": 0.5, "candour": 0.7},
    ("work", "wilderness"): {"observing": 1.6, "alone": 1.8, "independence": 1.5, "resourceful": 1.8},
    ("work", "healing"): {"care": 1.8, "observing": 1.5, "decisive-under-pressure": 1.5, "patience": 1.3},
    ("work", "religious"): {"meaning": 1.8, "ideals": 1.7, "forgiveness": 1.5, "duty": 1.4},
    ("work", "magical"): {"theory": 1.8, "novelty": 1.6, "curiosity": 1.6, "precise": 1.4},
    ("work", "performance"): {"drama": 2.5, "play": 1.8, "warmth": 1.5, "charismatic": 2, "unobtrusive": 0.4},
    ("work", "animal"): {"patience": 1.8, "observant-of-behaviour": 2, "decisive-under-pressure": 1.3},

    ("wealth", "poor"): {"resourceful": 2, "practical": 1.2, "skeptic": 1.2, "grandly-ambitious": 0.7},
    ("wealth", "comfortable"): {"wealth": 1.5, "conventional": 1.2},
    ("wealth", "rich"): {"wealth": 2, "ambition": 1.6, "authoritative": 1.6, "exacting": 1.4, "resourceful": 0.6},

    ("moral", "good"): {"care": 1.6, "forgiveness": 1.6, "ideals": 1.4, "altruistic": 1.5, "hardness": 0.5,
                        "opportunity": 0.6, "calculating": 0.5},
    ("moral", "evil"): {"care": 0.35, "altruistic": 0.1, "humane": 0.1, "forgiveness": 0.2, "ideals": 0.4,
                        "compassionate": 0.4, "hardness": 2, "calculating": 2.2, "opportunity": 1.9,
                        "trust": 0.4, "principled": 0.5},
    ("law", "lawful"): {"duty": 1.5, "order": 1.3, "tradition": 1.3, "unconventional": 0.6},
    ("law", "chaotic"): {"independence": 1.6, "novelty": 1.4, "impulse": 1.4, "procedural": 0.4, "duty": 0.7},

    ("age", "adult"): {"impulse": 1.2, "ambition": 1.2, "experience-oriented": 0.7},
    ("age", "old"): {"experience-oriented": 2, "tradition": 1.4, "patience": 1.3, "sentiment": 1.6, "impulse": 0.6,
                     "energetic": 0.6},

    ("score", "low-int"): {"theory": 0.3, "strategic": 0.4, "concrete-minded": 1.6, "literal-minded": 1.8,
                           "analytical": 0.5},
    ("score", "high-int"): {"theory": 1.4, "reason": 1.4, "strategic": 1.6, "curiosity": 1.3, "literal-minded": 0.5},
    ("score", "low-wis"): {"impulse": 1.6, "quick-to-trust": 1.5, "observing": 0.5, "caution": 0.6,
                           "intuitive": 0.6},
    ("score", "high-wis"): {"observing": 1.6, "inward": 1.3, "intuitive": 1.5, "patience": 1.3},
    ("score", "low-cha"): {"charismatic": 0.1, "persuasive": 0.3, "socially-cautious": 1.6, "blunt": 1.4,
                           "diplomatic": 0.5},
    ("score", "high-cha"): {"charismatic": 2.5, "persuasive": 1.8, "diplomatic": 1.4, "socially-cautious": 0.5},
    ("score", "high-dex"): {"reactive": 1.6},
    ("score", "low-con"): {"energetic": 0.5},

    ("ties", "friends"): {"trust": 1.4, "loyalty": 1.4, "company": 1.2, "warmth": 1.2},
    ("ties", "enemies"): {"candour": 1.5, "skeptic": 1.4, "contest": 1.3, "harmony": 0.7},
    ("home", "parent"): {"protective": 1.7, "nurturing": 1.7, "patience": 1.2},
    ("home", "widowed"): {"sentiment": 1.8, "withdrawn": 1.6, "self-contained": 1.3},
    ("home", "courting"): {"sentiment": 1.3, "enthusiastic": 1.4},
    ("office", "holder"): {"authoritative": 2, "well-connected": 1.6, "duty": 1.3, "ambition": 1.4},
    ("owner", "owner"): {"initiative-taking": 1.6, "independence": 1.4, "organised": 1.3},
}
# The alignment traits too.
for _fact, _shifts in {
    ("work", "criminal"): {"deceitful": 1.8, "greedy": 1.6, "lawless": 2, "treacherous": 1.5},
    ("work", "trade"): {"greedy": 2.2, "deceitful": 1.6, "honest": 1.5, "legalistic": 1.6},
    ("work", "martial"): {"violent": 2, "threatening": 1.8, "courageous": 2, "cruel": 1.3},
    ("work", "civic"): {"domineering": 1.6, "law-abiding": 1.6, "just": 1.6, "authoritarian": 1.6},
    ("work", "healing"): {"kind-hearted": 1.5, "helpful": 1.5, "callous": 1.5},
    ("class", "barbarian"): {"violent": 2, "threatening": 1.5},
    ("class", "paladin"): {"courageous": 2, "honourable": 2, "just": 1.6},
    ("class", "rogue"): {"deceitful": 1.8, "lawless": 1.6},
    ("class", "aristocrat"): {"domineering": 1.8, "authoritarian": 1.6, "respectful-of-authority": 1.4},
    ("wealth", "poor"): {"envious": 2, "generous": 0.7},
    ("wealth", "rich"): {"domineering": 1.5, "generous": 1.6, "envious": 0.5},
    ("score", "high-cha"): {"deceitful": 1.5},
    ("score", "low-cha"): {"deceitful": 0.6, "spiteful": 1.4},
    ("ties", "enemies"): {"vengeful": 1.6},
}.items():
    BACKGROUND[_fact].update(_shifts)
