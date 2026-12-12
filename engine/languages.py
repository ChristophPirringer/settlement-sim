"""The languages a person speaks (3.5 SRD). Pure Python, no Django.

Everyone speaks their race's automatic languages (Common and, for most
races, their own). An Intelligence bonus adds one bonus language per point,
from the race's list plus the class's extra choices (clerics: Abyssal,
Celestial, Infernal; druids: Sylvan; wizards: Draconic). Druids also know
Druidic, their secret language.

Which bonus languages: a mixed-race couple's language comes first (the
spouse's race language, weight SPOUSE_WEIGHT), then the languages of the
settlement's prominent races (PROMINENT_WEIGHT), and any other language on
the list is least likely (weight 1). The choices are the race's (and
class's) bonus list, as in the SRD, plus the spouse's languages (a project
decision, the user's: a dwarf married to an elf may learn Elven, though it
is not on the dwarf list). Druidic is never learned this way.
"""

CLASS_BONUS_LANGUAGES = {
    "cleric": ("Abyssal", "Celestial", "Infernal"),
    "druid": ("Sylvan",),
    "wizard": ("Draconic",),
}
CLASS_AUTOMATIC_LANGUAGES = {"druid": ("Druidic",)}
SPOUSE_WEIGHT = 8
PROMINENT_WEIGHT = 3


def choose_languages(rng, automatic, bonus, int_modifier, class_slug="", spouse=(), prominent=()):
    """The languages of one person, automatic ones first.

    spouse:    the automatic languages of the spouse's race (mixed couples).
    prominent: the automatic languages of the settlement's prominent races.
    """
    spoken = list(dict.fromkeys(list(automatic) + list(CLASS_AUTOMATIC_LANGUAGES.get(class_slug, ()))))
    spouse, prominent = set(spouse) - {"Druidic"}, set(prominent)
    options = sorted(set(bonus) | set(CLASS_BONUS_LANGUAGES.get(class_slug, ())) | spouse - set(spoken))
    for _ in range(max(0, int_modifier)):
        if not options:
            break
        weights = [SPOUSE_WEIGHT if o in spouse else PROMINENT_WEIGHT if o in prominent else 1
                   for o in options]
        choice = rng.choices(options, weights=weights)[0]
        options.remove(choice)
        spoken.append(choice)
    return spoken
