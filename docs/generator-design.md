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
- Tags: water, coastal, desert, forest, mountain, underground, polluted
  (terrain choices set default tags; more can be added by hand).
- Slider names and tags live in `engine/parameters.py`.

## Seed rules and tags
`rules/data/srd/weight_rules.json` holds the weight rules for classes and
deities. Load them with `python manage.py load_srd`. The loader creates or
updates rules but never deletes them: remove an unwanted rule in the admin.

Allowed tags are listed in `engine/parameters.py` (TAGS). A test fails if a
seed rule uses a tag that is not in that list.

Inspect the effect of settings without a web page:
`python manage.py show_weights --set militarization=100 --tags forest`
(add `--deities` for deities).

## The Settlement model
`world.models.Settlement` stores the inputs: owner, name, seed, population
(10 to 2,000,000), sliders (`parameters`, JSON, missing sliders = 50) and
`tags` (JSON list). Slider names, tags and the population limits live in
`engine/parameters.py`. `engine/demographics.py` holds population
arithmetic, so far the DMG community size category.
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
  `rules/data/srd/businesses.json` and `business_rules.json`, then run
  `python manage.py load_srd`.

Staff sizes and owners come when the people are generated.

## Characters and levels (plan)
Every inhabitant gets a race, an age, a class and a level. Children (under
their race's adulthood age) have no class. Level distribution: about half as
many characters at each level as at the one below (my recollection of the
DMG, to be checked), capped by community size, and shifted by the settlement's
sliders and tags through the weight rules. The current class preview counts
children as having a class; it becomes adults-only when age structure exists.

## Planned
- Race affinity rules (a deity or class depends on the settlement's races).
- Building types with requirements (a basilica needs a large settlement).
- Worship sites in two tiers: shrines and temples, depending on settlement
  size and religiosity.