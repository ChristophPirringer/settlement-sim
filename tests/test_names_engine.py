import re

import pytest

from engine.names import DEFAULT_PROFILE, person_name, validate_profile

# A tiny profile whose names are easy to predict: every female name ends in
# "a" and every male name in "o".
SIMPLE = {
    "given": {
        "syllables": {"2": 1},
        "onsets": {"b": 1, "d": 1},
        "vowels": {"a": 1, "e": 1},
        "suffixes": {"female": {"a": 1}, "male": {"o": 1}},
    }
}


def given(**changes):
    """SIMPLE with some part of its "given" section changed."""
    return {"given": {**SIMPLE["given"], **changes}}


INVALID_PROFILES = [
    "elf",                                              # not a dictionary
    {},                                                 # no "given" part
    {"given": SIMPLE["given"], "middle": SIMPLE["given"]},  # unknown key
    {"blend": {"human": 1}, "given": SIMPLE["given"]},  # blend plus something else
    {"blend": {}},                                      # empty blend
    given(syllables={}),                                # no entries
    given(onsets={"b": 0}),                             # weight not above zero
    given(onsets={"B": 1}),                             # capital letter
    given(suffixes={"female": {"a1": 1}}),              # digit in a suffix
    given(syllables={"7": 1}),                          # syllable count out of range
    given(suffixes={"other": {"a": 1}}),                # unknown suffix key
    given(vowels={"b": 1}),                             # a consonant as a vowel
    given(max_consonants=9),                            # out of range
    given(onsets={"b": True}),                          # a boolean is not a weight
]


def test_valid_profiles_pass_validation():
    validate_profile(SIMPLE)
    validate_profile(DEFAULT_PROFILE)
    validate_profile({"blend": {"human": 1, "elf": 1}})


@pytest.mark.parametrize("profile", INVALID_PROFILES)
def test_invalid_profiles_are_rejected(profile):
    with pytest.raises(ValueError):
        validate_profile(profile)


def test_a_name_is_repeatable_and_people_differ():
    assert person_name(7, 3, "human", "female", {}) == person_name(7, 3, "human", "female", {})

    names = {person_name(7, index, "human", "female", {}) for index in range(30)}
    assert len(names) > 10


def test_the_sex_decides_the_suffix():
    profiles = {"x": SIMPLE}

    for index in range(30):
        assert person_name(1, index, "x", "female", profiles)[0].endswith("a")
        assert person_name(1, index, "x", "male", profiles)[0].endswith("o")


def test_names_are_capitalised_and_made_of_letters():
    for index in range(200):
        given_name, family_name = person_name(3, index, "anyone", "male", {})

        for name in (given_name, family_name):
            assert name.isalpha()
            assert name == name.capitalize()


def test_the_family_name_is_empty_without_a_family_part():
    assert person_name(1, 1, "x", "male", {"x": SIMPLE})[1] == ""


def test_races_without_a_profile_use_the_default():
    given_name, family_name = person_name(1, 1, "unknown", "male", {})

    assert given_name and family_name


def test_blends_use_each_parent_profile():
    first = {"given": {"syllables": {"2": 1}, "onsets": {"b": 1}, "vowels": {"a": 1},
                       "suffixes": {"any": {"k": 1}}}}      # always "babak"
    second = {"given": {"syllables": {"2": 1}, "onsets": {"d": 1}, "vowels": {"o": 1},
                        "suffixes": {"any": {"z": 1}}}}     # always "dodoz"
    profiles = {"a": first, "b": second, "mix": {"blend": {"a": 1, "b": 1}}}

    names = {person_name(5, index, "mix", "male", profiles)[0] for index in range(200)}

    assert names == {"Babak", "Dodoz"}


def test_a_broken_blend_raises_an_error():
    with pytest.raises(ValueError):
        person_name(1, 1, "mix", "male", {"mix": {"blend": {"nobody": 1}}})

    blend_of_blend = {"a": {"blend": {"b": 1}}, "b": {"blend": {"a": 1}}}
    with pytest.raises(ValueError):
        person_name(1, 1, "a", "male", blend_of_blend)


def test_runs_of_three_identical_letters_are_shortened():
    triple = {"given": {"syllables": {"2": 1}, "onsets": {"": 1}, "vowels": {"a": 1},
                        "suffixes": {"any": {"a": 1}}}}  # would build "aaa"

    for index in range(20):
        name = person_name(1, index, "x", "male", {"x": triple})[0]
        assert not re.search(r"(.)\1\1", name.lower())


def test_names_respect_the_consonant_limit():
    limited = {"given": {"syllables": {"2": 1}, "onsets": {"b": 1, "bl": 1},
                         "vowels": {"a": 1, "e": 1}, "codas": {"": 2, "n": 1},
                         "max_consonants": 2}}

    for index in range(300):
        name = person_name(1, index, "x", "male", {"x": limited})[0]
        assert not re.search(r"[^aeiouy]{3,}", name.lower())