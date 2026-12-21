# Generator design

## Reproducibility
Every settlement has a seed. Each generation step takes its own random
stream with `engine.rng.make_rng(seed, "step name", ...)`. Never use the
global `random` module or Python's `hash()` in the engine.
A seed reproduces a settlement exactly only while the engine code and the
Python version stay the same.

## Weight rules
`effective_weight(base_weight, rules, parameters, tags)` in
`engine/weights.py` decides how likely a class, business, deity or
building is in a settlement.

- Requires tag: weight 0 unless the settlement has the tag.
- Forbids tag: weight 0 if the settlement has the tag.
- Boost tag: weight x strength if the settlement has the tag; no effect
  (and no gate) if it does not. Used for terrain and climate preferences.
  A strength below 1 turns a boost into a reduction. To rule something out
  entirely, use "forbids tag".
- Scale by parameter: weight x strength ** ((value - 50) / 50).
  Value 50 is neutral, 100 gives x strength, 0 gives x 1/strength.
- Rules for the same candidate multiply together.
- "Rare" means a low strength; "impossible" means a forbids or requires gate.

## Settlement inputs
- Sliders (0 to 100, 50 = typical): wealth, development, militarization,
  religiosity, magic, trade access, homogeneity, segregation,
  intermarriage acceptance.
- Tags, in four groups (`TAG_GROUPS` in `engine/parameters.py`):
  - Climate, one choice, temperate when none is chosen: arctic, cold,
    temperate, warm, tropical, arid.
  - Terrain, any number: plains, hills, mountain, forest, jungle, marsh,
    desert, tundra, volcanic, island, underground, planar.
  - Water, any number: river, lake, coastal, delta, oasis.
  - Conditions, on/off: capital, trade route, port, frontier, fortress, mining
    town, university town, pilgrimage site, holy city, magical nexus, haunted,
    monster-threatened, bandit country, war-torn, plague, occupied, boomtown,
    declining, polluted, and "No airships in this world" (rules out the
    airship wharf, see "Buildings of the peoples").
- Derived tags (`full_tags`, used by `Settlement.tag_set`): "water" for any
  water tag or a port; "coastal" for an island; the default climate. Rules
  keep using "water" for "any water". Settlements saved with the old plain
  "water" tag were moved to "river" (migration world 0021).
- Conditions also move sliders (`CONDITION_SHIFTS`, a project decision): e.g.
  fortress +25 militarization, holy city +25 religiosity, war-torn -20 wealth,
  +15 militarization, -15 trade access. The shift is added to the chosen value
  and kept within 0-100. `Settlement.effective_parameters` is the shifted
  value the generator uses; `chosen_parameters` is what the form shows. The
  settlement page shows both ("50 → 75") when they differ.
- Terrain, climate, water and conditions boost or damp businesses, classes and
  deities through ordinary boost-tag rules in the rules data, for example
  port: harbour offices x3; plague: undertakers x3, theatres x0.5; arctic:
  furriers x3, wineries x0.05; jungle: druids x3; war-torn: Erythnul x2.
  Damping uses a boost below 1 rather than a forbid, so nothing becomes
  impossible.
- Slider names and tags live in `engine/parameters.py`.

## Seed rules and tags
One file per kind of entry in `rules/data/srd/`: everything about a race is
in `races.json` (its traits included), about a class in `classes.json`, about
a deity in `deities.json`, about a business type in `businesses.json`. Weight
rules sit under `"rules"` in the entry they belong to, e.g.
`"rules": [{"parameter": "militarization", "strength": 3.0}]`. Load them with
`python manage.py load_srd`. The loader creates or updates rules but never
deletes them: remove an unwanted rule in the admin.

Allowed tags are listed in `engine/parameters.py` (TAGS: every group tag
plus the derived "water"). A test fails if a seed rule uses a tag that is not
in that list.

Inspect the effect of settings without a web page:
`python manage.py show_weights --set militarization=100 --tags forest`
(add `--deities` for deities).

## The Settlement model
`world.models.Settlement` stores the inputs: owner, name, seed, population
(10 to 2,000,000), sliders (`parameters`, JSON, missing sliders = 50) and
`tags` (JSON list). Slider names, tags and the population limits live in
`engine/parameters.py`. `engine/demographics.py` holds population
arithmetic, so far the DMG community size category.
The size categories follow the 3.5 DMG table: thorp up to 80, hamlet 81-400,
village 401-900, small town 901-2,000, large town 2,001-5,000, small city
5,001-12,000, large city 12,001-25,000, metropolis above (corrected from an
earlier version written from memory; `GENERATION_VERSION` 9). Note: the DMG
counts every inhabitant, this project's population counts adults only.
Everything else about a settlement is generated from these inputs and the seed.

## Counts instead of percentages
`engine/apportion.py` splits a whole number of people between classes (or
deities) by weight, using the largest remainder method: the counts always
add up to the population exactly. Ties are broken by key, not by dict order.

Limitation: at small sizes, rare classes round to zero. The real generator
will use seeded randomized rounding so that rare classes can appear by
chance (the "20% of an inn" idea from Medieval Demographics).

## Followers of deities (provisional)
`engine/demographics.devout_population`: 20% of inhabitants follow a deity
at religiosity 0, rising linearly to 100% at religiosity 100. This is an
assumption, not a rule from the DMG; change `DEVOUT_AT_ZERO` or the formula
there if it feels wrong.

## Businesses
`engine/businesses.py` implements the support values of "Medieval
Demographics Made Easy": one business of a kind per SV inhabitants.

- Each settlement varies every SV by (4d4 - 6) x 10 percent, rolled once per
  settlement and business type from the seed (`sv_factor`).
- Weight rules multiply the count: a requires/forbids tag rule gives 0 when it
  fails (fishmongers need water), a scale or boost rule raises or lowers it.
- The fractional part is a chance of one more, decided by a seeded roll, so a
  settlement too small for a business of a kind often has none.
- Counts never go down as the population grows, for a fixed seed.
- Business types and their rules are data: edit them in the admin or in
  `rules/data/srd/businesses.json` (rules under `"rules"`), then run
  `python manage.py load_srd`.

Staff sizes and owners come when the people are generated.

### More business types and professions
`businesses.json` holds the 52 types of Medieval Demographics (source `MDME`,
support values and rules unchanged) and 132 more (source `HOUSE`, my own
numbers, provisional): crafts, trade and money, transport, town services,
health, learning, magic, entertainment, civic institutions, arms for hire and
the underworld.

- Support values are calibrated against MDME's: everyday trades 500 to 2,000,
  specialists 3,000 to 8,000, rare institutions 10,000 to 40,000 (banks
  15,000, magical academies 40,000). A small settlement gets a rare kind
  only by the seeded chance of the fraction: a village of 300 has a bank in
  about 2 seeds out of 100. There is no minimum size on purpose (decided
  2026-12-15): such a bank serves the farms and hamlets around it too.
- Requirements and preferences: harbour trades (shipyards, harbour offices,
  fishing boats, sailmakers, ...) require `water`; whaling requires `coastal`.
  "Mountain or underground" cannot be a requirement (a rule has one tag), so
  mines, quarries and smelters have a high support value and a strong boost
  for each of those tags instead (mines x5 each). Magic businesses scale x3
  or x4 with the magic slider. Rules with a non-obvious reason carry a `note`.
- Not included: farms, ranches, orchards and other farming. Farmers are the
  population that the businesses do not employ, not a business kind: at
  MDME-style support values a city would get hundreds of farms. Their
  professions are in `professions.json`, attached to no business type.
- Merged from the first draft: overlapping kinds became one type (glassworks
  and glaziers stay separate, but furniture makers, joiners and furniture
  repairers became "Joiners and Cabinetmakers"; boat services and ferries
  became "Boatmen and Ferries"). Dropped: bandit camps (outside the
  settlement), canal offices, quilting workshops, peat works.

Settlement basics: a business type with `basic_from` (a community size name,
e.g. `"basic_from": "Hamlet"`) has at least one business in every settlement
of that size or larger. The count is `max(count, 1)`, so a basic never lowers
the count, and counts still never go down as the population grows. A
requires/forbids rule still wins: fishing boats are a basic from hamlet size,
but only where there is water. The settlement page marks basics.

| From | Basics |
|---|---|
| Hamlet | taverns, general stores, mills, blacksmiths, fishing boats (with water) |
| Village | carpenters, midwives, herbalists, bakers, butchers, inns, shoemakers |
| Small town | watch houses, doctors, undertakers, masons, tailors, weavers, town hall, harbour office (with water) |
| Large town | schools, guild halls, courts of law, tax and customs offices, apothecaries |
| Small city | prisons, hospitals |
| Large city | banks, libraries |

The thresholds come from `COMMUNITY_SIZES` in `engine/demographics.py`
(`size_minimum`), so they follow any correction of that table.

Professions (`rules.Profession`, `professions.json`) are the jobs a person can
do: 563 of them, each with its key `abilities` (most important first, e.g.
`["str", "wis"]`) and D&D 3.5 `skills` (e.g. `["Profession (miller)",
"Appraise", "Craft (carpentry)"]`). `engine/skills.py` checks every skill
name: Craft and Profession take any subject, Knowledge and Perform only the
3.5 subjects. Each business type lists the professions it employs by slug; a
profession can belong to several types (physicians: doctors and hospitals) or
to none yet (farmers, servants of noble households: those workplaces are not
business types yet). `load_srd` fails on
an unknown slug. A new profession goes into `professions.json` first.

The abilities, skills and many workplaces come from a profession table
(dnd35_profession_expansion.csv): its workplaces were matched to business
types, except where the table sent a job to the nearest business because a
better one did not exist in it (armorers' jobs to blacksmiths, for example).
Its "increases likelihood" and "negated by" columns are not used: they name
conditions the generator does not model yet (climate, harvest season, noble
presence, port access). The generator does not use professions yet: people
get professions and their skills in a later piece.

## Characters and levels (plan)
Every inhabitant gets a race, an age, a class and a level. Children (under
their race's adulthood age) have no class. Level distribution: about half as
many characters at each level as at the one below (my recollection of the
DMG, to be checked), capped by community size, and shifted by the settlement's
sliders and tags through the weight rules.

## Faiths
A settlement does not host every deity. `engine/faiths.py`: the number of
established faiths grows slowly with the number of devout inhabitants,
`round(3 x log10(followers) - 2)` between 1 and 12 (about 4 for 100 followers,
7 for 1,000, 10 for 10,000). The gods are chosen by seeded weighted draws
without replacement, and the followers are split between the chosen gods by
weight; every established faith has at least one follower. Secret cults and
lone worshippers of other gods come when individual people are generated.

A deity's weight is its base weight, times its weight rules, times its race
affinity.

- Base weight: by rank (greater 100, intermediate 60, lesser 15, demigod 5,
  demon lord 3), times 0.2 for hidden worship. Set by `load_srd` unless the
  deity entry gives its own `base_weight`. Provisional.
- Race affinity (`engine/affinity.py`, `Deity.racial_affinity`): a deity tied
  to races has full weight when those races make up 25% of the population
  and 5% of its weight when none live there. Universal deities (empty
  affinity) are unaffected. Race slugs that do not exist in the database
  (orc, kobold, dragon, drow) count as absent. Affinities are listed in
  the `racial_affinity` key of each entry in `rules/data/srd/deities.json`
(or the deity's page in the admin). An entry without the key keeps whatever the
database has, so deities added by hand are never touched by `load_srd`.

The "rare minority" rule (`engine/presence.py`, under 5%) still applies to races.

## Children
The settlement's population is the number of adult, fully formed characters.
Business support values, class and faith counts all use that number.
Children (under their race's adulthood age) are light records added on top
(see Families): name, race, sex, age and parent links, no class or
profession. They can be upgraded to a full character later.

## People (first step)
`engine/people.py` and `world/generation.py` create one `Person` row per
adult inhabitant: race, sex, age group and age. More fields follow (names,
class, level, abilities, skills, equipment).

- Race: `race_counts` (the same numbers as the race preview) become a
  shuffled list, one slot per person (`race_order`).
- Each person has their own sub-seed `make_rng(seed, "person", index)`, so
  changing one person never changes the others. The order of the random
  draws in `person_traits` must not change, or existing seeds would give
  different people.
- Age groups (provisional): adult 60%, middle age 28%, old 10%, venerable 2%
  of the adults; ages are spread evenly within a group. The group boundaries
  are the race's adulthood, middle, old and venerable ages.
- Generating replaces all people of the settlement. The settlement stores a
  fingerprint of the inputs (seed, population, sliders, tags, dominant races).
  If they change afterwards, the page marks the people as outdated; renaming
  does not. Race data and engine changes are not part of the fingerprint.
- Settlements above `GENERATION_LIMIT` (10,000: large cities and up) are
  generated in the background (`world/jobs.py`, below "Progress view"), up
  to `GENERATION_MAX` (120,000). People are stored in batches of
  `SAVE_BATCH` (1,000): each batch's objects are dropped once stored and
  only their ids are kept, so memory does not grow with every stored person
  (a 10,000 settlement peaked at about 176 MB before, most of it while
  saving).

## Names
`engine/names.py` builds names from a per-race phonetic profile stored in
`Race.naming` (JSON, validated on save, editable in the admin). A part
("given" or "family") has weighted pieces: syllable counts, onsets, vowels,
codas and suffixes (by sex). Suffixes give a race its signature (elves end in
-iel or -dir, dwarf clans in -hammer or -forge). A mixed race can use
`{"blend": {"human": 1, "elf": 1}}`: each person then uses one parent's
profile. Races without a profile use `DEFAULT_PROFILE`.

- Each person's name uses its own stream `make_rng(seed, "name", index)`, so
  names never change the other traits of a person. The order of the random
  draws in `_build` and `person_name` must not change.
- A name is redrawn (25 attempts) if it is shorter than 3 or longer than 16
  letters or has too many consonants in a row (`max_consonants`, default 3).
  Runs of three identical letters are shortened to two.
- Family names are generated per person and then follow the family lines
  (see Families).
- Try a profile: `python manage.py show_names elf --count 10 --seed 3`.
  Tune it in `rules/data/srd/races.json` (then `load_srd`) or in the admin.
- `GENERATION_VERSION` in `world/generation.py` is part of the fingerprint:
  raise it when an engine change alters the people of existing seeds, so
  their settlements are marked outdated.

 ## Classes and levels
Classes and levels are exact for each settlement's seed.

- Base weights (`base_weight` in `classes.json`), together 20,001: the NPC
  classes 19,400 (97%) split as the DMG's remainder rule (commoner 91%,
  warrior 5%, expert 3%, aristocrat and adept 0.5% each); the PC classes 601
  (3%, a decision of the project, not the DMG): fighter 107, rogue 80,
  barbarian, bard and cleric 67, ranger 53, druid and wizard 40, monk,
  paladin and sorcerer 27. At typical sliders a small town or larger has
  about 3% PC classes (2.7-3.5% by seed); thorps and hamlets fewer, because
  classes whose DMG highest-level roll is 0 or less have no members there.
- Quotas: the settlement's class weights (sliders and tags) get a little noise,
  each race splits its people by those weights times its `class_affinity`
  (`class_expectations`), and the total per class becomes a whole number
  (`seeded_quotas`): the whole part is guaranteed, the fraction is a seeded
  chance of one more. The commonest class absorbs the difference.
- Assignment: people take classes from the places still open, weighted by
  their race's affinity (`assign_classes`). Every class gets exactly its quota.
- Levels: each class gets exact level counts (`level_counts`): each level is
  `level_ratio` times as common as the one below (0.5 halves, commoners 0.1,
  varied by the noise), up to the class's highest level in this settlement.
  A rare high level can appear by seeded chance.
- Highest level (DMG "highest-level locals"): each class rolls its dice
  (`highest_level_dice` in `classes.json`: commoner 4d4, expert 3d4, warrior
  2d4, fighter and rogue 1d8, adept, bard, cleric and druid 1d6, aristocrat,
  barbarian, monk, sorcerer and wizard 1d4, paladin and ranger 1d3) plus the
  community modifier (`COMMUNITY_MODIFIERS`: thorp -3, hamlet -2, village -1,
  small town 0, large town +3, small city +6, large city +9, metropolis +12),
  once per settlement and class, at most 20. A result of 0 or less means the
  class has no members in this settlement (its quota weight becomes 0), so a
  thorp never has paladins or rangers. The settlement page shows the highest
  level of every class. The DMG's "two of half that level" below the top is
  replaced by the class's level ratio.
- Who gets the higher levels: the career score `sqrt(relative age) + noise`,
  with prodigies (3%, +0.5) and stalled careers (12%, -0.4). Relative age is
  measured within the race's adult life (0 at adulthood, 1 at the venerable
  age), so an elf of 175 compares with a human of 30. Within a class the
  highest scores get the highest levels.
- The settlement page and the generator both use `class_counts`
  (`world/previews.py`), so the table and the people always agree.
- All numbers are provisional (mine, not checked against the DMG).
- Not yet: the sliders do not shift the highest levels.
- People generated by earlier versions show as outdated
  (`GENERATION_VERSION` is now 10); generate them again.

## Noise
`engine/noise.py`: every candidate's weight is multiplied by a random factor
from its own sub-seed (log-normal: always above 0, and as likely to be 20% too
high as too low). Two settlements with the same inputs but different seeds
therefore differ in more than the rare races.

| What | Spread | Applied to |
|---|---|---|
| Minority races | 0.25 | minorities against each other (dominant races keep the slider's share) |
| Faiths | 0.30 | the choice of established gods and the follower split |
| Classes | 0.15 | all classes except the commonest |
| Level ratio | 0.10 | per class and settlement |
| Age groups | 0.10 | the shares of the four groups |

The spreads are provisional; change them in `NOISE`. Sex stays plain random.
Businesses already vary through the per-seed support value factor.

## Surnames
Done: see Families (`Race.family_name_line`, `inherit_family_names`).

## Racial patrons
A sizeable race has its own god among the established faiths
(`engine/faiths.py`, `racial_patrons`).

- Which races: every dominant race, and every race that makes up at least 15%
  of the population (`PATRON_SHARE`).
- Which god: the deity tied to that race (`Deity.racial_affinity`) with the
  highest weight in this settlement. Gods with a weight of 0 are never
  patrons, so an underground god stays out of a surface town. Races that
  share a patron (elf and half-elf: Corellon) give only one patron. Races
  with no tied god (humans) get none.
- Patrons are always established, and raise the number of faiths if there are
  more patrons than the size formula allows (never above the number of
  followers; if there are too many, the strongest are kept).
- The affinity curve now keeps rising (`engine/affinity.py`; this replaces the
  numbers in "Faiths" above): 5% of the weight when none of the tied races
  live here, the normal weight at 25% of the population, and 3 times the
  weight at 75% or more.
- Provisional. Later, individual worship (people choosing their own deity)
  will refine this, and the settlement's faiths become a summary of it.

  ## Effects and racial traits
`engine/effects.py` defines one format for "this changes a number":
`{"target": "save.fort", "bonus": 2, "type": "racial", "condition": "poison"}`.

- Targets: `save.fort|ref|will` (`save.all` means all three), `ac`, `attack`,
  `skill.<name>`, `skill_points`, `bonus_feats`. More are added when something
  needs them (speed, hit points, initiative, damage).
- Stacking (the 3.5 rule): bonuses of the same type do not stack, only the
  highest counts; dodge, circumstance, untyped and synergy bonuses stack;
  penalties always add up (a simplification). So a halfling's +1 racial and
  +2 morale bonus against fear make +3.
- Spell targets: `caster_level`, `spell_dc`, `caster_level_check` (against
  spell resistance) and `ray_attack`, with an optional `"spells"` filter
  (`{"school": ...}`, `{"subschool": ...}` or `{"descriptor": ...}`; on a
  feat `"choice"` is the school chosen for it) and, on feats, `"choice"`
  (the effect counts only with that choice). Feats and domains carry
  effects for these only; see "Spells worked out for a caster".
- A bonus with a condition is shown next to the number, not inside it:
  `conditional_extras` computes how much the total grows in each situation.
- Racial traits (`RacialTrait`) are written out in full under `"traits"` in
  each race's entry in `races.json`. They are text first; numeric ones also
  carry effects. A shared trait (low-light vision) is written in every race
  that has it and stored as one row linked to all of them; `load_srd` stops
  if the copies differ.
- Size modifiers (Small: +1 AC and attack, +4 Hide) are not traits: they will
  come from `Race.size` through a size table, so that they are not counted twice.
- The trait data is from my memory of the SRD; please check it. Feats, class
  features and magic items will use the same effect format later.

## Ability scores
`engine/abilities.py` gives every adult six ability scores.

- Method: one rules setting for every settlement (`RulesSettings.ability_method`),
  set by the superadmin in the rules editor's settings (until December 2026 it
  was each user's own choice; the superadmin's choice was carried over): the DMG arrays (NPC classes 13, 12, 11, 10, 9, 8;
  PC and prestige classes 15, 14, 13, 12, 10, 8), 3d6 six times, or 4d6 drop
  the lowest six times. Rolled methods apply to everyone, commoners included.
  The method is part of the people fingerprint: changing it marks existing
  people as outdated.
- Assignment: the six scores, best first, go to the person's abilities in
  order of importance. A class lists that order in `ability_priority`; each
  person's order is shuffled a little (spread 1.0) so not every fighter has
  the same best ability.
- Then: racial modifiers (`Race.str_mod` and the others), the aging table
  (cumulative: middle age -1 physical, +1 mental; old -3 / +2; venerable
  -6 / +3), and +1 to an ability every 4 levels, given in turn to the
  person's top two abilities. No score goes below 1.
- Arrays, aging table and increases are from my memory of the DMG and PHB:
  please check them. `GENERATION_VERSION` is now 5.
- The ability modifier is `(score - 10) // 2` (`engine.abilities.modifier`).
  Hit points, saves, attack bonus, initiative and AC come in the next piece,
  using these modifiers, the effects of `engine/effects.py` and the size
  modifiers of the race.

  ## More noise: the racial distribution
`engine/races.py` and `world/previews.py`: the combined share of the dominant
race(s) is varied per settlement (`noisy_dominant_share`): the log-odds of the
slider's share get a seeded normal variation (spread 0.25), so the share stays
between 0 and 1. At slider 50 it is usually 75-83% instead of exactly 79%. For
the same seed a higher slider always gives a higher share. Several dominant
races split the share unevenly (spread 0.30), and the minorities vary against
each other as before. `GENERATION_VERSION` is now 6.

## Combat numbers and the character sheet
`engine/combat.py` rolls hit points per person (stored): the first level is
the full hit die, each further level a roll, plus the Constitution modifier
every level, at least 1 per level. It also holds the size modifier (SRD:
fine +8, diminutive +4, tiny +2, small +1, medium 0, large -1, huge -2,
gargantuan -4, colossal -8).

Everything else on the sheet is computed when shown, not stored
(`engine/character_sheet.build_sheet`, fed by `world/sheet.character_sheet`),
following the standard 3.5 character record sheet:
- Abilities with the score and modifier; magic items that raise an ability
  (enhancement) show as the temporary score.
- AC = 10 + armor + shield + Dex + size + natural armor + deflection + misc,
  with touch and flat-footed. Dex is capped by the armor's and shield's
  maximum and by the load (medium +3, heavy +1). Armor and bracers of armor
  do not stack (both armor bonuses). A monk without armor or shield and
  with a light load adds Wis and +1 per 5 levels.
- Armor check penalty: armor plus shield (masterwork 1 better), or the
  load's (-3 medium, -6 heavy) if worse; it applies to the Str and Dex
  skills, double to Swim. Arcane spell failure adds up (shown for arcane
  casters only).
- Speed: medium and heavy armor or a medium or heavy load slow (30 ft to
  20, 20 to 15), except dwarves in armor; barbarian and monk fast movement;
  magic items.
- Saves: base + ability + magic (resistance, the best) + misc.
- Attacks: one per weapon carried, plus an unarmed strike if no unarmed
  weapon. Melee uses Str, ranged Dex, Weapon Finesse Dex for light weapons
  and the SRD's finesse weapons. Masterwork +1 to hit; enhancement to hit
  and damage. Weapon Focus +1, Greater +1; Specialization +2 damage,
  Greater +2; -4 without proficiency. Damage adds Str (1.5 times with
  two-handed weapons, thrown weapons and slings add Str, bows only a
  penalty). Iterative attacks from BAB +6. A monk's unarmed strike uses the
  monk table and is lethal. Ammunition is counted.
- Grapple: BAB + Str + the special size modifier (small -4, large +4).
- Load: the SRD carrying capacity table (with size multipliers); the first
  outfit worn does not count. Money: what is not spent on gear, in coins
  (platinum from 100 gp).
- Situational bonuses (racial save bonuses against poison and the like)
  are listed under "Conditional modifiers", not added.
- Only effects without a condition count, by the stacking rule of
  `engine/effects.py`. Two magic rings work at a time (the dearest).
Not yet: temporary effects (spells, rage), special weapon abilities, the
physical description (height, weight, eyes...: shown as not described yet).

## Languages
`engine/languages.py`: everyone speaks their race's automatic languages
(`Race.languages`, races.json, from the SRD race entries); an Intelligence
bonus adds one bonus language per point from the race's bonus list (humans
and half-elves: any but Druidic; half-elves not Elven, which they know),
plus the class's extra choices (cleric: Abyssal, Celestial, Infernal; druid:
Sylvan; wizard: Draconic). Druids also speak Druidic.
Which bonus languages are picked: the language of a spouse of another race
(late spouses too) has weight 8, the languages of the settlement's
prominent races (the dominant races and any race with at least 10 % of the
inhabitants) weight 3, any other language on the list weight 1. The
choices are the person's bonus list (SRD) plus the spouse's languages, even
off the list (the user's decision: a dwarf married to an elf may learn
Elven); Druidic never. Editable on the sheet.

## Marriage and couples
`engine/marriage.py` gives every adult a marital status and, if married or
courting, a partner (`Person.partner`, a one-to-one link set in both
directions; it needs database ids, so `generate_people` links the couples in a
second pass). Both partners have the same status.

- Status: each person aims for single, courting, married or widowed by age
  group (adult 26/14/58/2%, middle age 8/4/73/15%, old 6/2/54/38%, venerable
  4/1/35/60%). Nobody under human-equivalent 16 has a partner; between 16 and
  18, those who would marry court instead and nobody is widowed. The married
  share varies per settlement (`RATE_NOISE` 0.15). People who aim to marry but
  find nobody are single (adults) or widowed (older people); people who aim to
  court but find nobody are single.
- Married and courting people look for partners separately: a married person's
  partner is married, a courting person's partner is courting.
- Same-sex couples: `SAME_SEX_SHARE` (5%) of the people looking for a partner
  look for one of their own sex (own stream per person, `"orientation"`). They
  are paired with each other (`match_within`) with no typical age gap. In
  practice about 4% of couples are same-sex.
- Children: only married couples of mixed sex can have children
  (`may_have_children`, `Person.can_have_children`). Courting and same-sex
  couples have none.
- Age: ages are compared in human-equivalent years (`life_position`: how far
  through the race's adult life, scaled to a human's 55 adult years). An elf
  of 175 is about as far along as a human of 30. Husbands are on average 2
  years older, with a spread of 4 years; nobody is matched more than 12 years
  from that average.
- Matching (`match_couples`): the men go in a shuffled order. Each meets up to
  12 women of his own race and up to 12 of other races in the right age
  window, and picks one by closeness of age (own race counts fully, other
  races by the intermarriage factor) or stays single (weight 0.25). A minority
  man in a settlement of another race therefore mostly marries within his
  group, or stays single.
- The intermarriage slider sets the factor for a candidate of another race:
  0 gives none, 50 about 3 mixed couples per 100 marriages, 100 about one in
  three. Specific race pairs are not modelled yet.
- Not yet: remarriage or courting by widowed people, adoption and households.
  Late spouses and children: see Families.
- All numbers are provisional (mine). `GENERATION_VERSION` is now 8.

## Work: businesses and professions in a settlement
Generating people also creates the settlement's businesses (`world.Business`:
type, number, owner; the same counts as the business preview) and gives people
a profession (`Person.profession`) and, for business staff, a workplace
(`Person.workplace`). `engine/employment.py` does the matching; it is pure
Python.

- Which classes can do a job: every profession has a `category` in
  `professions.json` (craft, trade, learned, labour, service, farming, civic,
  martial, wilderness, animal, healing, religious, magical, performance,
  criminal). `CATEGORY_CLASSES` gives each category's class weights: craft and
  learned work is mostly experts, simple work commoners, minor magic adepts,
  PC classes only where they fit (rogues in crime, wizards in magic, fighters
  in martial jobs). A class not listed can never do the job: no druid
  blacksmiths. A profession can replace its category's weights with its own
  (`"class_weights": {"expert": 5, "adept": 1}`).
- Staff: every business type has `"staff": [fewest, most]` (owner included:
  a shoemaker 1-3, a mill 2-4, a shipyard 8-20) and an owner profession, the
  first profession it lists (Miller for mills). The other places draw from
  all its professions, the owner's twice as often.
- Matching: first every place gets its profession. Then the places are filled
  owners first and the most skilled categories first (`FILL_ORDER`), so the
  few experts and adepts go to the jobs that need them. A class's chance is
  its weight times the square root of how many of its people are still free.
  Owners are picked from a few fitting candidates by level squared, so they
  tend to be the experienced ones. A place nobody fitting is free for stays
  empty.
- Everyone else: commoners without a business job farm or labour; the share of
  farmers falls with size (`FARMING_SHARE`: thorp 95%, small town 60%,
  metropolis 10%). Warriors without a business job serve under arms anyway
  (`military_work`): militiaman, hired sword or retainer, weights 4/3/2; the
  militia weight scales with the militarization slider (0 at 0, 8 at 100).
  Other classes without a fitting job have no profession.
- Soldiers: Garrisons and Barracks (SV 800, staff 6-30, militarization x3)
  employ a garrison captain, sergeants, soldiers and military support staff.
  Town guards work at watch houses, caravan guards at caravanserais and
  trading houses, marines at shipping companies.
- With the DMG class mix (experts are a few percent of the people) most craft
  places are still held by commoners: there are not enough experts to fill them.
- The person list shows profession and workplace and a summary of who works
  where; the businesses page lists every business with its owner and staff.
- All numbers are provisional (mine). `GENERATION_VERSION` is now 13.

## Holy sites
Shrines, chapels, temples, monasteries and great temples are business types
with `"holy_site": true` (`BusinessType.holy_site`). They are counted per
established faith (`world/previews.holy_site_rows`), with the faith's
followers in place of the population: SV 200 shrines, 400 chapels, 1000
temples, 3000 monasteries, 6000 great temples, each more common with
religiosity. Shrines are a basic from thorp size: every faith has at least
one. The others need at least half their SV in followers
(`HOLY_SITE_MINIMUM`), so a few hundred followers never get a great temple
by a lucky roll. Each holy site (`Business.deity`) is staffed only by
followers of its deity: shrine keepers and lay devotees (commoners,
experts), chaplains and acolytes (mostly adepts), priests and high priests
(clerics), temple guards, scribes, cantors, abbots and monastics. Religiosity
moves holy-site staff towards clerics (cleric weight x2 at 100, /2 at 0,
commoners the other way round).

## Faith of each person
`engine/faiths.assign_faiths`: the settlement's followers per deity (the
same numbers as the settlement page, `world/previews.faith_counts`) are given
to inhabitants. Adepts, clerics and paladins always follow a deity; the
other devout people are chosen at random. Each follower's deity is drawn by
remaining quota x race (x5 for a deity tied to the person's race, x0.4 for a
deity tied to other races) x family (x8 for each parent or partner who
follows it), oldest first, so children tend to share their parents' faith.
Light records have no deity. Clerics do not check alignment or domains yet.

## Skills
`engine/skills.allocate_skills`, 3.5 rules: skill points per level are class
points + Int modifier (at least 1), four times at first level; humans get +1
per level (the racial `skill_points` effect, also x4 at first level). A class
skill costs 1 point per rank up to level + 3; a cross-class skill buys half a
rank per point, up to half that. Class skills are in `classes.json`
(`class_skills`; "Craft", "Profession", "Knowledge", "Perform" without a
subject cover every subject); the expert picks 10 (`free_class_skills`): its
profession's skills, its interests, then its favourites.
- The profession's main skill (the first listed) is raised to its cap every
  level first.
- Every other point is a weighted draw: the profession's other skills (12),
  the person's two interests (4), other class skills (1), cross-class skills
  (0.15); each weight x a personal noise factor exp(gauss(0, 0.5)) and x1.2
  per point of the key ability modifier. A person's own Knowledge, Perform
  and Craft subject come from their own stream. So two level 1 commoners
  with the same abilities still end up with different skills.
- Stored as `Person.skills` (`{"Profession (farmer)": 4, "Spot": 0.5}`). The
  person page adds the key ability modifier and the always-on racial and feat
  bonuses (`engine/feats.skill_bonus`; a bonus on Craft counts for every Craft
  subject); situational bonuses are left out.

## Families
`engine/families.py`, pure Python. Every adult inhabitant gets two parents,
every couple that can have children gets some, and inhabitants are linked to
each other where it fits. The rest of each family are light records
(`Person.presence`: `child` under adult age and living here, `away` alive
elsewhere, `deceased` with `died_years_ago` and the age at death). Light
records have no class, skills or job; they are not inhabitants:
`Person.objects` and `settlement.people` see inhabitants only,
`Person.records` sees everyone.
1. Parent couples: married mixed-sex couples, and widowed inhabitants with a
   made-up late spouse (dead, and their `partner`). Courting and same-sex
   couples have no children.
2. Each couple's family size: drawn from `CHILDREN_WEIGHTS` (0-8, mostly 2-3)
   x the fertility of the mother's race (`Race.fertility`: human 1, halfling
   1.2, half-orc 1.3, half-elf 0.7, dwarf and gnome 0.6, elf 0.35) x noise
   exp(gauss(0, 0.3)), at most 12. Births fall in the mother's fertile years
   (adulthood to halfway between middle and old age, most likely early),
   after which a generation is about one age bracket. Births still in the
   future or after a parent's death do not happen. Children's race: the
   parents' (human + elf: half-elf; other mixed couples have none).
3. A young child lives with the couple (8% died young). A grown child stays
   in the settlement with the stay chance if an inhabitant of the right race
   and age (within ~5% of the race's adult life, while both parents lived)
   has no parents yet; otherwise they live elsewhere or died (the chance of
   death rises with the age group they would be in).
4. Inhabitants still without parents are, with the stay chance, an extra
   child of a fitting couple here (at most 2 more than its planned size).
5. Everyone left gets made-up parents (alive elsewhere or dead): they came
   from elsewhere, or their parents did. Other parentless inhabitants who fit
   become their siblings.
- The isolation slider sets the stay chance: 20% at 0, 60% at 50, 95% at
  100. An isolated village keeps its grown children and has few newcomers;
  an open trade town has many people without parents here and many
  relatives elsewhere.
- Family names (`inherit_family_names`): each race follows its father's or
  mother's line (`Race.family_name_line`: human, dwarf, gnome, half-orc
  father; elf, half-elf, halfling mother). A couple carries one name; if the
  spouses' races disagree, the spouse with the higher Charisma decides (a
  seeded coin on a tie; light records count as Cha 10). Children are born
  with it, and the spouse who marries in takes it (`Person.birth_family_name`
  keeps the name they were born with, so a married daughter appears in her
  parents' tree under her married name). Made-up parents carry the name their
  inhabitant was generated with. Same-sex and courting couples keep their names.
- Storing: parents are created before their children, one generation per
  bulk insert, so the links are set directly; partners need a second pass.
- The person page (`/settlements/<id>/people/<number>/`) shows the character,
  skills, faith and family: parents, grandparents, partner or late spouse,
  (half-)siblings, children and grandchildren, each as living here, child,
  elsewhere or died (age, years ago). Light records have a page too.
- A 10,000 settlement takes about 12 seconds and has about 10,000 light
  records besides its inhabitants.

## SRD reference: classes, spells, feats, domains
The rules text comes from the System Reference Document 3.5 (core rules: 11
base and 5 NPC classes, 616 spells including the cleric domains, 110 feats;
no psionics, epic rules, divine ranks or prestige classes). It is Open Game
Content under the Open Game License 1.0a (`rules/data/srd/ogl.md`, shown at
`/rules/license/` and linked in the footer).
- Source: the Markdown edition of the SRD (github.com/olimot/srd-v3.5-md),
  converted once by a script into the data files; the files are what the
  project keeps, edited by hand from then on:
  - `spells.json`: school, subschool, descriptors, class levels (`{"wizard":
    3}`, the adept list included), domain levels, components, casting time,
    range, target/effect/area (`aim`), duration, saving throw, spell
    resistance and the text.
  - `feats.json`: types, fighter bonus feat or not, the prerequisites as text
    and structured (`{"ability": "str", "minimum": 13}`, `{"feat":
    "power-attack"}`, `base_attack`, `caster_level`, `character_level`,
    `class`, `skill`, `class_feature`, `proficiency`; `text` for what cannot
    be checked), benefit, normal, special.
  - `classes.json` adds per class: alignment, the class table (`progression`:
    special, spells per day, spells known, the monk's extra columns), the
    class features and other sections as text, `spellcasting` (list, kind,
    style, ability, domains, half caster ratio) and `feat_grants` (granted
    feats, bonus feat levels and the pool they come from, ranger combat
    styles).
  - `domains.json`: the granted powers. Charm 4, Liberation 9, Madness 1 and
    Rune 8 name 3.0 spells the 3.5 SRD does not have (Emotion, Unbinding,
    Random Action, Symbol); that domain level stays empty.
- Pages (`rules/views.py`): spells (filter by list, level, school, name),
  spell, feats (by type, fighter bonus feats), feat (what it leads to, which
  classes grant it), class (full table with links from the Special column to
  the feature, spells per day and known, features, the feats from the class,
  link to the spell list), class spell list by level, domains, domain (power,
  spells, deities), license.
- Text: `rules/srd_text.py` renders the small Markdown subset the data uses.
  Everything is escaped; only table tags pass, without attributes. An italic
  spell name ("_fireball_", "_greater dispel magic_") links to the spell, a
  feat name as written in the rules ("Power Attack") to the feat ("Run" is
  too common a word to link); a page never links to itself.

## Class features, feats and spells of each person
`world/character_build.py` (with `engine/class_features.py`, `engine/feats.py`,
`engine/spellcasting.py`), at generation, stored on the person:
- Class features (`Person.class_features`): every Special entry of the class
  table up to the person's level; an entry that improves an earlier one
  replaces it (rage 1/day -> 2/day, sneak attack +1d6 -> +2d6), each linked
  to the feature's text on the class page.
- Feats (`Person.feats`, `[{"slug", "choice", "source", "level"}]`), level by
  level (`level`: the character level each was gained at; sources: `level`
  general feat, `race` the human's extra feat at 1st, `class` granted,
  `class bonus`, `combat style`, `fighter bonus`, `wizard bonus`, `manual`
  added by hand). Racial traits that are feats in the SRD (an elf's Martial
  Weapon Proficiency with longsword, rapier, longbow and shortbow, composite
  versions included: `RACIAL_FEATS` in world/views.py) are shown with the
  feats as racial bonus feats on the page and the PDF sheet, but not
  stored, so they count toward no feat total. `choice` is what a feat is taken for (Weapon Focus: a
  weapon, Skill Focus: a skill, Spell Focus: a school); the sheet shows it in
  brackets after the feat. One at 1st level and every 3rd level, humans one
  more at 1st; fighter bonus
  feats (1st and every even level), wizard bonus feats (5th, 10th, ...;
  metamagic, item creation, Spell Mastery), the monk's choices (no
  prerequisites needed), ranger combat style (a seeded choice of archery or
  two-weapon), granted feats (Scribe Scroll, Track, Endurance, Improved
  Unarmed Strike). A feat is taken only if its prerequisites are met at that
  level (skill ranks approximated as at most level + 3); prerequisites
  written as text are never met, so such feats are never drawn. People who
  cast no spells never take metamagic or spell feats. The draw: the class's
  favourite feats, the profession's category, 0.15 for any other feat, x
  exp(gauss(0, 0.6)). Choices: Skill Focus prefers the main profession skill;
  Weapon Focus a class weapon (clerics and paladins: the deity's favoured
  weapon); specialization and greater feats follow an earlier focus.
- Feat effects count in the numbers: skill feats +2 on their two skills,
  Skill Focus +3, Great Fortitude, Lightning Reflexes, Iron Will +2,
  Improved Initiative +4 (computed when shown); Toughness +3 hit points
  (added to the stored hit points).
- Spellcasting (`Person.spellcasting`): caster level (paladin and ranger:
  half their level, from 4th), spells per day by spell level with bonus
  spells (`1 + (mod - level) // 4` once the modifier reaches the level), none
  for a level whose ability score is below 10 + spell level; clerics get one
  domain slot per level they can cast and two domains of their deity.
  Prepared casters (cleric, druid, paladin, ranger, adept) get only their
  slots: they prepare from the whole list. Sorcerers and bards get spells
  known as in the table; wizards a spellbook with every cantrip, 3 + Int
  modifier 1st-level spells and 2 more per level, favouring the highest level
  they can cast. Spells are a weighted draw with noise and a bias by the
  profession's category (healers: healing, performers: enchantment and
  illusion, ...).
- Each person draws from their own streams ("feats", "spells"), so the
  builds are reproducible.

## Alignment
`engine/alignment.py`, step 9b of generation (after faith):
- Class rules are fixed (`CharacterClass.allowed_alignments`, from the SRD
  text): paladin LG, monk any lawful, barbarian and bard any nonlawful,
  druid any neutral. Clerics (SRD) and paladins (my assumption) are within
  one step of their deity: one step on one axis, never both; a cleric is
  true neutral only with a neutral deity. Faith assignment already gives
  them only deities that leave them an alignment (`compatible_deity`).
- Within that, a weighted draw: a base table (N 22, LN 14, NG 12, LG 10, CN
  10, CG 8, LE 6, NE 6, CE 3), x4 for the race's usual alignment
  (`Race.alignment_tendency`: dwarf LG, elf and half-elf CG, gnome NG,
  half-orc CN, halfling N; human none) and x2 one step from it, x4 for the
  deity's alignment, x2 one step from it, x0.2 opposed to it, x
  exp(gauss(0, 0.4)). All PROVISIONAL.
- Spells: divine casters never take spells opposed to their alignment
  (Good/Evil/Lawful/Chaotic descriptors); everyone takes a spell sharing
  their alignment x2, an opposed one x0.1. Clerics take the Good, Evil, Law
  or Chaos domain only if their alignment matches.
- Feats: every feat has a role (`feat_role`: combat = fighter bonus feats,
  Toughness, Diehard; casting = metamagic, item creation, spell feats;
  skill = the +2 skill feats and Skill Focus; general = the rest). Feats that
  are not a class or category favourite get 0.15 x the class's factor for
  the role (`ROLE_FACTORS`): commoner and expert combat x0.15 and skill x3,
  fighters combat x3, casters casting x4 and combat x0.3-0.6, and so on.

## Rules editor and reset (superadmin)
The rules data is one set for the whole site. Only the superadmin edits it,
at `/rules/editor/` (linked from the settings page and from each catalog
page): every kind of entry (classes, feats, spells, domains, deities, races,
racial traits, professions, business types, sources) with all its fields;
JSON fields (class tables, prerequisites, spell levels, ...) as indented
JSON, checked by the model's validation; weight rules as rows with their
class, deity or business type. The slug is fixed once an entry exists: other
data refers to it.
- Deleting is refused while a settlement uses the entry (`rules/usage.py`:
  people and businesses by database link, feats and spells by slug in the
  stored JSON); making an entry inactive hides it instead.
- Reset to the standard (`rules/reset.py`, settings page): entries not in
  the data files are deleted (refused, with the list of settlements, while
  one is used); every entry in the files gets back all its values (fields
  the file does not mention go back to their default: `load_srd --reset`),
  its links and its weight rules; deleted standard entries come back; hand-
  added sources go. One transaction. Existing settlements keep their people.
- The catalog pages (races, classes, deities, domains, spells, feats,
  equipment, personal items) show the superadmin an Add button and an edit
  and a delete icon by each entry's source; saving or deleting goes back to
  the page it came from (`?next=`, only addresses on this site).
- Editor help (`rules/editor_help.py`): every JSON field has a format
  description with the keys and their meaning, and an example taken from an
  existing entry; long text fields explain the Markdown they accept.
- Lists of linked entries (a race's traits, a deity's domains, a business
  type's professions) are checklists with a filter, what each entry does
  (a trait's effects, a domain's granted power), ticked entries first, an
  edit link per entry and a link to add a new one.

## Wealth
Every inhabitant has a wealth in gp (`Person.wealth_gp`): the value of their
gear, goods and savings, to be spent on equipment later (`engine/wealth.py`).
- Base: the NPC gear value by level of the 3.5 Dungeon Master's Guide
  (Table 4-23: 900 gp at 1st level, 4,300 gp at 5th, 16,000 gp at 10th,
  220,000 gp at 20th). The table is not in the SRD; the values were entered
  from the book and could not be checked online.
- That table is for NPCs with adventuring classes. Each class has a share of
  it (`CharacterClass.wealth_factor`, `classes.json`, editable): PC classes
  1, aristocrat 1, expert and adept 0.35, warrior 0.25, commoner 0.1. These
  shares are a project decision (the DMG gives NPC classes no table of their
  own): a 1st-level commoner owns about 90 gp, a 3rd-level expert about
  875 gp, a 5th-level fighter about 4,300 gp.
- Business owners have 1.5 times as much (stock, tools, savings).
- Personal variation: x exp(gauss(0, 0.35)), from the person's own random
  stream (`make_rng(seed, "wealth", index)`), so it changes nothing else.
  Rounded to whole gp, two significant digits from 100 gp up.
- Light records (children, relatives elsewhere, the dead) own nothing.

## Equipment (rules data)
`rules/data/srd/items.json` (`rules.Item`, 327 entries): the SRD equipment
chapter (trade goods, weapons with ammunition, armor and shields, adventuring
gear, special substances and items, tools and skill kits, clothing, food,
drink and lodging, mounts and their gear, transport, spellcasting and
services), the special materials with masterwork weapons and armor, and the
poisons.
- Source: the Markdown SRD (github.com/olimot/srd-v3.5-md), converted once
  by a script outside the project; the file is edited by hand from then on.
- Price in copper pieces (`cost_cp`); where the SRD gives no plain price
  (barding "x2", "Caster level x 30 gp", "3 cp per mile", "special" for a
  shield used as a weapon, material surcharges) `cost_text` holds it. The
  same for weight (`weight_lb`, `weight_text`). Weights are for Medium
  characters; `small_weighs_quarter` marks the SRD's footnote for gear.
- `stats` by category: weapons (proficiency, use, damage Small and Medium,
  critical, range increment, damage type, reach, double, nonlethal),
  ammunition (`used_with`: the weapons' slugs), armor and shields (bonus,
  maximum Dex, check penalty, arcane spell failure, speeds, running in heavy
  armor, tower shield cover), poisons (delivery, Fortitude DC, initial and
  secondary damage, permanent drain), materials (cost modifiers).
- Three rows of the source's weapon table have shifted cells (the bolts of
  the repeating crossbows, the net); they were set by hand.
- Pages: `/rules/equipment/` (one table per category, filter by category)
  and one page per item. Editable in the rules editor; part of the SRD reset.
- Magic items (`magic_items.json`, 1297 entries, category "magic", group
  potion, ring, rod, scroll, staff, wand, wondrous): the SRD's random magic
  item tables (minor, medium and major chance in `stats.tiers`), with aura,
  the spell and its level for potions, scrolls and wands, charges, and the
  bonuses of the items a sheet adds up (`stats.effects`: rings of
  protection, cloaks of resistance, amulets of natural armor, bracers of
  armor, the ability items, the stone of good luck, skill items, boots of
  striding and springing). Converted once from the same Markdown SRD by a
  script outside the project. Magic weapons and armor are mundane items
  with an enhancement (+1 to +5): weapon N² × 2,000 gp, armor or shield
  N² × 1,000 gp, on top of the masterwork price (an enhanced item is
  masterwork).
- Not included yet: the barding speed table and the armor table for
  unusual creatures (rules text, not items); specific magic weapons and
  armor and special abilities (flaming, ...).

## Equipment of each person
Every inhabitant owns equipment (`Person.equipment`: item slug, count,
masterwork) chosen from the items, in their own random stream
(`make_rng(seed, "equipment", index)`), by `engine/equipment.py`.
- What a class carries is rules data (`CharacterClass.equipment`,
  `classes.json`, editable): weapon proficiency (simple, martial or a list),
  armor (light, medium, heavy), shields ("all", "wooden" or none), whether
  metal armor is allowed (druids: no), the chance to carry a weapon and to
  wear armor, a ranged weapon, a sidearm, a mount, preferred weapons, a kit
  (a wizard's spellbook and component pouch, a cleric's holy symbol, a
  rogue's thieves' tools) and the share of wealth spent on gear. Armor and
  shields say whether they are metal (`stats.metal`).
- Order: clothes (by class and job), belt pouch, class kit and job tools,
  then the main weapon (the deity's favoured weapon for clerics, a Weapon
  Focus weapon, a race's familiar weapons, then the class's preferred
  ones), a ranged weapon with ammunition, a dagger as sidearm, the best
  armor the person can wear (armor bonus plus Dex up to the maximum), a
  shield only beside a one-handed weapon, a buckler beside a bow or
  crossbow as the main weapon (3.5 lets archers shoot with one), a mount, travel gear, alchemical
  items (adventuring classes from 2nd level), poison (never for good
  people), a cart or wagon for farming and trade owners, and masterwork
  upgrades from 3rd level.
- Clothes, pouch, kit, job tools and a weapon for the always-armed classes
  (warrior, fighter, barbarian, paladin, ranger, rogue, cleric, druid) may
  use all the wealth; the rest only a budget: wealth x the class's share x
  exp(gauss(0, 0.25)), at most 90 %. What is not spent is coins and
  savings, shown on the sheet.
- From 3rd level (the user's wish, 2026-12-16; `GENERATION_VERSION` 34):
  - Everyone whose class is proficient with armor owns some, as far as the
    money goes; the class's chance (`armored`) counts at 1st and 2nd level
    only. Experts and aristocrats (merchants, courtiers) keep the chance.
  - Adventurers (the PC classes and warriors) spend all but a reserve: 10 %
    of their wealth at 3rd level, rising evenly to 20 % at 15th
    (`equipment.kept_share`). The magic upgrades then go on without the
    chance to stop until nothing more fits, followed by up to twelve rings
    and wondrous items of their tier (two rings at most, no item over half
    the wealth). In practice 11 to 20 % stays in coin. The other classes
    keep their shares: their wealth is mostly stock, goods and savings.
- Job tools: a profession's own list (`Profession.tools`) if it has one;
  otherwise from its first two skills and every Craft skill (artisan's
  tools, a healer's kit for Heal, ink and pen for scribes, a miner's pick,
  a merchant's scale for Appraise in trade, ...). Master craftsmen (4th
  level up) get masterwork artisan's tools when they can afford them.
- The rules: one armor and one shield at most, only what the class may use
  (or its race's weapon familiarity), druids without metal, no poison for
  good people, never more than the wealth. The sheet warns about hand edits
  that break them (also: an enhancement other than +1 to +5 on a weapon,
  armor or shield; more than two rings).
- Travel gear is bought only while the carried weight stays within a light
  load, so weak spellcasters are not slowed by bedrolls.
- Magic items (step 7 in `engine/equipment.py`), from 50 gp of budget left:
  potions of cure light wounds (adventuring classes, one to 1 + level/3;
  others 20 %), scrolls and a wand of spells the person can cast; then
  upgrades one step at a time, weighted by role (martial: weapon, armor,
  shield; arcane: cloak, ring, bracers, the key-ability item; divine and
  skilled in between), each paying the price difference and stopping with
  12 % chance per step; then up to two rings or wondrous items from the
  person's treasure tier (minor below 6th level, medium below 12th, major
  above). No single magic or enhanced item may be worth more than half the
  person's wealth (a project decision: wealth is meant to be spread), two
  rings at most. A 1st-level commoner with 90 gp owns none; a rich
  aristocrat or a 5th-level fighter usually a few.

## Personal items
Things without a price that make a person seem alive
(`rules/data/srd/personal_items.json`, `rules.PersonalItem`, 104 house
entries, editable; page `/rules/equipment/personal-items/`): keepsakes,
charms, religious objects, games, habits, food, grooming, reading,
documents, work things and small magic oddities.
- Each has conditions (classes, alignments, races, job categories,
  professions, a deity, age group, sex, wealth range, married, widowed,
  spellcaster, minimum level) and details with placeholders ({deity},
  {partner}, {profession}), one of which is filled in.
- Every inhabitant gets one to three, weighted by `base_weight`, from
  their own stream (`make_rng(seed, "personal items", index)`).

## Hand edits: character sheets and businesses
The owner of a settlement can edit every inhabitant's sheet
(`/settlements/<id>/people/<number>/edit/`): names, sex, age, race, class,
level, alignment, deity, profession, workplace, marital status, hit points,
wealth, abilities, skills, feats (with choice, source and level), spells known or
spellbook, and domains; and every business (type, owner, staff, deity).
- Saved even when against the rules. What follows from the rules is worked
  out again (`world/sheet.recompute`): class features, spells per day,
  caster level; chosen spells and domains are kept while the spell list
  stays the same.
- The sheet and the person page list the problems (`sheet_warnings`):
  alignment against class or deity, levels beyond the class table, skill
  ranks over the cap and skill points overspent, unknown or doubled feats,
  prerequisites not met (granted class feats exempt), a feat count other
  than the rules give, spells not on the list or not castable yet, more
  spells known than the table, domains not of the deity, not matching the
  alignment, or not two. Generated people have none.
- Equipment rows have masterwork and an enhancement (+1 to +5); languages
  are a comma-separated list.
- `Person.edited`, `Business.edited` and `Office.edited` mark hand edits.
  Generating again asks first, with the number of edited people, businesses
  and roles, because it replaces them all.

## Character sheet export (PDF)
`/settlements/<id>/people/<number>/sheet.pdf` fills in the official D&D 3.5
character record sheet (2 pages, WotC). The sheet has no form fields: the
values are drawn at measured positions with reportlab and laid over the
original pages with pypdf (`world/sheet_pdf.py`). Player stays empty, and the
physical description of races without looks; Campaign is the settlement; XP is the minimum for
the level; feats, special abilities, languages, possessions, money, loads
and spells (per day, DC, known or spellbook, domains) are filled.
A person with a portrait has it in the upper right corner of page one, without
its background, instead of the logo and "Character Record Sheet" (the user's
wish, 2026-12-15). Those are taken out of the page, not covered: all paths and
text drawn wholly inside `LOGO`. `world/portrait_image.py` turns the SVG into a
picture with Pillow, numpy and scipy; it knows only what `engine/portrait.py`
uses, so a new SVG feature there needs adding here too.
The template is not part of the repository: it is WotC's own sheet, not
Open Game Content. It is read from `CHARACTER_SHEET_PDF` (default
`private/dnd35-character-sheet.pdf`, a git-ignored folder). Without it the
download page says where to put it.

## Export and import (CSV)
`world/transfer.py`: people as `people.csv` (one person, or the people list
with its filters); businesses as a ZIP with `businesses.csv` and the
people.csv of their owners and staff; a whole settlement as a ZIP with
`settlement.csv`, `people.csv` (light records included), `businesses.csv`
(with each business's fortune and name), `stock.csv`, `roles.csv` and
`marks.csv` (bookmarks and notes, optional), `hooks.csv` (plot hooks,
optional); a businesses ZIP
carries their `stock.csv` too. Files without fortune or stock import as well. Rules entries are referenced by slug, the sheet's lists as
JSON cells; links between rows by the person's number and
"<business type>#<number>".
- Importing into a settlement (people.csv or a businesses ZIP) adds the
  people with numbers after the existing ones and businesses with the next
  free number of their type; links to anyone not in the file are dropped;
  everything imported counts as edited. Roles, bookmarks and notes are not
  imported this way (they belong to the settlement).
- Importing a settlement ZIP creates a new settlement with its people,
  businesses, roles, bookmarks and notes, unedited.
- Unknown rules entries are reported; a person without a known race is
  skipped. Uploads are limited to 20 MB and 20,000 rows per file.

## Settlement pages: links and lists
- Every business type has a description of two or three sentences
  (`businesses.json`, house text, editable). The pages `/rules/businesses/`
  (trades and holy sites) and one per type show it with the support value,
  staff, owner's profession and professions.
- The settlement page is laid out in compact panels side by side
  (character, races, classes, deities; businesses as a multi-column list,
  holy sites one line per deity); the explanations fold away under "How
  this is worked out". Once the people are generated, a class's highest
  level links to the highest-level character of that class.
- On the settlement page, race, class, deity and business names link to
  their rules pages. Once the people are generated, every number links to
  the people or businesses behind it: the people list filtered by
  `?race=`, `?class=`, `?deity=` (`none`: no deity); the business list
  by `?type=` and, for holy sites, `?deity=`. The preview numbers are the
  expected ones; the lists show the generated people, whose class numbers
  may differ slightly.
- The people list's summary tables link their numbers the same way (also
  `?level=`, `?age=`, `?sex=`, `?marital=`, `?classes=multi` for more
  than one class; `?profession=` works too). Filters combine and stay on
  when sorting and turning pages. Deities have no summary table there: the
  settlement page already shows them, and its numbers link to `?deity=`.
- Each generated business has its own page
  (`/settlements/<id>/businesses/<id>/`): its kind with the description,
  deity, owner and staff, each linked.
- Site layout (2026-12-14): the header holds the brand, "Settlements" and
  "New settlement", and the account links. The rules lists (characters,
  faith, settlements, equipment; the rules editor for the superadmin) are
  in a side menu on the left (`templates/base.html`,
  `static/js/side_nav.js`): the button in the header shows or hides it,
  the browser remembers the choice, it starts closed on narrow screens and
  lies over the page there. The current page is marked. The footer stays
  at the bottom of the window on short pages. The landing page has a
  "Create settlement" button under the die.

## Settlement roles
The offices and positions of note a settlement has (mayor, council, reeve,
parish priest, captain of the watch, guildmasters, court wizard...): not a
class or a profession, but a position an adult inhabitant holds
(`world.Office`, one row per seat), or that is vacant.
- Data: `rules/data/srd/roles.json` (`rules.Role`, 264 house entries,
  editable, part of the SRD reset), converted once by a script outside the
  project from the user's catalogue "D&D 3.5 Settlement Roles Catalogue"
  (one sheet per community size). Each role appears once with its seat
  range for every size it is listed in (`seats`), the union of its likely
  NPC and player classes, and the description from the smallest size. The
  catalogue's 26 section names are merged into 15 categories.
- Added by the converter (a project decision, the catalogue names only
  classes): fitting professions and job categories, workplaces (business
  types whose owner or staff fit), `requires_business` (the role exists
  only where such a business is, at most one seat each: innkeeper, miller,
  ferryman, harbourmaster, bank director, theatre patron...), qualities
  (elder, wealthy, devout) and weight rules (religion by religiosity x2,
  magic by magic x3, military by militarization x2.5, law x1.5, trade by
  trade access x2, nature x2 with the forest tag, scouts, road and monster
  wardens by isolation x1.5).
- Cumulative roles (a project decision: the catalogue lists some roles only
  for small sizes, yet a small town should not lack the village's
  physician): `engine/roles.effective_seats`. A size a role is listed for
  keeps the catalogue's range. A larger size it is not listed for takes the
  nearest smaller listed range x1.5 per size step (at most x4), rounded,
  always at least one seat; a single office ([1, 1]) stays one seat. The
  carrying over stops where the role's `successor` takes over (headman to
  mayor, physician to chief physician): at the size the successor is first
  listed, or right after the role's own last listing if the two are listed
  side by side (`successor_stops`). Successors are set by the converter.
- Importance (converter): 1 leading figure (41 roles: the head of the
  settlement, high priest, captain, guildmaster and the like), 2 notable,
  3 other. Leading figures are shown at the top of the settlement page and
  first within each section of the roles pages.
- Seats (`engine/roles.seat_counts`, `make_rng(seed, "role seats")`): roles
  of the settlement's size (listed or carried over); an optional role (range from 0) is there with
  chance 0.5 x its weight (at most 95 %); the number within the range
  follows the population's place within its size and chance, half each,
  leaning higher with a higher weight.
- Holders (`assign_holders`, `make_rng(seed, "role holders")`): roles tied
  to a workplace first, then by category, within one leading figures
  first, offices every settlement has before optional ones, single seats before councils. Score: matching
  profession x25 (job category x6), owning a matching business x15
  (working there x5), a likely player class x4 or NPC class x2 (another
  class x0.2 unless the job fits), (1 + level)^1.3, elder (middle x1.5,
  old x2, venerable x1.2, adult x0.5), wealthy (1 + log10(1 + gp)/2),
  devout (x0.05 without a deity), a second role x0.25. Drawn by score
  among the best six. At most 3 roles per person in thorps and hamlets, 2
  in villages, 1 elsewhere; one seat per role per person.
- Vacancies: 5 % per seat (half "died recently", with the late holder
  linked if someone of 30 or more died within two years, a quarter "left",
  a quarter "contested"); a seat nobody fits stays empty half the time
  ("no suitable candidate"), else the best misfit takes it.
- Pages: the settlement page (a "Leading figures" box at the top: every
  row the same height, the role and two lines for the holder, name, then
  class and profession or the vacancy, cut to fit with the full text on
  hover; below it "Where they sit", like the holy sites: one line per
  business type that the leading figures work at and the settlement has,
  with its number linked to those businesses and the roles seated there;
  holy sites keep their own box),
  `/settlements/<id>/roles/` (by category, holder or vacancy, edit link), the person page (roles held, former roles of the dead), the
  catalogue `/rules/roles/` (seats per size, carried-over ones marked *) and one page per role.
  Hand edits change the holder or the vacancy.

## Guards
Businesses that deal in valuables keep guards on top of their staff
(`BusinessType.guards`, `engine/employment.guard_count`; a project decision,
the user's wish). 29 types: banks 2-6, magical academies, tax and customs
offices, enchanters, caravanserais (caravan guards), trading and shipping
houses, auction houses, gambling halls 1-3, warehouses 1-4, moneychangers,
magic shops, vice houses, menageries, courts 1-2, and 0-1 or 0-2 for
jewellers, engravers, antiquarians, alchemists, spice, cloth and salt
merchants, libraries, smelters, mines, harbour offices, town halls and great
temples (temple guards). A new profession, Guard (martial: mostly warriors,
some fighters and experts), works there.
- Count: a number within the type's range (`make_rng(seed, "guards", type,
  number)`), x (1 + 0.25 x fortune + 0.3 x (wealth - 50)/50), rounded: a
  thriving bank in a wealthy city keeps about twice the guards of a
  struggling one in a poor town.
- The fortune (see Business stock) is now drawn before the staff are hired
  (`make_rng(seed, "fortune", type, number)`, from the planned staff count),
  so the guards and the stock follow the same fortune.
- Guard places are filled like other staff, by the class weights of the
  guard's profession; with too few fighting people some stay empty.

## Business names
`engine/business_names.py`; `rules.BusinessType.naming`, `Business.name`
(shown as "Name (Type)"; without a name "Type #n").
- Which types have names (a project decision, the user's): 158 of 190.
  Holy sites, offices (town hall, courts, tax, toll, harbour office, guild
  hall), the watch, prisons, garrisons, militia, gatehouses, waterworks
  and street cleaners, household servants, nurses and midwives, street
  hawkers, guides, hunters and the secret trades (fences, smugglers,
  counterfeiters, spies) have none.
- Each named type has a style, the trade's nouns ("Smithy", "Forge"),
  theme words ("Anvil", "Horseshoe"), an owner factor and optional patterns
  (data written by hand, merged into `businesses.json` by a script outside
  the project; editable). Styles: sign (inns, taverns, alehouses, bathhouses,
  gaming and vice houses: "The Drowsy Badger", "The Three Keys"), shop ("The
  Silver Thimble", "Cheapside Hatters", "Blackcrag Tannery"), house (trading
  houses, banks, advocates: "House Ambrell", "Corvin & Marsh"), band
  (thieves' guilds, mercenaries, circuses: "The Grey Knives"), site (mines,
  mills, quarries: "Oakridge Mill"), boat (fishing boats, ferries).
- Owner's name (the user's wish: smaller places go by the owner): with
  thorp 90 %, hamlet 80 %, village 65 %, small town 50 %, large town 35 %,
  small city 25 %, large city 20 %, metropolis 15 %, x the type's factor
  (inns x0.4, thieves' guilds 0), a business with an owner is named after
  them: "Hobb's Smithy", "The Marsh Bakehouse", "Marsh & Sons" (a grown
  son), "Marsh & Daughters", "Widow Tull's Bakehouse", "Old Wat's Mill".
- Otherwise a pattern of the style, filled from shared lists (70
  adjectives, 20 colours, 60 animals, 60 sign objects, 20 plural signs,
  27 streets and quarters plus places for the settlement's terrain, water
  and some conditions (riverside, harbour, fen, crossroads, college lane;
  `TAG_PLACES`, taken in sorted tag order so the result does not depend on
  set order; fixed in `GENERATION_VERSION` 24), 600 compound place
  names such as Blackcrag) and the type's words. Family names for houses
  come from the settlement's families.
- Unique within the settlement (`make_rng(seed, "business name", type,
  number)`, in a fixed order): a name already taken is drawn again up to
  40 times, then the place or the owner is added. A simulated metropolis
  of 100,000 (about 9,400 named businesses) has no shared names.
- The name can be edited by hand and travels in `businesses.csv`.

## Business stock
What each business has for sale (`engine/stock.py`; `rules.BusinessType.stock`,
`world.StockEntry`, one row per entry; `Business.fortune`).
- Data: the user's file "businesses_with_stock.json" (190 business types,
  52 shared stock profiles, 3-5 items per tier poor/average/rich), merged by
  a script outside the project with hand-written additions into the `stock`
  list of `businesses.json` (house data, editable, part of the SRD reset).
  The shared profiles gave many trades wrong goods (hatmakers sold tunics,
  prisons full plate, sawmills silver ore): those were dropped per business
  and replaced with the trade's own goods and services (a project decision,
  2,318 fixed entries in all). The repeated tier sentences were cut from
  the descriptions. The user's items keep the user's prices (in cp); the
  additions use the SRD price where the SRD lists the item.
- Draws from the SRD items (52): weapon, armour, bow, saddle, livestock,
  gear, inn, alchemical, poison and magic shops draw a number of real items
  ("items": a slug list, or "pool": a category and group, e.g. potions), so
  their stock and prices follow the SRD and differ from shop to shop.
- Fortune (`business_fortune`, `make_rng(seed, "fortune", type, number)`, drawn when the
  staff are planned):
  (wealth - 50)/50 x 0.6 + (staffing - 0.5) x 0.8 + a normal draw (sd
  0.6); below -1 failing, -0.35 struggling, 0.35 getting by, 1 doing well,
  above thriving. Staffing is where the staff count lies within the type's
  range. A project decision: well-staffed businesses in wealthy towns do
  better.
- Fixed entries are carried with a chance by tier: plain 80 % (less for a
  thriving shop), good 30 % + 10 % per fortune step + 6 % per size step +
  up to 15 % for wealth, fine 2 % + 7 % per size step + 12 % per fortune
  step + up to 20 % for wealth (all clipped); services +10 %. At least
  three entries: the cheapest skipped ones fill up.
- DMG gp limit (DMG Table 5-2: thorp 40 gp, hamlet 100, village 200, small
  town 800, large town 3,000, small city 15,000, large city 40,000,
  metropolis 100,000): goods above it are not stocked; services and
  commissions are made to order and have no limit.
- Draws: the given count, one more for a business doing well, one fewer
  for one doing badly; magic draws x magic/50. Weapons, armour and shields
  may be masterwork (SRD +300 gp / +150 gp) at the entry's chance.
- Prices: base x price level (wealth 0 x0.8, 100 x1.2) x markup by fortune
  (x0.85, 0.93, 1, 1.07, 1.15) x the item's variation (x0.85-1.2; SRD and
  magic items x0.95-1.08), rounded to cp under 1 gp, sp under 10 gp, 5 sp
  under 100 gp, gp above. Price 0 means on request.
- Quantities: goods and magic only: plain 6-30, good 2-10, fine 1-3, magic
  1-2, x(1 + fortune/4); a struggling or failing shop has run out of some
  items (12 % / 25 % chance each).
- Official fees (decided with the user, 2026-12-12; the offices are the
  settlement's official buildings, no separate table): stock kind "fee",
  "Fees and dues". Town halls, courts, tax and customs offices, toll
  houses, harbour offices, guild halls, prisons, watch houses, gatehouses
  and militia halls have their own fee lists, written by hand (a project
  decision, the user's data gave all offices one notarial profile, so toll
  houses offered "Complex legal proceeding"; notaries and advocates keep
  it). The offices keep their own services (guild hall hire, a watch guard
  for a house, a bribe at the prison). Only the road or gate toll (1 cp)
  is an SRD price; the rest are project decisions. Fees are the
  settlement's tariff, not a shop's price: always listed, priced at the
  base x the price level only (no fortune markup, no variation, no gp
  limit), so every office of a kind charges the same. An entry's optional
  `"from"` (a community size) keeps big-place charges out of small ones:
  freedom of the town and audiences from a small town, appeals, charters,
  customs seals and berth leases from a large town, the tax farm from a
  small city. Garrisons have no fees.
- Pages: the business page lists the stock by kind (goods, food and drink,
  magic, services, fees and dues) with quality, price, unit, how many and the skill; the
  business list shows the fortune; the rules page of a business type shows
  its catalogue stock and draws. The fortune can be edited by hand.

## Buildings of the peoples
`engine/race_buildings.py`, `engine/bouts.py`, `world/race_buildings.py`
(built 2026-12-21, decided with the user the same day; `GENERATION_VERSION`
39, `MAP_VERSION` 12, migrations rules 0045, world 0053).

Every dominant race of a settlement has exactly one building, minorities have
none; several dominant races have one each. It is a business type with
`race`, `stages` and `park`, so it has an owner, staff, stock, a name and a
place like any business, and a new race gets one in the rules editor. Support
value and weight rules do not count for it. A race with a building cannot be
deleted before the building is (PROTECT).
- Stages: "from" a community size (the core races: thorp, large town, large
  city), with name, description, staff, name patterns, size on the map and
  "not_with" (tags that rule the stage out; the one before stays). The stage
  is worked out from the settlement (`previews.race_stages`), not stored.
- Dwarf: forge, clan forge, great forge of the clans. Elf: grove, sacred
  grove, great grove (in a park). Gnome: tinkers' workshop, crafts hall,
  airship wharf (not with "no-airships"; elsewhere there are no airships).
  Halfling: common kitchen, provisioners' hall, great larder: it feeds the
  poor and stores food; it does not slow outbreaks (user's decision).
  Half-orc: fighting pit, fighting hall, grand arena. Half-elf: evening
  school, school and college of two peoples. Human: record house, archive,
  great library.
- Staff: these are staffed before all other businesses, owner and staff only
  from the race (`plan_jobs`, `race_of`). Guards count as staff.
- Stock (`engine/stock.py`, usable by any type): "stage" (from which stage an
  entry is sold), "always", "quality" (a way of making with its own name and
  price on top of the item's), "spells" (spells for hire) and kind "event".
  - Dwarven quality, called clan-forged: +600 gp a weapon, +300 gp armour or
    a shield, +2 hardness, +10 hit points, +2 on saving throws, Craft DC 22
    (numbers given by the user). Woven-leaf armour +740 gp, silk-padded suit
    250 gp, skipping stone 3 gp, halfling war sling 25 gp: the numbers follow
    3.5 supplements, names and wording are our own (the supplements are not
    open content).
  - Spells for hire: only what a caster of the race living here can cast, by
    the one with the lowest caster level who can, at the SRD price (caster
    level x spell level x 10 gp, level 0 half of level 1). Sorcerers and bards
    are left out, since their known spells may not be drawn yet. The lists
    hold no spells with costly components.
  - Everything else, airships included, has house prices.
- Bouts (house rules throughout): a stock entry's "bout" gives who may enter
  (martial: full or medium attack bonus, but no experts or aristocrats; magic:
  full casters), the sides, the
  prize per level of the best fighter and beasts. `day_card` draws a day's
  bouts (3, 5 or 7 by stage) from the town's adults, shown on the business
  page with "Another day"; never stored. More of the pit's own people fight,
  and in later stages the more experienced. A fighter is worth level + half
  the ability modifier; sides win by the square of their sums. Bets are one
  pot, the house keeps 10%, the crowd misjudges the chance by up to 12 points.
- Districts: a race with a quarter of its own has the building there
  (`ensure_quarter`).
- Map: a block of its own, like the seats of power but without a number; a
  yard, or a garden with trees for a park. Its symbol has a golden disc, is
  drawn before all others, and the legend names each by its stage; a click
  shows it on the map. On the map before the people are generated. Villages
  (no districts) give it an ordinary building.

## Local resources
What a settlement's land and water give, and what it lacks
(`engine/resources.py`; `rules.Resource`, `rules/data/srd/resources.json`;
`Settlement.chosen_resources`, `resources_only`; `world/previews.py`).
All numbers are project decisions.
- Catalogue: 119 resources in 20 categories (grain, produce, livestock, fish,
  game, timber, fuel, stone, clay, minerals, metal, precious metals, gems,
  fibre, dye, herbs, spice, water, magical, creatures), each with a rarity
  (common, uncommon, rare, legendary; 10 legendary ones such as mithral,
  adamantine, a darkwood grove, a planar rift), where it is found (terrain or
  water tags, any one; climates, any one; empty = anywhere), its producer and
  user business types, goods words (matched as whole words in stock entry
  names) and whether it is a staple. Written in the scratchpad as text and
  converted (conversion script outside the project).
- Draw (seeded, `make_rng(seed, "resources")`): the hand-picked resources
  first, always, suitable or not; then, unless "only these", drawn by weight
  among the suitable ones up to a count by size: thorp 2-4, hamlet 3-5,
  village 4-7, small town 5-8, large town 6-10, small city 8-12, large city
  10-15, metropolis 15-20 (a larger place draws on a wider area). Weights:
  common 10, uncommon 4, rare 1, legendary 0.25, x1.5 for each further
  matching tag; at most one legendary. Abundance 1 local, 2 plentiful, 3
  abundant, by rarity (common 3:4:3, uncommon 5:3:1, rare 7:2:0.5, legendary
  always 1).
- Businesses: producers x(1 + 0.5 x abundance), users x(1 + 0.15 x
  abundance), multiplied with the weight-rule multipliers; at most x4 from
  resources. Applies to the page's counts and the generated businesses.
- Needs (top 10): resources the settlement does not have, ranked by demand:
  the number of its businesses that use them, half of those that produce
  them, and 1 per 100 inhabitants for staples. Legendary resources are never
  needs. The settlement page shows the local resources and the needs; a
  separate surplus list was dropped (the user's decision), since it only
  repeated the local resources (`needs_and_surplus` still ranks them,
  abundance x rarity value 1, 2, 4, 8). Known
  for: up to three, legendary first, then uncommon or rarer ones and
  abundant common ones.
- Prices and availability (stock): goods and dishes whose name matches a
  local resource's goods words cost x0.85 / x0.75 / x0.65 by abundance and
  are carried 15 % more often; those matching a need are imported: x(1.15 +
  0.35 x (1 - trade access/100)), carried 15 % less often. Services and
  magic do not change. The first matching rule counts (local before
  import). Both effects are scaled by the rules setting "resource price
  strength" (`rules.RulesSettings`, 0-200 %, default 100 %; the superadmin
  sets it under Rules editor -> Settings; the SRD reset puts it back to 100).
  Each stock entry keeps its `origin` ("local", "import" or empty), shown as
  a tag next to the price. Resources whose words match no stock names (rice,
  coral, jade, ...) still count for businesses and needs.
- Form: the resources are ticked in a fold-out list by category; ones that
  do not fit the chosen terrain and climate are shown lighter (a script
  re-checks them as the terrain boxes change) but can still be picked.
  "Only these resources" draws no others. The chosen resources are part of
  the settlement fingerprint and travel with a settlement export
  (`resources`, `resources_only` in settlement.csv; `origin` in stock.csv,
  both optional on import). A resource a settlement chose cannot be
  deleted or removed by a reset.
- Rules data changes (catalogue, the strength setting) are not part of the
  fingerprint, like the rest of the rules data: generate again by hand.
- `GENERATION_VERSION` 25.

### Keeping resources, stock and items together
The chain is held by plain words and slugs: a resource names its producer
and user business types, its goods words find stock entries by name, a
stock list draws SRD items by slug or pool. `engine/resources.py` `audit`
checks it (`rules/checks.py` runs it on the stored rules data):
- Errors: a resource no business works or uses, or with no goods words; a
  resource none of whose businesses sells anything its words name (it
  would change no price: "orphaned"); an unknown business type, resource
  or item; a draw from a pool without items.
- Warnings: a goods word no stock name contains (a typo, or goods nobody
  sells yet); a word of two resources (the more abundant local one prices
  it); a trade listed as producer and user; one stock list naming an entry
  twice.
The rules editor shows the audit on its first page. Saving a resource or a
business type is refused when it adds an error (a renamed slug, a removed
stock entry the last of its resource's goods, a typo in a business
name); errors that were there before never block an unrelated change. A
test keeps the shipped data free of errors.

36 resources were orphaned (rice, maize, citrus, coral, jade, sulphur,
adamantine, ...). Each got a stock entry at one of its trades, with
`"local": [resource]`: an entry that is only carried where one of those
resources is local (`stock_for(..., local)`), so a mill sells rice only in
a rice-growing town. `GENERATION_VERSION` 33.

## Guilds
Trades organised in guilds (`engine/guilds.py`; `rules.Guild`,
`rules/data/srd/guilds.json`; `Office.guild`; `world/previews.py`,
`settlement_guilds`). Numbers are project decisions.
- Catalogue: 25 guilds (bakers and millers, butchers, brewers and vintners,
  innkeepers, fishmongers, grocers and spicers, smiths, armourers, goldsmiths,
  miners, masons, carpenters, weavers, tailors, cordwainers, potters and
  glaziers, stationers, chandlers, physicians and apothecaries, merchants,
  moneychangers, shipwrights and mariners, carters, arcanists, players), 125
  business types; a business type belongs to one guild at most. Each has the
  number of businesses it needs and its skill ("Craft (blacksmithing)").
- A guild forms in a settlement of at least a small town once it has that
  many businesses of its types between them (3 to 6). Every business of
  those types belongs to it; the business page names the guild and its
  master.
- Master (step 10b, `make_rng(seed, "guildmasters")`): one of the owners of
  the guild's businesses, drawn among the best four by (1 + level)^1.3 x age
  (adult 0.6, middle 1.5, old 1.8, venerable 1.0) x (1 + 0.2 x the
  business's fortune). Nobody masters two guilds. The master gets the
  guild's skill as a second profession skill: after the main skill it is
  raised each level to half its cap, at least one rank
  (`allocate_skills(second=...)`).
- Office: the Guildmaster role has one seat per guild instead of its listed
  seats, its `guild` set; a guild without an owner to choose from leaves the
  seat unfilled. Guildmasters count as holding a role for the other offices.
  The office shows as "Guildmaster (Smiths' Guild)" on the role list and the
  person page. `guild` travels in roles.csv (optional on import).
- `GENERATION_VERSION` 26.

## Role names
Roles that existed side by side with the same job were made distinct (the
user found them redundant): Market Master -> Master of the Markets ->
Superintendent of Markets as a ladder (successors); Warden of the Wilds
(patrols and warns) apart from the Monster Hunter (hired to kill), led by
the Lord Warden of the Wilds; Court Wizard -> Court Magister as a ladder;
Master of the Lazar House (isolation house, x3 with plague) instead of a
second hospital head; Superintendent of Roads and Bridges; Commissioner of
Foreign Merchants; Master and Chief of the Hidden Watch (secret police,
apart from the interior ministers); Archmagister of the Arcane College;
herald, chamberlain and chief justice ladders fixed so one holds the
office at a time. A test checks that no two roles share a name.

## Dice on the character sheet
Every number one rolls a d20 for has a d20 button beside it: the six
abilities (the modifier with items, if any), initiative, grapple, the three
saves, each attack (one d20 per iterative attack) and every skill.
`static/js/dice.js` rolls in the browser (crypto random, equal faces) and
shows each total inside a die shape beside the button, green on a natural
20, red on a natural 1, with the roll and bonus in brackets. Nothing is
sent or saved: the result stays until the next roll on that row or a
reload.

Damage has a button too (`world/_damage.html`, `data-dice`): it rolls the
dice of "1d8+2" ("1d6/1d6": each part of a double weapon), at least 1
damage per part, and shows each total in a square die with the single dice
in brackets. Damage without dice ("1 plus poison") has no button. The dice
and their results use the column-header colour (`--accent`).

## Spells worked out for a caster
A spell opened from a person's page (`world/spell_views.py`,
`world/spell_caster.py`, `engine/spell_rolls.py`; decided with the user
2026-12-17) is worked out for them; opened from the rules it is the plain
text, with a "caster level" box that fills in what only needs a level.

**The caster.** The spellcasting entry of the class they cast it with (the
link carries the spell list): its caster level, the spell's level on that
list (else on one of their domains; neither: no save DC), the casting
ability's modifier, base attack, Strength and Dexterity modifiers and size.
Their effects on spells: feats (Spell Focus and Greater Spell Focus +1 DC
for the chosen school, Spell Penetration and Greater Spell Penetration +2 on
caster level checks against spell resistance, Weapon Focus (ray) +1 to hit
with rays), racial traits (gnomes +1 DC for illusions) and domains (Chaos,
Evil, Good, Law: +1 caster level for spells of that descriptor; Healing for
healing spells; Knowledge for divinations). The superadmin can give more
in the rules editor. Bonuses that change nothing for the spell are not
listed; the 3.5 stacking rule holds. Archmage and hierophant Spell Power is
not counted (that choice is not stored per person).

**What is worked out.** Caster level with its bonuses; save DC 10 + spell
level + ability modifier + bonuses; the caster level check against spell
resistance (d20 + caster level + bonuses); a touch or ray attack (base
attack + Strength for melee, Dexterity for ranged and rays, + size, + Weapon
Focus for rays), found from the text ("ranged touch attack") and the
"Effect: Ray" line; range ("Medium (100 ft. + 10 ft./level)" becomes "160
ft."), duration and targets ("1 round/level", "10 min./level", "one
creature/level"); and the spell's rolls.

**Rolls.** `Spell.rolls` (rules data): `[{"label", "dice", "after",
"words"}]`. "dice" is a formula in CL, "min(CL,10)d6"; whole numbers, CL,
+ - * //, min, max and brackets only, read with a safe parser (no eval);
one kind of dice; a formula without dice is a number (magic missile's
missiles). "after" is the description's own words after which the worked
roll is shown, "(6d6 [die])". 81 spells have rolls, written by a one-off
conversion from the SRD's usual wordings ("1d6 points of fire damage per
caster level (maximum 10d6)", "+1 point per caster level (maximum +5)",
"Roll 2d4 and add your caster level", "(1d20 + caster level, maximum +10)")
plus a hand list (magic missile, scorching ray, acid arrow, call lightning,
chain lightning, bolt of glory, spiritual weapon). Every other dice
expression in the text ("1d4 rounds", "1d6+4 points") gets a plain roll
button where it stands; dice that grow with the level or that are a
maximum get none.

**Pages.** The person's spell links go to their worked-out spell; "All the
spells they can cast" lists, up to their highest slot level, the spells
known (sorcerers, bards), the spellbook (wizards) or the whole class list
and domain spells (those who prepare from it). Owner only, like the person.
Not on the PDF sheet.

## Familiars
`engine/familiars.py`, data `rules/data/srd/familiars.json` (rules.Familiar,
converted from the SRD monster pages: each creature's stat block and
special abilities). Generation step 12b, after feats; its own random stream
per person (`make_rng(seed, "familiar", index)`). Stored as a slug in
`Person.familiar`; the stat block is worked out when the sheet is shown.

- Who: wizards and sorcerers from 1st level, adepts from 2nd (SRD; DMG for
  the adept). Calling one is optional in the SRD. Project decision
  (`FAMILIAR_CHANCE`): 85% of wizards, 75% of sorcerers, 50% of adepts have
  one.
- Which: the ten SRD familiars (bat, cat, hawk, lizard, owl, rat, raven, Tiny
  viper, toad, weasel), weighted by `weight`, doubled where one of the
  familiar's `boost_tags` is a settlement tag (toads in marshes, cats and
  rats in capitals and ports, ravens in haunted places). Project decision.
- Improved Familiar: the feat's prerequisites are now structured (familiar
  class feature, caster level 5), so wizards and sorcerers can take it (feat
  weight 1.5); adepts never do (weight 0: the SRD wants arcane levels). A
  person with the feat always has an improved familiar from the feat's main
  table whose arcane level (shocker lizard and stirge 5th; formian worker,
  imp, pseudodragon and quasit 7th) they have and whose alignment is within
  one step of theirs on each axis (N always is, so one always fits). The
  feat's second table (celestial/fiendish animals, elementals, homunculus,
  mephits) is left out.
- Its numbers (SRD): hit points half the master's; the master's base attack
  bonus, the creature's attacks and grapple changed by the difference; each
  base save the better of its own and the master's (its own = listed save
  minus the ability modifier); skills the better of its own total and the
  master's ranks plus its own ability modifier (a skill only the master has
  is shown when that gives at least +1, a project simplification); natural
  armor adjustment and Intelligence by master level (+1/6 at 1st-2nd up to
  +10/15 at 19th-20th); special abilities by master level (Alertness,
  improved evasion, share spells and empathic link; deliver touch spells
  3rd; speak with master 5th; speak with animals of its kind 7th; spell
  resistance level + 5 at 11th; scry on familiar 13th). An animal familiar
  counts as a magical beast. The master level is the class level (people
  have one class).
- The master's benefit (`master_effects`) goes onto the master's sheet as
  effects: +3 on a skill, +2 on a save, +3 hit points for a toad (the new
  effect target `hp`); the hawk's and owl's are situational. The familiar
  section of the person page shows its stat block with d20 and damage
  buttons. It travels with exports (`people.csv`, optional column
  `familiar`); the PDF sheet does not show it.
- `GENERATION_VERSION` 27.
- A person who could call a familiar but has none says so on their page
  ("none: could call a familiar, but has not").

## Notable people in full, everyone else on demand
`world/details.py`. Generating a settlement runs every step that needs the
whole population (races, ages, names, classes, levels, ability scores, hit
points, couples, families, faith, alignment, jobs, guilds, wealth, roles,
stock) for everyone, but the per-person details (skills, feats, spells,
familiar, equipment, personal items, languages: steps 11 to 14) only for
the notable people:
- business owners and office holders (guildmasters included);
- everyone at the two highest levels present in each class.

Everyone else is stored without them (`Person.detailed` False) and gets them
the first time their character sheet is opened (`ensure_details`, also for
the PDF, the sheet editor and a one-person export), which then stores them.
Each detail step has its own random stream per person, and its inputs are
all stored (race, sex, age group, class, level, scores, profession, guild,
deity, alignment, wealth, business ownership, partner), so details made
later are exactly those that would have been made at once
(`tests/test_lazy_details.py` checks this). Roles now come before the
details: they never needed them. A settlement export marks people without
details (`detailed` 0); the importing settlement makes theirs with its own
seed. The setting `GENERATE_ALL_DETAILS` makes everyone's at once (the
tests use it).

Not stored, because they follow from class, level and scores: class
features, and of spellcasting everything but the spell list and the
person's choices (spells known, spellbook, domains). `Person.save` drops
them; `world/sheet.py` `recompute` (via `prepare`) works them out before a
sheet is shown, exported or edited. Migration world 0025 dropped them from
people already stored.

## Personality and relationships
Decided with the user (2026-12-12).

Personality (`engine/personality.py`; `rules.PersonalityType`,
`rules/data/srd/personalities.json`, house data, editable, part of the SRD
reset; `/rules/personalities/`):
- Sixteen types, one letter of each of Jung's pairs: I/E, S/N, T/F, J/P.
  The names and descriptions are the project's own ("The Steward", "The
  Gadfly", ...): the commercial type names and the Myers-Briggs trademarks
  are not used.
- Every inhabitant gets one when the settlement is generated (step 9c,
  `make_rng(seed, "personality", index)`), drawn by the type's weight x its
  alignment weights: J lawful x1.6 / chaotic x0.6, P the other way round, F
  good x1.3 / evil x0.7, T good x0.85 / evil x1.15, neutral x1; I/E and S/N
  do not touch alignment (a project decision). In a town of 2,500: 71 % of
  lawful people are J, 76 % of chaotic people P.
- Hand edits: the sheet editor sets it; the sheet warns when both of the
  alignment's axes go against the type (fit under 0.55, e.g. a lawful good
  ESTP).

Relationships (`engine/relationships.py`, `world/relationships.py`,
`world.Relationship`): how one inhabitant sees another, as a close
friend, amicable, adverse or hostile.
- One-sided views over a shared affinity. Each pair has one affinity, the
  same from both sides: chance (a standard normal from a hash of seed and
  pair), personality compatibility (shared S/N +0.3, J/P +0.15, T/F +0.1,
  I/E +0.05, opposite in all -0.4; centred by -0.25) and alignment (good
  against evil -0.7, both good +0.3, law against chaos -0.3, the same side
  of law or chaos +0.15). Each person adds their own bias (up to ±0.3,
  more trusting or more suspicious). Bands: 2 and above close friend, 1
  amicable, -1 and below adverse, -2 hostile. So two people's views differ
  by at most one step and never run from friendly to hostile; in a town of
  2,500 four in five pairs agree exactly.
- Who: living adult inhabitants only, on both sides. Never immediate
  family: partner, all ancestors and descendants (up to four generations),
  siblings, aunts and uncles, nieces and nephews.
- Sources, in this order (someone in several counts for the first): work
  (the same workplace, its owner, the staff of a business one owns);
  extended family (descendants of one's ancestors up to the
  great-grandparents, so cousins, their children, great-aunts; in-laws:
  the partner's blood family, and the partners of one's own and the
  partner's family); the same class (any class on the path, at most one
  level apart in that class); every other inhabitant. Large pools are
  sampled (40 per source).
- How many: 4 + Binomial(8, 0.4), so 4 to 12, 7 on average; fewer only
  where too few candidates fall in a band (small places). Per source at
  most one close friend and one hostile, at most two amicable and two
  adverse. Each pick takes a category by weight (close 1, amicable 3,
  adverse 3, hostile 1: the extremes rarer, about one in five), among those
  with a candidate left, then a source (work 2, family 2, class 1.5, everyone
  else 1), then a candidate of that band at random
  (`make_rng(seed, "relationships", index)`).
- When: made once per person (`Person.related`): for the notable people
  when the settlement is generated, for everyone else the first time their
  page, sheet or export is opened (`ensure_relationships`, from
  `world/sheet.prepare`). Kept apart from the details, because the tests
  make everyone's details at once and everyone's relationships would cost
  them over a minute. They follow only from stored facts, so they are the
  same whenever they are made (`tests/test_relationships.py`).
- Pages: the person page shows the personality and a "Relationships" table:
  the other person, who they are, the source, then both directions side by
  side, "Sees them as" and "Seen by them as" (the second worked out from
  the same affinity).
- Hand edits: the sheet editor lists the relationships by the other
  person's number and category; the source is worked out on saving. The
  sheet warns (on edited sheets) about immediate family, someone who is not
  a living adult inhabitant, more than 12, and more than the limits per
  source.
- Export and import: people.csv gains "personality" (slug) and
  "relationships" (JSON [[key, category, source]]), kept when both people
  are in the file; people imported without them get theirs when opened.
- Later: other people's views of someone are only known once those people
  have been opened (the person page shows how each of *their* relationships
  sees them back, which is always known).

## Character descriptions
Decided with the user (2026-12-15), who drew up the steps and the trait
lists. `engine/personality_traits.py` (the catalogue: 162 traits
of temperament and 31 of alignment, pools,
opposites, background shifts), `engine/character_wording.py` (all other
wording), `engine/character_description.py` (drawing and writing),
`world/character_description.py` (gathers the facts). Shown on the person
page of every adult inhabitant: the text, and "All traits" below it.

- Pools: each letter of the personality type has core, secondary and
  contradictory traits. Near-duplicates in the user's lists are one trait
  (e.g. Deadline-conscious is Punctual, Emotionally demonstrative is
  Demonstrative, Structured is Systematic, Rational is Logical).
- Alignment (added 2026-12-15: an evil person's description read like
  anyone's but for its last sentence). Its traits are drawn first: two for
  evil (cruel, greedy, deceitful, ...) or good (generous, merciful, just,
  ...), one for law or chaos
  (an evil person from pools of their own: legalistic, lawless, violent).
  They are the second sentence of the text, and the second one of good
  or evil is in the opening line. All other traits have to fit: some are never drawn
  (`NEVER`: nobody evil is compassionate), opposites are refused, and
  some traits mean something else (`SLANTS`): 16 kind-sounding ones in evil
  people (supportive is "helps people so that they owe her something"), 14
  harsh ones in good people (critical is "points out mistakes so that others
  can learn from them"). Work and office have lines of their own for both
  (`GOOD_WORK`, `EVIL_WORK`, ...), family and age for evil people.
  Contradictions keep their plain meaning; the kind ones an evil person can
  have are loyal, protective and devoted.
- Hiding it (the user's wish, 2026-12-15): some evil people pass for decent,
  and some good people do good in secret. Chance 50 % for evil and 30 % for
  good, 12 points more for each secretive trait (`SECRETIVE`) and fewer for
  each open one (`OPEN`), within 5 to 90 %; the domineering, threatening,
  violent and authoritarian cannot hide it. The opening line then says only
  how they seem, the next one what they do in secret (`SECRETS`, by alignment
  trait), and four in ten of those with a partner or close friend have
  someone who knows or suspects. Their lines about work fit: hidden evil only
  has lines nobody would notice, hidden good the ordinary ones.
- Drawing: 2 core traits per letter, then 1 or 2 secondary ones (half each),
  then contradictions from the contradictory pool of a random letter: none
  30 %, one 50 %, two 20 %. So 12 to 18 traits.
- Compatibility: no trait twice. Every trait belongs to a family (what it is
  about); a second trait of a family has its weight x0.12. A person's own
  traits are never from opposed families (`OPPOSED_FAMILIES`) nor direct
  opposites (`ANTONYMS`); a contradiction may cross families, but is never
  the direct opposite of a trait they have.
- Background (`BACKGROUND`): race, class, profession category, wealth, both
  axes of alignment, age, ability scores (8 or less, 14 or more), four or
  more friendly or unfriendly relationships, children, marital status,
  office and owning a business multiply the weight of traits and families;
  the product stays between 0.05 and 5. They lean, they do not decide.
- Stable: every trait has a fixed random number per person, bent by its
  weight (key = u^(1/weight), highest first). So when one fact changes, most
  traits stay.
- Text: the profile lists all traits, the text tells only some of them. Two
  paragraphs: what the person is like (an opening line with two core traits,
  then one or two other traits per letter in one sentence), and what does not
  fit plus their life. A contradiction is set against what the person is
  usually like, by the letter it goes against ("Although she likes order,
  she decides things on the spur of the moment."). Two to four sentences come from the
  person's life: work (by category and J or P), class, office, a named close
  friend or enemy, partner, children, faith, wealth (NPC classes only: an
  adventurer's is gear) and age.
- Style (2026-12-15, after the user found a first version, made of witty
  stand-alone lines, vague to the point of senselessness): say plainly what
  the person is like and does. No riddles, no metaphors, no filler.
- Repetition: three phrases per trait, combined in pairs; the person's name
  replaces He or She after three sentences in a row that begin with it.
- Not stored: worked out when the page is opened, from the settlement's seed
  and the person's number, like the building descriptions. Hand edits (type,
  wealth, relationships, ...) show at once, towns generated earlier have
  descriptions too, and `GENERATION_VERSION` did not change. Editing the
  catalogue changes existing descriptions, and people imported into a
  settlement with another seed get another description.
- New phrases must be plain and claim nothing the settlement may
  contradict (a spouse, a child, a shop).

## Looks and portraits
Decided with the user (2026-12-15); all seven races
of the Player's Handbook.
`engine/looks.py` (what someone looks like), `engine/portrait.py` (the
drawing), `engine/jewellery.py` (what jewellery they wear, its drawing and
words), `engine/armour.py`, `engine/weapons.py` and `engine/holy_symbols.py` (the
same for armour, slung weapons and holy symbols), `engine/cloth.py` (garment outlines and folds),
`engine/drawing.py` (colours and curves for all), `world/looks.py` (gathers the facts). Only living adult inhabitants
of a race in `looks.RACES` have looks; the others keep the placeholder.

- Nothing is stored but `Person.has_portrait`, which says that the owner
  pressed "Create portrait" (the user's wish, for speed: no portraits are made
  up front). Looks follow from the seed, the person's number, their ancestors
  and what is on their sheet, so `GENERATION_VERSION` stays and existing
  settlements have looks too. A person added to another settlement looks
  different there. Changing the order of random draws in `looks.py` changes
  everybody's looks: give new traits a generator of their own.
- Inheritance: every trait has two values. A child gets one of the mother's
  two and one of the father's, each hardly changed (spread 0.04), and shows a
  mixture that leans to either side (8 to 92%). So siblings differ, some take
  after one parent, and a grandparent's nose can come back. Skin tone stands
  for many small traits, so a parent passes on a mixture of its two values
  (20 to 80%) and the child's lean is smaller; with a plain choice two dark
  parents could have a pale child. Red hair needs a red value from both. Dark
  eyes prevail. Parents who are dead or live elsewhere count like the others;
  an unknown parent is drawn.
- Types (the user's wish, 2026-12-15, for more variety): head (oval, round,
  square, heart, long), nose (straight, hooked, snub, broad, flat, narrow),
  eyes (almond, round, hooded, narrow, downturned), mouth (even, curved, wide,
  full) and ears (plain, attached, narrow, standing out, long-lobed), in
  `portrait.TYPES`. Elves add the angular head and slanted eyes, and four
  shapes of pointed ears (upright, swept, leaf-shaped, sideways), which humans
  carry too but never show. Everyone has two of each, one from each parent, unchanged.
  One is shown, with up to 25% of the other mixed in, and the sliding shape
  traits come on top. They have random generators of their own.
- People without known parents: skin tone over the whole range (beta 1.5,
  1.9), hair, eyes, curls, nose and lips loosely with it.
- Elves (project decisions; `looks.RACES`, `ELF_MEANS`): narrower faces, high
  cheekbones, tilted and larger eyes, thin arched brows, long pointed ears, no
  beard and no balding. Age shows half as much as in humans. Two traits of
  their own: elven eyes (amber, silver, bright green, violet, bright blue; one
  value is enough) and elven hair (white-gold, silver, golden, copper,
  blue-black; takes both values). They often wear leaf ornaments, temple
  braids, wrapped tunics, high collars, headbands and ear cuffs.
- Half-elves: a child of a human and an elf inherits like any child, so nothing
  is made up for it. One whose parents are unknown gets one value of each trait
  from a human and one from an elf. Their ears are slightly pointed whatever
  the parents are, they may have beards and go bald, and age shows 0.8 times as
  much. Elven eyes are therefore common in them, elven hair only appears when
  both parents carry it. The race comes from the sheet, so a person whose race
  is changed by hand keeps the family's features under the new race's ears and
  height.
- Dwarves, gnomes, halflings and half-orcs (project decisions; `looks.KIN`,
  `RARE_EYES`, `RARE_HAIR`, `_kin_style`): skin runs over the whole range in all
  of them. Each has usual hair and eye colours and one or two rare ones (a rare
  eye colour needs one value, rare hair both), head, nose, eye and ear types of
  its own, and a `frame` (shoulders, neck, how low the neck sits).
  Dwarves: broad faces, short thick necks, every man bearded (full, long,
  braided, two braids, forked with rings), women without beards (off by default;
  a switch may come). Gnomes: small faces, big eyes and noses, large pointed
  ears, fair hair standing up, pointed beards, vests, pointed caps, goggles for
  those in fine crafts. Halflings: small round faces, curls, small pointed ears,
  sideburns only, vests. Half-orcs: one value of each trait from a human and one
  from an orc if the parents are unknown; heavy jaw and brow, tusks, small
  pointed ears, skin mixed with grey or grey-green by an inherited trait
  (`cast`) that a human parent halves; shaved sides, locks, fur.
  The weight of the small races hardly differs in the SRD, so how slim or stout
  they look is drawn separately.
- Height and weight: SRD, "Random Height and Weight". The height trait decides
  how high the 2d10 falls (elves 2d6, half-elves 2d8,
  half-orcs 2d12, the others 2d4), so tall parents have
  tall children; 2d4 (elves 1d6, dwarves and half-orcs 2d6,
  gnomes and halflings x 1) are thrown for the weight. Build (gaunt to very fat) follows from weight for height,
  strength, wealth and bodily work.
- Age: 0 at adulthood, 0.3 at middle age, 0.65 when old, 1 when venerable.
  It brings lines, grey hair from an inherited onset, and balding in men. Hair
  styles for old women are mostly buns and braids. Just grown up: at most
  stubble.
- Clothes: the armour they own (always, the user's wish, 2026-12-16), else robes for religious and magical
  work, an apron for crafts and kitchens (leather for smiths and the like), a
  hood on the shoulders for some outdoor workers, doublet or gown for the rich and for those who own fine outfits, tunic,
  gown or shirt with jerkin for the rest. Colours and trim go with wealth.
- Armour (`engine/armour.py`, the user's wish, 2026-12-16): every armour of the
  SRD has a drawing of its own: a coat quilted in diamonds (padded), a leather
  cuirass with shoulder caps (leather, with rivets for studded), hides with a fur
  mantle, a chain shirt over a quilted collar, mail under a surcoat
  (chainmail), scale mail in steel or bronze, a breastplate on straps over an
  arming coat, splint and banded mail over mail, half-plate (breastplate and
  shoulder plates over mail) and full plate. Someone who owns several wears
  the heaviest (`armour.WORN`, in that order). Its leather, the scales' metal and the colour of quilts and hides
  come from a generator of their own. Necklaces and pendants are worn over
  armour, as over clothes (the user's wish, 2026-12-16; before, only a holy
  symbol was), and no hat.
- Slung weapons (`engine/weapons.py`, the user's wish): an owned spear or
  polearm (shortspear, spear, longspear, javelins in threes, trident, halberd,
  glaive, guisarme, ranseur) and an owned bow or crossbow (short, long and
  composite bows; light, heavy and repeating crossbows) are always shown,
  one of each kind at most (the first in `BOWS` and `SPEARS`), on opposite
  shoulders; a generator of its own picks the side. They are drawn behind
  the hair and body, so only what rises above the shoulder shows. They rise
  far enough out to stand beside hair that falls to the shoulders (which
  reaches up to 37 beyond the skull); a strap crosses the chest, for a bow
  its string.
  Near life size, within the picture (the user's wishes, 2026-12-16: a
  crossbow looked like a toy, then at full life size long weapons left the
  picture by far): about 6.5 picture units to the centimetre (`weapons.SIZE`),
  a little under the 7.5 of the head and shoulders: spear shafts some 2.5 cm
  thick, spearheads 15 to 25 cm, a light crossbow's prod some 40 cm across
  and a heavy one's 50 (two thirds of life), a lute's body 35 cm across.
  Everything slung stays within the picture: a spear's or polearm's shaft
  ends where its head (`HEADS`) reaches just under the top (`TOP`), a longbow
  reaches there too, and a polearm with a wide head (`WIDE`, blades facing
  outwards) rises close enough to the head to keep its blade within the
  sides (`EDGE`); a lute and bagpipes likewise. A crossbow is slung across
  the back as it is carried: the stock rises from the other hip, leaning 24
  degrees out, and the prod lies behind the shoulder, tilted with it, its
  inner arm hidden behind the head. A bow with arrows and no spear
  brings a quiver over the other shoulder. Lances and hand crossbows are not
  slung, nor are shields (not drawn: hardly seen in a bust).
- Instruments (the user's wish): an owned musical instrument goes on a
  shoulder that weapons leave free, chosen by the subject of the person's
  best Perform skill: a lute for string instruments (and for any other
  subject, or none), bagpipes for wind, a frame drum for percussion. A
  quiver needs the other shoulder free of instruments too.
- Everyday clothes (`looks._everyday`, the user's wish): tunic, jerkin and
  plain gown are only the first choice; a generator of its own then picks the
  cut (smock, bordered tunic, laced shirt, vest, for women also kirtle and
  shawl; a gown with a wide neckline for the rich), undyed linen, stripes or
  checks (30%), patches for the poor and kerchiefs.
- Women's figure (the user's wish): `bust`, from build, shades the cloth, and
  about half of the kirtles, laced shirts and wide gowns have a low neckline
  (fewer with age and for religious and healing work, more for performers).
  Both only from 18 years on, although humans count as adults at 15 and
  half-orcs at 14 here: `looks` gives younger ones neither, the drawing
  ignores a low neckline without `bust`, and a test holds both.
- Jewellery (`jewellery.choose`): one necklace at most, earrings, a brooch, each
  with a chance that grows with wealth, and a holy symbol besides if one is owned. A chain
  of office for office holders; else chain (1 or 2) with one of 8 pendants
  (gem, drop, medallion, crescent, star, locket, key, leaf), pearls, ribbon
  round the neck, torc or beads for the well-off, and beads or a cord with a
  tooth, shell, wooden disc, leaf or medallion for the others. Six kinds of
  earrings, four of brooches, four of circlets. Metal and stones go with
  wealth: copper and bronze for the poor, no gold below 300 gp. The pieces are not
  on the equipment list. Jewellery and marks have random generators of their
  own.
- Holy symbols (`engine/holy_symbols.py`, the user's wish, 2026-12-16): each of
  the 38 deities of the rules data has an emblem after its "symbol" (Pelor's
  sun face, Moradin's hammer and anvil...), in silver or wood after the item,
  with coloured inlays where the symbol names colours. It hangs on a chain of
  its own (a thong for wood) below where any other pendant hangs, so both can
  be worn without overlapping. A deity added in the rules editor, or a
  symbol owned without a deity, shows a plain sun disc. The words name the
  deity ("a silver holy symbol of Pelor").
- Marks: freckles (inherited), scars by level for martial people, dirt for the
  poor and those who work outdoors, soot for smiths and the like.
- Sickness (the user's wish, 2026-12-16): while a disease outbreak is real
  (applied, see "Outbreaks"), those it has made ill show it on the face, more
  strongly when bedridden; incubating shows nothing. `world/outbreaks.illness`
  reads the person's state from the outcome, `looks.SIGNS` says what each of
  the rules' diseases shows (project decisions after the SRD texts): filth
  fever flush, sweat and pustules; red ache flush and a red rash; slimy doom
  pallor and weeping sores; mummy rot ashen grey-brown skin, sunken cheeks
  and sockets and dry, cracking, flaking skin;
  blinding sickness pallor, dark rings and clouded eyes; devil chills pallor,
  blue lips and rings; demon fever flush, sweat, dark veins at the temples
  and rings; mindfire a burning red brow and temples, bloodshot eyes and
  sweat; cackle fever flush and sweat;
  the shakes pallor, rings and sweat. Diseases of one's own show what goes
  with how they are caught (`SIGNS_BY_INFECTION`: contact flush and
  pustules, injury also sweat, inhaled flush, sweat and rings, ingested
  pallor and rings). Pallor mixes the skin colour with grey, the word for the
  skin stays. Those who recovered from a disease with pustules or sores keep
  pockmarks. The description says it ("She looks ill: flushed with fever
  and sweating, with pustules on the face."). Signs and pockmarks have random
  generators of their own, so nothing else in the portrait changes; undoing
  the outbreak takes them away.
- The town's colours on its watch (the user's wish, 2026-12-17;
  `engine/livery.py`): members of the watch (see "Organizations") wear a
  tabard over garment or armour, in the two tinctures of the settlement's
  arms (the field, and the ordinary or else the charge), the second as a
  band along its edge, with the arms small on the chest
  (`heraldry.badge`: field, divisions, ordinary and charges, drawn straight
  into the portrait as paths, so the PDF sheet can draw them too; no crown,
  branches or what lies behind). Commanders and captains have a gilt line
  inside the band (silver on a gold tabard); investigators wear their own
  clothes with only a badge of the arms. The tabard lies under shoulder
  plates, gorget, weapon straps, necklaces, cloaks and hair. Derived from
  the arms when drawn, so editing the arms changes the tabards; no
  `GENERATION_VERSION`.
- The town's colours on its office holders (the user's wish, 2026-12-17;
  `engine/regalia.py`): official positions only (government, law, the
  army, envoys, the town's clerks and keepers; not priests, guildmasters,
  merchants or the underworld), by role slug in `ROLES`. Nine kinds, a
  person with several offices wearing the first: rulers a mantle of state,
  heads of the town a chain of office with the arms on its badge, judges a
  shoulder cape, councillors and ministers an open gown with facings,
  commanders and officers a sash over the shoulder, heralds a tabard with
  the arms large (a town crier a coat halved in the two colours), envoys a
  medallion on a ribbon, clerks, treasurers, the learned and the town's
  mages a stole, keepers of markets, tolls, the harbour and the water a
  badge. The harbour's officials add a sign of their own (`SIGNS`, the
  user's wish, 2026-12-21): the harbourmaster an anchor, the pilot a whistle
  on a cord, the water bailiff an oar (the historical sign of that office),
  the quay keeper a coil of mooring rope over the shoulder (nothing at the
  belt shows in a bust); silver, in the poorest towns pewter; only with the
  badge, not with a higher office's dress. All in the two tinctures of the livery. A grade of 0 to 3 makes
  them finer: (size − 1) / 2 + (wealth − 50) / 35, + 1 for a capital,
  rounded (pewter, silver, gold; wool, fur, ermine; a rosette, the arms in
  enamel, a gold fringe). A seeded variant (`make_rng(seed, "regalia",
  index)`) picks the links of a chain, the stripes and shoulder of a sash,
  the colours of a stole. Mantles, gowns and judges' capes are worn instead
  of a cloak; members of the watch keep the watch's tabard; the plain chain
  of office of `jewellery.py` stays for holders of unofficial roles
  (guildmasters, high priests). Derived when drawn: no
  `GENERATION_VERSION`. The kind per role lives in engine code; it could
  become a field of the rules' roles later.
- Armour details: on full plate the necklaces pass under the gorget and the
  pendant hangs below it; the gilt edge of half-plate's shoulder plates
  follows their outline; buckles lie across their strap, turned with it.
- The drawing is an SVG of 400 x 480 (about 160 KB, up to 300 KB in mail; 40 ms;
  sent gzipped, about a quarter of that). Paths are written short
  (`drawing.compact`: relative coordinates in tenths, so no error adds up;
  no separators or repeated commands SVG can do without), round caps and
  joins and `fill="none"` are set once on the picture, put together from
  parts: background, hair behind, neck, clothes, ears, head, eyes, nose, mouth,
  lines of age, marks, brows, beard, hair, headgear. `Face` works out
  measurements from the shape traits, fullness, strength and age, and every
  part is placed by them, so all parts fit thin and wide faces. Clothes follow
  `Face.over_shoulder`, the line of neck and shoulder a little higher, so no
  skin shows beside a collar. Necklaces are laid with the garment: they pass
  behind the neck, under a standing collar, a hood and a cloak. The picture is cut to 4:5, the placeholder's
  shape. 26 hairstyles, 19 kinds of clothes and 12 of armour, 11 of headgear, 11 of beards. Pointed ears lie
  over the hair; hoods, headscarves and linen caps cover them. Style: inked
  outlines with shading and single strands of hair, not a cartoon (the user's
  wish; may still change after feedback).
- Palettes (the user's wish, 2026-12-17): every race's colours are rules
  data, `Race.palette` (`races.json`, `load_srd`, the SRD reset): lists of
  [colour, word] for skin and hair (light to dark), red hair, light and dark
  eyes, and the special eyes and hair (the elven colours for elves and
  half-elves, the rare ones for dwarves, gnomes, halflings and half-orcs;
  humans have none). The superadmin edits them in the rules editor with
  colour pickers and words (`rules/editor.py` PaletteEditor,
  `static/js/palette_editor.js`), 2 to 16 skin colours, 1 to 16 of the
  others; `looks.clean_palette` checks them (the model's `clean()`), and a
  list that is wrong falls back to the built-in one when drawn. The race's
  page shows them. People fall along a list by their inherited traits as
  before, so a longer list spreads them over more colours; elven eyes and
  hair always come from the elves' palette, also in a human with elven
  blood. Empty = the built-in colours (`looks.default_palette`), which are
  what `races.json` holds, so nobody's looks changed. Derived when drawn:
  editing a palette changes the portraits of every settlement at once.
- Not yet: editing looks by hand.

## Bookmarks and notes
`world/marks.py`, `world/mark_views.py`, models `Bookmark` and `Note`. The
owner bookmarks people, businesses, districts, buildings and open places
(squares, parks, gardens) and writes one note per person (light records
included) or business. The page "Bookmarks and notes" of the settlement lists
them all; "My bookmarks and notes" in the menu under the user's
name lists those of all settlements.
- Where: a button under the title of a person, business or district, with the
  note below it, and a button in the map's panel. In the panel a building with a business bookmarks the
  business, which has a page of its own. The list opens the map at a
  building or place (`?building=`, `?place=`).
- A note shows the day and time it was first written; both text and time can
  be edited, and the note deleted, with the icons beside it (pages of their
  own, as for settlements). Times are in the browser's time zone
  (`core/middleware.py`, from a cookie set in `templates/base.html`).
- They survive generating again, which deletes every person, business and
  district. So they hold no link to a row but a `key` (person number,
  "<business type>#<number>", district number, index on the map) and a
  `trace` of what they were put on: a person's name and race, a business's
  name and deity, a district's type and race, a building's or place's
  corners. Before the rows go, `refresh()` takes over names changed by hand;
  afterwards `settle()` compares. Same trace: same target.
- Anything else makes the mark `lost`: it is listed under "No longer found"
  with the name it had, never shown on the page of whoever has the number
  now, and finds its target again if a later generation brings it back. A
  name given by hand is undone by generating again, so a renamed person's
  note ends there too; the confirmation page says so.
- A building is its plot, not its residents: the list names whoever lives
  there now.
- `settle()` runs at the end of generating (people, businesses), when the
  districts are remade and when the map is redrawn, also after a new
  `MAP_VERSION`.

## Saved people and businesses
`world/library.py`, model `SavedEntry`: a user keeps people and businesses
under their account and adds them to any of their settlements, from the
page "My saved people and businesses" (menu under the user's name) or the
import boxes. An entry is the file the export would give, so it outlives
its settlement, and adding it is the import of that file: new numbers, a
business with its owner, staff and stock, counted as edited by hand. At most
500 entries per user. Bookmarks and notes are not part of it.

The button beside the bookmark button saves or removes the copy. An entry
remembers whom it was saved from like a bookmark does (settlement, key,
trace, lost; `world/marks.py` keeps them up to date), so the button is right
after hand edits and after generating again. The copy itself stays as it was
when saved: to renew it, remove it and save again. If the source is lost or
deleted the entry stays; saving the very same person again links it instead
of making a second one.

## Hooks and rumours
`engine/hooks.py` (casting, drawing, putting the text together),
`engine/hook_wording.py` (the 38 kinds and their sentences),
`engine/hook_people.py` (sentences chosen by character),
`world/hooks.py` (gathering the town, storing, showing),
`world/hook_views.py`, models `Hook` and `HookLink`. Not part of generation:
they are read off the finished town, so they do not change
`GENERATION_VERSION`.

A hook has a title, the situation, what is really going on, who knows
something, what happens if nobody acts, and 2 or 3 rumours (one true, one
false, often one half true), each with how and where it is heard and a
Gather Information DC (true 15-20, half 12-17, false 8-12). By the user's
decision hooks have no difficulty rating; they name no monster statistics.

**Casting.** Every kind has a function in `CASTING` that looks for its
situation in the town: a vacant seat needs a vacant office, a feud two people
who are hostile to each other, a shortage a needed resource the town lacks,
an inheritance a dead person with two living children here. A kind that finds
nothing is left out. The kinds are then drawn by weight; the settlement's
conditions raise some (bandit country: bandits 1 to 8). Number by size
(`HOOKS_BY_SIZE`, 2 in a thorp to 12 in a metropolis). At first no kind comes
twice and no group (power, people, trade, crime, faith, town and country)
fills more than a third. Nobody is in two hooks. Who is behind it is drawn
55% evil, 27% neutral, 18% good where the part allows it.

**Alignment and character.** The text is put together from separate draws,
each from the lines that fit the person:
- how the seeker asks: one of the trait families of their character
  description, the first ones more likely;
- what they offer: 8% of their wealth give or take, rounded; the wording by
  purse and by good or evil;
- the truth: each kind has its own truths for an evil, neutral or good
  culprit. Those of evil people can be dark (murder, trade in people);
  good and neutral people have an understandable reason, or only look guilty;
- why: the culprit's own alignment trait (evil and good) or trait family
  (neutral);
- how the town sees an evil culprit, by whether they hide it, and perhaps a
  secret, the very one their own page tells;
- when confronted: evil by law and chaos, others by trait family;
- the witness: their tie to the culprit and what makes them talk, by
  alignment and traits.
A truth that begins with "~" means the culprit did nothing to be sorry for:
then comes a line on how they help instead of a motive and a confession.
People without a personality type (generated before there was one) get the
lines for anyone.

**Stored.** Hooks are drawn the first time the page is opened
(`Settlement.hook_draws` counts the draws and is part of the seed, so the same
town gives the same hooks in the same order). Names are stored as tokens
(`[[culprit|given]]`) and filled in when shown, so they are links and follow
a rename. Whom a hook names is in `HookLink`, which follows its target like a
bookmark (see "Bookmarks and notes"); who is gone keeps the old name without
a link. Generating the people again forgets the hooks, and the next opening
draws new ones; hooks marked as played, bookmarked or with a note stay, also
with "Draw others".

**Pages.** "Hooks and rumours" (button on the settlement's page): the hooks,
the truth folded away; add one, draw others; replace, remove, mark as played,
bookmark or note a single one. "Rumours for the players": the rumours alone in
mixed order, without verdict or DC, for printing. A person's and a business's
page say what they are "Involved in". All of it is for the owner only, and
part of the settlement's ZIP.

**Groups in hooks.** Five kinds need an organization (see "Organizations"):
a mercenary company unpaid by its last employer, deserters from a company,
a war between two criminal groups (needs two), a watch officer in the pay
of a criminal group, an adventuring party that has not come back. A town
without such groups never draws them.

## Secrets

Every living adult inhabitant hides a few things (`engine/secrets.py`,
`world/secrets.py`; decided with the user 2026-12-17).

**How many.** Most adults 2 or 3 (1: 10 %, 2: 50 %, 3: 35 %, 4: 5 %);
office holders 3 to 5 (45 / 35 / 20 %). Children have none.

**How serious.** Embarrassing (people would laugh), ruinous (it would cost
work, office, marriage or good name) or deadly (the gallows, or their own
group would kill them). The severity of each secret is drawn first, 6 : 3 : 1,
bent by alignment: evil people have deadly ones about 2.5 times as often and
ruinous ones 1.4 times; good people deadly ones a third as often. An office
holder whose secrets came out all embarrassing has the last one drawn again
from the serious ones.

**What fits.** The tables are keyed by what the person is: anyone; their
work (profession category); owning a business; class (arcane, divine,
sneaks, soldiers, and paladin, assassin, monk, bard, aristocrat, druid,
blackguard, commoner, expert of their own); their group by kind, with more
for its leaders; their offices, by role category (all fifteen) and for any
office; family (married, courting, widowed, single, parents); wealth (poor
under 30 gp, rich from 1,500 gp); race (all seven); faith. Every table has
at least ten entries (2026-12-18: 69 tables, 758 entries), so two people of
the same work, class or group rarely share one; adding entries changes no
stored secret. Within a severity each source has a weight (offices
4, groups 3, anyone 3, work and family 2, ...) shared among its entries; an
entry can be for some alignments only (a poisoner is evil), need someone (a
partner, a close friend, a foe, a child, a lover among their friendly ties)
or be ruled out (who reads cannot hide that they cannot). At most two from
the "anyone" table and one from each other.

**Against the grain.** One person in seven has a secret that does not fit how
they seem, from tables by alignment and by group or office: the evil gang
member who warned a family the gang meant to rob (deadly, for the gang would
kill them), the evil boss who gives to the orphans, the good judge who once
destroyed a paper against the law, the watchman who lets hungry thieves go.
Marked "against the grain" on the page.

**Who knows, what would happen.** Nobody, a few who have guessed, a close
friend or the partner (not for an affair), or a foe who suspects it and
looks for proof (more often for deadly ones). A sentence says what would
happen if it came out, by its kind (law, work, office, marriage, group,
faith, family, debts) and worse for the deadly ones.

**Stored.** Drawn the first time the person's page is opened, after their
relationships, from stored facts only, and stored (`Secret`,
`Person.secrets_made`); they stay until the people are generated again.
Names are tokens (`[[confidant|full]]`) with the indexes in `people`, so the
page links them. The owner can edit one (the names of the people it was drawn
with become links again), remove one, draw one more or draw all again. Not on
the PDF character sheet. Part of the settlement's ZIP (a person whose secrets
were not drawn yet draws them after the import).

**Hooks.** Only deadly secrets feed hooks: the kind "A deadly secret"
(`dark-secret`) casts someone with one, the person it names (if any) as the
victim, and the foe who suspects it, if free, as the one who asks for help.
The secret is the truth and a true rumour. People whose page was not opened
yet get their secrets drawn the same way for this; the culprit's are stored
with the hook, so their page shows the same.

## Organizations
`engine/organizations.py` (plan and ranks), `world/organizations.py`
(storing, rank names), `world/organization_views.py`, model `Organization`,
`Person.organization` and `Person.organization_rank`. Part of generation
(`GENERATION_VERSION` 35).

**Where.** Only from a small city upwards (decided with the user): smaller
places have watchmen and a few sell-swords, but no groups with ranks. Every
member is an inhabitant who already exists; nobody is made for a group.

**Which groups.**
- *The watch*, one for the town: the staff of all watch houses and
  gatehouses, based in the first watch house. Its size follows those
  businesses, which are weighted by militarization and are more common where
  monsters threaten (1.5), on the frontier (1.3) and in bandit country (1.3).
- *Mercenary companies*, one per mercenary company business: its staff plus
  free fighters, barbarians, rangers, paladins, warriors, adepts and clerics
  (5-15 in a small city, 10-30 in a large one, 15-45 in a metropolis).
- *Criminal groups*, only when the owner ticks "Criminal organizations" on the
  settlement form: one per thieves' guild, assassins' or smugglers' business,
  staff plus free rogues, bards, warriors, experts and the like who are not
  lawful (3-10, 5-20, 10-40; assassins and smugglers a third of that).
- *Adventuring parties* (2, 4 or 8): free people of an adventuring class at
  level 2 or more, 3 to 6, no more than 2 levels apart from the first, whose
  alignments are at most one step apart on each axis; they prefer roles they
  lack (front, skill, arcane, divine). They meet at an inn or tavern.
"Free" means without a job, a business of their own or an office, adult or
middle-aged. Nobody is in two groups.

**Ranks.** Like a small town government: who leads, a few specialists, and
ranks that grow with the group. Mercenaries: captain; from 60 members a
chaplain, a scout captain, a paymaster and two lieutenants; from 15 a healer,
a quartermaster and a sergeant per 10; below 15 a second. The watch:
commander, an investigator per 30, a captain per watch house when there are
two or more, a sergeant per 8 from 6 members. Criminals: boss, spymaster,
treasurer, from 8 a fence, a lieutenant per 15 (a second below 15), an
enforcer per 5. Parties: a leader; the others are named by role. Ranks are
filled in that order, each by the member whose class fits it best (a cleric
for chaplain, a ranger or rogue for scout captain, an expert for paymaster)
and then by level; a rank no class fits goes to the highest level left. The
rest are members.

**Signs** (`engine/org_arms.py`, the user's wish, 2026-12-16/17). Each kind
shows itself as such groups did. Derived when shown, like the town's arms,
from the seed, the group's number, its name and (for a party) its members'
ranks; renaming a group can change it; no `GENERATION_VERSION`.
- *Mercenary companies*: a standard on a pole (the banner drawing of
  `engine/heraldry.py`: pointed, swallow-tailed or fringed), after the free
  companies and the landsknechts. A plain field (3), halved per pale (2), per
  fess (1.5) or per bend (1), in a colour and a metal, with one charge
  counterchanged on a divided field. The name's adjective sets a tincture
  (Black and Iron sable, Red, Crimson and Bloody gules, Golden or, Silver,
  White and Grey argent, Steel azure); its noun the charge (Boars a boar,
  Wolves and Hounds a wolf's or hound's head, Lions a lion, Bears a bear,
  Hawks an eagle, Ravens a bird, Lances and Spears a spear, Blades and
  Swords swords); otherwise sword 3, spear, lion and wolf 2, eagle, boar and
  bear 1. Members wear the arms as a badge on the breast; lieutenants and
  seconds a sash in the company's two colours besides; the captain the
  finest sash, fringed in gold, with the arms in its rosette.
- *Adventuring parties*: a round badge with a silver rim, after the livery
  badges retainers wore: one charge in a metal on a colour or the other way
  round. From the name (Lanterns and Torches a flame, Stars and Compass a
  star, Seekers and Pathfinders a key, Oaths a book, Wanderers a bird,
  Shields a tower, Blades a sword), else from what the members do: front
  line a sword, healer a cup, arcanist a book, scout a key, weighted by how
  many. Members pin it on.
- *Criminal groups*: no arms, which would give them away; a secret mark in
  chalk, after the signs of thieves and tramps: a hand, knife, rat, hooded
  head, mask, crow, lantern, three strokes under a bar, two linked rings,
  thorn, key or eye, by the name's noun or else at random; plain, struck
  through or in a circle. Shown on a patch of dark stone; members wear
  nothing of it.
- *The watch* bears the town's arms (its tabard, see "Looks and portraits").
- An office comes first: a member who also holds an official position wears
  its regalia instead of the group's sign.
- The group's page shows the sign and a sentence about it
  (`organization_sign_svg`). For the company standards four charges were
  added to the arms (wolf or hound, lion, bear or bear's paw, spear or
  lance); the town's arms can use them in the editor.

**Names.** Drawn from patterns and word lists by kind ("The Iron Company",
"The <town> Watch", "The Crooked Knives", "The Lucky Pathfinders", or after
the leader's family: "<family>'s Blades").

**Pages.** "Organizations" on the settlement page lists them; each has a page
with its members by rank, linked from the members' pages and from its base.
The owner can rename a group, move its base, change ranks, drop members and
add inhabitants. Part of the settlement's ZIP (`organizations.csv`).
Generating the people again replaces them.

## Outbreaks
Diseases, and cults as a second kind (`Outbreak.what`; "Cults" below).
`engine/plague.py` (the spread), `world/outbreaks.py` (gathering, storing,
making it real), `world/outbreak_views.py`, models `Outbreak` and
`OwnDisease`, rules data `rules.Disease` (`rules/data/srd/diseases.json`).
Decided with the user on 2026-12-15: a layer over the settlement that changes
nothing until asked; a snapshot of any day, no changes by hand in between; up
to 365 days; it does not feed the hooks. Not part of generation.

**Diseases.** The ten of the SRD's table (the demon fever's and slimy doom's
permanent drain and blinding sickness's blindness are only described, not
simulated). The superadmin edits them in the rules editor; every user can add
diseases of their own, which only they see. An outbreak keeps the numbers it
was started with.

**Start.** A person, who is certain to be infected; or a business, open place
or district, where "source_people" are exposed on each of the first
"source_days" (a corpse, a tainted well). Those who pass a place are its
district's inhabitants, the main market everyone, a business its staff and
customers (with its district where they are fewer than ten). Left empty, a
start is drawn: an open place (or, for ingested diseases, a food shop), else an inn or
shop. The start is followed like a bookmark; if it is lost, the owner chooses
another.

**Person by person** (`simulate`), as the SRD has it. Whoever is exposed makes
a Fortitude save (class levels, Constitution, racial bonuses on all saves,
divine grace; no feats, since those are made only when a sheet is opened) or is
infected. After the incubation comes the first damage, then a save each day:
failure means the damage again, the disease's number of successes in a row
ends it. Lost Constitution lowers the next saves; Constitution 0 is death, 0 in
another ability helpless (shown as bedridden). Paladins from 3rd and monks
from 5th level are immune (monks not to magical diseases).
Project decisions: children have 8 in everything and a base save of 0; nobody
is caught twice; the helpless die with 2% a day (the owner can set 0, the rules
as written); ability damage does not heal while ill.

Whom a contagious person exposes goes by circles, each with a slider: for the
household and close family elsewhere a chance per person and day, for work,
the places they visit, the district and the town a number of people per day. `SPREAD` has the usual numbers by kind of infection, tuned on
a town of 8,000. Friends are not a circle: working out everyone's
relationships takes too long (1 ms each). The helpless expose only their
household. Measures, each from a day of choice: the sick stay at home (90%
obey), venues close, districts close, healers care (a healer, by profession,
has six patients, who may use 1d20+6 instead of a failed save), remove disease
(slots of the town's clerics and druids from 5th and paladins from 6th level
who are not ill). The form shows what
the last two come to in this town (`relief`), and the owner can let fewer
help: settings "healers" and "casters", None for all; the most able casters
help first, and healthy ones stand in for those who fall ill. A new outbreak's form suggests the days (`usual_measures`,
project decision): development decides how soon the town notices (day 12 down
to 4, day 3 with the plague condition), healers and casters help if it has any,
sooner with religiosity and magic; keeping the sick at home goes by order (the
mean of militarization and development), closing venues needs order 35 and
comes later in a trading town, closing districts needs militarization 60.

**Places people visit** (2026-12-21). Every adult has one place for company
(business types whose `customers` are drink, entertainment or night, and baths
and barbers), one for daily needs (`customers` daily: bakers, butchers, street
vendors, general stores ...), both in their district if there is one, and a
holy site of their deity. It goes by the rules data, so the buildings of the
peoples and new types take part. Shops for goods, offices and healers do not:
people go there seldom. Whoever works in such a place meets its visitors:
- of the people a visitor meets there, 30% (`SERVED`) are staff;
- the staff meet the same people from the other side (`serving`): 0.3 x the
  visitors of a day / the staff, times the "visits" number, at most 8 times
  (`BUSIEST`), which most taverns and bakers reach;
- with an ingested disease, twice that (`FOOD`) where food or drink is sold;
- closing the venues stops all of it.
The usual "visits" numbers were lowered in return (0.25 to 0.18, ingested 0.1
to 0.06, wounds 0.05 to 0.04, cults 0.25 to 0.16), so that outbreaks are as
large as before on average: compared on towns of 3,000, 6,000 and 13,000. What
changed is who matters. Averages for cities use `STAFFED` instead. An ingested
disease without a chosen start begins half the time where food is sold.
Outbreaks keep the outcome they had until they are worked out again.

**By district** (`simulate_districts`), where no people are generated: cities
above 120,000, or any town before its people are. 600 ordinary people go
through the same course; the shares of them in each state so many days after
infection move averages for each district. No names, no chance, nothing to
make real.

**Making it real.** The dead of the chosen day become deceased (0 years ago),
partners are widowed (courting ones single), offices fall vacant, businesses
go to an adult of the household, else to the most experienced of the staff.
The settlement's population figure, an input, stays. `Outbreak.applied` holds
the old values of exactly what was changed; undo puts them back and leaves
other edits alone. One outbreak at a time can be real, and it cannot be
changed or deleted until undone. Generating the people again clears outcomes
and applied deaths (`reset_outbreaks`). Outbreaks are not part of the ZIP
export yet. While an outbreak is real, everyone it has reached by that day has
a note on their page (`status_note`): read from the outcome, not stored with
the person, so undo removes it. It is not on the PDF character sheet, which
may be handed to players.

### Cults
`engine/cult.py` (how a cult grows) and `world/cults.py` (its faith, settings,
leader and making it real); everything else is shared with the diseases. The
fields named "days" hold weeks here, up to 52. Decided with the user on
2026-12-15: by the week, adults only, any deity or cause and any alignment. All
numbers are project decisions, at the top of `engine/cult.py`.

**Start.** A person, who leads it as a fanatic; or a business, place or
district where a preacher from elsewhere speaks to "source_people" in each of
the first "source_days" weeks. Left empty, the leader is drawn from the ten
with the highest half level + half Charisma among those nearest to the cult's
alignment. The DC is 10 + half the leader's level + Charisma modifier (15 for
a preacher from elsewhere) unless the owner sets one.

**Stages.** Whoever is approached makes a Will save (class levels, Wisdom,
racial bonuses on all saves, divine grace): failure makes them *curious*,
success makes them harder to win the next time (+2). The curious save every
week: failure makes them a *member*, the second success turns them away
(*left*, final). Members turn away if they beat DC + 5; after four weeks a
failed save makes them *fanatics*, who stay. *Arrested*: see below.

**Who is open to it** (`openness`, a modifier on the save): each step between
the alignments, from -2 for none to +6 for four; -4 for followers of its deity,
+1 for those of another, +2 if devout; -2 for the poor (wealth below 65 gp) and
for the widowed; 1 each for intuitive (-) or sensing (+) and feeling (-) or
thinking (+) personalities. Few friends are not a factor.

**Whom a member approaches.** As for diseases, with friends as a circle of
their own: close and amicable relationships, stored or as they would be made
(`world/cults.py` `_friends`; only members need theirs, so it is fast enough,
and above 20,000 inhabitants only the stored ones count). Everyone beyond
household, family and friends is approached less often by a secret cult.
Members who serve customers reach many more of them, as with diseases
("Places people visit"), and members look for such people: whoever they would
approach beyond family and friends is swapped half the time (`SOUGHT`) for a
second random one if that one serves customers.

**Discovery.** Whoever refuses or leaves may tell the watch (4% at secrecy 50,
0 at 100, 8% at 0; more for lawful people, and for good ones if the cult is
evil; less if it is not evil). Three reports and the watch knows; more in
places above 8,000 inhabitants, with the square root of the population. From
then on members approach strangers less (x 0.4), and the preacher is gone. The
town's measures count from that week: arrests (the watch looks into a number of
members a week; 30% are taken, fanatics 20%; without its leader the DC falls by
4), sermons (+2 on the saves of those who hear
them: the share of the town's holy sites that preach, setting "temples", None
for all), venues watched. `usual_measures` and
`watch_strength` suggest them by militarization, development and religiosity.

Tuned on a town of 8,000: an evil cult mostly stays below a hundred people and
is broken up within the year, a neutral or good one can reach a third of the
town. `simulate_districts` gives averages close to these.

**Making it real** (`convert`). Members and fanatics of the chosen week follow
the cult's deity, if it has one; fanatics also take its alignment, unless one
of their classes forbids it. Clerics, paladins, druids and adepts keep both.
The arrested only get their note, since the settlement has no prisoners. Undo as
for diseases; one outbreak or cult at a time.

## Progress view
`static/js/generate_progress.js`. The generate buttons send their form in
the background; a dialog shows a progress bar, the current step and a
small 3D d20 (the landing page's die, below) that tumbles: it turns once in
2.5 seconds about an axis that itself drifts. On failure it stops and turns
red. The dialog never scrolls: its box includes the padding, the die turns
inside a fixed 96 px stage that clips it, and the status line is cut to
two lines. `generate_people(progress=...)` reports the share done and the
step; the view keeps it in Django's cache (the default local-memory cache,
shared by the requests of one server process), and
`people/generate/progress/` returns it as JSON twice a second. The
background request is answered with JSON (where to go, or that hand edits
need confirming, which then goes the plain way). Without JavaScript the
forms work as before.

Large cities (above `GENERATION_LIMIT`) run as a background job
(`world/jobs.py`, `world.GenerationJob`, one row per settlement): the
request starts a thread in the server process and answers `{"job": true}`;
the progress view then also carries the job's status (running, done,
failed, interrupted) and, when done, where to go. The job writes its
progress to the database only outside the transaction that stores the
people, and to the cache all along. The browser may be closed: the
settlement page shows a running job (`data-running`) and its dialog
follows it again, or tells why it failed. Saving is atomic, so a failed
job leaves the old people. A job whose server process is gone (a restart)
is shown as interrupted and can be started again. Like the cache, this
assumes one server process. SQLite runs in WAL mode with a 20 s lock
timeout (config/settings.py), so pages can be read while a job stores its
people.

Slow pages (the map, opening a settlement, saving a settlement, imports)
show the same die and a running bar while the next page loads
(`static/js/loading.js`, links and forms with `data-loading`); a page that
comes within a quarter second shows nothing.

## Landing page die and favicon
`static/js/d20.js` (shared with the progress view; `static/js/big_d20.js`
places it on the landing page) builds a real icosahedron from its twelve corners:
twenty triangular faces placed with `matrix3d`, numbered so opposite faces
add up to 21, shaded from the accent colour. Decoration only: it keeps an
orientation and a spin (axis and speed), turned a little each frame. It
turns lazily on its own (one turn in 30 seconds). A click pushes the
clicked side away from the viewer: the push's axis lies in the screen,
across the line from the centre to the click, and is stronger further out.
It is added to the current spin, so the die turns faster in the new
direction. The extra speed dies away over a few seconds, and the die keeps
turning lazily along the new axis. Reduced motion: it stands still. The favicon
(`static/img/favicon.svg`) is a d20 in the accent colour.

## Multiclassing and prestige classes
Decided with the user (2026-12-12). Built in steps; each step ends with
the tests passing. Status per step below.

Rules: the SRD multiclass rules (no experience penalties): base attack
bonus and base saves added up per class; hit die and skill points by the
class of each level (four times at first character level, from the first
class); class skills are those of every class; feats by character level,
class bonus feats by class level; class features by class level. SRD class
restrictions hold (a paladin or monk who multiclasses takes no further
levels in it; a barbarian who becomes lawful loses rage).

Model:
- `Person.class_levels`: the class path in the order taken,
  `[{"class": "wizard", "levels": 7}, {"class": "loremaster", "levels": 3}]`.
  `Person.character_class` stays the starting class and `Person.level` the
  total character level: the settlement page, the DMG class quotas, the
  highest level per class and jobs all go by the starting class (prestige
  classes count under it); jobs and roles may prefer prestige classes.
- Prestige classes are `CharacterClass` rows of type "prestige" with
  structured requirements (base attack bonus, skill ranks, feats, arcane or
  divine spell level, specific spells, spontaneous casting, race,
  alignment, class features such as sneak attack +2d6, languages).
  Requirements that cannot be checked (fluff) are left out. The 15 SRD
  prestige classes; their own spell lists (assassin, blackguard) join the
  spell data. A prestige level that adds a spellcasting level advances the
  base class's spellcasting.
- Multiclass guidelines are editable data: each class's likely next
  classes, and weights for prestige classes (level, settlement size, trade
  access, tags, sliders).

Generation:
- The class path is planned right after levels, before ability scores
  (planning backwards): a person's race and alignment limit which paths
  they may aim for; the chance of a second class or a prestige class grows
  with level, settlement size and trade access. Entry into a prestige class
  at the earliest level its requirements can be met, plus noise; then its
  levels up to its maximum; then maybe another prestige class or a base
  class. NPC classes may multiclass and enter prestige classes, rarely.
- Ability scores follow mostly the starting class's priority, partly the
  target class's. Skills and feats are steered toward each requirement in
  time.
- Notable people tend to be higher level: owners and office holders are
  chosen much more strongly by level (the DMG level counts stay exact).
  Everyone with a prestige class is notable.
- Existing settlements: migration to the class path; `GENERATION_VERSION`
  raised. Exports get a `class_levels` column; old files (class and level)
  still import.

Steps:
1. Class path model, migration, export and import. Status: done.
2. Multiclass maths on the sheet and in generation (BAB, saves, hit points,
   skill points, class skills, features, feats, spellcasting per class).
   Status: done. `engine/multiclass.py` does the path maths,
   `world/class_path.py` applies it to the class rows; the sheet
   (`world/sheet.py`), the builder (`world/character_build.py`), details
   and generation use it. Single-class people come out exactly as before (a
   town of 3174 people compared field by field), so the generation version
   stays. Details of the rules as built:
   - Feat grants of all classes are mapped to the character level each
     class level was taken at (`combined_grants`); the starting class still
     decides which feats a person likes. A prerequisite of "fighter level 4"
     looks at the fighter levels only.
   - Each casting class gets its own spells: `Person.spellcasting` holds the
     class with the most levels (the first taken among equals), the others
     under `"more"` in the same shape. Stored are the choices of each.
   - Familiar classes stack (SRD): the master level is the sum of the
     levels in every class that grants one.
   - Deviation: a skill that is a class skill for any of the person's
     classes costs 1 point per rank at every level (the SRD charges by the
     class of the level the rank was bought at). The class an expert picks
     makes every skill a class skill, as for a single-class expert.
   - The sheet warns when the class levels don't add up to the character
     level, and checks each class's alignment and table length.
3. Prestige class data and structured requirements; spell lists.
   Status: done. The 15 SRD prestige classes are `CharacterClass` rows of
   type "prestige" in `rules/data/srd/classes.json` (converted from the SRD
   markdown by a script outside the project; requirements, weights and
   ability priorities written by hand from the SRD text).
   - `CharacterClass.requirements`: structured, checked by
     `engine/prestige.py` (kinds listed there: race, base attack, skill
     ranks, feats with choices or counts, feat types, casting a spell level
     (optionally spontaneous), a given spell, spells of a school, spells
     from several schools, sneak attack dice, a language, martial weapon
     proficiency). Left out as fluff: the assassin's kill, the
     blackguard's contact with an outsider, the dragon disciple's
     "nondragon" and dragon variety. The alignment a class needs is its
     `allowed_alignments`.
   - Spellcasting: a progression row with `"casting": ["arcane"]`
     (`"divine"`, `"any"`, or both for the mystic theurge) adds a
     spellcasting level to a casting class taken before; the hierophant's
     `"caster_level": ["divine"]` adds to the caster level only. The SRD
     lets the player pick the class to advance; the generator always takes
     the class of that kind with the most levels (the first taken among
     equals).
   - Assassin (arcane, spontaneous, Intelligence) and blackguard (divine,
     prepared, Wisdom) cast from their own lists, added to `spells.json`.
     Two SRD list entries are missing: corrupt weapon (not among the SRD
     spells) and protection from elements (a 3.0 spell; 3.5 has no such
     spell).
   - Weapon and armor proficiency of the arcane archer, assassin,
     blackguard, duelist and dwarven defender are in their `equipment`, for
     requirements such as "all martial weapons"; gear is still chosen by the
     starting class.
   - `base_weight` and the weight rules of a prestige class say how readily
     people take it (used from step 4). Prestige classes are never a
     starting class: class weights, quotas and highest levels leave them
     out, and the sheet's class field offers base classes only.
   - The sheet warns when a prestige class's requirements are not met,
     checked against the person as they are now (the SRD asks for them at
     entry; ranks, feats and spells only grow, so this is close enough).
4. Path planning in generation (multiclassing and prestige).
   Status: done. `GENERATION_VERSION` 28. Step 4b of generation, right
   after levels (`engine/class_paths.py`, `world/class_planning.py`); the
   starting class and character level from steps 3 and 4 stay, so the DMG
   counts are exact.
   - Chances (PROVISIONAL, in `engine/class_paths.py`): a prestige class
     from 5th level, 6% a level above 4th (at most 70%); a second base class
     3% + 1.5% a level (at most 35%), its square root scaled by size and
     trade. Both scale with settlement size (thorp 0.4 to metropolis 1.6)
     and trade access (0.5 at none, 1.5 at 100). NPC classes have 15% of
     those chances. A person who aims at a prestige class but finds none in
     reach may still take up a second class.
   - Second base class: drawn from the starting class's `next_classes`
     (editable data, e.g. a fighter: rogue 2, barbarian 1.5, ...). It takes
     1 to 40% of the levels, picked up along the way (fighter 3, rogue 2,
     fighter 4); a paladin or monk who leaves never returns, so those paths
     have two blocks.
   - Prestige class: among those the person could reach (race, alignment),
     weighted by the class's `base_weight` and weight rules in this
     settlement. Planned backwards: for the starting class alone and with
     each second class of its `next_classes`, the lowest character level
     at which the requirements can be met (base attack, spell levels by the
     class tables, skill ranks against the rank cap and a share of the skill
     points, feats with their prerequisite chains against the feat slots,
     sneak attack dice, martial weapons). Cheaper options are more likely
     (each extra level halves the weight); then 0 to 2 levels of noise in
     the starting class. Then prestige levels up to the class's maximum,
     maybe (25%) a second prestige class the path already qualifies for,
     and the rest back in the starting class (or the second class, if the
     starting class allows no return). The planner's checks are cached per
     settlement.
   - Steering (the plan's needs): skills raised before anything else at
     each level before the entry, feats taken at the first slot that can
     take them (fighter bonus feats only fighter feats, wizard bonus feats
     only metamagic and item creation), required spells put into the spells
     known or the spellbook, a required language added. Abilities: the
     priority blends the starting class's (65%) and the target class's
     (35%), abilities a requirement needs come first, and if one still
     falls short it swaps scores with an ability nothing needs.
   - Check: after the details, the requirements are checked; a person who
     still misses one (about 2% in a probe of 440 high-level plans, mostly
     loremasters short of skill points) keeps those levels in the base
     classes instead (hit points and details made again).
   - Alignment and faith: a multiclass person's alignment is chosen among
     those all their classes allow (and their prestige classes need); they
     are devout and deity-bound if any of their classes is.
   - Everyone with a prestige class is notable (stored in full).
   - In a small city of 10,000 (highest PC level 7) about 30 people have a
     second class and one has a prestige class: prestige classes need the
     high levels that large settlements have.
5. Notable people chosen more strongly by level.
   Status: done. The levels themselves stay as the DMG counts give them;
   who gets the posts changes. Business owners: from 200 random candidates
   of a fitting class (was 8), weighted by level cubed (was squared).
   Office holders: the role score grows with (1 + level) ** 2.5 (was 1.3;
   3.5 would let a 3rd-level expert outrank the mill's owner for the
   Miller seat, and the job is meant to count most). Measured on towns of
   2,500 and 6,000: owners average level 1.9 and 1.7, office holders 2.6
   and 2.8, everyone 1.2 (before: owners 1.5, holders 2.5). Owners cannot rise much further: most businesses need classes
   (commoners, experts) that are nearly all 1st level.
6. Pages (class path, people list filter, PDF) and the rules editor.
   Status: done.
   - `Person.class_label` ("Fighter 3 / Rogue 2"; a class taken again later
     counts together) wherever class and level are shown: person page
     (each class linked, the character level, and the path in the order
     taken), people list, business staff, roles, settlement page, the PDF
     sheet's class field.
   - The person page has a spells section per casting class; class
     features link to the class that gives them.
   - People page: a table of prestige classes (people with levels in each,
     linked to the list filtered by it) and the number with more than one
     class. `?class=assassin` filters on the path; base classes still filter
     on the starting class, so the class counts and the filter agree.
   - Sheet editing: a "Class levels" field ("Fighter 1, Wizard 5, Eldritch
     Knight 2", by name or slug); it sets the starting class and the level.
     The first class must be a base class; at most 40 levels. Empty: the
     class and level fields as before.
   - Rules editor: `requirements` and `next_classes` are editable on every
     class, with help texts.

## Districts (decided with the user 2026-12-14; steps 1-4 built)
A settlement from small town up (901 adults and more) is divided into
districts of varying types and wealth. Its businesses and inhabitants each
belong to one. The districts are also what the town map (next section) lays
out, so they carry an abstract layout: rings, directions, neighbours and
streets.

### Works from the settlement's figures, up to 2 million
People can be generated up to 120,000 inhabitants (`GENERATION_MAX`; above
`GENERATION_LIMIT`, 10,000, as a background job), but a settlement can have
up to 2,000,000. So districts never need the
individual people. They follow from the inputs and the figures the
settlement page already shows (race counts, business counts per type), like
the previews: seeded, the same every time.
- `District` rows are stored for every settlement from small town up, about
  700 at 2,000,000 (light rows). Each holds its adult count (and, from step
  2, its business counts per type). Planning 2,000,000 takes about 0.15 s.
- When (`world/districts.py`): without people, `ensure_districts` remakes
  them whenever their fingerprint changes (the settlement's inputs as for
  its people, the rules setting, the district types and their weight
  rules), on the settlement and district pages. With people they are made
  together with them (`generate_people` calls `store_districts`) and then
  kept as they are, so the people's districts stay valid; the page marks
  the people as outdated as before. `Settlement.districts_fingerprint`,
  `Settlement.layout` (walls, water side, river, island).
- Individual businesses and people get their district only when the people
  are generated (up to 120,000).
- An idea, not planned: the district as the unit of lazy generation (large
  settlements are already made in the background, their details on demand): generate one district's people when it is opened. What crosses
  districts (families, couples, offices, relationships) still needs a design
  of its own.

### How many
- A rules setting "inhabitants per district" (default 3,000 adults, about a
  medieval city ward or parish). The count is the population divided by it,
  rounded up, x a little noise (0.9-1.1), at least 2. There is no upper
  limit: 2 at 901 adults, 4 at 10,000, about 35 at 100,000, about 670 at
  2,000,000.
- Below small town there are no districts, and nothing changes.
- Each district gets a size share drawn around the average (x0.6-1.4). The
  adult counts add up to the population exactly (`engine/apportion.py`).

### District types (rules data)
`rules.DistrictType`, `rules/data/srd/district_types.json`, house data,
editable in the rules editor, part of the SRD reset. Each type has:
- `ring`: where it lies. Centre, inner, outer, or outside the walls (several
  allowed, the first preferred).
- `wealth`: the typical wealth (0-100) and its spread.
- `requires`: tags (docks: any water or port) and a minimum size.
- `share`: the usual share of districts (a weight), and `max_count` (castle:
  one; market: one per 30 districts, at least one).
- `trades`: weights per trade group (below), the businesses it draws.
- `racial`: the type of a racial quarter (see below).
- names for its districts ("Docks", "Harbourside", "Fishgate"; "the Iron
  Quarter" for a dwarven quarter).

The 14 types (house data, `base_weight` and weight rules like business
types, `DistrictTypeWeightRule`): market (centre, at least one, at most 4%
of the districts), castle (at most one; capital and fortress x6,
militarization), patrician quarter (from large town; wealth x2.5), merchant
quarter (trade access, trade route, port), craft quarter (at least one),
temple quarter (religiosity, holy city x4), docks (only with water, at least
one, waterfront), warehouse quarter (from small city, waterfront), garrison
(militarization x4, fortress, frontier, war-torn), university quarter
(university town x30), slums (more at low wealth; declining, war-torn,
plague), suburb (outside the walls), common ward (an ordinary
neighbourhood, the most common with the craft quarter) and the racial
quarter. The types with a minimum come first, inner rings first, as many as
fit: a small town of two districts has a market and a craft quarter.

### Trade groups of business types
Business types have no grouping yet, so each gets a `trade_group` (new
field, in `businesses.json`): food, drink and lodging, cloth and leather,
metal, wood and building, luxury, learned, magic, money and trade, religious,
civic, military, maritime, farming, service, crime, entertainment. Plus a
`nuisance` flag for the trades towns pushed out and downstream (tanners,
dyers, butchers, smelters, lime kilns, soapmakers, charcoal burners).

### Drawing the districts
`engine/districts.py`, pure Python, `make_rng(seed, "districts")`.
1. Required first: the market (the centre).
2. Racial quarters, right after the market, so that a small town of two or
   three districts still has room for one: a race (not the largest) whose
   share is at least 5% gets its own quarter when the segregation slider is
   above 60 and it has at least half an average district of adults. The
   share of the race that lives in its quarters is
   `quarter_share(s) = 0.5 + 0.5 x (s - 60) / 40` (s = segregation, 0-100;
   0.5 at 60, 1 at 100). Quarters: round(adults of the race / average
   district), at least one; each is sized to hold its part of that share
   (race adults x quarter_share / quarters, at least 0.2 of an average
   district).
3. The other required types: a castle where the tags or sliders ask for one;
   docks where there is water; at least one craft quarter.
4. The rest by weight (`share` x rule weights), within `max_count`.
5. Wealth: the type's typical wealth, shifted by the settlement's wealth
   slider ((slider - 50) / 2), plus gauss noise with the type's spread;
   0-100.

### Layout for the map
Each district gets abstract coordinates, which the map turns into geometry:
- `ring`: 0 centre, 1 inner, 2 outer, 3 outside the walls. The sizes fill
  the rings from the inside out; types prefer their own ring.
- `angle`: its direction from the centre (0-360). Districts of one ring are
  spread round it in order. Docks face the water side (a seeded direction
  for coast or lake; a river runs through the centre in a seeded
  direction, docks lie on its banks). Nuisance trades go downstream.
- Neighbours: districts next to each other in the same ring, and those of
  neighbouring rings whose angles overlap. Stored as a list on each
  district.
- Walls: whether the settlement is walled (fortress tag, militarization,
  size), and which rings are inside.
- The owner's layout choices (settlement form, "Town layout";
  `Settlement.layout_options`, `LAYOUT_OPTIONS`), each "decide for me"
  unless chosen, as in watabou's generator (walls, citadel, shanty town,
  more roads):
  - Walls: walled or no walls (the chance is still drawn, so the seed's
    other draws stay the same). Villages, which have no districts, get a
    wall only when chosen.
  - Castle: always a castle district (at any size, one at most) or none.
  - Districts outside the walls: none, or many (35% instead of 15% of the
    districts, a shanty town); only for walled towns.
  - Gates and roads: few (half the usual gates) or many (twice, up to 32).
  The choices go into the settlement's fingerprint only when one is made,
  so settlements without choices keep theirs. Exported and imported with
  the settlement (`layout_options` in settlement.csv).

### Businesses in districts: clustering with noise
`engine/districts.py` (`place_businesses`, `street_names`),
`world/districts.py`. Placed type by type, so it stays fast at 2,000,000
(about 230,000 businesses, 190 types, 730 districts: 0.6 s). The counts are
the settlement page's (businesses and holy sites), the same the generator
makes. For each business type:
- Each district's pull = (its type's weight for the trade group + 0.15,
  so every district draws every trade a little) x its adults x where it
  lies x its wealth:
  - nuisance trades (`BusinessType.nuisance`): x0.05 in the centre, x0.3
    inner, x1 outer, x2 outside the walls; with a river, up to x1.5
    downstream and x0.5 upstream (1 + 0.5 cos of the angle to the flow);
  - luxury, magic and learned trades: x(wealth / 50)^1.5; crime: x((100 -
    wealth) / 50)^1.5.
  Holy sites, town halls, courts and garrisons follow from the trade
  weights of the district types (temple quarter: religious x5; castle:
  government x4, market x2; garrison: military x5).
- Placement (`BusinessType.placement`, the user's wish, 2026-12-16: in a town
  of three districts all inns lay in the market, and a weight of 0 seldom
  fits a trade that serves everyone). Three kinds, `engine.districts.PLACEMENTS`:
  - in its trade's quarters (the default): as above;
  - in every neighbourhood: everyday places that serve the people around
    them (taverns, beer and wine sellers, bakers, street vendors, general
    stores, chandlers, barbers, bathers, laundries, midwives, nurses,
    herbalists, apothecaries, doctors, shoemakers, tailors, schools, shrines,
    chapels, almshouses, undertakers, theatres, music halls, gambling halls,
    vice houses, watch houses, fences, moneylenders ...): pull = (1 + 0.25 x
    the type's weight) x adults, and x6 the concentration, so they hardly
    clump;
  - at the market and the gates: where travellers arrive (inns, livery
    stables, caravanserais, carriage services, hay merchants, guides,
    couriers, adventurers' outfitters, pilgrim hospices, toll houses,
    gatehouses): pull = (0.6 + 0.5 x weight) x adults x by ring (centre 1.2,
    inner 0.7, outer 1.5, outside the walls 2), x4 the concentration.
  The wealth and nuisance factors apply to all three. Also: the craft
  quarter draws lodging (1) and the castle a little (0.5).
- Standing (`Business.standing`, `engine.stock.business_standing`): who a
  business is for, humble, plain, respectable, fine or splendid; mostly
  the wealth of its district ((wealth - 50) / 30), a little its fortune
  (x0.25), noise 0.5. So a theatre is a plain one in a poor quarter and a
  splendid one in a rich one. Its stock and prices follow the wealth of its
  district too (`plan_stock`), instead of the settlement's. Shown on the
  business page and list, editable, exported.
- The business page describes the place by its standing
  (`world/business_looks.py`, the user's wish): its building (by the kind
  of building its trade group keeps: shop, workshop, house, hall, holy
  site, yard, office or den; five steps from a sagging timber house to a
  carved stone front with coloured glass), who comes (the faithful of a
  holy site; nobody for government and military places), its wares (by
  trade group, coarse, good or fine) and how business goes (its fortune;
  offerings for a holy site). Whole sentences, translatable; derived each
  time, never stored, so it follows a hand-edited standing.
- The count is split over the districts by a Dirichlet-multinomial draw
  (a Pólya urn, `make_rng(seed, "district businesses", type)`): shares
  from Dirichlet(concentration x pull / total pull), then the businesses by
  those shares (largest remainder). The concentration is 1 per district
  (`CLUSTERING`) x 2^((development - 50) / 50), x0.5 for a trade some
  guild lists (guilds kept their members together): a less developed town
  and a guild trade clump more. In a town of 30,000 (11 districts) half of
  a trade lies in one district on average, about 15% in districts whose
  type does not draw it (tried against 0.5 and 2 per district: 0.57/0.17
  and 0.45/0.12).
- Stored as `District.businesses` ({type: count}). When the people are
  generated, each business row gets its district and street
  (`Business.district`, `Business.street`, `place_rows`): a type's
  businesses are dealt to its districts by their counts, the numbers
  shuffled first.

Streets: where a district has at least `RulesSettings.street_minimum` (3)
businesses of one trade that has a street word (`BusinessType.street`:
"Cooper", "Bread", "Cordwainer"; empty for trades that never make one:
crime, offices, garrisons, mines ...), they form a street. Stored as
`Street` rows (district, business type, name, count). Each street is an
anchor for the map: a road through the district, its businesses along it.
A town of 30,000 has about 250, a city of 2,000,000 about 15,000.
- Not all of them lie on it (`street_members`, asked for by the user): each
  has a chance drawn between 45% and 85% for the street, at least 2 do;
  the others are elsewhere in the district (`Street.count` is the number on
  it). Of 18 tailors, 8 to 17 line Tailors' Row, 12 on average. Trades
  placed in every neighbourhood or by the travellers (taverns, inns,
  bakers) have at most `STREET_GATHER` (4) on their street: they serve the
  whole district, so a street of 13 taverns while the rest of the district
  has none would be wrong (the user's wish, 2026-12-18; generation 36).
- Names (`street_candidates`, a small generator, asked for by the user):
  weighted patterns, so a street of tailors may be Tailor Lane (the word),
  Tailors' Row or Street of the Tailors (only for words naming people:
  Tailor, Smith, Cordwainer, not Bread or Fish), Needle Lane or Thimble Row
  (themes of its trade group, `STREET_THEMES`), Tailorgate or Needlewick
  (compounds), Tailor Hill or Needle Cross (place endings), Old Tailor Row,
  Crooked Lane (adjectives) or Swan Alley (inn signs); 14 suffixes (Street,
  Lane, Row, Alley, Way, Yard, Gate, Close, Court, Walk, Passage, Wynd,
  Steps, Hill). The first name not yet taken in the settlement wins; when
  all are taken, a prefix (Upper, Lower, Little ...) is added.

Pages: the district page lists its streets and its businesses by trade
group (with people, linked to the business list, which filters by
`?district=<number>`); the business list and page show the street and
district; the district list counts the businesses. businesses.csv gains
"district" and "street" (for reading; ignored on import, an imported
business has no district).

### Inhabitants: households, wealth and race
Only when the people are generated, after jobs, wealth and the businesses'
districts (`plan_homes` in `world/generation.py`, `engine/households.py`).
- Households (`form_households`): a married couple and their children living
  here; everyone else alone. A widowed inhabitant moves in with a married
  grown child here (60%, `WIDOW_JOINS`). Courting couples keep two
  households. `Person.household` is a number per settlement, for children
  too; relatives elsewhere and the dead have none.
- A household's race is that of the adult with the highest Charisma (a mixed
  couple goes with the spouse with more say); its wealth is the sum of its
  adults' wealth.
- Order (`place_households`, `make_rng(seed, "households")`): a seeded
  shuffle, then households of a race with a quarter first (so the quarter is
  theirs before others fill it), then owners, then staff, then the rest.
- Racial quarter: a household of a race with a quarter lives in one of them
  with the chance `quarter_share(s)` (the share the quarters were sized
  for), chosen by room left. A first version only pulled them there by
  weight; wealth fit outweighed the pull, and a halfling quarter at
  segregation 95 was 42% halfling. Now it is about 77% (the rest: owners
  whose shop lies there, staff and mixed households).
- Owners live at their business (medieval shop-houses): the household lives
  in the district of a business one of its adults owns. Staff live in their
  workplace's district (60%) or a neighbouring one (30%); segregation
  loosens this: x(1 - 0.6 x s/100).
- Everyone else: score = (wealth fit + 0.02) x race fit x quarter x room.
  - Wealth fit: the household's wealth rank in the settlement (0-1, plus
    gauss noise 0.15) against the district's wealth rank:
    exp(-(gap / 0.2)^2). District wealth only sorts people. It never changes
    anyone's wealth (decided with the user).
  - Race fit (like draws like): (local share of the race / its share in
    town) ^ (2 x s/100). The local share counts 100 adults of the town's mix
    as already there (`ENCLAVE_PRIOR`), so one early household does not make
    an enclave. At s = 0 race plays no part.
  - Quarter: x(1 + 4 x s/100) for its own race's quarter, x max(0.02,
    1 - 0.9 x s/100) for another race's.
  - Room: room left / the district's planned adults; full districts take
    nobody. If all are full, the one with the most room left.
- After placement, `District.adults` is set to the residents actually
  there (planned sizes are targets: owners and staff may overfill one).
- Homogeneity still decides the overall race mix. Segregation only decides
  how it is spread.
- Example (9,000 adults, river, homogeneity 40): at segregation 20 every
  district is about 16-20% halfling; at 95 Halfling Row is 77% halfling and
  the others under 5%. Median wealth by district follows district wealth
  (110-120 gp in the market, 85-100 gp in the poorer quarters).
- Numbers are provisional (mine).

### Storing and pages
- `world.District`: settlement, number, type, name, ring, angle, wealth,
  adults, race shares, business counts per type (JSON), neighbours (JSON),
  edited. `world.Street`: district, business type, name.
- `Business.district`, `Business.street`; `Person.district`,
  `Person.household`.
- Pages: a districts list on the settlement page; a district page (type,
  wealth, ring, neighbours, streets, businesses by trade group, residents:
  inhabitants, households, children, race mix with links). The people list
  has a sortable district column and `?district=`; the business list a
  "Where" column and `?district=`. A person page shows "Lives in" and the
  household's other members.
- Export: people.csv gains "district" (number and name) and "household";
  businesses.csv "district" and "street". For reading only; ignored on
  import (an imported settlement has no districts for its people).
- Hand edits (step 4):
  - Rename a district and its streets (`/settlements/<id>/districts/<n>/edit/`).
    Names stay unique in the settlement; an empty street field keeps the
    name. `District.edited` / `Street.edited` mark them. When the districts
    are made again (the settlement changed, or the people are generated
    again), a renamed district keeps its name if the new plan has a district
    with the same number, type and race; a renamed street if that district
    has a street of the same trade. So the market (always number 1) keeps
    its name through any change.
  - Move a business: the business editor has District and Street (a street
    of its trade in that district, or none). A form without these fields
    leaves the place as it is. The business counts as edited.
  - Move a household: on a person's page, "Move the household" moves all
    its members (children too). They count as edited by hand, so generating
    again asks first.
  - After a move, `recount` (`world/districts.py`) sets the districts'
    adults, business counts and street counts from what is actually there.
- `GENERATION_VERSION` rises. The district plan is part of the fingerprint
  through the existing inputs.

### Steps
1. District types and trade groups (data, editor, reset), drawing the
   districts, layout, district pages. Status: done.
   - Rules: `rules.DistrictType` (`/rules/districts/`, in the rules editor
     and the SRD reset), `BusinessType.trade_group` and `nuisance` (shown
     on the business type page), `RulesSettings.inhabitants_per_district`
     (default 3,000, in the rules settings).
   - Settlement: a "Districts" box (count, walls, water, types) and button;
     `/settlements/<id>/districts/` (100 a page, `?type=`) and
     `/settlements/<id>/districts/<number>/` (type, ring and direction,
     wealth, adults, the districts it borders).
   - A district type or race used by stored districts cannot be deleted
     (`rules/usage.py`).
   - No change to the people: `GENERATION_VERSION` stayed 30.
2. Businesses in districts: clustering, streets. Status: done;
   `GENERATION_VERSION` 31, migrations rules 0037, world 0030.
3. Households and inhabitants: wealth, race, segregation, racial quarters.
   Status: done; `GENERATION_VERSION` 32, migration world 0031.
4. Hand edits: rename districts and streets, move businesses and
   households. Status: done; migration world 0032 (`Street.edited`); the
   generated output does not change.

## Town map (steps 5 and 6 built 2026-12-14)
A map of the settlement with a legend and click information (who lives and
works where): `/settlements/<id>/map/`, a "Map" button on the settlement
page. Every settlement has one, villages included (one area without
districts).

### Source
Based on Oleg Dolya's (watabou) Medieval Fantasy City Generator, whose early
source is published under the GPL-3.0 (github.com/watabou/TownGeneratorOS,
Haxe). The project is GPL-3.0 too (`LICENSE`, decided 2026-12-14), so it may
be adapted, translated to Python and changed. The footer credits it once it
is in the project. The current version's source is not public; its devlog
(watabou.itch.io/medieval-fantasy-city-generator/devlog) describes only the
ideas, most details are on Patreon.

What the published source does (`Model.hx`, `Topology.hx`,
`CurtainWall.hx`, `Ward.hx`):
1. Points in a spiral (nPatches x 8; angle sa + sqrt(i) x 5, radius
   10 + i x (2 + random)), a Voronoi diagram, three relaxation passes on the
   central cells, cells sorted by distance from the centre. The first is
   the centre (plaza), one is the citadel, the first nPatches are the city.
2. Walls: the outline of the inner cells, smoothed. Gates at outline corners
   shared by several cells; towers at the other corners.
3. Streets: a graph of cell corners and edges (weight = length); each gate is
   joined to the plaza by A*; roads outside the walls likewise, avoiding the
   city. Joined into arteries and smoothed.
4. Ward types: plaza = market; each type takes the free cell it rates best
   (military near the walls and citadel, ...), the rest are farms or plain
   wards.
5. Buildings: each cell is shrunk by half the street width (main streets 2,
   regular 1, alleys 0.6), then cut recursively at its longest edge
   (`createAlleys`: minSq, gridChaos, sizeChaos, emptyProb 0.04) until the
   lots are small enough.
Size there: 6 cells (small town) to 40 (metropolis).

What later versions added, by the devlog (ideas only):
- 0.5.0: one river through the town, with bridges and a river mouth; houses
  as the largest rectangle in a lot, cut up.
- 0.5.3: neighbourhoods of adjacent wards of one type (fewer labels); fewer
  triangular lots.
- 0.5.5: farm fields outside the walls; a block view without buildings
  "for maps of large cities"; three street widths; smooth coastlines.
- 0.7.0: districts "seeded around prominent city features" with borders
  "shaped by the landscape", of very different sizes; a half-edge data
  structure (doubly connected edge list).
- 0.9.0 to 0.12: new alleys and buildings (bisection, Voronoi and twisted
  lots), streets across whole districts instead of each cell, labels along
  a straight skeleton (0.11.1), forests (0.11.4), more complex buildings
  (0.12 previews).

### How the map is made (step 5)
`engine/townmap.py` (geometry, no Django; numpy and scipy for the Voronoi
diagram, randomness only from `make_rng(seed, "town map", ...)`),
`world/townmap.py` (stored map, SVG, click information),
`world/district_views.py` `town_map`, `static/js/town_map.js`.
1. Cells: each district gets round(adults / 300) cells, 3-12 (a settlement
   without districts: 4-10 in all). Town points on a sunflower spiral
   (equal area, 10 map units apart, gauss noise 0.25), two Lloyd
   relaxation passes (his three), then farmland points 1.7 times as far
   apart out to 4 cells + 0.3 town radii beyond the town, and a far frame
   that closes every cell. scipy's Voronoi.
2. The town: grown from the middle cell through neighbouring cells, nearest
   the centre first, so it is always one piece.
3. Districts: each starts at the cell nearest its place (the middle of its
   ring's band, in its direction from engine/districts.py) and grows into
   neighbouring free cells, the least filled district first. A district
   that is boxed in stops; its neighbours take the rest. Every district is
   one area; sizes may differ a little from the share. (A first version cut
   each ring into arcs; a thin ring then fell apart.)
4. The market square: the town cell nearest the centre, left open.
5. Water: with a coast or lake (`water_side`), the farmland within 80
   degrees of that side; on an island all farmland beyond 1.5 cells of the
   town. The river crosses the whole map in its direction, 1 cell off the
   centre (so the market stays dry), gently winding further out.
6. Walls (when `layout.walled`): the outline of the town without the ring
   outside the walls, smoothed twice (vertices moved towards their
   neighbours; shared by the cells, so the mesh stays whole). Towers at
   every other corner. Gates: one per 7 cells of wall, 2-16, spread round
   it (farthest first), never onto water or the market square. Without
   walls the same places are the town's entries.
7. Gate split (his): where no edge leads on from a gate, inwards or out,
   the cell there is cut in two from the gate to its far corner.
8. Main roads: A* along the cell edges from each gate to the market square;
   an edge already a road costs 0.6 of its length, so roads merge into
   arteries. Country roads on from each gate to the edge of the map (or the
   shore), never across water. Bridges where a road crosses the river.
9. Blocks (his createAlleys): every town cell is cut in two at its longest
   side (the cut a little off the middle, its angle with gauss noise 0.15
   rad; a straight cut through the middle if that leaves a sliver), again
   and again until a piece is under 6 (poor) to 12 (rich) map units x
   1-1.8 (3.5 to 8 where buildings are drawn, step 6); 4% of the blocks
   stay empty (yards, gardens). No blocks within 0.8
   of the river's banks. Above 1,500 town cells (about 450,000 people) the
   map shows cells only, his block view of large cities.
10. Trade streets: each `Street` of a district takes the first cut of one of
    its cells (in a block view: one of its edges); hovering shows its name,
    trade and how many businesses lie on it. Which cell: drawn by its
    trade's pull (below, `_pull`) to the power `STREET_LEAN` (3), so a
    street of shipwrights lies by the water and one of tanners at the
    town's edge more surely than a single shop would.
11. Labels on the cell nearest the middle of the district; landmark symbols
    for the market, castle, temple quarter, garrison, university and docks.

Stored: `Settlement.map_data` (the geometry) and `map_fingerprint` (the
districts fingerprint and `MAP_VERSION`): the map is made again only when
the districts are. Renamed districts and streets and moved households change
the labels and the click information, not the drawing. The page draws it as
SVG (y flipped), zoom and pan on the viewBox; names too small to read are
hidden. A click on a district shows its type, place, wealth, adults,
businesses, residents by race (with people), streets and main trades, with
links to the district page and its residents.

Sizes: a city of 2,000,000 (about 8,800 cells) takes 1.3 s to make and 2.6
s to draw; its page is about 3.5 MB. The SVG might later be cached or
drawn on a canvas.

### Changes for this project
- Our districts come first: the map places them by their ring, angle and
  neighbours. Each district gets several cells, more for more people.
- Scale: 2,000,000 people is about 700 districts and hundreds of thousands
  of households, far beyond 40 cells. So the map works on two levels: the
  whole town as districts, streets, walls and water (generated with the
  settlement); the lots and buildings of one district made when that
  district is zoomed into, then stored. Drawn on a canvas with levels of
  detail, with a spatial index for clicks.
### Buildings and homes (step 6, built 2026-12-14)
For settlements whose people can be generated (up to `GENERATION_LIMIT`)
the map shows every building. Larger cities keep the block view.

- Scale: 15 m per map unit (`engine/townplots.py` `METRES`). Town cells
  then hold 180 adults (not 300) x 0.65 (poorest) to 1.5 (richest
  district), so the rich live roomier; blocks are cut down to 3.5 (poor)
  to 8 (rich) map units^2. Streets between cells are 10 m wide, alleys
  between blocks 3.5 m (`STREET`, `ALLEY`).
- Burgage plots (`furnish`): medieval houses stood on narrow strips running
  back from the street. Every side of a block is lined with plots 11 m
  (poor) to 18 m (rich district) deep, at most 0.42 of the block's width.
  Near a corner a side gives way to its neighbour (by depth / tan(half the
  inner angle)). Every plot is a rectangle; one that would leave the block
  or overlap a plot of another side (near a sharp corner) is left out, the
  longest sides lined first. Where two sides meet, the widest rectangle
  along either side that fits between both sides' plots is a corner house
  (at least 3 m wide). Plots take about 75% of the street front
  (`FRONT_USE`), which the plot width allows for. The plot
  width gives each district about the plots it needs (`lot_targets`: adults
  / 1.4 x 0.55 (poorest) to 1.0 (richest district), plus its businesses),
  kept between 4-7 m and 7.5-15 m (poor to rich); in a rich district
  neighbouring plots are sometimes merged. What lies behind the plots is
  the block's court: a garden (more likely the richer the district and the
  larger the court, with trees) or a bare yard.
- Spare room: a district with more street front than its plots need (poor
  and outer districts mostly) turns some of its blocks into gardens and
  orchards, up to half of its blocks, as inside many medieval walls. So
  there are no runs of empty buildings. They are spread out: each the
  block farthest from the gardens, greens and seats so far (up to 4 map
  units counts), off the main roads, with a little chance. A rich district
  already does so when its plots would be narrower than 75% of its widest
  (`SURPLUS_RICH`): the rich would rather have gardens than narrow plots.
- Ground without houses becomes gardens too: the blocks the cut leaves
  empty (`EMPTY_LOT`) and those on the river bank, cut back to 0.25 map
  units from the water (`GARDEN_BANK`, `_off_water`) instead of left out.
- Open spaces: a share of each district's blocks stays open, by its type
  (market 8%, patrician, temple and university 10%, craft 4%, slums 2%,
  villages 8%, ...) x 0.6 (poorest) to 1.4 (richest). What they are
  depends on the type: squares (paved, with a public well) and market
  squares (stalls round a well) open onto the main roads; greens (well,
  trees) and parks (more trees) anywhere. At most 2 market squares in a
  market district, 1 in a merchant or docks district, none elsewhere.
- The market: where buildings are drawn the plaza cell is a market square
  of 3 + 5 x sqrt(population / 1000) map units^2 (about 40 m across in a
  village, 80 m in a city of 30,000), at most half the cell, ringed by
  blocks whose houses front the square. Each ring block lies between one
  side of the cell and the same side of the square, so it stays convex.
  Stalls (3 x 2 m) stand in loose rows round the well.
- Houses (`house_shape`): by the wealth tier of who lives there (0-4, from
  the household's wealth rank in the settlement): the poorest fill their
  plot's front; the richest take less than half its depth and stand free
  with a garden (and a tree) behind. Every house keeps at least half a
  metre from its plot's sides, so no two houses touch; all parts are
  rectangles square to the street, drawn as one outline (no lines where
  they meet). Larger houses (tier 3, some shops) may have a wing behind
  (an L), the richest two (a U), some middling houses a lean-to. Every
  wing is at least 3 m across and reaches at least 3 m behind the house,
  and the yard between the wings of a U is at least 3 m wide; a wing that
  does not fit is left off (a U becomes an L). Shops take most of the plot; tenements are drawn as the poorest
  tier. Without generated people the tier follows the district's wealth.
- Main roads are drawn as wide as the streets between cells (10 m) where
  buildings are drawn, so they never cover a block.
- Homes (`assign_homes`, stored as `Settlement.homes_data` with a
  fingerprint of the people's households and districts and the businesses'
  places and owners, so it is redone after generating, moving a household
  or moving a business), per district:
  1. Businesses on a trade street take the plots nearest that street. The
     others are drawn one by one over the district's free plots
     (`_spread`, the user's wish, 2026-12-18: they used to take the plots
     nearest a main road or the market, so a district that a main road
     only touches had all its shops in a heap or two). Each plot's weight
     is its trade's pull (`_pull`) x how far it is from the businesses
     already placed (`_apart`, 1 - e^-(d/reach)^2):
     - pull by placement (`BusinessType.placement`): most trades
       e^-(d/2.5) from a busy lane (a main road, the market square or the
       main cut through a block of town, `BUSY_REACH`); travellers' trades
       (inns, stables) e^-(d/4) from a main road or the market, the roads
       starting at the gates (`MAIN_REACH`); everyday trades (taverns,
       bakers) 0.6 + 0.4 x the busy-lane pull, so nearly anywhere
       (`NEIGHBOURHOOD_FLOOR`); x e^-(d/3) from the water for the maritime
       group (`WATER_REACH`), x e^-(d/4) from the town's edge for nuisance
       trades (`EDGE_REACH`). Distances count from the district's nearest
       plot, so a district far from the water still has its shipwrights on
       its watery side.
     - apart: from any business a little (reach 1.2, at most 70% less,
       `CROWD`), from its own trade more (reach 3, `KEEP_APART`), the
       lodging group (inns, taverns, wine sellers) from each other most
       (reach 8, about 360 m, `LODGING_APART`).
     Each plot stores its distances to a main road or the market (`r`), a
     busy lane (`s`), the town's edge (`e`) and the water (`w`, none
     without water). Businesses that find no plot share one.
  2. A household one of whose adults owns a business in its own district
     lives in that building (the shop-house).
  3. The other households by wealth (their adults' wealth together): the
     richest take the largest plots. Where households outnumber the plots,
     the poorest share the smallest, two to a building if that is enough,
     otherwise three, at most four (tenements).
- Drawing: plots coloured by what lies behind the house (yard, kitchen
  garden, garden), buildings in the district's colour, businesses darker
  and tenements a little darker (as fills, so hovering never hides them),
  empty buildings (barns, stables, stores, vacant) faint; trees, wells,
  stalls and landmarks on top.
- Downloads: the map as shown (zoom first for detail) as SVG, or as PNG
  at four times the size on screen, both made in the browser with the
  map's styles copied in; a PDF through the browser's print dialog, whose
  print style shows only the map and its legend. Hover: the business or the household's family name, or
  "Tenement: n households". A click loads the building
  (`/settlements/<id>/map/building/<n>/`, JSON): its description, district,
  business (type, street, owner, staff, link) and households with their
  members (age, race, job, links).
- Trade streets never take a cut that runs into the river. Labels and
  landmark symbols stay readable when zoomed in (at most 20 px); thin
  lines (district borders, trade streets, building outlines) keep their
  width on screen.
- `MAP_VERSION` 9 (7: businesses by the nearest main road; 8: spread by
  their trade's pull; 9 to 11: the harbour, its lights and its businesses;
  12: the buildings of the peoples); migration world 0034 (`homes_data`).
- Downloads: SVG (the map as shown, its styles copied in); PNG and PDF the
  same picture: the map as shown at four times the size on screen, with the
  side panel's legend and seats drawn beside it on the canvas. The PDF
  prints that picture alone on a page (landscape or portrait by its shape)
  from a hidden frame; the print dialog saves it as a PDF.
- The information panel beside the map has a × that empties it again.

### Seats of power
The business types where the leading figures sit (the settlement page's
"Where they sit": `rules.Role.businesses` of importance 1) are drawn as
large buildings when they are one of `SEAT_SIZES` (engine/townplots.py):
town halls, courts of law, garrisons, temples and great temples (huge);
watch houses, militia halls and trading houses (large). Chapels, shrines
and general stores stay ordinary buildings (a city has dozens of shrines).
- Each district's seats come from its planned business counts (at most 3
  of a type), so they are on the map before the people are generated.
- Each gets a block of its own before the open spaces and plots are
  chosen: near the main roads or the market (a seeded jitter), the larger
  blocks preferred for the huge ones (at least 3 map units^2, 2 for large).
  Its building is a rectangle on the block's longest side: up to 85%
  (huge) or 60% (large) of it, 0.7 / 0.55 of the block's width deep (at
  most 39 m / 22 m), never more than 2.2 times as wide as deep, 1.8 m in
  from the block's edge. The rest of the block is a drill yard (garrisons,
  watch houses, militia halls) or a garden with trees.
- `assign_homes` gives the building to a business of its type in the
  district; nobody else lives there (the owner's household does).
- Drawn darker with a heavier outline and a number; the map page lists
  them as "Seats of power", one line per type with its numbers ("2, 3, 7
  Garrison and barracks"); a click on a number finds the building on the
  map. Who sits there is on the building's panel and the settlement page.
- The description names them (town hall, court house, barracks, temple,
  cathedral, watch house, militia hall, trading house) and gives two
  details and their yard or garden.

### Harbour
`engine/harbour.py` (built 2026-12-21, decided with the user 2026-12-18).
Every town with districts (small town and up) on the sea, a river or a lake
has one harbour. Villages have no water on their map, so none either.
- Kind and size (`plan`, no random draws): sea (coast, delta, island) 3,
  river 2, lake 1; "A port" one more; none at an oasis or for a port without
  water. River and lake together count as a river. Piers by size (1-3, 2-4,
  3-6, 4-9), within that by the number of maritime businesses (log scale,
  30 give the most).
- Quay: 7, 11, 16 or 22 map units (15 m) long by size, x sqrt(town radius /
  30) in larger towns, at most 0.9 of the town's radius. One bounded
  stretch, by the shore of the `waterfront` districts; without them where
  the water comes nearest the market.
- Sea and lake (`_on_shore`): the shoreline between town and water cells,
  seen along its mean direction, levelled out by its upper hull (bays up to
  4 units deep are paved over). The first stretch of at least 75% of the
  length wins, otherwise the longest. Piers stand square to it, at least 2
  units apart. From size 3 two breakwater arms, half an ellipse with its
  mouth to the open water; piers stop short of them. It keeps clear of a
  river's mouth.
- Island: fields lie between the town and the sea, so a bay (water instead
  of fields) opens before the docks, or in a seeded direction. Only here
  does the rest of the map change.
- River (`_on_river`): along one bank inside the town, clear of bridges and
  the town wall; piers end before 0.45 of the river's width.
- A road to the market along the streets where one stays dry, and a harbour
  gate where the town wall runs along the quay. Neither counts as a main
  road for the plots, so the houses stay as they were.
- `_pull`: with a harbour, the maritime trades lean to its quay instead of
  any water (lots' `w`).
- Cities drawn in blocks: quay and breakwater with an anchor, no piers.
- Cities (`CITY`, `_structures`; the user's wish, 2026-12-21): from 5,001
  people a lighthouse at one end of the breakwater, from 12,001 also a
  beacon at the other end, from 25,001 a great lighthouse. Treadwheel cranes
  on the quay: 0-1, 1-2, 2-4 (`CRANES`, seeded; at least 3 units apart). Without a breakwater (rivers, lakes) a
  beacon on the last pier. Listed as the harbour's landmarks.
- Click: name and description (seeded), piers, breakwater, maritime trades
  with their numbers (linked to the business list) and officials. It is a
  place like the squares, numbered after them (`harbour_index`), so it can
  be bookmarked; hooks and outbreaks do not use it.
- Officials: the derived tag `harbour` (river, lake, coast, delta) gates the
  roles Quay Keeper (at least one in every town with a harbour), Harbour
  Pilot and Water Bailiff. The Harbourmaster still needs a harbour office,
  which rivers and lakes now have more often (x1.5 each; the coast had its
  boost). The panel lists every role with a `requires_tag` harbour rule or a
  harbour office as workplace, then the customs officers.
- By the entrance (the user's wish, 2026-12-21): one business of each kind of
  `ROW` (harbour office, customs office, ship chandler, tavern, warehouse,
  fishmonger, shipping company), as far as the town has them. The planner
  (`world/districts.plan`) asks the map where the harbour will lie
  (`build_map(harbour_only=True)`, the same inputs, so the same answer;
  `layout["harbour_district"]`) and gives that district one of each from the
  district with the most (`ensure_row`; the totals stay). `assign_homes`
  puts them on the plots nearest the gate or quay (lots' `h`), in cities
  drawn in blocks their symbols on the nearest blocks. One whose kind lies
  wholly on a trade street there stays on its street.
- `MAP_VERSION` 11, `GENERATION_VERSION` 38 (the officials; the businesses by
  the entrance).

### Open places and landmarks
`engine/landmarks.py` (`plan_places`), drawn and explained by
`world/townmap.py` (`open_places`). Every open place (squares, market
squares, greens, parks, gardens and orchards, and the main market) gets a
name, landmarks and a short description, seeded by the settlement's seed
and the place's number; a click shows them.
- About 150 landmarks, each with conditions: the kind of place, the
  district's type (a hedge maze only in patrician or castle parks, a cockpit
  in slums and docks), its wealth (fountains above 40, pumps below 45), the
  town's size (a market hall from 5,000), its tags (gallows in war-torn or
  bandit country, a herald's column in a capital, a plague cross after a
  plague, a humming ley stone on a magical nexus), its resources (fish
  stones, livestock pens, a bee garden, a warm spring, dragon ribs, old
  columns of ancient ruins), the races living there (a dwarven rune
  pillar, a gnomish clock, an elven living arch, a halfling common oven, a
  half-orc wrestling ring) and their gods (a shrine or statue of a deity
  the townsfolk follow, by how many do).
- Per place: the main market 2-4 landmarks, other markets 1-3, squares
  and greens 1-2, parks 1-3, gardens 1. Each landmark stands at most once
  in a town and no two share a name (two gallows entries, one gallows); a
  place whose fitting landmarks are all taken gets fewer or none. Many are
  meant for any town (a well-house, a hiring stone, kitchen gardens, hen
  runs, nut groves), so the pool rarely runs dry.
- Names: markets after a local product (Fish Market, Swine Market) or Old,
  New, High Market; squares, greens, parks and orchards after their first
  landmark (Fountain Square, Maypole Green) or a family of the town
  (Ashford's Green, Brook Gardens).
- Drawn as small symbols (fountain, statue, cross, shrine, gallows, post,
  stone, pond, hall, stalls, pens, tree, maze, beds), clickable like their
  place; trees standing where a landmark is are left out.
- A landmark lies inside its place with all of its symbol (`SYMBOLS` has their
  sizes, for placing and drawing alike): `_settle` moves it to the nearest spot
  to the drawn point (`_point`) where it is `EDGE` clear of the sides, the well
  and the other landmarks, and of the stalls while that leaves it 70% of its
  size. Where there is no such spot it gets smaller, down to 40% (`SMALLER`);
  one that fits nowhere is left out, stalls under one are not drawn. It draws
  nothing, so the names do not depend on it.

### On their own ground
What is drawn on the map is not cut off by what is drawn over it
(`tests/test_map_ground.py`; `MAP_VERSION` 13):
- Trees keep their crown on their ground (`_grown`: moved in from the sides, or
  smaller) and off the seats' buildings; a garden's tree stands beside, between
  or behind the house's wings, where there is most room.
- Blocks, the ring round the market and the market itself are cut back to
  `GARDEN_BANK` from the river (`_off_water`), not only those without houses.
- A cell with a very short side is cut back like the others (`_trim`), so its
  blocks leave the street free.
- Where houses are drawn, walls and roads are 0.66 wide like the streets
  (2 x `STREET`), towers, gates and bridges about as wide; a bridge is as long
  as the river is wide along its road (`_bridge_length`). Maps drawn in blocks
  (large cities) keep the bold lines.
- A crane is turned to the water (`"a"` in the harbour's structures).

### Building descriptions
`engine/house_descriptions.py` writes 3 to 7 sentences about a clicked
building, seeded by the settlement's seed and the building's number, so the
same building always reads the same. Like the names of people and
businesses it is generated content in English. The facts
(`world/townmap.py` `building_facts`) decide what is possible, the seed
picks among the possibilities and among several wordings of each:
- Walls by tier, climate, terrain and local resources: dressed stone or
  marble for the richest where stone is quarried, brick where there is
  clay, timber framing, wattle and daub or cob for the poor, logs in cold
  forests, mud brick in the desert (timber is rare there without a wood
  resource), stilts in marshes and jungles, turf in the arctic, rock-hewn
  underground. Roofs likewise: slate, tiles, shingles, thatch or reeds,
  turf, flat roofs in hot dry lands, palm thatch, lead for the richest.
- Storeys by tier, more in cities of 20,000 and up, at most 2 in a village
  and 3 in a town under 8,000; the size in feet from the drawn house (15 m
  per map unit).
- The front by tier (a door on leather hinges ... leaded glass and a coat
  of arms), one tier lower in a poor district.
- A business: its sign (when it has a name), a detail of its trade group
  (the forge's smoke, a bush over an inn's door, bolts of cloth), the
  building called an inn, chapel, guardhouse, forge, ... by the group.
- Households: a tenement's families and its shared stair and yard; many
  children or a lone resident; a touch of the household's race (a dwarf's
  iron-banded door, gnomish pulleys, a halfling's round green door); a
  shrine to the household's deity.
- Behind the house: a yard with what the local resources suggest (a pig,
  hens, a goat, bee skeps), a kitchen garden of what grows in the climate,
  or a garden with a tree from the local orchards, olives, citrus, dates or
  vines and a sundial, arbour, dovecote or fishpond.
- The settlement's conditions now and then (a chalk cross after the plague,
  scorch marks in a war-torn town, a cold upper room in a haunted one, new
  pale timber in a boomtown); salt-bleached timbers on the coast.
- Empty buildings: a storehouse in warehouse, docks, market and merchant
  districts (smelling of the local goods), a barn, stable or shed in
  villages and suburbs, otherwise mostly a house standing empty.

### Symbols and markers
`rules/map_symbols.py` holds the set of symbols (one path each on a 10 x 10
grid). Each business type and district type has a `symbol`, chosen in the
rules editor; several types share one. Types of the crime group have none
in the standard data: a map given to the players must not show the
thieves' guild. `world/map_symbols.py` places them, `static/js/town_map.js`
draws them.
- With buildings drawn, a symbol stands on its business's building (above
  the number of a seat of power). Cities above 10,000 are drawn in blocks:
  there each business gets a seeded spot on its trade street or in one of
  its district's blocks, and a click shows the business. No symbols before
  the people are generated.
- The legend has one line per symbol with its count, never one per
  business, so it cannot grow beyond the set (a city of 30,000: 33 lines
  for 3,200 businesses). Each can be switched off, or shown alone.
- Crowding: the kinds with the fewest in view come first; a kind that
  would bring more than 80 symbols into view waits until the map is zoomed
  in (grey in the legend), except that one kind is always drawn. Symbols
  keep their size on screen and never cover each other, a marker or a
  district's name. Only those in view are drawn.
- Markers (`MapMarker`): the owner's own, with name, symbol and
  description, at a spot they click; in another colour, always drawn, and
  listed by name. They are kept when the map is redrawn, moved out or in
  with the town's size, and say that they may stand wrong until moved. At
  most 500 on a map. Part of the settlement ZIP (`markers.csv`).
- On the page the panel, the seats of power and the legend stand beside the
  map; the list of businesses and holy sites and the markers (with their
  edit and delete icons) under it.
- Downloads show the symbols drawn at that moment and list only those; a
  legend longer than the map goes on in a second column.

Still to come: perhaps a canvas drawing for the largest cities. Office
holders' homes are not marked on the map (the user's decision, 2026-12-15).

## Coats of arms

Every settlement has a coat of arms (the user's wish, 2026-12-16): a shield
on the settlement page, a banner in the corner of the town map (and in its
downloads). `engine/heraldry.py` designs and draws it, its charges are in
`engine/heraldry_charges.py`, `world/heraldry.py` gathers the facts and keeps
what is stored. No words and no blazon on it or about it: the editor names
things in plain words.

- Derived, like a person's looks: `design(seed, facts, draw)` with
  `make_rng(seed, "arms", draw)`, so no `GENERATION_VERSION`. The facts: the
  community size (0 thorp to 7 metropolis), the wealth slider as the
  generator uses it, the tags, the three resources the settlement is known
  for (`known_for`), the dominant races and the faith with most followers.
  `Settlement.arms` stores `{"draw": n}` ("Draw another" adds one) and, once
  the owner edits the arms, `"design"`, the whole design. "Back to the drawn
  arms" drops the design again. Export and import carry the field.
- Charges: 37 kinds, each in three drawings (`VARIANTS`), so two towns with
  trees need not show the same tree: tree (oak, fir, uprooted), leaf, flower
  (rose, fleur-de-lis, tulip), wheat, grapes, fruit, fish, scallop shell,
  fountain, ship or anchor, mountain, tower or castle, tools or anvil, gem,
  coin or purse, fire, cup or jug, sun, wheel, key, sword or axe, book,
  crown, star, crescent, bull, ram or goat, boar, horse or horseshoe, stag or
  hunting horn, eagle (single, double-headed, wings down), bird (martlet),
  bee or hive, and for the companies' standards (2026-12-17) wolf or hound,
  lion, bear or bear's paw, spear or lance (the generator does not pick
  these four for towns). Each is drawn in its own frame of 100 units from parts (filled
  with the tincture, dark lines and holes, thick outlined lines), and
  `transform` moves, turns and mirrors them (crossed keys, two fish back to
  back). The main charge is weighted: the first resource 8, the second 5, the
  third 3 (`RESOURCE_CHARGES` by name, else `CATEGORY_CHARGES`), each
  terrain, water and condition tag 3 (`TAG_CHARGES`: a port a ship, a
  fortress a tower, a university a book), each race 2 (`RACE_CHARGES`:
  dwarves tools and mountains, elves trees and stars, halflings wheat and
  fruit). A second charge from what is left goes into a chief, the 2nd and 3rd
  quarters or an inescutcheon.
- Tinctures by the rule of tincture: metals (gold, silver; ermine counts as
  one) and colours (red, blue, green, black, purple). The field is a colour
  with metal charges (55%) or the other way round; a charge that would sit
  metal on metal or colour on colour takes another tincture of the arms
  (`on()`), which counterchanges it on a divided field. Colours lean on the
  facts: blue by water, green by forests and elves, black and red by mines,
  dwarves and orcs, purple by magic and capitals; gold is likelier the
  richer the town.
- Complexity (`size_level`): size + (wealth − 50) / 25, + 1 for a capital:
  under 2.5 level 0 (a plain field with one to three charges, sometimes a
  band or a halved field), under 4 level 1 (bands, halved fields, tierced,
  partition lines 35%, a chief 20%), under 5.5 level 2 (quartered, striped
  fields with an inescutcheon, lines 60%, a chief 40%, a border 30%, a
  diaper 30%), else level 3 (also eight wedges and chequy, a chief 50%, a
  border 55% with coins half the time, a diaper 70%). Partition lines are
  wavy by water, embattled for fortresses, frontiers and capitals, zigzag in
  the mountains.
- Outer ornaments: a mural crown of 3 towers for a large town (and a small
  town of level 2), 4 for a small city, 5 for large cities and metropolises,
  of gold for capitals or wealth 70 and up, else of stone. Branches round the
  shield (laurel, oak by forests, palm by deserts and holy places) at level 3
  (80%) and level 2 when rich (50% from wealth 60, else 15%). Crossed things
  behind it at level 2 (30%) and 3 (60%), after the tags: swords (fortress,
  frontier, war), anchors (port), keys (trade route, capital), croziers
  (holy city). Anchors, keys and croziers are drawn slim and outlined, so that
  the ring bow of a key shows above the shield and its bit below.
- Helmet, crest and supporters (the user's wish, 2026-12-17;
  `engine/heraldry_ornaments.py`): a front-facing helmet on the shield
  (closed steel for a burgher, barred steel, barred gold for a capital)
  with mantling in the arms' colour and metal, a twisted wreath and a crest
  (plumes, two wings, two horns, or the main charge again); supporters
  either side on a grassy mound (lions, bears, wolves or stags, rampant: one
  body, the heads from the charges). Helmets and crests belong to families
  and are rare on towns' arms; supporters are common on great towns'. So
  the generator gives supporters at level 3 (45%) and level 2 (15%), lions
  most, bears by forests, mountains, hills and dwarves, wolves on the
  frontier and in the cold, stags by forests and elves; a helmet with
  mantling and crest at level 3 (20%) and 2 (8%), gold for a capital. Their
  own random numbers (`make_rng(seed, "arms ornaments", draw)`), so the
  rest of the arms stay as they were. A helmet takes the wall crown's
  place, supporters the branches'; mantling and crest need a helmet
  (`clean()` keeps to this). No motto (the user's decision). The wall
  crowns stay as they are, of stone or gold with 3 to 5 towers (the user's
  decision, 2026-12-17).
- Holy cities and pilgrimage sites always bear the emblem of the faith with
  most followers (`engine/holy_symbols.py`), always on a colour, in one of
  four places: in a chief (3), in the middle (2; the resource charge then
  moves up into a chief), on a small shield in the middle (2) or in a canton
  (1, only without a chief).
- Shapes: pointed (heater), square with a pointed foot (likelier for dwarves
  and gnomes) and rounded (likelier for halflings). The banner shows the field
  alone, as banners do: pointed, swallow-tailed or fringed after the shield's
  shape, on a pole.
- Drawing: paths, circles and ellipses only, with clip paths and blur, as the
  PDF rasterizer (`world/portrait_image.py`) reads them; crescents and other
  curves that it would cut into corners are built from points.
- Room for the charges (`engine/heraldry_fit.py`, the user's wish,
  2026-12-16): no charge overlaps what it should not, and each keeps a
  margin (3 + 5% of its size, plus half its thick lines) from the borders
  of its space. Its outline (curves and arcs flattened to points no more
  than 3 apart, so no line can slip between them) must lie inside the
  shield or banner (inside the border, 14, when there is one) and inside its
  part of a divided field, or the chief, canton or small shield it is on,
  and outside the chief, canton, small shield, band and crown when it lies
  on the field. A god's emblem in the middle lies over the whole field,
  across its partitions. A charge that does not fit is tried a little to
  each side (8 ways, 10% and 20% of its size away) and made smaller in steps
  of 7%, down to 40%; then the larger of any two that come too close shrinks
  too. Generated arms never need more: the generator does not give a
  divided field a border and a small shield together. Arms edited by hand
  that are too crowded go down to 25%, and a charge with no room even then
  is left out. Placing takes some 25 ms and is cached.
- The editor (`/settlements/<pk>/arms/`): every value a choice from a fixed
  list (`ArmsForm`), checked again by `clean()`; the picture follows the form
  before saving (`?preview=1` on the picture's address draws the form's
  values and saves nothing).

## Daily schedules
Decided with the user 2026-12-18. `engine/schedules.py` (pure), 
`world/schedules.py` (facts, the town's day, the person's day),
`world/schedule_views.py`, `static/js/day_map.js`.

- **Nothing is stored but day numbers.** `Settlement.day` is the town's
  day; `Person.day` a day of a person's own ("Another day" on their page,
  only that person). A plan follows from the settlement seed, the day number
  and stored facts, so the same day always gives the same plan. "New day" on
  the map counts the town's day on and ends everyone's own day.
- **Only facts that are always there.** Job, workplace, profession, faith,
  household, district, family links, personality, alignment, wealth,
  organization, offices, an outbreak made real. Never details,
  relationships or secrets: those are made when a page is first opened, and
  a plan must not change because a page was looked at. So friends for
  visits are not the stored relationships but kin in other households,
  workmates (a staff of more than 12 split into circles of about 12) and a
  neighbourhood circle of about 15 in the district (`circle`, a hash of
  the person), of those the pair affinity of `engine/relationships.py`
  (no personal bias) puts at amicable or better; kin unless adverse.
- **Kinds of day** (`day_kind`, from the town's day number): ordinary 64,
  market 14 (only above 400 inhabitants with shops for daily needs), holy
  day 8 (of the deity with the most followers; only with a faith), rest day
  11, festival 3. A person's own day keeps the town's kind of day.
- **Rules data.** `BusinessType.hours` (OPENING: day 7-18, shop 8-18, early
  4-12, office 8-16, evening 11-24, night 19-4, always, temple 5-21, fields
  5-19) and `BusinessType.customers` (daily, drink, goods, services, care,
  entertainment, night, learning, official, or none);
  `Profession.work_hours` (the opening hours' keys, shifts, street, patrol,
  travel, home, idle; empty: as the workplace is open). Without a
  workplace the category decides (`CATEGORY_HOURS`: farming in the fields,
  labour and trade in the streets, crafts and learning at home, martial on
  patrol, religious at their deity's holy site, performance at a tavern,
  criminal by night). Office holders without a workplace sit 9-14 in a
  building of their role's business types. Staff of a business open
  "always" work a fixed shift of three (`shift_of`); its owner 7-19. Staff of
  a "fields" business work outside the town.
- **First pass** (`plan_day`), per person, by its own random stream:
  1. Work spans with up to 20-30 minutes' jitter. A day off 9% (owners
     5%), never for shifts, patrol, evening, night and temple work. On a rest
     day or festival only those keep working (fields: feeding the animals
     until 9); on a holy day work starts at 11. The venerable without a
     business or office do not work. Travel: 35% of days away from town.
     Patrol: two-hour rounds, alternately in the watch-house and the
     streets.
  2. Sleep 7.5 hours (8 when old), an elf's trance 4 (SRD): up between 6
     and 8, earlier for early work; after night work, sleep into the day;
     bakers early to bed.
  3. Meals: breakfast on waking, midday at work when working (in the
     fields for farmers), else at home or out (wealthier and single people
     eat out more, more on market days and festivals), supper from 17:30.
  4. Worship 8% of days (rest day 45%, festival 30%; clerics, paladins,
     monks, druids and religious jobs 80%; the town faith on its holy day
     85%, at the service 8-10), at their deity's holy site, else prayer at
     home.
  5. Errands 45% (market day 75%, of them 70% at the market), a second one
     less often: a business for daily needs, goods, services or official
     business, open then, in their own district 80% of the time.
  6. Leisure between 5:00 and 23:30 in stretches of 1-3 hours: home,
     a pastime (by class and personality: study, prayer, training, music,
     craft, games, garden, reading, meditation, a walk into the country,
     mending, chatting with neighbours), a visit, a drink (evenings, more
     for extraverts), a walk on a green, an evening's entertainment
     (wealthier people), a night out (from 20:00; chaotic and evil people
     more, never the old or the devout), an organization's meeting, the
     festival. Elves, who trance only four hours, spend the rest of the
     night at home.
  7. The sick of an outbreak made real (ill or helpless) stay in bed; 40%
     see a healer in the morning.
- **Second pass** (`settle_visits`, `resolve_visits`): a visit goes to one
  of the friends who is at home and awake through it by their first-pass
  plan (weighted: kin 3, close 3, amicable 1); none: the time is spent at
  home. Being visited never moves the host, so the second pass changes no
  one else's plan, and a person's page can work out their day from their
  friends' first passes alone (who visits them: their friends' friends').
- **The person's page** works out their day on the spot (about half a
  second in a town of 8,000), folded away under the kind of day until
  opened (it stays open after "Another day": the redirect says
  `?shown=day`). **The map** asks for the whole town's day
  (`TownDay`): made in the request up to `INLINE_MOST` (2,500 adults),
  else in a thread while the dial shows the d20 and "the day is being
  made" (about 4 seconds for 8,000 adults, so about a minute for the
  largest cities). It is kept in the server process, compact (four numbers
  per block), for `KEEP` towns, with a fingerprint of everything a plan
  uses; a person's other day or a new day drops it. Like the generation
  jobs, this assumes one server process.
- **A time of day** (half hours, `STEP`): who is where (`TownDay.at`,
  kept for a few times). Indoors (home, a business, a visit) counts for the
  building (homes from `ensure_homes`; a village or a city drawn in blocks
  has none, so only the totals count them). Walking: from the place of one
  block to the next, at 75 m a minute with 30% for the streets
  (`walk_minutes`, 3 to 60 minutes), ending when the next block begins;
  the dot is the share of the way, moved to the nearest street point.
  Outdoors (streets of their district, the market, a green, the fields)
  is a dot at a spot drawn per person and time. Dots: on the way, working
  outdoors, out (shopping, a walk, the festival), the watch on patrol.
- **On the map** (`static/js/day_map.js`): beside the map's title, a round
  dial with the legend next to it (no counts, user's wish 2026-12-18), noon
  at the top and midnight at the bottom; its ring runs in the page's colours
  (dark brown by night, rust at dawn and dusk, parchment by day) as one
  gradient. The handle is the sun by
  day and the moon by night (before 6, from 19:30); arrow keys move it. The
  map darkens from 17:30 to 20:30 and lightens from 5 to 7. Who is inside a
  building shows only when it is clicked: no counts or lit windows on the map
  (user's wish 2026-12-18). More than 700 dots in view gather in groups,
  clicked to zoom in.
- **Not yet:** children (they stay light records), and plans that change
  with the season.

## Planned
- More hairstyles and headdresses in portraits (the user's wish, 2026-12-15).
  Men's styles first: about a third are drawn combed back, and cropped hair
  looks like it too; ideas are a real crop, a short fringe, a buzz cut, a
  centre parting and inherited hairlines.
- Upload an image of one's own as a person's portrait.
