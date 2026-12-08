import json
import re
from pathlib import Path

import pytest

from engine.names import person_name, validate_profile
from engine.people import SEXES

RACES_FILE = Path(__file__).resolve().parents[1] / "rules" / "data" / "srd" / "races.json"
PROFILES = {
    race["slug"]: race["naming"]
    for race in json.loads(RACES_FILE.read_text(encoding="utf-8"))
}
SLUGS = sorted(PROFILES)

DWARF_CLANS = ("hammer", "forge", "beard", "helm", "shield", "axe", "fist", "anvil", "stone", "delve")
HUMAN_FAMILY_ENDINGS = ("ford", "wick", "ham", "ton", "wood", "field", "stead", "brook", "worth")
ELF_FAMILY_ENDINGS = ("nodel", "ion", "thil", "alis", "rian", "ael", "dalen")


def names(slug, count):
    """(given, family) of `count` people, alternating the sexes."""
    return [
        person_name(11, index, slug, SEXES[index % 2], PROFILES)
        for index in range(count)
    ]


def share(names_, letters):
    """The share of names that contain any of the given letters."""
    return sum(any(ch in (g + f).lower() for ch in letters) for g, f in names_) / len(names_)


def test_every_srd_race_has_a_valid_naming_profile():
    assert len(SLUGS) == 7
    for slug in SLUGS:
        validate_profile(PROFILES[slug])


@pytest.mark.parametrize("slug", SLUGS)
def test_names_are_well_formed(slug):
    for given, family in names(slug, 300):
        for name in (given, family):
            assert name.isalpha()
            assert name == name.capitalize()
            assert 3 <= len(name) <= 16


@pytest.mark.parametrize("slug", SLUGS)
def test_given_names_are_mostly_unique(slug):
    given_names = [given for given, _ in names(slug, 300)]

    assert len(set(given_names)) / len(given_names) >= 0.85


def test_elf_names_avoid_harsh_letters():
    for given, family in names("elf", 500):
        assert not any(letter in (given + family).lower() for letter in "kzgx")


def test_half_orc_names_are_harsher_than_elf_names():
    half_orc = share(names("half-orc", 500), "gkz")
    elf = share(names("elf", 500), "gkz")

    assert half_orc > 0.5
    assert elf == 0


def test_half_elves_sound_like_both_parents():
    families = [family.lower() for _, family in names("half-elf", 600)]

    human_like = sum(f.endswith(HUMAN_FAMILY_ENDINGS) for f in families) / len(families)
    elf_like = sum(f.endswith(ELF_FAMILY_ENDINGS) for f in families) / len(families)
    assert human_like > 0.2
    assert elf_like > 0.2


def test_dwarf_clan_names_are_compounds():
    for _, family in names("dwarf", 300):
        assert family.lower().endswith(DWARF_CLANS)


def test_no_name_has_three_identical_letters_in_a_row():
    for slug in SLUGS:
        for given, family in names(slug, 200):
            assert not re.search(r"(.)\1\1", (given + " " + family).lower())