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
- Scale by parameter: weight x strength ** ((value - 50) / 50).
  Value 50 is neutral, 100 gives x strength, 0 gives x 1/strength.
- Rules for the same candidate multiply together.

## Settlement inputs
- Sliders (0 to 100, 50 = typical): wealth, development, militarization,
  religiosity, magic, trade access, homogeneity, segregation,
  intermarriage acceptance.
- Tags: water, coastal, desert, forest, mountain, underground, ...
  (terrain choices set default tags; more can be added by hand).