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

## Planned
- Race affinity rules (a deity or class depends on the settlement's races).
- Building types with requirements (a basilica needs a large settlement).
- Worship sites in two tiers: shrines and temples, depending on settlement
  size and religiosity.