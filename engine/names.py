"""Generating names from per-race phonetic profiles. Pure Python, no Django.

A profile describes the sound of a race's names:

    {"given":  {...part...},
     "family": {...part...}}          (family is optional)

or, for a mixed race, {"blend": {"human": 1, "elf": 1}}: each person then
uses the profile of one of the listed races, chosen by weight.

A part is built from weighted pieces. Every "weighted" value is a dictionary
of text -> weight (a number above 0):

    "syllables":      how many syllables, e.g. {"2": 3, "3": 1}
    "onsets":         how a syllable starts (the empty text means "no consonant")
    "vowels":         the vowel sound of a syllable
    "codas":          how a syllable ends (optional; default: none)
    "suffixes":       optional, with the keys "female", "male" and "any":
                      the final piece of the name, chosen by sex
    "max_consonants": optional, 2 to 5 (default 3): the longest run of
                      consonants allowed in a name
"""
import re

from .rng import make_rng, weighted_choice

MIN_LENGTH = 3
MAX_LENGTH = 16
ATTEMPTS = 25  # how often a rejected name is redrawn before giving up
DEFAULT_MAX_CONSONANTS = 3

SEX_KEYS = ("female", "male", "any")
PART_KEYS = {"syllables", "onsets", "vowels", "codas", "suffixes", "max_consonants"}

_LETTERS_OR_EMPTY = re.compile(r"^[a-z]*$")
_LETTERS = re.compile(r"^[a-z]+$")
_VOWELS = re.compile(r"^[aeiouy]+$")
_SYLLABLE_COUNT = re.compile(r"^[1-5]$")
_SLUG = re.compile(r"^[a-z0-9-]+$")

# Used for races that have no naming profile of their own.
DEFAULT_PROFILE = {
    "given": {
        "syllables": {"2": 3, "3": 1},
        "onsets": {"b": 1, "d": 1, "f": 1, "g": 1, "h": 1, "k": 1, "l": 2, "m": 2,
                   "n": 2, "r": 2, "s": 2, "t": 2, "v": 1, "w": 1, "": 1},
        "vowels": {"a": 3, "e": 3, "i": 2, "o": 2, "u": 1},
        "codas": {"": 6, "n": 1, "r": 1, "l": 1, "s": 1},
        "suffixes": {
            "female": {"a": 3, "ia": 2, "ena": 1},
            "male": {"o": 2, "an": 2, "or": 1},
        },
    },
    "family": {
        "syllables": {"2": 3, "3": 1},
        "onsets": {"b": 1, "d": 1, "f": 1, "g": 1, "h": 1, "k": 1, "l": 2, "m": 2,
                   "n": 2, "r": 2, "s": 2, "t": 2, "v": 1, "w": 1, "": 1},
        "vowels": {"a": 3, "e": 3, "i": 2, "o": 2, "u": 1},
        "codas": {"": 6, "n": 1, "r": 1, "l": 1, "s": 1},
    },
}


def _check_weights(value, label, key_pattern):
    """A dictionary of text -> weight: not empty, valid keys, weights above 0."""
    if not isinstance(value, dict) or not value:
        raise ValueError(f"{label} must be a dictionary with at least one entry.")
    for key, weight in value.items():
        if not isinstance(key, str) or not key_pattern.match(key):
            raise ValueError(f"{label}: {key!r} is not allowed here.")
        if isinstance(weight, bool) or not isinstance(weight, (int, float)) or weight <= 0:
            raise ValueError(f"{label}: the weight of {key!r} must be a number above 0.")


def _validate_part(part, label):
    if not isinstance(part, dict):
        raise ValueError(f"{label} must be a dictionary.")
    unknown = set(part) - PART_KEYS
    if unknown:
        raise ValueError(f"{label}: unknown key(s) {sorted(unknown)}.")
    for required in ("syllables", "onsets", "vowels"):
        if required not in part:
            raise ValueError(f"{label} needs '{required}'.")

    _check_weights(part["syllables"], f"{label}.syllables", _SYLLABLE_COUNT)
    _check_weights(part["onsets"], f"{label}.onsets", _LETTERS_OR_EMPTY)
    _check_weights(part["vowels"], f"{label}.vowels", _VOWELS)
    if "codas" in part:
        _check_weights(part["codas"], f"{label}.codas", _LETTERS_OR_EMPTY)

    if "suffixes" in part:
        suffixes = part["suffixes"]
        if not isinstance(suffixes, dict) or not suffixes:
            raise ValueError(f"{label}.suffixes must be a non-empty dictionary.")
        unknown = set(suffixes) - set(SEX_KEYS)
        if unknown:
            raise ValueError(f"{label}.suffixes: unknown key(s) {sorted(unknown)}.")
        for sex, weights in suffixes.items():
            _check_weights(weights, f"{label}.suffixes.{sex}", _LETTERS)

    if "max_consonants" in part:
        limit = part["max_consonants"]
        if isinstance(limit, bool) or not isinstance(limit, int) or not 2 <= limit <= 5:
            raise ValueError(f"{label}.max_consonants must be a whole number from 2 to 5.")


def validate_profile(profile):
    """Raise ValueError with a readable message if the profile is unusable."""
    if not isinstance(profile, dict):
        raise ValueError("A naming profile must be a dictionary.")

    if "blend" in profile:
        if set(profile) != {"blend"}:
            raise ValueError("A profile with 'blend' must not contain anything else.")
        _check_weights(profile["blend"], "blend", _SLUG)
        return

    unknown = set(profile) - {"given", "family"}
    if unknown:
        raise ValueError(f"Unknown key(s) in the profile: {sorted(unknown)}.")
    if "given" not in profile:
        raise ValueError("A profile needs a 'given' part (or 'blend').")
    _validate_part(profile["given"], "given")
    if "family" in profile:
        _validate_part(profile["family"], "family")


def _build(rng, part, sex):
    """One raw name, before the quality checks.

    The order of the random draws below must not change, or existing seeds
    would give different names.
    """
    count = int(weighted_choice(rng, part["syllables"]))
    codas = part.get("codas", {"": 1})

    pieces = []
    for _ in range(count):
        pieces.append(weighted_choice(rng, part["onsets"]))
        pieces.append(weighted_choice(rng, part["vowels"]))
        pieces.append(weighted_choice(rng, codas))

    suffixes = part.get("suffixes", {})
    options = suffixes.get(sex) or suffixes.get("any")
    if options:
        pieces.append(weighted_choice(rng, options))
    return "".join(pieces)


def _tidy(name):
    """Shorten any run of three or more identical letters to two."""
    return re.sub(r"(.)\1{2,}", r"\1\1", name)


def _too_many_consonants(name, limit):
    # "y" counts as a vowel here. {limit + 1,} means "limit + 1 or more".
    return re.search(rf"[^aeiouy]{{{limit + 1},}}", name) is not None


def make_name(rng, part, sex):
    """A capitalized name built from one part of a profile.

    A name that is too short, too long or has too many consonants in a row is
    redrawn. If no attempt works, the last one is used anyway.
    """
    limit = part.get("max_consonants", DEFAULT_MAX_CONSONANTS)
    name = ""
    for _ in range(ATTEMPTS):
        name = _tidy(_build(rng, part, sex))
        if MIN_LENGTH <= len(name) <= MAX_LENGTH and not _too_many_consonants(name, limit):
            break
    return name.capitalize()


def _resolve(profile, profiles, rng):
    """For a blended profile, pick one of the parent profiles; else return it."""
    if "blend" not in profile:
        return profile
    slug = weighted_choice(rng, profile["blend"])
    target = profiles.get(slug)
    if target is None or "blend" in target:
        raise ValueError(
            f"Cannot blend with {slug!r}: it has no naming profile, or it is a blend itself."
        )
    return target


def person_name(seed, index, race_slug, sex, profiles):
    """The (given name, family name) of one person.

    profiles: dict of race slug -> naming profile. A race without a profile
    uses DEFAULT_PROFILE. The family name is empty if the profile has no
    "family" part. The order of the draws below must not change.
    """
    rng = make_rng(seed, "name", index)
    profile = _resolve(profiles.get(race_slug) or DEFAULT_PROFILE, profiles, rng)

    given = make_name(rng, profile["given"], sex)
    family = make_name(rng, profile["family"], sex) if "family" in profile else ""
    return given, family