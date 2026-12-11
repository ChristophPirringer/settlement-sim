"""The settlement sliders and tags.

Rule models, the settlement form and the seed-data tests all take their
names from here, so a slider or tag is added in exactly one place.
"""

NEUTRAL_VALUE = 50  # "typical"; rules that scale with a slider have no effect here
MAX_VALUE = 100
# Allowed population range: a small hamlet up to a huge metropolis.
MIN_POPULATION = 10
MAX_POPULATION = 2_000_000

# Sliders: each 0 to 100. Internal name -> label shown to users.
PARAMETERS = {
    "wealth": "Wealth",
    "development": "Level of development",
    "militarization": "Militarization",
    "religiosity": "Religiosity",
    "magic": "Magic prevalence",
    "trade_access": "Trade access",
    "homogeneity": "Racial homogeneity",
    "segregation": "Racial segregation",
    "intermarriage": "Intermarriage acceptance",
    # How cut off the settlement is: high keeps grown children at home and
    # brings few newcomers (engine/families.py).
    "isolation": "Isolation",
}

# Tags: yes/no facts about a settlement. Internal name -> meaning.
TAGS = {
    "water": "Has access to fresh or salt water",
    "coastal": "On the coast",
    "desert": "In a desert",
    "forest": "In or beside a forest",
    "mountain": "In the mountains",
    "underground": "Built underground",
    "polluted": "Heavily polluted land or water",
}


def with_defaults(overrides):
    """Return values for every slider: the given ones, the rest at 50.

    Raises ValueError for an unknown slider name or a value outside 0 to 100,
    so a typo in a name never passes silently.
    """
    unknown = set(overrides) - set(PARAMETERS)
    if unknown:
        raise ValueError(f"Unknown parameter(s): {sorted(unknown)}")

    values = {name: NEUTRAL_VALUE for name in PARAMETERS}
    values.update(overrides)

    for name, value in values.items():
        if not 0 <= value <= MAX_VALUE:
            raise ValueError(f"{name} must be between 0 and {MAX_VALUE}, not {value}.")
    return values